# Hardware

We draw in the Fusion project HIVE. When a part is final, Bhavya puts its files here, so everyone can print or cut it.

| Folder | What is in it |
|---|---|
| [`drone/`](drone/) | Body, camera gimbal, wiring |
| [`mule/`](mule/) | Body, wheel modules, mounts, wiring |
| [`rover/`](rover/) | Base, the SO-ARM-102 with our fingers and mount, wiring |
| [`arm-station/`](arm-station/) | The fixed arm. After the first demo |
| [`supplies/`](supplies/) | Screws, inserts and wire that all robots share |

The website shows for each robot the parts we have with all their screw holes, what's left to do and what we still buy: https://bhavya007-17.github.io/project-hive/

## Rules for all drawings

- Millimeters. Z points up, X points forward, Y to the left, as in ROS.
- Frames are 1 inch aluminum extrusion (80/20 1010) with 1/4-20 screws. Boards and small parts use metric screws.
- Threads in printed parts are brass heat-set inserts. The hole for each insert is on the website's Supplies page.
- Printed parts are PLA or PETG. Near motors and regulators use PETG.
- Draw the real part, not a box of about its size. If a size is not known yet, write "measure" on the drawing instead of a guess.
- Give each body its real material, so the weight is right.
- Files here: the design as `.step`, printed parts as `.3mf` or `.stl`, a drawing as `.pdf`. At most 25 MB each.
