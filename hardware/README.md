# Hardware

CAD exports, drawings and wiring of the robots. The source of each design is the Fusion project HIVE or a KiCad project; what lies here is what others need to build it.

| Folder | What is in it |
|---|---|
| [`drone/`](drone/) | Body, camera gimbal, wiring |
| [`mule/`](mule/) | Body, wheel module, mounts, wiring |
| [`rover/`](rover/) | Base, arm, gripper, mounts, wiring |
| [`arm-station/`](arm-station/) | The fixed arm. After the first demo |
| [`parts/`](parts/) | The parts we still have to pick: one list for each group of parts |
| [`supplies/`](supplies/) | Screws, inserts and wire that all robots share |

The website shows for each robot the parts we have with all their screw holes, and what is left to do: https://bhavya007-17.github.io/project-hive/. Every number behind it is in [`docs/notes/`](../docs/notes/).

## What goes into a part's folder

`hardware/<robot>/<your part>/` holds:

- the design as `.step`
- every printed part as `.3mf` or `.stl`
- a drawing as `.pdf` with the sizes that matter
- pictures as `.png`
- a `README.md`: what it is, material, print settings, screws and inserts with their number, weight, open questions

Keep every file under 25 MB.

## Rules for all drawings

- Millimeters. Z points up, X points forward, Y to the left, as in ROS.
- Frames are 1 inch aluminum extrusion (80/20 1010) with 1/4-20 screws. Boards and small parts use metric screws.
- Threads in printed parts are brass heat-set inserts. The hole for each insert is on the website's Supplies page.
- Printed parts are PLA or PETG. Near motors and regulators use PETG.
- Draw the real part, not a box of about its size. If a size is not known yet, write "measure" on the drawing instead of a guess.
- Give each body its real material, so the weight is right.
