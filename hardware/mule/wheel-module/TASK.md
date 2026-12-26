# Wheel module

Finish one wheel module that fits both the mule and the rover: motor, coupling, axle, bearings, wheel.

Bhavya assigned this to Sungwoo C. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m6

## Steps

1. **Clean start:** Copy one wheel corner of the mule and fix what overlaps.
   - Take it from `ATLAS / HIVE_Mule_8020_Hybrid_42PG` into your own design file
   - Swap the motor for one with the size from its part card
   - Find the four places where parts overlap today
2. **Bearings:** Model the plate and the printed holder for the two bearings.
   - The plate bolts to the rail
   - The holder keeps two flanged bearings far apart, so the wheel can't wobble
3. **Motor plate:** Draw the aluminum plate with the holes for our gear motor.
   - The motor's collar sits in a hole. With a tight hole you can't shift the motor
   - So pick one: a larger hole with slots, or a tight hole and thin shims at the bearings
   - Write down why
4. **Axle:** Draw the axle and leave room for the coupling.
   - The motor end of the axle is turned down to fit the coupling
   - The coupling needs a window for its set screws
   - A hex key has to reach every screw when it's all mounted
5. **Wheel:** Pick the wheel of the mule and set the axle height.
   - The axle height is the radius of the wheel you pick
   - Move the bearing holes so the deck stays at 217.9 mm
6. **Rover check:** Put two modules into the rover, one on each side.
   - Check that motors and couplings fit between the walls
   - Nobody has measured that room yet, so write down what's left
7. **Drawings:** Make the drawings of the module and a parts list for all eight, four per robot.
   - The two plates and the axle need tolerances
   - Export DXF, STEP and print files
   - Write the README with the order of assembly

## What I need from you

- The module, in the HIVE Fusion project
- Drawings as PDF, plus STEP files
- A parts list for eight modules

## Links

- [What to buy, at the end of the mule's notes](../../../docs/notes/mule.md)
- [What the mule wheel has to do](../../../docs/notes/mule.md#pick-the-cheaper-wheel-and-set-the-axle-height)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Bearing plate | 76 × 162 mm, aluminum 6061, 1/4 in |
| Holes in the bearing plate | four Ø6.6 to the rail, four Ø5.5 on a 40 mm square, one Ø41.3 in the middle |
| Bearings | two, flanged, for a 1/2 in hex axle, Ø28.6 outside, about 51 mm apart |
| Motor | 42 mm, four screw holes M4 on a circle of Ø35 mm |
| Torque when the motor is blocked | 32 N·m |
| Coupling | Ø41.3 × 53 mm, with Ø48 mm of free room |
| Axle | 1/2 in hex, about 176.6 mm, the motor end turned to Ø12 mm |
| Wheel on the mule | 1/2 in hex bore, about 7.6 in across, carries at least 20.5 lb |
| Axle height on the mule | 96.5 mm with our reference wheel am-3936. The CAD has 101.6 mm |
| How far to lower the bearing holes | 101.6 mm minus your wheel's radius |
| Wheel on the rover | 101.6 mm in diameter (4 in), so the axle is 50.8 mm up |
| Room on one axle line | two motors with couplings need 462 mm on either robot. The mule has about 533 mm |

## Sizes for each part

- [Bearing plates: four, 1/4 in aluminum](../../../docs/notes/mule.md#bearing-plates-four-14-in-aluminum)
- [Bearing cartridge: seats, bolts and height](../../../docs/notes/mule.md#bearing-cartridge-seats-bolts-and-height)
- [Motor plates: four, with the right motor holes](../../../docs/notes/mule.md#motor-plates-four-with-the-right-motor-holes)
- [Axle ends and coupling room](../../../docs/notes/mule.md#axle-ends-and-coupling-room)
- [Wheels: replace the placeholders](../../../docs/notes/mule.md#wheels-replace-the-placeholders)
- [Pick the cheaper wheel and set the axle height](../../../docs/notes/mule.md#pick-the-cheaper-wheel-and-set-the-axle-height)
- [Room for the motors and couplings on each axle line](../../../docs/notes/mule.md#room-for-the-motors-and-couplings-on-each-axle-line)
- [Coupling data: ask for the holding torque](../../../docs/notes/mule.md#coupling-data-ask-for-the-holding-torque)
- [Room for four motors and couplings in the frame](../../../docs/notes/rover.md#room-for-four-motors-and-couplings-in-the-frame)
- [Seats for the wheel bearings in the cartridge](../../../docs/notes/rover.md#seats-for-the-wheel-bearings-in-the-cartridge)

## You're done when

- Fusion's interference check finds no clash in the module
- The module fits the mule's rail and the rover's rail in the two assemblies
- The deck stays at 217.9 mm with the wheel you picked. The math is in the README
- Screenshots show that a hex key reaches every screw of the mounted module

## Working with the others

- The rover frame comes from me. Until then draw two rails with 0.55 m from outside to outside
- On January 18 put two modules into the real frame and check again

## Not part of your task

- The frames. Nischay R. does the mule, I'm doing the rover
- Ordering and cutting. We do that once the drawings are final

Stuck? Ask John or Clark first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
