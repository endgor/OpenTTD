/*
 * This file is part of OpenTTD.
 * OpenTTD is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, version 2.
 * OpenTTD is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public License for more details. You should have received a copy of the GNU General Public License along with OpenTTD. If not, see <https://www.gnu.org/licenses/old-licenses/gpl-2.0>.
 */

/** @file guide_gui.cpp Guide that leads new players to their first working bus line. */

#include "stdafx.h"
#include "guide_gui.h"
#include "command_func.h"
#include "company_base.h"
#include "company_func.h"
#include "depot_base.h"
#include "depot_func.h"
#include "engine_base.h"
#include "engine_func.h"
#include "error.h"
#include "genworld.h"
#include "gui.h"
#include "newgrf_roadstop.h"
#include "openttd.h"
#include "order_cmd.h"
#include "road_cmd.h"
#include "road_func.h"
#include "road_gui.h"
#include "road_map.h"
#include "roadstop_base.h"
#include "roadveh.h"
#include "settings_type.h"
#include "station_base.h"
#include "station_cmd.h"
#include "strings_func.h"
#include "town.h"
#include "tilearea_type.h"
#include "timer/timer.h"
#include "timer/timer_window.h"
#include "vehicle_cmd.h"
#include "vehicle_gui.h"
#include "viewport_func.h"
#include "window_func.h"
#include "window_gui.h"
#include "zoom_func.h"

#include "widgets/guide_widget.h"
#include "widgets/road_widget.h"

#include "table/strings.h"

#include <queue>

#include "safeguards.h"

/** The steps of the guide, in the order in which they are done. */
enum class GuideStep : uint8_t {
	Look, ///< Move the map.
	Town, ///< Find the town.
	Stops, ///< Build two bus stops.
	Depot, ///< Build a road depot.
	Bus, ///< Buy a bus.
	Orders, ///< Tell the bus where to go.
	Start, ///< Start the bus.
	Earn, ///< Wait for the first income.
	Finished, ///< Everything is done.
};
DECLARE_INCREMENT_DECREMENT_OPERATORS(GuideStep)

/** Texts and buttons for a step of the guide. */
struct GuideStepInfo {
	StringID title; ///< Short name for in the list.
	StringID text; ///< Explanation of what to do.
	bool can_show; ///< Whether there is something to show.
	bool can_do; ///< Whether the game can do the step for the player.
};

/** All steps, indexed by #GuideStep. */
static constexpr GuideStepInfo _guide_steps[] = {
	{STR_GUIDE_LOOK_TITLE, STR_GUIDE_LOOK_TEXT, false, false},
	{STR_GUIDE_TOWN_TITLE, STR_GUIDE_TOWN_TEXT, true, false},
	{STR_GUIDE_STOPS_TITLE, STR_GUIDE_STOPS_TEXT, true, true},
	{STR_GUIDE_DEPOT_TITLE, STR_GUIDE_DEPOT_TEXT, true, true},
	{STR_GUIDE_BUS_TITLE, STR_GUIDE_BUS_TEXT, true, true},
	{STR_GUIDE_ORDERS_TITLE, STR_GUIDE_ORDERS_TEXT, true, true},
	{STR_GUIDE_START_TITLE, STR_GUIDE_START_TEXT, true, true},
	{STR_GUIDE_EARN_TITLE, STR_GUIDE_EARN_TEXT, true, false},
	{STR_GUIDE_FINISHED_TITLE, STR_GUIDE_FINISHED_TEXT, false, false},
};

/** Settings to put back once a guided game has been created; empty when no guided game is being created. */
static std::optional<GameSettings> _settings_before_guide;

/**
 * Get the town in which the guide builds its bus line.
 * @return The town with the most inhabitants, or nullptr when there is none.
 */
static const Town *GetGuideTown()
{
	const Town *best = nullptr;
	for (const Town *t : Town::Iterate()) {
		if (best == nullptr || t->cache.population > best->cache.population) best = t;
	}
	return best;
}

/**
 * Find the roads that a bus can reach from the centre of a town, nearest first.
 * @param t The town.
 * @return Tiles with normal road.
 */
