# Find the control parts

Find the exact small electronics for the mule and the rover, plus one Wi-Fi adapter that works on all three moving robots.

Bhavya assigned this to Adam W. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e7

## Steps

1. **Wheel controller:** Find the small board that runs the four wheels, one for each robot.
   - It has to run the wheel firmware from your other task as it is. The firmware already sets the board type, see Numbers
   - It needs 25 signal pins, 3 of them analog. That's our pin list plus one pin for the lights and one for the buzzer
   - Check the marking on the chip. It has to say A3 or A4, not A2. Ask the shop if the page doesn't show it
   - Find the USB cable too: short, with data wires, USB-A on the computer side. It carries power and data
2. **Motion sensor:** Find the sensor that tells each robot how fast it turns.
   - It gives turning speed, acceleration and a heading without using a magnet, because motors disturb magnets
   - Pick one from the sensor list of linorobot2, so the firmware can read it
   - It talks over I2C at 3.3 V. Address `0x45` is taken by the battery current sensor
   - It needs screw holes, because it sits on a stiff, level pad in the middle of the robot
   - Find the cable to the controller too, about 150 mm. The controller end needs single sockets that fit on pins
3. **Wiring boards and plugs:** Find the blank boards, resistors, terminals and plugs that connect it all.
   - Get two blank boards per robot, about 50 × 70 mm (our guess) with corner holes. One is for Ayush's stop circuit
   - Your board links controller, 2 motor drivers, 4 encoders, motion and current sensor, stop board. Add pins and terminals
   - Get twelve 4.7 kΩ resistors per robot. Four keep the wheels braked if the controller dies, eight are for the encoders
   - The motor's power plug has 2 pins, 3.96 mm apart. The encoder plug has 4 pins, 2.54 mm apart
   - Get the cable side of both plugs with their crimp contacts, for 4 motors on each robot
4. **Lights and buzzer:** Find a light strip and a buzzer that show what the robot is doing.
   - Pick a 5 V color strip where the controller can set every light by itself with one data wire
   - The mule needs about 2.8 m, our guess. The rover's length is still open, so note the price per meter
   - The controller sends 3.3 V. Many 5 V strips want 3.5 V or more, so check that and add a level shifter if needed
   - Pick a 5 V buzzer that makes its own tone, and a small transistor to switch it. One of each per robot
5. **Storage and cooling:** Find storage for both computers and a cooler for the mule's.
   - Mule: storage that its Raspberry Pi 4 can start from, 64 GB or more. A card saves the USB current a drive would take
   - Mule: a heatsink and a 5 V fan for the Pi 4. The body is closed, and the Pi slows down from 80 °C
   - The Pi 4 has about 70 mm of height with its fan. Keep the plugs, the card slot and the four screw holes free
   - Rover: an NVMe drive for the Jetson, M.2 size 2280, 256 to 512 GB. This fits if it's an Orin Nano kit
   - We read the Jetson's label after January 19. Write down what changes if it's another model
6. **Wi-Fi adapter:** Find one adapter with its antenna and cable for the drone, the mule and the rover.
   - It has to work with the Linux driver `mt7921u`. Look for the chip name, not only the brand
   - It needs 5 GHz with 80 MHz wide channels, WPA3, and an antenna that comes off
   - The antenna stands outside the body. On the mule it's above the metal deck with the adapter below, so find a lead
   - Find a short USB 3 extension cable. Compare current, size and weight, because the drone has to carry it
   - We test one adapter first. The other two come after it passes

## What I need from you

- A list with maker, part number, shop link and price for every part
- Size, screw holes and a data sheet for each one
- A second choice for each, and one line on why you like the first
- All of it in `parts.csv` in your folder. The general rows are already in there

## Links

- [Our first ideas for the mule, section To buy](../../../docs/notes/mule.md)
- [Our first ideas for the rover, section To buy](../../../docs/notes/rover.md)
- [Our first ideas for the drone's Wi-Fi](../../../docs/notes/drone.md)
- [Our pin list](../../../firmware/wheels/include/pins.h)
- [linorobot2 firmware with its sensor list](https://github.com/linorobot/linorobot2_hardware/tree/3d18632)
- [Motor driver data sheet](https://www.farnell.com/datasheets/4726006.pdf)
- [Motor and encoder data sheet](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf)
- [Raspberry Pi 4 drawing](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf)
- [Jetson Orin Nano kit, slots and plugs](https://docs.nvidia.com/jetson/orin-nano-devkit/user-guide/latest/hardware_layout.html)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| How many | One set for the mule, one for the rover. Three Wi-Fi adapters in the end |
| Controller board type | `board = rpipico2` in `firmware/wheels/platformio.ini` |
| Controller signals | 8 for the motors, 8 for the encoders, 2 for I2C, 2 for the stop circuit, 3 analog, 2 for lights and buzzer |
| Motor driver input | 0 to 0.8 V is low, 1.5 V and up is high, so 3.3 V is enough |
| Motion sensor | 50 readings a second, at least 100 mm from motors and power wires (our guess) |
| Speed and direction wires | Under 150 mm from the controller to the motor drivers |
| Current for lights and buzzer | 5 A at 5 V on the mule. 84 lights at full white already take about that (our guess) |
| Raspberry Pi 4 board | 85 × 56 mm, four 2.7 mm holes on 58 × 49 mm |
| USB current on the mule | 1.2 A for all ports. The LiDAR takes 0.8 A of it at its start if it's a C1 |
| USB current on the rover | 0.5 A for each port. Our first adapter idea takes up to 0.54 A, so look for less |
| USB current on the drone | 1.6 A for all ports. The depth camera takes up to 0.69 A |
| Wi-Fi network | 5 GHz only, channel 149, 80 MHz wide, WPA3 |
| All parts of all robots | 5,000 dollars at most, so note every price |

## You're done when

- Every row for the mule and the rover is filled, and so is the Wi-Fi row for all three robots
- A data sheet proves the key number of each part, like its voltage, its current or its driver
- Every part is in stock at a shop that ships to Virginia
- Every part has a second choice that meets the same limits
- Someone else can open each link and land on the exact part

## Working with the others

- Clark needs size and screw holes of controller, motion sensor, wiring boards and Pi 4 cooler by January 9, so start there
- By January 9 Shaashwat M. needs sizes for the mule's lights, buzzer and Wi-Fi adapter, and Nischay R. holes for the floor tiles
- Ayush B. and Kyle H. draw the wiring. Until that's in, go by the plugs in the motor and driver data sheets

## Not part of your task

- Ordering. Send me your list and I'll order it through the university. That takes 1 to 2 weeks
- Buying Wi-Fi. I order the first adapter once VT gives its written OK
- Drawing the mounts. Clark does the boards on both robots, Shaashwat M. the mule's lights, buzzer and Wi-Fi
- Soldering and testing. We do that together in the lab after January 19

Stuck? Ask Anna first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
