/*
 * This file is part of OpenTTD.
 * OpenTTD is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, version 2.
 * OpenTTD is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public License for more details. You should have received a copy of the GNU General Public License along with OpenTTD. If not, see <https://www.gnu.org/licenses/old-licenses/gpl-2.0>.
 */

/** @file reborn_gfx.cpp Drawing with the optional Reborn artwork. */

#include "stdafx.h"
#include "reborn_gfx.h"
#include "clear_map.h"
#include "debug.h"
#include "fileio_func.h"
#include "gfxinit.h"
#include "house.h"
#include "industry_map.h"
#include "landscape.h"
#include "settings_type.h"
#include "slope_func.h"
#include "spritecache.h"
#include "town.h"
#include "town_map.h"
#include "transparency.h"
#include "viewport_func.h"
#include "water_map.h"

#include "table/reborn_sprites.h"
#include "table/sprites.h"

#include "safeguards.h"

static const std::string REBORN_FILENAME = "reborn.grf"; ///< Name of the file with the artwork, among the base sets.

bool _reborn_gfx = false; ///< Whether the Reborn artwork is loaded for the current game.

/**
 * Check whether the artwork can be used: it is optional, and only covers the temperate climate.
 * @return True iff the artwork should be loaded.
 */
bool IsRebornGfxAvailable()
{
	return _settings_game.game_creation.landscape == LandscapeType::Temperate && FioCheckFileExists(REBORN_FILENAME, Subdirectory::Baseset);
}

static_assert(REBORN_SPRITE_COUNT <= MAX_REBORN_SPRITE_COUNT);

/**
 * Get the position of a tile in a square of tiles that share one large picture.
 * @param ti The tile.
 * @param size The number of tiles along an edge of the square; a power of two.
 * @return The number of the tile within the square.
 */
static uint GetPatternOffset(const TileInfo &ti, uint size)
{
	return (ti.x / TILE_SIZE & (size - 1)) * size + (ti.y / TILE_SIZE & (size - 1));
}

/** Load the artwork, and let it take the place of the original sprites. */
void LoadRebornGfx()
{
	_reborn_gfx = false;
	if (!IsRebornGfxAvailable()) return;

	uint loaded = LoadGrfFile(REBORN_FILENAME, SPR_REBORN_BASE, false);
	if (loaded != REBORN_SPRITE_COUNT) {
		Debug(Facility::Sprite, Severity::Critical, "{} has {} sprites instead of {}, and is not used", REBORN_FILENAME, loaded, REBORN_SPRITE_COUNT);
		return;
	}

	for (const auto &[original, replacement] : _reborn_replacements) DupSprite(SPR_REBORN_BASE + replacement, original);
	for (uint i = 0; i < std::size(_reborn_drive_through); i++) DupSprite(SPR_REBORN_BASE + _reborn_drive_through[i], SPR_ROADSTOP_BASE + i);

	/* The variants that leave out walls at the back look the same, as those walls are never visible. */
	for (uint block = 0; block < 4; block++) {
		SpriteID base = SPR_SLOPES_VIRTUAL_BASE + block * TRKFOUND_BLOCK_SIZE;
		for (uint i = 0; i < TRKFOUND_BLOCK_SIZE; i++) {
			bool original = block == 0 && i + 1 < SLOPES_INCLINED_OFFSET;
			DupSprite(SPR_REBORN_BASE + REBORN_FOUNDATION + i, original ? SPR_FOUNDATION_BASE + 1 + i : base + 1 + i);
		}
		for (uint i = 0; i < HALFTILE_BLOCK_SIZE; i++) {
			DupSprite(SPR_REBORN_BASE + REBORN_FOUNDATION + TRKFOUND_BLOCK_SIZE + i, SPR_HALFTILE_FOUNDATION_BASE + block * HALFTILE_BLOCK_SIZE + i);
		}
	}

	/* Stations and track look cleaner without the original fences. */
	for (SpriteID i = SPR_TRACK_FENCE_FLAT_X; i <= SPR_TRACK_FENCE_SLOPE_NW; i++) DupSprite(SPR_REBORN_BASE + REBORN_EMPTY, i);

	/* The new beaches do not go together with the original rocks in the water. */
	for (uint i = 0; i < NUM_SLOPES; i++) DupSprite(SPR_REBORN_BASE + REBORN_EMPTY, SPR_OVERLAY_ROCKS_WATER_COAST + i);

	/* Plain land is normally chosen per tile, but windows draw these sprites directly. */
	for (uint i = 0; i < NUM_SLOPES; i++) {
		DupSprite(SPR_REBORN_BASE + REBORN_GRASS + i * 16, SPR_FLAT_GRASS_TILE + i);
		for (uint j = 0; j < 3; j++) DupSprite(SPR_REBORN_BASE + REBORN_LAND + (j * NUM_SLOPES + i) * 4, SPR_FLAT_BARE_LAND + j * NUM_SLOPES + i);
	}
	DupSprite(SPR_REBORN_BASE + REBORN_WATER, SPR_FLAT_WATER_TILE);

	_reborn_gfx = true;
}

