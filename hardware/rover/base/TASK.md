# Rover base

Finish the base that carries the arm: frame, deck and four wheel modules.

Bhavya is doing this one. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m7

## Steps

1. **Frame:** Redraw the frame in 1 inch 80/20 rails.
   - Copy `ROVER / 00_Master / Hive_R3_Master` into its own design file
   - Delete the old parts first. The lines under "Sizes for each part" further down name them
2. **Wheels:** Fit four of Sungwoo's wheel modules.
   - Draw their seats in the frame
   - The wheels are 101.6 mm in diameter
3. **Deck:** Draw the deck plate and the plate below it.
   - Mark the holes for the arm's turret
   - List the height of every part that sits below the upper deck
4. **LiDAR:** Draw the bracket that holds the LiDAR leaning 45° forward.
   - Draw its cone of view
   - The arm in its parking pose has to stay out of it
5. **Tip check:** Check on paper that the rover doesn't tip and fits everywhere.
   - Three arm poses with the box, feet up
   - Does it fit between two boxes? Their centers are at least 0.65 m apart, so the gap is about 520 mm
   - Does it stay clear of the mule when it loads the box?
6. **Drawings:** Make the drawing, the cut list and the list of screws and brackets.
   - Export the files and write the README
   - Do the tip check and the interference check again on January 18

## What comes out of it

- The base, in the HIVE Fusion project
- Drawings as PDF, plus STEP files
- The cut list

## Links

- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Frame | 1010 rail, about 0.55 m wide, wheelbase 160 mm |
| Turret J1 | 162.5 mm from the left face |
| LiDAR | 45° forward, 4 holes Ø3.4 mm on a circle of Ø51 mm, view 96° to each side of its axis |
| Gap to the mule when loading | 70 mm, allowed 50 to 95 mm |
| Feet | four small support feet under the old base. "Feet up" means they carry nothing |
| When the feet can go | once every tipping ratio is 1.5 or more |
| Arm at the floor pick | flange 363 mm from the axis of J1, 197 mm high, once in front and once at the side |
| Arm at the deck | flange 415 mm high, and 342 mm out at a 50 mm gap, 362 mm at 70 mm, 387 mm at 95 mm |
| Weight of the base, our guess | 10.3 kg with turret and motors |
| Weight of the arm, our guess | upper arm 0.20 kg, elbow 0.08 kg, forearm 0.25 kg, gripper with box 0.69 kg |
| Wheel module as blocks | motor Ø42 × 135.5 mm, coupling Ø41.3 × 53 mm, bearing plate 76 × 162 mm |

## Sizes for each part

- [Redraw the frame in inch 80/20 1010](../../../docs/notes/rover.md#redraw-the-frame-in-inch-8020-1010)
- [Delete the old parts from the CAD](../../../docs/notes/rover.md#delete-the-old-parts-from-the-cad)
- [Deck plate and layout plate with their holes](../../../docs/notes/rover.md#deck-plate-and-layout-plate-with-their-holes)
- [Drawing of the LiDAR bracket](../../../docs/notes/rover.md#drawing-of-the-lidar-bracket)
- [LiDAR field of view against the rover's own parts](../../../docs/notes/rover.md#lidar-field-of-view-against-the-rovers-own-parts)
- [Tip check in the CAD with real materials and masses](../../../docs/notes/rover.md#tip-check-in-the-cad-with-real-materials-and-masses)
- [Rover and mule look different from above](../../../docs/notes/rover.md#rover-and-mule-look-different-from-above)
- [Parking beside the mule: reach and wheel clearance](../../../docs/notes/rover.md#parking-beside-the-mule-reach-and-wheel-clearance)

## It's done when

- Fusion's interference check finds no clash, with the arm parked and with the arm at the floor pick
- The tipping ratio is at least 1.5 in all three arm poses
- The height of every part below the upper deck is listed, and they all fit
- The LiDAR's cone of view is clear with the arm parked. A screenshot shows it

## Working with the others

- Arm from John and gripper from Alex B.: use the poses and weights from the table
- Wheel module from Sungwoo C.: use the three blocks from the table

## Not part of this task

- The arm is John's, the gripper is Alex B.'s
- The wheel module is Sungwoo C.'s, the mounts for the electronics are Clark's
- Printing and ordering. We do that once the drawings are final

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
