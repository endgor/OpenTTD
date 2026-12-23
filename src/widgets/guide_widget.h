/*
 * This file is part of OpenTTD.
 * OpenTTD is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, version 2.
 * OpenTTD is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU General Public License for more details. You should have received a copy of the GNU General Public License along with OpenTTD. If not, see <https://www.gnu.org/licenses/old-licenses/gpl-2.0>.
 */

/** @file guide_widget.h Types related to the guide widgets. */

#ifndef WIDGETS_GUIDE_WIDGET_H
#define WIDGETS_GUIDE_WIDGET_H

/** Widgets of the #GuideWindow class. */
enum GuideWidgets : WidgetID {
	WID_GU_STEPS, ///< List of all steps.
	WID_GU_TEXT,  ///< Explanation of the current step.
	WID_GU_SHOW,  ///< Show where to do the current step.
	WID_GU_DO,    ///< Do the current step for the player.
};

#endif /* WIDGETS_GUIDE_WIDGET_H */