static std::vector<TileIndex> FindTownRoads(const Town *t)
{
	static constexpr uint MAX_DISTANCE = 16; ///< Distance from the centre of the town within which to search.

	std::vector<TileIndex> result;
	TileIndex start = INVALID_TILE;
	for (TileIndex tile : TileArea(t->xy, 1, 1).Expand(3)) {
		if (!IsNormalRoadTile(tile) || GetRoadBits(tile, RoadTramType::Road).None()) continue;
		if (start == INVALID_TILE || DistanceManhattan(tile, t->xy) < DistanceManhattan(start, t->xy)) start = tile;
	}
	if (start == INVALID_TILE) return result;

	std::set<TileIndex> visited{start};
	std::queue<TileIndex> queue{{start}};
	while (!queue.empty()) {
		TileIndex tile = queue.front();
		queue.pop();
		if (IsNormalRoadTile(tile)) result.push_back(tile);

		RoadBits bits = GetAnyRoadBits(tile, RoadTramType::Road);
		for (DiagDirection dir = DiagDirection::Begin; dir < DiagDirection::End; ++dir) {
			if (!bits.Any(DiagDirToRoadBits(dir))) continue;
			TileIndex next = TileAddByDiagDir(tile, dir);
			if (!IsValidTile(next) || visited.contains(next) || DistanceManhattan(next, t->xy) > MAX_DISTANCE) continue;
			if (!GetAnyRoadBits(next, RoadTramType::Road).Any(DiagDirToRoadBits(ReverseDiagDir(dir)))) continue;
			visited.insert(next);
			queue.push(next);
		}
	}
	return result;
}

/**
 * Get the stations of the player where buses can stop.
 * @return The stations.
 */
static std::vector<const Station *> GetOwnBusStations()
{
	std::vector<const Station *> result;
	for (const Station *st : Station::Iterate()) {
		if (st->owner == _local_company && st->bus_stops != nullptr) result.push_back(st);
	}
	return result;
}

/**
 * Get the first road depot of the player.
 * @return The depot, or nullptr when there is none.
 */
static const Depot *GetOwnRoadDepot()
{
	for (const Depot *d : Depot::Iterate()) {
		if (IsRoadDepotTile(d->xy) && IsTileOwner(d->xy, _local_company)) return d;
	}
	return nullptr;
}

/**
 * Get the bus of the player that has come furthest with the steps of the guide.
 * @return The vehicle, or nullptr when there is none.
 */
static const RoadVehicle *GetOwnBus()
{
	const RoadVehicle *best = nullptr;
	auto progress = [](const RoadVehicle *v) {
		return std::make_tuple(v->GetDisplayProfitThisYear() + v->GetDisplayProfitLastYear() > 0, v->GetNumOrders() >= 2, !v->vehstatus.Test(VehState::Stopped));
	};
	for (const RoadVehicle *v : RoadVehicle::Iterate()) {
		if (v->owner != _local_company || !v->IsPrimaryVehicle() || !v->IsBus()) continue;
		if (best == nullptr || progress(v) > progress(best)) best = v;
	}
	return best;
}

/**
 * Check whether a vehicle goes to at least two different stations.
 * @param v The vehicle.
 * @return True iff the vehicle can transport something.
 */
static bool HasUsefulOrders(const Vehicle *v)
{
	StationID first = StationID::Invalid();
	for (const Order &order : v->Orders()) {
		if (!order.IsType(OT_GOTO_STATION)) continue;
		StationID station = order.GetDestination().ToStationID();
		if (first == StationID::Invalid()) first = station;
		if (station != first) return true;
	}
	return false;
}

/**
 * Build two bus stops on the roads of a town, near as many houses as possible.
 * @param t The town.
 * @return True iff both stops exist afterwards.
 */
