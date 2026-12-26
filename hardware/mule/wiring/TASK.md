# Mule wiring and stop board

Draw a wiring plan of the mule that anyone can build from, and the small stop board.

Bhavya assigned this to Ayush B. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e3

## Steps

1. **Power:** Draw the battery, the breaker, the fuses, the regulators and the motor drivers.
   - Install KiCad 10 and read the wire list
   - Follow the current once from the battery to a motor, and once through the stop circuit
   - Also draw the current sensor, both fuse blocks and the contactor
2. **Signals:** Draw the Pico 2, the encoders, the LiDAR and the Raspberry Pi 4.
   - Show the Pico 2 with all its pins. The pin list is in `firmware/wheels/include/pins.h`
   - Motor drivers, motion sensor, buttons and USB go in too
3. **Stop board:** Draw the board that cuts the motors at a red button. The rover uses it too.
   - Give it its own sheet, with every part and value
   - Plan where each part sits on a board of 50 × 70 mm
   - Work out the voltage at each pin with one button pressed, the other, both, or none
   - Do the same for a wire that is cut and for wires that touch
   - No pin of the Pico ever sees more than 3.3 V
4. **Current check:** Check the current on every wire, every fuse and the USB ports.
   - Add up the USB ports of the Raspberry Pi 4. When the LiDAR starts, everything together takes more than they give
   - Come up with a fix for that
5. **Wire list:** Fill in the table: color, length, plugs, fuse.
   - Add the wires the list doesn't have yet, like encoders, LiDAR and USB. Name the plugs at both ends of every wire
   - Export the PDF and write the README

## What I need from you

- The wiring plan as a PDF
- The stop board drawing
- The finished wire list

## Links

- [Wire list](../../../hardware/mule/wiring/wires.csv)
- [KiCad](https://www.kicad.org/)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Main path | 10 AWG with a 50 A breaker |
| Each motor driver | 14 AWG pair with a 25 A fuse |
| Each regulator | 18 AWG with a 5 A fuse |
| Stop circuit | 12 V, 20 AWG, 1 A fuse. The contactor opens within 10 ms |
| Button voltage at node A | 1.60 V released, 2.42 V button A, 2.98 V button B, 3.30 V both. The Pico pin sees 0.6 times that |
| Same board on the rover | It has one button, and that button's resistors sit at the button, not on the board |
| Wires between Pico and motor driver | under 150 mm, with 4.7 kΩ to ground at each speed pin |
| USB ports of the Raspberry Pi 4 | 1.2 A together. Wi-Fi adapter 0.54 A. If the LiDAR is a C1, 0.80 A at its start and 0.23 A later |

## Sizes for each part

- [Wiring plan, wire sizes and fuse rule](../../../docs/notes/mule.md#wiring-plan-wire-sizes-and-fuse-rule)
- [USB current budget on the Pi 4](../../../docs/notes/mule.md#usb-current-budget-on-the-pi-4)

## You're done when

- KiCad's electrical rules check ends with 0 errors
- Every wire in the drawing is in the list and the other way round
- No fuse is bigger than its wire can take. The table shows it for every line
- The voltage table covers all six states, and you can tell each one from the others
- Someone else can follow any wire from just the PDF

## Working with the others

- On January 18 compare the stop board's connections with Kyle's drawing. The rover uses the same board

## Not part of your task

- Soldering and crimping. That starts in the lab
- The rover's wiring. Kyle H. has that

Stuck? Ask Anna or Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
