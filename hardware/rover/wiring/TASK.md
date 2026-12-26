# Rover wiring

Draw a wiring plan of the whole rover, from the battery to the wheels, the arm and the computer.

Bhavya assigned this to Kyle H. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e4

## Steps

1. **Power:** Draw the battery, the breaker, the fuses and the regulators.
   - Install KiCad 10 and read the wire list
   - Mark in one color what the red button cuts, and in another what stays on
   - Also the current sensor, both fuse blocks, all four regulators and the contactor (the relay the red button opens)
   - The wheel drivers and the stepper drivers go here too
2. **Arm:** Draw the Teensy, the three motor drivers, the angle sensors and the servos.
   - There are three angle sensors and six end switches. Anna sends plugs, volts and amps, and tells you if a pin is wrong
   - The two servos have their own supply
3. **Wheels and sensors:** Draw the Pico 2, encoders, LiDAR, camera and Jetson.
   - The motion sensor, lights, buzzer, USB and Ethernet go in too. Agree with Ayush on the pins for lights and buzzer
   - Ayush draws the stop board. Put it in as a block, with the red button
4. **Lab sheets:** Make two sheets for the wall of the lab.
   - One shows the wire, the fuse and the plug of every circuit
   - The other shows every pin of the Pico 2 and the Teensy
5. **Current check:** Check the current on every wire, every fuse and the USB ports.
   - Add up the current on each regulator and on the USB ports of the Jetson
   - Say what's close to its limit
6. **Wire list:** Fill in the table: color, length, plugs, fuse.
   - Add the wires that aren't in it yet: motors, encoders, USB, sensors, 5 V. Name the plugs at both ends
   - Export the PDF and write the README

## What I need from you

- The wiring plan as a PDF
- The finished wire list

## Links

- [Wire list](../../../hardware/rover/wiring/wires.csv)
- [KiCad](https://www.kicad.org/)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Main path | 10 AWG with a 50 A breaker |
| Each wheel driver | 14 AWG pair with a 25 A fuse |
| Stepper drivers and regulators | 18 AWG with a 5 A fuse each. Servo supply 7.5 A |
| Stop circuit | 12 V, 20 AWG, 1 A fuse |
| Resistors at the button | 470 Ω across its contact NC2 and 470 Ω in series |
| Button voltage at node A | 1.60 V released, 2.42 V pressed. The Pico pin sees 0.6 times that |
| Contacts beside the board | NC3 opens the data wire of the servos, NC4 tells the Teensy (pin 39) |
| Pico 2: encoders | GP2/3, GP6/7, GP10/11, GP20/21 |
| Pico 2: speed and direction | GP8/9, GP12/13, GP14/15, GP16/17 |
| Pico 2: sensor and stop board | motion and current sensor GP4/5. Stop board GP18, GP19, GP26, GP27, GP28 |
| Teensy: motors and sensors | step and direction 0 to 5, SPI 11 to 13, sensor select 8 to 10. First pin map |
| Teensy: switches | end switches 26 to 31, stop contact 39. First pin map |
| USB ports of an Orin Nano kit | 0.5 A each. The Wi-Fi adapter can take 0.54 A |

## Sizes for each part

- [One wiring diagram of the rover from the wiring list](../../../docs/notes/rover.md#one-wiring-diagram-of-the-rover-from-the-wiring-list)
- [Sheet: which wire and which fuse for every circuit](../../../docs/notes/rover.md#sheet-which-wire-and-which-fuse-for-every-circuit)
- [Sheet: every Pico 2 pin and what it does](../../../docs/notes/rover.md#sheet-every-pico-2-pin-and-what-it-does)

## You're done when

- KiCad's electrical rules check ends with 0 errors
- Every wire in the drawing is in the list and the other way round
- No fuse is bigger than its wire can take. The table shows it for every line
- The red button cuts wheels and arm motors. Computer, sensors and gripper stay on
- Someone else can follow any wire from just the PDF

## Working with the others

- Stop board from Ayush B.: draw it as a block with the connections of the wires R14, R19 and R25 to R32
- On January 18 compare the block with Ayush's sheet, connection by connection

## Not part of your task

- The stop board itself. Ayush B. draws it
- Soldering and crimping. That starts in the lab
- The exact Jetson plug, until we've read the label. Mark it as open

Stuck? Ask Anna or Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