static bool BuildGuideStops(const Town *t)
{
	struct Candidate {
		TileIndex tile; ///< Location for the stop.
		DiagDirection dir; ///< Direction of the road.
		uint houses; ///< Number of house tiles that the stop serves.
	};

	static constexpr uint MIN_DISTANCE = 7; ///< Passengers pay by distance, so do not put stops next to each other.

	auto build = [](DoCommandFlags flags, const Candidate &c) {
		return Command<Commands::BuildRoadStop>::Do(flags, c.tile, 1, 1, RoadStopType::Bus, true, c.dir, GetRoadTypeRoad(c.tile), ROADSTOP_CLASS_DFLT, 0, NEW_STATION, true).Succeeded();
	};

	std::vector<Candidate> candidates;
	for (TileIndex tile : FindTownRoads(t)) {
		RoadBits bits = GetRoadBits(tile, RoadTramType::Road);
		if (bits != ROAD_X && bits != ROAD_Y) continue;
		Candidate c{tile, AxisToDiagDir(bits == ROAD_X ? Axis::X : Axis::Y), 0};
		if (!build(CommandFlagsToDCFlags(GetCommandFlags<Commands::BuildRoadStop>()), c)) continue;
		for (TileIndex near : TileArea(tile, 1, 1).Expand(3)) {
			if (IsTileType(near, TileType::House)) c.houses++;
		}
		candidates.push_back(c);
	}

	/* The player may have built the first stop already. */
	std::vector<TileIndex> stops;
	for (const Station *st : GetOwnBusStations()) stops.push_back(st->bus_stops->xy);

	while (stops.size() < 2) {
		const Candidate *best = nullptr;
		for (const Candidate &c : candidates) {
			if (std::ranges::any_of(stops, [&c](TileIndex stop) { return DistanceManhattan(stop, c.tile) < MIN_DISTANCE; })) continue;
			if (best == nullptr || c.houses > best->houses) best = &c;
		}
		if (best == nullptr) return false;
		if (!Command<Commands::BuildRoadStop>::Post(STR_ERROR_CAN_T_BUILD_BUS_STATION, best->tile, 1, 1, RoadStopType::Bus, true, best->dir, GetRoadTypeRoad(best->tile), ROADSTOP_CLASS_DFLT, 0, NEW_STATION, true)) return false;
		stops.push_back(best->tile);
	}
	return true;
}

/**
 * Build a road depot next to the roads of a town.
 * @param t The town.
 * @return True iff the depot was built.
 */
static bool BuildGuideDepot(const Town *t)
{
	for (TileIndex tile : FindTownRoads(t)) {
		if (!IsTileFlat(tile) || GetRoadBits(tile, RoadTramType::Road).Count() < 2) continue;
		RoadType rt = GetRoadTypeRoad(tile);
		for (DiagDirection dir = DiagDirection::Begin; dir < DiagDirection::End; ++dir) {
			TileIndex depot = TileAddByDiagDir(tile, dir);
			if (!IsValidTile(depot) || !(IsTileType(depot, TileType::Clear) || IsTileType(depot, TileType::Trees))) continue;
			if (!IsTileFlat(depot) || GetTileMaxZ(depot) != GetTileMaxZ(tile)) continue;

			RoadBits entrance = DiagDirToRoadBits(dir);
			bool connected = GetRoadBits(tile, RoadTramType::Road).All(entrance);
			DoCommandFlags test = CommandFlagsToDCFlags(GetCommandFlags<Commands::BuildRoadDepot>());
			if (!connected && Command<Commands::BuildRoad>::Do(test, tile, entrance, rt, {}, TownID::Invalid()).Failed()) continue;
			if (Command<Commands::BuildRoadDepot>::Do(test, depot, rt, ReverseDiagDir(dir)).Failed()) continue;

			if (!Command<Commands::BuildRoadDepot>::Post(STR_ERROR_CAN_T_BUILD_ROAD_DEPOT, depot, rt, ReverseDiagDir(dir))) return false;
			return connected || Command<Commands::BuildRoad>::Post(STR_ERROR_CAN_T_BUILD_ROAD_HERE, tile, entrance, rt, {}, TownID::Invalid());
		}
	}
	return false;
}

/**
 * Buy the fastest bus.
 * @param depot The depot to buy it in.
 * @return True iff the bus was bought.
 */
