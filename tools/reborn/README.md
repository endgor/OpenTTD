# Reborn artwork

These scripts make `reborn.grf`, the optional full colour artwork of the temperate climate.
Terrain is painted by `ground.py`; everything else is a 3D model that Blender renders.

| File | Contents |
| --- | --- |
| `build.py` | List of all models, rendering, packing, and the table `src/table/reborn_sprites.h` |
| `scene.py` | Camera, sun, materials and helpers for models |
| `buildings.py` | Houses, offices, shops, trees and building sites |
| `transport.py` | Vehicles, stations, depots and industries |
| `ground.py` | Land, water, beaches, fields, roads and track |
| `grfwriter.py`, `lz77.c` | Writer for the file format of the game |

## Making the file

You need Python 3.13 and a C compiler.

    pip install bpy numpy pillow scipy
    python3 tools/reborn/build.py baseset/reborn.grf

The first run takes about 15 minutes on four processor cores. Finished models are kept in `tools/reborn/.cache`, so
later runs only render what changed. Remove that directory after changing one of the shared helpers.

Build the game again afterwards, as the table with sprite numbers belongs to the file. The game looks for `reborn.grf`
in the `baseset` directory, next to the base graphics. Without the file, or in another climate, it uses the graphics of
the selected base set.
