# Patch Atlas Studio: setup

Patch Atlas Studio is a blank DayZ world: a flat, plain grey floor 5 km square, with no buildings, trees, grass or weather, and fixed daylight. Its offline mission can photograph a list of objects one by one, each framed the same way, so the Object Finder gets clean, matching pictures.

## What's in this folder

| Folder | What it is |
| --- | --- |
| `@PatchAtlas_Studio/` | The mod: mission, launcher, mod info. The packed terrain goes in `addons/`. |
| `source/pa_studio/` | The terrain source that you pack with Addon Builder: world config, terrain file and floor material. |
| `workshop_preview.jpg` | The Steam Workshop picture. |

The capture tools are in `tools/object-search/studio/` in your repo.

## 1. Pack the terrain (Addon Builder, once)

1. Copy `@PatchAtlas_Studio` into your DayZ folder: `C:\Program Files (x86)\Steam\steamapps\common\DayZ\`. Your `@PatchAtlas_Objects` should already be there.
2. Open **DayZ Tools → Addon Builder** and fill it in:
   - **Addon source directory:** `...\PatchAtlas_Studio\source\pa_studio`
   - **Destination directory:** `...\DayZ\@PatchAtlas_Studio\addons`
   - **Addon prefix:** `pa_studio`
   - **Binarize:** ticked. This converts the terrain file into the game's format.
3. Click **PACK**. You should get `@PatchAtlas_Studio\addons\pa_studio.pbo`.

If packing fails with an error about the work drive or `P:`, open the **DayZ Tools** launcher, mount the work drive (P:) under Settings, and pack again. If it still fails, click **LOGS** and send the error.

## 2. Look at it

Double-click `@PatchAtlas_Studio\Start_PA_Studio.bat`. DayZ starts offline, in a window, standing on the grey floor. Take a screenshot so we can check the floor colour and lighting.

## 3. Photograph a test batch

From the repo folder:

```
python tools/object-search/studio/make_capture_list.py --limit 25 --shuffle
```

Then:

1. Start the studio: double-click `Start_PA_Studio.bat`.
2. Straight away, run:
   ```
   python tools/object-search/studio/capture.py
   ```
3. Leave the PC alone until it says **Finished**. Anything that covers the DayZ window ends up in the pictures.

The pictures appear in `assets/model-images-studio/`. Problems are logged in `%LOCALAPPDATA%\DayZ\pa_studio_log.txt`.

You can adjust the look at the top of `missions\PAStudio.pa_studio\init.c`:

| Setting | What it changes |
| --- | --- |
| `PAS_HOUR` | Time of day. |
| `PAS_OVERCAST` | Shadow softness. |
| `PAS_YAW`, `PAS_PITCH` | Camera angle. |
| `PAS_MARGIN` | How tightly objects are framed. |

## 4. The full run

```
python tools/object-search/studio/make_capture_list.py
```

Then start the studio and `capture.py` as in step 3. By default this covers Structures, Plants, Rocks and Vehicles: about 7,000 objects, at roughly 2–3 seconds each. To stop part-way, close the game. Running `make_capture_list.py` again lists only the objects that don't have a picture yet.

Then, from the repo folder:

```
python tools/object-search/build_catalogue.py
python tools/object-search/describe_images.py
python tools/object-search/build_catalogue.py
python tools/object-search/build_embeddings.py
python tools/object-search/build_text_index.py
```

`describe_images.py` redoes only the objects that have a new studio picture. Commit `assets/model-images-studio/` and `tools/object-search/`, then push.

## 5. Publish to the Steam Workshop

1. Open **DayZ Tools → Publisher**.
2. Fill it in:
   - **Folder:** `...\DayZ\@PatchAtlas_Studio`
   - **Title:** Patch Atlas Studio
   - **Preview image:** `workshop_preview.jpg`
   - **Tags:** Terrain
   - **Description:** use the text below.
3. Leave **Visibility** on **Private** for the first upload, subscribe to it yourself, and check it loads. Then switch it to **Public**.

If you also publish `@PatchAtlas_Objects`, add it under **Required items**. Without it, the studio still works for objects that have vanilla classes.

Workshop description:

> A blank world for clean screenshots: one flat, plain grey floor 5 km square, with no buildings, trees, grass or weather, and fixed daylight. Good for object and build screenshots, thumbnails and testing.
>
> Start it offline with Start_PA_Studio.bat in the mod folder, or pick "Patch Atlas Studio" in tools that list maps.
>
> The mission can also photograph a list of objects automatically. See README.txt in the mod folder.
>
> This mod is not affiliated or authorized by Bohemia Interactive a.s. Bohemia Interactive, ARMA, DAYZ and all associated logos and designs are trademarks or registered trademarks of Bohemia Interactive a.s.

## Two (or more) PCs

Batches can run on several PCs at the same time without photographing anything twice:

1. On each PC, once: double-click `tools/object-search/studio/Set_Up_This_PC.bat`, enter how many PCs
   there are, then this PC's number (1 on one PC, 2 on the other).
2. Run any `Batch_*.bat` as usual on both. Each PC only photographs its own half of the objects
   (decided from the object names, so the PCs need no contact with each other).
3. Uploads are safe at the same time too: each PC uploads its pictures, gets the other PC's, and
   rebuilds the catalogue from both before uploading it.

`Check_Progress.bat` shows how many of the objects left are this PC's. A PC that finishes its half
just stops; to have it help with the rest afterwards, run `Set_Up_This_PC.bat` again and enter 1 PC.

## Small objects

Small objects (a 9V battery, a bandage, ammo) only fill a little of the game window, so their
pictures used to be blurry blow-ups. The capture tool now measures how far the object reaches from
the middle of the picture; if it's under `ZOOM_BELOW` (55%) of the way to the edge, it asks the game
to zoom the camera in (up to 6x) and takes that view again, so the object fills about 85% of it.
Big objects are untouched. `Batch_Redo_Small_Objects.bat` photographs all gear, weapons and clothing
again to get the sharper pictures (several hours; carries on after a crash).

## Decals

`Batch_Decals.bat` photographs every decal. Upright ones (sign decals, graffiti, painted numbers)
are turned to face the camera on a plain concrete wall. Ground decals (road and runway markings,
patches, manholes) only draw on real terrain, so they're laid on the studio map's ground and looked
down on at `PAS_GROUND_PITCH`; ground decals with "nolc" (no land contact) in the name draw on any
surface, so they go on the wall like the upright ones. Decals that aren't walls themselves go in
the middle of the long 8 m wall, scaled to fit.
The studio takes three shots of each: the wall alone, side 1 and side 2. The capture tool compares
them with the bare wall and keeps side 1, or side 2 if only that one shows. Graffiti that is part
of a wall model is cut down so the paint sits in the middle.
`Batch_Decals_All.bat` photographs every decal again on this PC alone, even ones already done (after a crash it
carries on rather than starting over).
`Batch_Decals_Test.bat` does 6 of them and also keeps `_side1` and `_side2` in
`assets/model-images-studio/_decal_test` to look at. In `mission/init.c`, `PAS_DECAL_WALL` = false
goes back to decals on their own, and `PAS_WALL_LONG_ONLY` = false uses the 4 m wall when it fits.

Which objects count as decals is worked out in `tools/object-search/decal_rules.py`: "decal" or
"graffiti" in the name, anything in `use_decal_mode.txt`, and anything marked with the owner-only
"Mark as decal" button on the Object Finder (read from Patch Atlas at
`https://patch-atlas.com/api/1.1/wf/decal_list`). The Object Finder shows them all in its Decals
section.

## The studio's mission script

`mission/init.c` is the master copy of the studio's mission script. Every batch copies it into
`DayZ\@PatchAtlas_Studio\missions\PAStudio.pa_studio\init.c` when that differs (the first old copy
is kept next to it as `init.c.before_update`), so pulling the repo keeps every PC's studio up to date.