static bool BuyGuideBus(const Depot *depot)
{
	const Engine *best = nullptr;
	for (const Engine *e : Engine::IterateType(VehicleType::Road)) {
		if (!IsEngineBuildable(e->index, VehicleType::Road, _local_company) || !HasPowerOnRoad(e->VehInfo<RoadVehicleInfo>().roadtype, GetRoadTypeRoad(depot->xy))) continue;
		if (!IsCargoInClass(e->GetDefaultCargoType(), CargoClass::Passengers)) continue;
		if (best == nullptr || e->GetDisplayMaxSpeed() > best->GetDisplayMaxSpeed()) best = e;
	}
	if (best == nullptr) return false;
	return Command<Commands::BuildVehicle>::Post(STR_ERROR_CAN_T_BUY_ROAD_VEHICLE, depot->xy, best->index, true, INVALID_CARGO, ClientID::Invalid);
}

/**
 * Replace the orders of a bus by a line between the first two bus stations.
 * @param v The bus.
 * @return True iff the orders were given.
 */
static bool GiveGuideOrders(const Vehicle *v)
{
	std::vector<const Station *> stations = GetOwnBusStations();
	if (stations.size() < 2) return false;
	for (const Station *st : std::span(stations).first(2)) {
		Order order{};
		order.MakeGoToStation(st->index);
		order.SetNonStopType(OrderNonStopFlag::NonStop);
		order.SetStopLocation(OrderStopLocation::FarEnd);
		if (!Command<Commands::InsertOrder>::Post(STR_ERROR_CAN_T_INSERT_NEW_ORDER, v->tile, v->index, v->GetNumOrders(), order)) return false;
	}
	return true;
}

/** Window with the guide for new players. */
struct GuideWindow : Window {
	GuideStep step = GuideStep::Look; ///< The step to do now.
	Point start_position{}; ///< Position of the map when the guide was opened.

	GuideWindow(WindowDesc &desc, WindowNumber window_number) : Window(desc)
	{
		this->CreateNestedTree();
		this->FinishInitNested(window_number);

		const ViewportData &vp = *GetMainWindow()->viewport;
		this->start_position = {vp.scrollpos_x, vp.scrollpos_y};
		this->OnInvalidateData();
	}

	Point OnInitialPosition(int16_t sm_width, int16_t sm_height, [[maybe_unused]] int window_number) override
	{
		/* The bottom corner is the place where the fewest other windows open. */
		int margin = ScaleGUITrad(12);
		int left = _current_text_dir == TD_RTL ? _screen.width - sm_width - margin : margin;
		return {left, GetMainViewBottom() - sm_height - margin};
	}

	/**
	 * Check whether the player has completed the current step.
	 * @return True iff the guide can go on.
	 */
	bool IsStepDone() const
	{
		switch (this->step) {
			case GuideStep::Look: {
				const ViewportData &vp = *GetMainWindow()->viewport;
				int distance = ScaleByZoom(ScaleGUITrad(100), vp.zoom);
				return Delta(vp.scrollpos_x, this->start_position.x) > distance || Delta(vp.scrollpos_y, this->start_position.y) > distance;
			}

			case GuideStep::Town: {
				const Town *t = GetGuideTown();
				if (t == nullptr) return true;
				const Viewport &vp = *GetMainWindow()->viewport;
				Point pt = RemapCoords2(TileX(t->xy) * TILE_SIZE, TileY(t->xy) * TILE_SIZE);
				return IsInsideBS(pt.x, vp.virtual_left, vp.virtual_width) && IsInsideBS(pt.y, vp.virtual_top, vp.virtual_height);
			}

			case GuideStep::Stops: return GetOwnBusStations().size() >= 2;
			case GuideStep::Depot: return GetOwnRoadDepot() != nullptr;
			case GuideStep::Bus: return GetOwnBus() != nullptr;

			case GuideStep::Orders: {
				const RoadVehicle *v = GetOwnBus();
				return v != nullptr && HasUsefulOrders(v);
			}

			case GuideStep::Start: {
				const RoadVehicle *v = GetOwnBus();
				return v != nullptr && !v->vehstatus.Test(VehState::Stopped);
			}

			case GuideStep::Earn: {
				const Company *c = Company::GetIfValid(_local_company);
				if (c == nullptr) return false;
				return c->cur_economy.income > 0 || c->old_economy[0].income > 0;
			}

			default: return false;
		}
	}

