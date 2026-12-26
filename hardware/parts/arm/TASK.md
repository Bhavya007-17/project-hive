# Find the arm parts

Pick the exact motors, sensors, controller and camera for the rover's arm, so we can order parts that fit together.

Bhavya assigned this to Anna. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e8

## Steps

1. **Three big motors:** Start here and find one stepper motor that works for joints 1, 2 and 3.
   - John's drawing uses size NEMA 17, 48 mm long, with a 5 mm shaft. If yours is different, tell John right away
   - The shoulder and the elbow need about 0.21 Nm from the motor. We planned with 0.59 Nm holding torque
   - Look for a data sheet with a torque curve, because torque drops when the motor turns faster
   - Joint 1 isn't worked out yet. It turns on a belt, so ask John what it needs
   - Write down the current per phase. The driver depends on it
2. **Three motor drivers:** Find a driver that turns step signals into current for one motor, and take it three times.
   - It runs straight from the battery, 18.0 to 25.2 V. A label that only says 24 V isn't enough
   - It gives at least the current of your motor, about 2 A per phase
   - It has inputs for step, direction and enable, and they have to work with 3.3 V signals
   - It can lower the current while the arm stands still, so the motors don't get too hot
   - Our space for each one is 86 × 55 × 20 mm. Write down the real size and the screw holes
3. **Controller board:** Pick the board that runs the three big motors and reads the arm's sensors.
   - It has to run the firmware you pick in your other task. The AR4 page says which board that code needs
   - Count the pins in our pin list: 19 so far, and enable and motor power sensing aren't in it yet
   - It needs SPI for the angle sensors and USB to the Jetson
   - It gets 5 V from our regulator while USB is plugged in. Check in its guide how to do that safely
   - If it has no screw holes, note its size, so it can sit on a small carrier board
4. **Angle sensors, switches:** Find three angle sensors with magnets and six small end switches.
   - The sensor knows the angle right at power up, so the arm never has to search for its zero
   - It reads a magnet on the end of the joint's shaft, talks SPI and works with 3.3 V. 14 bit is our guess
   - Get the matching magnet too. Note its size and the gap to the sensor from the data sheet
   - The switches guard the ends of travel, two per joint. They have to be wired normally closed
   - Note the screw holes of the sensor board and the switch. John draws both mounts
5. **Wrist and gripper motors:** Find one small smart servo that can turn the wrist or close the jaws, and take it twice.
   - It runs on 12 V and talks over a Feetech STS bus, because we use the `feetech_ros2_driver` software
   - It reports its position and its load or current. That's how we know the box is held
   - It keeps holding when no new command comes. Check when it switches itself off under load
   - The wrist turns 120° each way, and each jaw presses with about 5 N (our guess)
   - Add the USB adapter for its data line. Motor power doesn't run through the adapter
6. **Gray camera and cable:** Find a small gray camera for the wrist, plus one spare cable that fits it.
   - It plugs into USB, needs no special driver (UVC) and works with the `usb_cam` software
   - It gives 1280 × 800 at 10 pictures a second and exposes all pixels at once (global shutter)
   - It sees 70° wide and can be focused by hand at 0.15 to 0.3 m, then locked
   - The cable is 2 m long. Check the plug on the camera side, because it's often not a normal USB plug
   - A board of about 38 × 38 mm fits Alex's bracket. Note its screw holes

## What I need from you

- The arm list `hardware/parts/arm/parts.csv` with every row filled
- In each row: exact part, maker and number, shop link, price and data sheet
- Also in each row: size, screw holes, a second choice and one line why
- Sizes and screw holes that John and Alex B. can draw with by January 9

## Links

- [Our first ideas (section "To buy")](../../../docs/notes/rover.md)
- [Our pin list](../../../firmware/arm/include/pins.h)
- [AR4 arm firmware](https://github.com/Annin-Robotics/ar4_ros_driver)
- [Servo software (feetech_ros2_driver)](https://github.com/ros-physical-ai/feetech_ros2_driver)
- [Camera software (usb_cam)](https://github.com/ros-drivers/usb_cam)
- [Data sheet of the Jetson board, if ours is an Orin Nano](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Battery voltage at the motor drivers | 18.0 to 25.2 V. The robot stops itself at 19.8 V (our guess) |
| Fuse for each motor driver | 5 A |
| Big motor, as drawn today | 42.3 mm square, 48 mm long, 5 mm shaft, four M3 holes on a 31 mm square |
| Turning force of the big motor | at least 0.21 Nm at the shoulder and the elbow, planned with 0.59 Nm |
| Controller pins | 3.3 V at most on every pin |
| Supply for the two small motors | 12 V, about 4.5 A for both together, behind a 7.5 A fuse |
| Small motor, as drawn today | 45.2 × 24.7 × 35 mm, the size of a 7.4 V version. Planned with 30 kg cm at 12 V |
| What the jaws lift | a 127 mm box of about 0.24 kg |
| USB on the Jetson, if it's an Orin Nano | 0.5 A per USB-A port. All four are taken, so the servo adapter goes into USB-C |
| Money for these parts | about $250 to $380 without the spare cable, partly our guess |
| Money for all robots together | at most $5,000 |

## You're done when

- Every row of the list is filled, with a second choice for each part
- A data sheet proves the key number of each part: voltage, current, torque, signal or picture size
- Each part is in stock at a shop that ships to Virginia, and you wrote down the day you checked
- Motor, driver and controller fit together: current, voltage and signal match in the data sheets
- The prices are added up and stand next to our first estimate

## Working with the others

- John needs the size, shaft and screw holes of the big motor, the angle sensor and the switch by January 9
- Alex B. needs the size and screw holes of the small motor and the camera by January 9. Ask Alex how strong the servo has to be
- By January 9 Clark needs the size and holes of the driver and the controller. Kyle needs plugs, voltage and current of each part

## Not part of your task

- Ordering. Send me your list and I'll order it through the university. That takes 1 to 2 weeks
- Worm gears, belt, bearings and shafts. John finds those. Alex B. finds the rods for the gripper
- Fuses, wires and power supplies. Kyle has those
- Mounts and brackets. John, Alex B. and Clark draw them from your sizes

Stuck? Ask Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
