PATCH ATLAS STUDIO
==================

A blank DayZ world for clean screenshots: one flat, plain grey floor, 5 km square,
with no buildings, trees, grass or weather, and fixed daylight.

PLAY IT
  Double-click Start_PA_Studio.bat. It starts DayZ offline, in a window, on the studio.
  The world is also listed as "Patch Atlas Studio" (class pa_studio) for tools that
  let you pick a map, such as the DayZ Editor.

AUTOMATIC OBJECT PHOTOS (Patch Atlas Object Finder)
  If %LOCALAPPDATA%\DayZ\pa_studio_list.txt exists, the mission shows each object in
  that list on its own, framed by a camera, and waits for the capture tool to take the
  picture. Objects are given by class name or by .p3d path, one per line:  id|name
  Settings (time of day, cloud, camera angle, framing) are at the top of
  missions\PAStudio.pa_studio\init.c.

  Progress and problems are written to %LOCALAPPDATA%\DayZ\pa_studio_log.txt.

This mod is not affiliated or authorized by Bohemia Interactive a.s. Bohemia Interactive,
ARMA, DAYZ and all associated logos and designs are trademarks or registered trademarks
of Bohemia Interactive a.s.