	/** Regularly look whether the player has done something. */
	const IntervalTimer<TimerWindow> progress_interval = {std::chrono::milliseconds(500), [this](auto) {
		if (this->IsStepDone()) {
			++this->step;
			this->ClearHint();
			this->InvalidateData();
		} else if (this->step == GuideStep::Stops) {
			/* Update the number of stops. */
			this->SetWidgetDirty(WID_GU_TEXT);
		}
	}};

	/** Stop pointing at a button. */
	void ClearHint()
	{
		Window *w = FindWindowById(WindowClass::BuildToolbar, TransportType::Road);
		if (w == nullptr) return;
		w->SetWidgetHighlight(WID_ROT_BUS_STATION, TextColour::Invalid);
		w->SetWidgetHighlight(WID_ROT_DEPOT, TextColour::Invalid);
	}

	/**
	 * Open the road toolbar and point at one of its buttons.
	 * @param widget The button.
	 */
	void ShowRoadTool(WidgetID widget)
	{
		const Town *t = GetGuideTown();
		if (t == nullptr) return;
		ScrollMainWindowToTile(t->xy);

		Window *w = FindWindowById(WindowClass::BuildToolbar, TransportType::Road);
		if (w == nullptr) {
			std::vector<TileIndex> roads = FindTownRoads(t);
			w = ShowBuildRoadToolbar(roads.empty() ? ROADTYPE_ROAD : GetRoadTypeRoad(roads.front()));
		}
		if (w == nullptr) return;
		this->ClearHint();
		w->SetWidgetHighlight(widget, TextColour::Yellow);
	}

	/** Show where the player can do the current step. */
	void ShowStep()
	{
		switch (this->step) {
			case GuideStep::Town:
				if (const Town *t = GetGuideTown(); t != nullptr) ScrollMainWindowToTile(t->xy);
				break;

			case GuideStep::Stops: this->ShowRoadTool(WID_ROT_BUS_STATION); break;
			case GuideStep::Depot: this->ShowRoadTool(WID_ROT_DEPOT); break;

			case GuideStep::Bus:
				if (const Depot *d = GetOwnRoadDepot(); d != nullptr) {
					ScrollMainWindowToTile(d->xy);
					ShowDepotWindow(d->xy, VehicleType::Road);
				}
				break;

			case GuideStep::Orders:
				if (const RoadVehicle *v = GetOwnBus(); v != nullptr) {
					if (std::vector<const Station *> stations = GetOwnBusStations(); !stations.empty()) ScrollMainWindowToTile(stations.front()->xy);
					ShowOrdersWindow(v);
				}
				break;

			case GuideStep::Start:
			case GuideStep::Earn:
				if (const RoadVehicle *v = GetOwnBus(); v != nullptr) ShowVehicleViewWindow(v);
				break;

			default: break;
		}
	}

	/** Do the current step for the player. */
	void DoStep()
	{
		const Town *t = GetGuideTown();
		bool success = false;
		switch (this->step) {
			case GuideStep::Stops: success = t != nullptr && BuildGuideStops(t); break;
			case GuideStep::Depot: success = t != nullptr && BuildGuideDepot(t); break;

			case GuideStep::Bus:
				if (const Depot *d = GetOwnRoadDepot(); d != nullptr) success = BuyGuideBus(d);
				break;

			case GuideStep::Orders:
				if (const RoadVehicle *v = GetOwnBus(); v != nullptr) success = GiveGuideOrders(v);
				break;

			case GuideStep::Start:
				if (const RoadVehicle *v = GetOwnBus(); v != nullptr) success = Command<Commands::StartStopVehicle>::Post(STR_ERROR_CAN_T_STOP_START_ROAD_VEHICLE, v->tile, v->index, false);
				break;

			default: return;
		}
		if (!success) ShowErrorMessage(GetEncodedString(STR_GUIDE_CANNOT_DO), GetEncodedString(STR_GUIDE_CANNOT_DO_HINT), WarningLevel::Info);
	}

