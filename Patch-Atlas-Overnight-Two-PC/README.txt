PATCH ATLAS OVERNIGHT CAPTURE

Extract this same ZIP into a local folder on each Windows PC. Keep the extracted
folders separate. Avoid a shared drive or a synchronised folder for live capture.
These two queues are a snapshot for this run: 1,822 objects per PC, covering
Structures, Rocks and Vehicles. Both angles of each object stay on one PC.

Each PC needs a working DayZ installation, Steam, the packed @PatchAtlas_Studio
mod and Python 3.10+ with Pillow and NumPy. Install @PatchAtlas_Objects too for
the PA_ classes. SciPy improves background cleanup and is used by the main
project when rebuilding images. If needed, install the Python packages with:
    python -m pip install Pillow numpy scipy
PC 2 does not need the map repository. The launcher asks for the game or studio
folder if the usual Steam paths do not match. Place @PatchAtlas_Objects alongside
the DayZ executable or in its !Workshop folder so it is loaded.

1. Finish any old capture batch. Start Steam, then Start-PC1.bat on the main PC
   and Start-PC2.bat on the other. Use the same role each time. Leave the DayZ
   windows visible, desktops unlocked, and laptops plugged in with lids open.
   Check the first few photos under Results-PC1 or Results-PC2. Only successful
   saves create JPGs. The local profile contains the DayZ studio log.
2. The workers advance in batches of 100, recording both pictures and unsuccessful
   attempts. Relaunch the same Start file in the same folder to resume.
   Create STOP.txt beside the launcher for a stop after the current batch.
   Remove STOP.txt to resume. Keep the whole results folder.
3. Once both workers have stopped, copy the entire Results-PC2 folder from PC 2
   beside Merge-on-PC1.bat on PC 1. Leave Results-PC1 there too. Run
   Merge-on-PC1.bat. This imports both sets, makes the cutouts and refreshes
   the catalogue. A repeated import skips records already merged. A differing
   photo at the same destination stops the merge and preserves both versions.
4. Run tools\object-search\studio\Push_Object_Finder.bat from your project on
   PC 1 when ready to publish. All overnight capture runs offline from GitHub.
