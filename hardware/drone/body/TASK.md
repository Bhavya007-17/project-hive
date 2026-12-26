# Drone body with every hole

Give every part on the drone its spot and its screw holes in the body.

Bhavya assigned this to Benjamin D. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m4

## Steps

1. **Arms and motors:** Finish the bolt holes where the arms meet the body and the motors.
   - Copy the body from `DRONE / Drone Assembly 10/13/2026` into your own design file
   - Give every body its real material, because the CAD says steel everywhere. List the weights
   - Four arm joints with through-bolts: a pocket for the nut inside, a flat seat for the bolt head outside
   - Draw the pads for the motors
2. **Battery:** Make room for the battery, its straps and its plug.
   - The bay needs slots for two straps and an opening in the top plate
   - The pack is as long as the body, so decide how to balance the drone
   - Two ways to do it: a longer bay, or move the Raspberry Pi
3. **Electronics:** Add holes for the flight controller, the Raspberry Pi 5, the regulators and the radio.
   - The fuses need a spot too
   - The part cards on the Drone tab have the holes of every part we already own
   - Austin is still picking the rest, so make those holes parameters
4. **Cameras:** Add holes for the RealSense and for Logan's gimbal.
   - Draw the wedge and the plate that tilt the RealSense 30° down
   - Draw its cone of view: no propeller, leg or arm can be in it
   - The gimbal needs four holes and a slot for the camera ribbon
5. **Landing legs:** Draw the four landing legs.
   - The gimbal has to hang free above the floor
   - With the old gimbal the feet sit at least 102 mm below the body. Update that when Logan has the new height
6. **Weight and fit:** Check that nothing touches, find the balance point, then export.
   - Check the weight, the balance point, the distance to the propellers and the length of every bolt
   - Export the files, write the README, and list all parts with numbers, also the battery pad and the 1 × 1 m landing pad

## What I need from you

- The body, in the HIVE Fusion project
- STEP and print files on GitHub
- A list of the screws and inserts

## Links

- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Body | octagon, 172.7 × 172.7 × 57.2 mm. Motors 438 mm apart side by side, about 620 mm across |
| Arm joint | 4 bolts M5 for each arm, hole Ø5.5, nut pocket 8.2 mm wide and 4.2 mm deep |
| Battery | bay of at least 163 × 55 × 54 mm, strap slots 22 × 3 mm |
| Flight controller and ESC | 30.5 × 30.5 mm |
| Raspberry Pi 5 | 58 × 49 mm, at least 10 mm of air above the cooler |
| RealSense | for a D455: 2 screws M4, 95 mm apart, 5 mm plate. We check the label on ours after January 19 |
| Gimbal | 4 M3 inserts on a circle of Ø50.8 mm, hole Ø4.0 mm and 6.7 mm deep |
| Legs | feet at least 102 mm below the body with the old gimbal |

## Sizes for each part

- [Arm joint: holes in the body](../../../docs/notes/drone.md#arm-joint-holes-in-the-body)
- [Arm joint: holes in the arm roots](../../../docs/notes/drone.md#arm-joint-holes-in-the-arm-roots)
- [Motor pads at the arm ends](../../../docs/notes/drone.md#motor-pads-at-the-arm-ends)
- [Battery pocket, tray and straps](../../../docs/notes/drone.md#battery-pocket-tray-and-straps)
- [Opening in the top plate above the battery](../../../docs/notes/drone.md#opening-in-the-top-plate-above-the-battery)
- [Holder for the battery plug at the rear](../../../docs/notes/drone.md#holder-for-the-battery-plug-at-the-rear)
- [Top deck over the battery](../../../docs/notes/drone.md#top-deck-over-the-battery)
- [Holes for the flight controller and the ESC](../../../docs/notes/drone.md#holes-for-the-flight-controller-and-the-esc)
- [Tray for the Raspberry Pi 5 with its cooler](../../../docs/notes/drone.md#tray-for-the-raspberry-pi-5-with-its-cooler)
- [Fixing points on the front of the body for the RealSense wedge](../../../docs/notes/drone.md#fixing-points-on-the-front-of-the-body-for-the-realsense-wedge)
- [Holes in the body floor for the gimbal dampers](../../../docs/notes/drone.md#holes-in-the-body-floor-for-the-gimbal-dampers)
- [Bosses for the two 5 V regulators](../../../docs/notes/drone.md#bosses-for-the-two-5-v-regulators)
- [Receiver and its antenna holder](../../../docs/notes/drone.md#receiver-and-its-antenna-holder)
- [Places for the two inline fuses](../../../docs/notes/drone.md#places-for-the-two-inline-fuses)
- [Holes for the landing gear](../../../docs/notes/drone.md#holes-for-the-landing-gear)
- [Draw the landing legs](../../../docs/notes/drone.md#draw-the-landing-legs)
- [Draw the RealSense wedge](../../../docs/notes/drone.md#draw-the-realsense-wedge)
- [Draw the aluminum plate for the RealSense](../../../docs/notes/drone.md#draw-the-aluminum-plate-for-the-realsense)
- [Set real materials and masses in the CAD](../../../docs/notes/drone.md#set-real-materials-and-masses-in-the-cad)
- [Balance point](../../../docs/notes/drone.md#balance-point)
- [Interference check of the cones and the propellers](../../../docs/notes/drone.md#interference-check-of-the-cones-and-the-propellers)
- [Bolt lengths in the CAD](../../../docs/notes/drone.md#bolt-lengths-in-the-cad)
- [Count the inserts and screws of the drone](../../../docs/notes/drone.md#count-the-inserts-and-screws-of-the-drone)

## You're done when

- Every drone part on the website has its screw holes in the model, with the hole sizes from its part card
- The balance point is within 5 mm of the middle between the motors
- The propeller tips stay at least 15 mm away from everything
- The lowest point of the gimbal is at least 20 mm above the floor when the drone stands
- Nothing sticks into the camera's cone of view

## Working with the others

- Regulators, fuses and radio from Austin T., with size, weight and screw holes, by January 9

## Not part of your task

- The gimbal. Logan C. has that. You only share the four holes and the room around it
- Guards for the propellers. The drone flies without them
- Printing. We do that once the drawings are final

Stuck? Ask John or Clark first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