	/**
	 * Get the explanation of a step.
	 * @param step The step.
	 * @return The text.
	 */
	std::string GetStepText(GuideStep step) const
	{
		const GuideStepInfo &info = _guide_steps[to_underlying(step)];
		switch (step) {
			case GuideStep::Town: {
				const Town *t = GetGuideTown();
				return t == nullptr ? std::string{} : GetString(info.text, t->index, t->cache.population);
			}
			case GuideStep::Stops: return GetString(info.text, std::min<size_t>(GetOwnBusStations().size(), 2));
			default: return GetString(info.text);
		}
	}

	void UpdateWidgetSize(WidgetID widget, Dimension &size, const Dimension &padding, [[maybe_unused]] Dimension &fill, [[maybe_unused]] Dimension &resize) override
	{
		switch (widget) {
			case WID_GU_STEPS:
				size.height = GetCharacterHeight(FontSize::Normal) * (uint)std::size(_guide_steps) + WidgetDimensions::scaled.vsep_normal * ((uint)std::size(_guide_steps) - 1) + WidgetDimensions::scaled.frametext.Vertical();
				size.width = std::max<uint>(size.width, ScaleGUITrad(240));
				break;

			case WID_GU_TEXT: {
				uint width = ScaleGUITrad(240);
				uint height = 0;
				for (GuideStep s = GuideStep::Look; s <= GuideStep::Finished; ++s) height = std::max<uint>(height, GetStringHeight(this->GetStepText(s), width));
				size.width = std::max(size.width, width + WidgetDimensions::scaled.frametext.Horizontal());
				size.height = std::max(size.height, height + WidgetDimensions::scaled.frametext.Vertical());
				break;
			}
		}
	}

	void DrawWidget(const Rect &r, WidgetID widget) const override
	{
		switch (widget) {
			case WID_GU_STEPS: {
				Rect ir = r.Shrink(WidgetDimensions::scaled.frametext);
				int line = GetCharacterHeight(FontSize::Normal) + WidgetDimensions::scaled.vsep_normal;
				bool rtl = _current_text_dir == TD_RTL;
				for (GuideStep s = GuideStep::Look; s <= GuideStep::Finished; ++s) {
					bool done = s < this->step || this->step == GuideStep::Finished;
					TextColour colour = s == this->step ? TextColour::White : (done ? TextColour::Green : TextColour::Black);
					Rect mark = ir.WithWidth(ScaleGUITrad(14), rtl);
					if (done) {
						DrawString(mark, STR_GUIDE_DONE, colour, AlignmentH::Centre);
					} else if (s == this->step) {
						DrawString(mark, rtl ? STR_JUST_LEFT_ARROW : STR_JUST_RIGHT_ARROW, colour, AlignmentH::Centre);
					}
					DrawString(ir.Indent(ScaleGUITrad(18), rtl), _guide_steps[to_underlying(s)].title, colour);
					ir.top += line;
				}
				break;
			}

			case WID_GU_TEXT:
				DrawStringMultiLine(r.Shrink(WidgetDimensions::scaled.frametext), this->GetStepText(this->step), TextColour::Black);
				break;
		}
	}

	void OnInvalidateData([[maybe_unused]] int data = 0, bool gui_scope = true) override
	{
		if (!gui_scope) return;
		const GuideStepInfo &info = _guide_steps[to_underlying(this->step)];
		this->SetWidgetDisabledState(WID_GU_SHOW, !info.can_show);
		this->SetWidgetDisabledState(WID_GU_DO, !info.can_do);
	}

	void OnClick([[maybe_unused]] Point pt, WidgetID widget, [[maybe_unused]] int click_count) override
	{
		switch (widget) {
			case WID_GU_SHOW: this->ShowStep(); break;
			case WID_GU_DO: this->DoStep(); break;
		}
	}

