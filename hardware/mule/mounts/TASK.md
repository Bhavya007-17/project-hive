# Small mounts and covers for the mule

Draw the last small parts of the mule: contactor spot, sensor clip, covers, antenna holder, lights and skirt.

Bhavya assigned this to Shaashwat M. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m8

## Steps

1. **Set up your files:** Put the mule and your own parts into two separate Fusion files.
   - Open `ATLAS / HIVE_Mule_8020_Hybrid_42PG` in the project HIVE and save it as your own copy, `M8 Mule reference`
   - Make a second, new file `M8 Mule mounts` in millimeters and insert the copy there. The copy itself has no parameters
   - In the mule file y points forward. Our rule is x forward and z up, so turn the mule when you insert it
   - Give sizes that can still change a name under Modify, Change Parameters, like `contactor_hole_gap`
   - Draw stand-in blocks for the contactor, sensor, light strip, buzzer and Wi-Fi adapter
2. **Contactor:** Give the big motor relay a solid spot on the electronics floor.
   - Bolt it down with two M4 bolts, washers and lock nuts. No inserts here, they're too weak for this torque
   - Keep 30 mm free above the terminals for the cable lugs and a tool
   - Standing up it needs 88 mm of height. Today's file has about 94 mm below the top rails, so it just fits
   - Keep it behind the LiDAR, because it's taller than the laser beam
   - Send Nischay the spot and the two holes. Nischay draws them into the floor tiles
3. **Sensor clip and covers:** Draw the clip for the current sensor and the covers for the driver test buttons.
   - The sensor board has no screw holes, so clip it by its edges on the main wire, between breaker and fuse block 1
   - Keep the board off all metal and leave room to pull its small plug
   - Cover the four test buttons on each motor driver. One press runs a motor at full speed, past every software stop
   - Cover only the buttons. The rest of the board needs open air and a screwdriver at both long edges
   - Nobody has published the board height, so make it a parameter. Ask Clark how the cover holds on to the driver tray
4. **Antennas and Wi-Fi:** Stand the antennas up at the back and strap the Wi-Fi adapter under the deck.
   - Our planned adapter has two antenna sockets, so give the holder two spots. Bolt it to the rear lip with an M4 bolt
   - Each antenna stands upright above the aluminum deck, which blocks the signal, and between the two red buttons
   - The deck hangs 1 in over the frame. Lead the cables down through that strip with a grommet, not over the rail
   - Send Nischay the holes in the lip and the deck, and leave a notch in the rear skirt for the cables
   - Give the adapter a clip and a strap slot, with room for a short USB extension, away from the motor cables
5. **Skirt:** Draw yellow panels that close the frame below the deck.
   - Split it into pieces of 240 mm at most, so they fit on our printers. One side has about 280 mm between the wheel plates
   - Leave the whole front open at the height of the LiDAR beam and carry the slot around both front corners
   - Stay at least 0.25 in away from the tires. Today's file has only about 19 mm between frame and tire
   - Make one rear panel easy to take off, so the battery slides out while the deck stays on
   - Keep the breaker lever and the stop plug in reach from outside
6. **Lights and buzzer:** Add a channel for the light strip around the skirt and a spot for the buzzer.
   - Run the channel just below the deck edge and keep it out of the LiDAR slot and away from the tires
   - Fix it with M3 inserts about every 100 mm, our guess. Make the skirt thicker there, the holes are 6.7 mm deep
   - The top rail sits right behind the upper 1 in of the skirt, so put the inserts below it
   - Leave a slot where the wire goes in, and don't cover any skirt screw
   - Put the buzzer inside at the rear, on two M3 inserts
7. **Fit and files:** Check that it all fits together, then save the files we need for printing.
   - Run Fusion's interference check on the whole mule
   - Put in the real holes of the parts we picked and the newest frame
   - Save the design as STEP, each print as `.3mf` or `.stl`, and a PDF drawing with the sizes that matter
   - List screws and inserts with their count, and note for each print the material and which side goes down

## What I need from you

- All mounts, covers and skirt panels in your own file in the HIVE Fusion project
- A STEP file, a PDF drawing and one print file per part
- A list of all screws and inserts, with the material for each print