/**
 * Check whether water next to this tile is shallow.
 * @param x X coordinate of the tile.
 * @param y Y coordinate of the tile.
 * @return True iff there is land on the tile.
 */
static bool IsLandForWater(int x, int y)
{
	if (x < 0 || y < 0 || x >= (int)Map::SizeX() || y >= (int)Map::SizeY()) return false;
	TileIndex tile = TileXY(x, y);
	return !IsTileType(tile, TileType::Void) && !HasTileWaterGround(tile);
}

/**
 * Get the shallow water that belongs on a flat water tile.
 * @param ti The tile.
 * @return The sprite, or 0 when all land is too far away.
 */
static SpriteID GetShallowWater(const TileInfo &ti)
{
	if (ti.tile == INVALID_TILE || !HasTileWaterGround(ti.tile)) return 0;

	int x = TileX(ti.tile);
	int y = TileY(ti.tile);
	uint corners = 0;
	/* Corner 0 is the northern one, followed by west, south and east. */
	static constexpr std::array<std::pair<int, int>, 4> corner_offset = {{{0, 0}, {1, 0}, {1, 1}, {0, 1}}};
	for (uint i = 0; i < corner_offset.size(); i++) {
		int cx = x + corner_offset[i].first;
		int cy = y + corner_offset[i].second;
		if (IsLandForWater(cx - 1, cy - 1) || IsLandForWater(cx, cy - 1) || IsLandForWater(cx - 1, cy) || IsLandForWater(cx, cy)) SetBit(corners, i);
	}
	return corners == 0 ? 0 : SPR_REBORN_BASE + REBORN_SHALLOW + corners;
}

/**
 * Get the slope offset of the ground below a piece of road or track that comes without ground.
 * @param image The sprite of the road or track.
 * @return The offset, or NUM_SLOPES when the sprite does not need ground.
 */
static uint GetGroundBelow(SpriteID image)
{
	/* Slopes of the sprites that contain sloped track and road, in sprite order. */
	static constexpr Slope track_slopes[] = {
		SLOPE_N, SLOPE_E, SLOPE_W, SLOPE_S, SLOPE_SEN, SLOPE_WSE, SLOPE_NWS, SLOPE_ENW, SLOPE_NE, SLOPE_SE, SLOPE_SW, SLOPE_NW,
	};
	/* Slopes of the sloped roads. */
	static constexpr Slope road_slopes[] = {SLOPE_NE, SLOPE_SE, SLOPE_SW, SLOPE_NW};

	static constexpr SpriteID first_sloped_track = SPR_RAIL_TRACK_Y + 12;
	if (IsInsideMM(image, first_sloped_track, first_sloped_track + std::size(track_slopes))) return SlopeToSpriteOffset(track_slopes[image - first_sloped_track]);
	if (IsInsideMM(image, SPR_RAIL_TRACK_Y, SPR_RAIL_TRACK_N_S + 2)) return 0;
	if (IsInsideMM(image, SPR_ROAD_SLOPE_START, SPR_ROAD_SLOPE_START + std::size(road_slopes))) return SlopeToSpriteOffset(road_slopes[image - SPR_ROAD_SLOPE_START]);
	if (IsInsideMM(image, SPR_ROAD_Y, SPR_ROAD_Y + NUM_SLOPES)) return 0;
	if (IsInsideMM(image, SPR_CROSSING_OFF_X_RAIL, SPR_CROSSING_OFF_X_RAIL + 4)) return 0;
	return NUM_SLOPES;
}

/**
 * Choose the sprites for a ground sprite of the original set.
 * Land and water use a different sprite for each tile, which together form a large seamless picture.
 * @param image The original sprite.
 * @param pal The palette it is drawn with.
 * @param ti The tile it is drawn on.
 * @return The sprites to draw.
 */