	void Close(int data = 0) override
	{
		this->ClearHint();
		this->Window::Close(data);
	}
};

static constexpr std::initializer_list<NWidgetPart> _nested_guide_widgets = {
	NWidget(NWID_HORIZONTAL),
		NWidget(WWT_CLOSEBOX, Colours::Grey),
		NWidget(WWT_CAPTION, Colours::Grey), SetStringTip(STR_GUIDE_CAPTION, STR_TOOLTIP_WINDOW_TITLE_DRAG_THIS),
		NWidget(WWT_SHADEBOX, Colours::Grey),
		NWidget(WWT_STICKYBOX, Colours::Grey),
	EndContainer(),
	NWidget(WWT_PANEL, Colours::Grey, WID_GU_STEPS), SetFill(1, 0), EndContainer(),
	NWidget(WWT_PANEL, Colours::Grey, WID_GU_TEXT), SetFill(1, 0), EndContainer(),
	NWidget(NWID_HORIZONTAL, NWidContainerFlag::EqualSize),
		NWidget(WWT_PUSHTXTBTN, Colours::Grey, WID_GU_SHOW), SetFill(1, 0), SetStringTip(STR_GUIDE_SHOW, STR_GUIDE_SHOW_TOOLTIP), SetMinimalTextLines(2, 0),
		NWidget(WWT_PUSHTXTBTN, Colours::Grey, WID_GU_DO), SetFill(1, 0), SetStringTip(STR_GUIDE_DO, STR_GUIDE_DO_TOOLTIP), SetMinimalTextLines(2, 0),
	EndContainer(),
};

/** Window definition for the guide. */
static WindowDesc _guide_desc(
	WindowPosition::Manual, "guide", 0, 0,
	WindowClass::Guide, WindowClass::None,
	{},
	_nested_guide_widgets
);

/** Open the guide, or bring it to the front when it is open already. */
void ShowGuideWindow()
{
	if (_game_mode != GameMode::Normal || !Company::IsValidID(_local_company)) return;
	AllocateWindowDescFront<GuideWindow>(_guide_desc, 0);
}

/** Create a small and forgiving world, and open the guide in it. */
void StartGuidedGame()
{
	static constexpr uint32_t GUIDE_SEED = 20261223; ///< Everybody gets the same world, so the guide is known to work.

	_settings_before_guide = _settings_newgame;

	GameSettings &s = _settings_newgame;
	s.game_creation.landscape = LandscapeType::Temperate;
	s.game_creation.map_x = 8;
	s.game_creation.map_y = 8;
	s.game_creation.starting_year = TimerGameCalendar::Year{1995};
	s.game_creation.land_generator = LG_TERRAGENESIS;
	s.game_creation.amount_of_rivers = 0;
	s.difficulty.terrain_type = GenworldMaxHeight::Flat;
	s.difficulty.quantity_sea_lakes = 1;
	s.difficulty.number_towns = 2;
	s.difficulty.industry_density = IndustryDensity::Normal;
	s.difficulty.max_no_competitors = 0;
	s.difficulty.max_loan = 500000;
	s.difficulty.initial_interest = 2;
	s.difficulty.vehicle_breakdowns = VehicleBreakdowns::None;
	s.difficulty.disasters = false;
	s.difficulty.town_council_tolerance = 0;
	s.economy.inflation = false;
	s.construction.command_pause_level = CommandPauseLevel::AllActions;
	s.vehicle.never_expire_vehicles = true;

	StartNewGameWithoutGUI(GUIDE_SEED);
}

/**
 * Put back the settings for new games that the player had before starting a guided game.
 * @return True iff a guided game was being created.
 */
bool RestoreSettingsAfterGuide()
{
	if (!_settings_before_guide.has_value()) return false;

	_settings_newgame = *_settings_before_guide;
	_settings_before_guide.reset();
	return true;
}

/** Open the guide when the game that has just started was made for it. */
void OnNewGameStartedForGuide()
{
	if (RestoreSettingsAfterGuide()) ShowGuideWindow();
}
