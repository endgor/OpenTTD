/*
 * This file is part of OpenTTD.
 * OpenTTD is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, version 2.
 * OpenTTD is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public License for more details. You should have received a copy of the GNU General Public License along with OpenTTD. If not, see <https://www.gnu.org/licenses/old-licenses/gpl-2.0>.
 */

/** @file reborn_gfx.h Drawing with the optional Reborn artwork. */

#ifndef REBORN_GFX_H
#define REBORN_GFX_H

#include "gfx_type.h"
#include "industry_type.h"
#include "house_type.h"
#include "tile_cmd.h"
#include "viewport_type.h"

extern bool _reborn_gfx;

bool IsRebornGfxAvailable();
void LoadRebornGfx();

/** Which sprites to draw for a ground sprite of the original set. */
struct RebornGround {
	SpriteID below = 0; ///< Sprite to draw first, or 0 when there is none.
	SpriteID image = 0; ///< The sprite itself.
	SpriteID above = 0; ///< Sprite to draw afterwards, or 0 when there is none.
};

RebornGround GetRebornGround(SpriteID image, PaletteID pal, const TileInfo &ti);
bool DrawRebornHouse(TileInfo *ti, HouseID house_id);
bool DrawRebornIndustry(TileInfo *ti, IndustryGfx gfx);

#endif /* REBORN_GFX_H */