## Links

- [How parameters work in Fusion](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-MODIFY-CHANGE-PARAMETERS.htm)
- [Contactor data sheet, drawing on page 4](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7158/ALEV100_DataSheet_05-Feb-2025.pdf)
- [Motor driver data sheet, drawing on page 2](https://www.farnell.com/datasheets/4726006.pdf)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Contactor, stand-in ALEV100-B | 2 M4 holes 46.2 mm apart, 53.9 mm wide, 58.0 mm tall, bolts at 2.3 N·m |
| Contactor lead for the coil | 390 mm long |
| Current sensor board | 27 × 20 × 6 mm, no holes |
| Motor driver board | 78.74 × 88.90 mm, 4 holes Ø3.0 mm on 73.66 × 83.82 mm, screws M2.5 |
| Test buttons on the driver | about 15 × 15 mm next to one corner on the signal side, read from a picture |
| Air above the driver board | 15 mm, our guess |
| Wi-Fi adapter | 87 × 29 × 12 mm without antennas, our notes say two RP-SMA sockets |
| Frame | 18 × 18 in, posts 4.375 in, floor tiles 79.4 mm above the ground |
| Frame height for the skirt | about 162 mm from the bottom of the lower rail to the top of the upper rail |
| Deck plate | 20 × 20 in, 1 in past the frame on every side |
| Cargo zone, keep it empty | 16 × 16 in, starts 50.8 mm behind the front edge |
| Rear lip | aluminum angle 3/4 × 3/4 × 1/8 in, 19 mm high |
| LiDAR beam above the ground | about 109 mm with a C1, about 100 or 121 mm with an A1M8 |
| LiDAR slot to start with | 95 to 125 mm above the ground, our guess. It covers every LiDAR we might have |
| Skirt screws | 1/4-20 × 1/2 in into rail nuts, clearance hole 6.6 mm |
| Skirt at each screw | at least 4.5 mm thick, or the screw hits the bottom of the rail slot |
| Battery opening, clear size | more than 55 × 54 mm, the pack comes out lengthwise |
| Light strip, stand-in | 10 mm wide, 12.5 × 4 mm with its sleeve, one light every 33 mm |
| M3 insert | hole Ø4.0 mm, 6.7 mm deep |
| Material | PETG, yellow for the skirt |

## Sizes for each part

- [Mount for the contactor](../../../docs/notes/mule.md#mount-for-the-contactor)
- [Clip for the current sensor board](../../../docs/notes/mule.md#clip-for-the-current-sensor-board)
- [Channel for the light band and mount for the buzzer](../../../docs/notes/mule.md#channel-for-the-light-band-and-mount-for-the-buzzer)
- [Antenna holder and Wi-Fi adapter clip](../../../docs/notes/mule.md#antenna-holder-and-wi-fi-adapter-clip)
- [Covers over the driver test buttons](../../../docs/notes/mule.md#covers-over-the-driver-test-buttons)
- [Skirt panels](../../../docs/notes/mule.md#skirt-panels)

## You're done when

- Fusion's interference check finds no clash between your parts and the mule
- A 30 mm block above the contactor terminals touches nothing
- You can slide the battery out of the back in Fusion with only one panel off
- Flat planes at 100, 109 and 121 mm above the ground hit none of your parts in front of the LiDAR
- Change one hole distance in the parameters and the model updates without errors

## Working with the others

- Ayush, Kyle and Adam W. pick the exact contactor, sensor, lights and buzzer by January 9. Use blocks and slots until then
- Nischay is still changing the frame and adding the LiDAR plate. Work on today's mule file and swap in the new one at the end
- Clark draws the battery cradle, breaker and red buttons. Use plain blocks, then compare with the real ones on January 18

## Not part of your task

- Printing and ordering. We do that once the drawings are final
- Trays for the boards, battery, breaker and red buttons. Clark does those
- The frame, deck, floor tiles and LiDAR plate. Nischay does those
- A drawn route for every cable. We do that once the layout and the wire list are final

Stuck? Ask John or Clark first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