RebornGround GetRebornGround(SpriteID image, PaletteID pal, const TileInfo &ti)
{
	RebornGround result{.image = image};
	SpriteID sprite = GB(image, 0, SPRITE_WIDTH);

	auto grass = [&ti](uint slope) { return SPR_REBORN_BASE + REBORN_GRASS + slope * 16 + GetPatternOffset(ti, 4); };
	auto land = [&ti](uint kind, uint slope) { return SPR_REBORN_BASE + REBORN_LAND + (kind * NUM_SLOPES + slope) * 4 + GetPatternOffset(ti, 2); };

	if (IsInsideMM(sprite, SPR_FLAT_GRASS_TILE, SPR_FLAT_ROUGH_LAND)) {
		uint slope = sprite - SPR_FLAT_GRASS_TILE;
		result.image = pal == PALETTE_TO_BARE_LAND ? land(0, slope) : grass(slope);
	} else if (IsInsideMM(sprite, SPR_FLAT_BARE_LAND, SPR_FLAT_GRASS_TILE)) {
		result.image = land((sprite - SPR_FLAT_BARE_LAND) / NUM_SLOPES, (sprite - SPR_FLAT_BARE_LAND) % NUM_SLOPES);
	} else if (IsInsideMM(sprite, SPR_FLAT_ROUGH_LAND, SPR_FLAT_ROCKY_LAND_1)) {
		/* The flat variants follow after the slopes. */
		result.image = land(3, sprite < SPR_FLAT_ROUGH_LAND_1 ? sprite - SPR_FLAT_ROUGH_LAND : 0);
	} else if (IsInsideMM(sprite, SPR_FLAT_ROCKY_LAND_1, SPR_FLAT_WATER_TILE)) {
		result.image = land(4, (sprite - SPR_FLAT_ROCKY_LAND_1) % NUM_SLOPES);
	} else if (sprite == SPR_FLAT_WATER_TILE) {
		result.image = SPR_REBORN_BASE + REBORN_WATER + GetPatternOffset(ti, 4);
		result.above = GetShallowWater(ti);
	} else if (IsInsideMM(sprite, SPR_SHORE_BASE, SPR_SHORE_BASE + SHORE_SPRITE_COUNT)) {
		/* The beach sprites come in an order of their own. */
		static constexpr uint8_t shore_slopes[SHORE_SPRITE_COUNT] = {16, 1, 2, 3, 4, 17, 6, 7, 8, 9, 15, 11, 12, 13, 14, 18, 5, 10};
		result.image = SPR_REBORN_BASE + REBORN_SHORE + shore_slopes[sprite - SPR_SHORE_BASE] * 16 + GetPatternOffset(ti, 4);
	} else {
		uint slope = GetGroundBelow(sprite);
		if (slope != NUM_SLOPES) result.below = pal == PALETTE_TO_BARE_LAND ? land(0, slope) : grass(slope);
	}
	return result;
}

/**
 * Draw a building of the artwork on the current tile.
 * @param ti The tile.
 * @param sprite The sprite within the artwork.
 * @param height Height of the building in pixels.
 * @param to The transparency option that applies.
 */
static void DrawRebornBuilding(const TileInfo *ti, int sprite, uint8_t height, TransparencyOption to)
{
	if (IsInvisibilitySet(to)) return;
	SpriteBounds bounds{{}, {TILE_SIZE, TILE_SIZE, height}, {}};
	AddSortableSpriteToDraw(SPR_REBORN_BASE + sprite, PAL_NONE, *ti, bounds, IsTransparencySet(to));
}

/**
 * Draw a town house.
 * @param ti The tile, with its foundation already drawn.
 * @param house_id The type of the house.
 * @return False when the artwork does not have this house.
 */
bool DrawRebornHouse(TileInfo *ti, HouseID house_id)
{
	if (!_reborn_gfx || house_id >= std::size(_reborn_houses)) return false;

	/* All tiles of a building must show the same look. */
	HouseID north_id = house_id;
	TileIndex north = ti->tile + GetHouseNorthPart(north_id);
	int sprite = _reborn_houses[house_id][TileHash2Bit(TileX(north) * TILE_SIZE, TileY(north) * TILE_SIZE)];
	if (sprite < 0) return false;

	static constexpr uint8_t TALL_HOUSE = 60; ///< Houses from this height on stand on paved ground, and use the tall building site.
	uint8_t height = _reborn_house_heights[house_id];
	uint stage = GetHouseBuildingStage(ti->tile);

	DrawGroundSprite(height >= TALL_HOUSE ? SPR_CONCRETE_GROUND : SPR_FLAT_GRASS_TILE, PAL_NONE);
	if (stage != TOWN_HOUSE_COMPLETED) {
		sprite = _reborn_sites[(stage == 0 ? 0 : 2) + (height >= TALL_HOUSE ? 1 : 0)];
	}
	DrawRebornBuilding(ti, sprite, height, TransparencyOption::Houses);
	return true;
}

/**
 * Draw an industry tile.
 * @param ti The tile, with its foundation already drawn.
 * @param gfx The type of the industry tile.
 * @return False when the artwork does not have this industry tile.
 */
bool DrawRebornIndustry(TileInfo *ti, IndustryGfx gfx)
{
	if (!_reborn_gfx || gfx >= std::size(_reborn_industries)) return false;

	int sprite = _reborn_industries[gfx];
	if (sprite < 0) return false;

	/* The pumps of oil wells move. */
	if (IsInsideMM(gfx, GFX_OILWELL_NOT_ANIMATED + 1, GFX_OILWELL_ANIMATED_3 + 1)) {
		sprite = _reborn_industries[GFX_OILWELL_NOT_ANIMATED + (GetAnimationFrame(ti->tile) & 3)];
	}

	static constexpr IndustryGfx GFX_FOREST_FIRST = 16; ///< Growing trees.
	static constexpr IndustryGfx GFX_FOREST_LAST = 17; ///< Trees that are ready for felling.
	if (!IsIndustryCompleted(ti->tile) && !IsInsideMM(gfx, GFX_FOREST_FIRST, GFX_FOREST_LAST + 1)) {
		sprite = _reborn_sites[GetIndustryConstructionStage(ti->tile) == 0 ? 0 : 2];
	}
	DrawGroundSprite(SPR_FLAT_GRASS_TILE, PAL_NONE);
	DrawRebornBuilding(ti, sprite, 80, TransparencyOption::Industries);
	return true;
}
