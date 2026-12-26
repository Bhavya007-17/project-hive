# Mule frame, deck and drawings

Finish the mule's frame and deck in Fusion, with drawings the shop can cut from.

Bhavya assigned this to Nischay R. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m2

## Steps

1. **Frame:** Swap in the right rails and brackets and count every part.
   - Copy `ATLAS / HIVE_Mule_8020_Hybrid_42PG` into a new assembly: frame, deck, floor, wheel modules
   - The lines under "Sizes for each part" further down say what's old or wrong in it. Delete that first
   - Decide if the deck plate lies on the rails or between them. That changes the length of the posts
   - Keep the deck height
2. **Deck:** Draw one flat aluminum plate, top at 217.9 mm, with no lip at the front.
   - Add its holes, the lips at the sides and the back, and the grip mats
   - The front stays open
3. **LiDAR:** Mount it low at the front, with a clear view of the whole front half.
   - The top of its plate is 79.4 mm above the floor
   - We read its label after January 19, so make its holes parameters. Check on paper what it sees
4. **Floor:** Add floor tiles with the holes for all the electronics.
   - Place drivers, Pi 4, Pico, motion sensor, regulators, fuse blocks, stop board and battery first, then draw their holes
   - The part cards on the Mule tab have the holes of every part we already own
5. **Paper checks:** Check the weight, the tipping and the gap to the rover.
   - Put in Sungwoo's wheel module. A tire never touches the frame, and the deck keeps its height
   - Weight and balance point, and tipping with 15 lb at the front edge
   - How much the deck bends
   - The gap to the rover when it loads the box
6. **Drawings:** Make the drawings and the cut list the shop needs.
   - Count the brackets, nuts and screws
   - Export the files, list the parts with their numbers, and write the README

## What I need from you

- The mule, in the HIVE Fusion project
- Drawings as PDF, plus STEP files
- The cut list

## Links

- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Frame | 18 × 18 in of 1010 rail in two layers, on four posts of about 4.375 in |
| Deck | aluminum 6061, 1/8 in, about 20 × 20 in. Top at 215.9 mm plus 2 mm mats |
| Cargo zone | 16 × 16 in, starting 50.8 mm behind the front edge |
| LiDAR plate | top at 79.4 mm above the floor |
| Tire to frame | at least 0.25 in |
| Wheel module as blocks | motor Ø42 × 135.5 mm, coupling Ø41.3 × 53 mm, bearing plate 76 × 162 mm, wheel 193 × 51 mm |
| Weight | 26 lb empty, 41 lb with its load, first estimate |

## Sizes for each part

- [Frame: swap the brackets and count the parts](../../../docs/notes/mule.md#frame-swap-the-brackets-and-count-the-parts)
- [Deck plate: one aluminum plate, no front lip](../../../docs/notes/mule.md#deck-plate-one-aluminum-plate-no-front-lip)
- [Deck lips on the sides and rear](../../../docs/notes/mule.md#deck-lips-on-the-sides-and-rear)
- [Floor tiles: add the holes for the electronics](../../../docs/notes/mule.md#floor-tiles-add-the-holes-for-the-electronics)
- [LiDAR mount, low at the front center](../../../docs/notes/mule.md#lidar-mount-low-at-the-front-center)
- [Real materials and mass in the CAD](../../../docs/notes/mule.md#real-materials-and-mass-in-the-cad)
- [Tip check with 15 lb at the front edge](../../../docs/notes/mule.md#tip-check-with-15-lb-at-the-front-edge)
- [How far the deck plate bends](../../../docs/notes/mule.md#how-far-the-deck-plate-bends)
- [Post length so the mat top is 217.9 mm](../../../docs/notes/mule.md#post-length-so-the-mat-top-is-2179-mm)
- [LiDAR view: beam height, front 180° and the motors](../../../docs/notes/mule.md#lidar-view-beam-height-front-180-and-the-motors)
- [Handoff reach with the rover](../../../docs/notes/mule.md#handoff-reach-with-the-rover)

## You're done when

- The top of the deck, with its mats, is 217.9 mm above the floor in the drawing
- Fusion's interference check finds no clash
- Every tipping ratio is above 1, and you say which one is the lowest
- A table shows the smallest distance to the rover at gaps of 50, 70 and 95 mm
- Someone else counts brackets, nuts and screws in the model and gets the same numbers

## Working with the others

- Wheel module from Sungwoo C.: use the four blocks from the table
- Mounts from Clark: use the holes of the part itself. The electrical team sends you sizes and holes of new parts by January 9
- Shaashwat sends you holes for the floor, lip and deck. On January 18 put in the real module and compare holes with Clark's mounts

## Not part of your task

- The wheel module itself. Sungwoo C. draws it
- The mounts for the electronics. Clark and Shaashwat M. draw them
- Ordering. I order the frame once your drawings are final

Stuck? Ask John or Clark first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
