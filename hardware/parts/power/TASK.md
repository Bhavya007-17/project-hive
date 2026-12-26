# Find the power parts

Find the exact batteries, breakers, fuses, sensors, regulators and cables that power the mule and the rover.

Bhavya assigned this to Kyle H. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e10

## Steps

1. **Batteries and alarms:** Find three battery packs and two alarms that beep when a cell gets low.
   - The type is fixed for all robots: 6S LiPo, 6000 mAh, 100C, with a plain XT90 plug, not the anti-spark one
   - One pack for the mule, one for the rover and one spare that all three robots share
   - The biggest pack the maker allows still has to fit 163 × 55 × 54 mm, so add the tolerance to its size
   - The drone flies with the same pack. Keep it near 817 g and agree on one with Austin
   - One alarm per robot. It reads 6 cells on the balance plug (JST-XH, 7 pins) and beeps near 3.5 V per cell, our guess
2. **Main breaker:** Find one 50 A breaker per robot that is also its on and off switch.
   - It trips on its own, stays off until someone resets it, and has a lever you can reach from outside the robot
   - Rated for direct current at 30 V or more. A full pack has 25.2 V
   - Look up how much current it can safely break. The 100C pack you're picking can push 600 A
   - Two mounting screws, and studs for 1/4 in ring lugs on 10 AWG wire
   - Clark plans with 73.4 × 48.3 × 36.6 mm and two 6.6 mm holes. Tell Clark if yours is different
3. **Fuse blocks and fuses:** Find two fuse blocks per robot and the fuses that go with them.
   - Each block has 6 circuits for ATO blade fuses, a shared minus bar and a cover, for 32 V DC or more
   - It carries 50 A or more in total and 30 A on one circuit
   - Fuses for both robots: 4 × 25 A, 10 × 5 A, 1 × 7.5 A and 6 × 1 A
   - Add three inline fuse holders: two for the rover (7.5 A and 1 A) and one for the mule (1 A)
   - Pick the 25 A fuses now, but we order them after the motor test. A stalled motor may draw more than we think
4. **Current sensor:** Find one small board per robot that measures battery voltage and current.
   - It sits in the 10 AWG main wire and has to carry 50 A all the time
   - It reads 30 V or more, and current in both directions, because braking wheels push current back
   - It talks to the wheel controller over I2C. The signal lines must stay at 3.3 V or the controller can break
   - Look for the I2C pull-up voltage in the data sheet. If it isn't there, write that in your row
   - Find its cable too, under 300 mm. A chip that also counts the used charge is a plus
5. **Voltage regulators:** Find two 12 V and four 5 V regulators that run from the battery.
   - All of them take 18 to 30 V in. The pack has 18 V when it's empty and 25.2 V when it's full
   - Mule, 5 V: two with 5 A each. One runs the Raspberry Pi 4 and the wheel controller, one the lights and the buzzer
   - Rover, 12 V: two with 4.5 A or more. One runs the Jetson, LiDAR and contactor coil, one the two arm servos
   - Rover, 5 V: two with 5 A each. One runs the small boards and encoders, one the lights and the buzzer
6. **Cables and plugs:** Find the power cables and plugs that join the battery, regulators and boards.
   - Mule: a short USB-C cable for the Pi 4 with bare wires on the other end, 18 AWG, good for 3 A at 5 V
   - Rover: three barrel plug leads with bare wires. One is 5.5 × 2.5 mm, one is 3.5 × 1.35 mm, one is a spare
   - The big one goes into the Jetson, the small one into the Unitree LiDAR. Check that plus is on the right side
   - Plain XT90 plugs for 10 AWG wire: two pairs for the rover and one pair for the mule

## What I need from you

- Your `parts.csv`, with one exact part in every row
- Each row has maker, part number, shop link, price, size, screw holes and data sheet
- A second choice for every part, and one line on why you picked the first
- The total price for the mule and for the rover

## Links

- [Our first ideas for the mule, under To buy](../../../docs/notes/mule.md)
- [Our first ideas for the rover, under To buy](../../../docs/notes/rover.md)
- [Rover wire list](../../../hardware/rover/wiring/wires.csv)
- [Mule wire list](../../../hardware/mule/wiring/wires.csv)
- [Battery sizes and plugs](../../../docs/notes/parts.md)
- [Motor driver data sheet](https://www.farnell.com/datasheets/4726006.pdf)
- [Raspberry Pi 4, power needs](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-product-brief.pdf)
- [Jetson Orin Nano kit, power jack](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf)
- [Unitree L2 LiDAR manual](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Battery voltage | 18 V empty, 22.2 V nominal, 25.2 V full |
| Limit of our motor drivers | 30 V, never more |
| One wheel motor | 24 V, 5 A or less at rated load, 24.5 A when stalled |
| Fuse for each wire size | 50 A on 10 AWG, 25 A on 14 AWG, 5 A and 7.5 A on 18 AWG, 1 A on 20 or 22 AWG |
| Battery place, inside | at least 163 × 55 × 54 mm, with a 20 mm strap |
| Room planned for one fuse block | 124.3 × 84.2 × 38.6 mm, M4 or #8 screws |
| Room planned for one regulator | 25.4 × 25.4 mm board, 9.5 mm tall, M2 screws, 5 to 10 mm of air around it (our guess) |
| Room planned for the current sensor | 27 × 20 × 6 mm, held by a clip, no screws |
| Address of the current sensor | `0x45` in our first plan. It can't be the same as the motion sensor's |
| Raspberry Pi 4 | 5 V over USB-C, at least 3 A |
| Jetson | 9 to 20 V if it's an Orin Nano kit. Jack 5.5 × 2.5 mm, plus in the center, 3.5 A at most |
| Unitree LiDAR, if it's the L2 | 12 V, 10 W, up to 13 W while it warms up |
| Contactor coil on the rover | 12 V, about 0.46 A |
| Two arm servos | 12 V, 5.4 A together when both are locked. We plan to limit them to about 50% torque |
| Money | 5,000 dollars at most for all parts of all robots together |

## You're done when

- Every row in `parts.csv` is filled, with no missing price, size or link
- A data sheet proves the key number of each part: volts, amps or size
- Every regulator reaches its amps all the time at 25 V in, not just for a moment
- Every part is in stock at a shop that ships to Virginia, and you wrote down the day you looked
- Every part has a second choice with its own shop link

## Working with the others

- Clark needs size and holes of breaker, fuse blocks and regulators by January 9, Shaashwat the current sensor's size. Start there
- Clark and Nischay need the pack size with its tolerance by January 9, for the battery places in the rover and the mule
- We read the Jetson and LiDAR labels after January 19. Until then, plan for an Orin Nano kit and a Unitree L2

## Not part of your task

- Ordering. Send me your list and I'll order it through the university. That takes 1 to 2 weeks
- Wire, ring lugs and spare fuses. They're on the shared supplies list
- The stop buttons, the contactor, the stop board parts and the mule's 12 V regulator. Ayush finds those
- The holders for your parts. Clark draws them for both robots, Shaashwat the clip for the mule's current sensor

Stuck? Ask Anna or Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
