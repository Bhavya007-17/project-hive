# Figure out how to run the arm motors

Find out what the arm's controller has to do, which open firmware we can start from, and what's left for us to write. No code yet.

Bhavya assigned this to Anna. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e2

## Steps

1. **Read the AR4 firmware:** Note what this open-source arm firmware already does for us.
   - It's the Teensy firmware in ar4_ros_driver (MIT)
   - Look at the motion, the sensors, the stop and the messages
2. **Compare:** Put it next to moveo_ros and grblHAL in one small table.
   - Compare board, motion, sensors, stop, messages and license
   - moveo_ros (MIT): an Arduino moves a printed arm by ROS messages. It's for the old ROS 1
   - grblHAL for the Teensy 4 runs machine tools. Read it, but don't copy from it: its license is GPL-3.0
3. **Our arm:** List what's different on our arm: motors, angle sensors, stop button.
   - J2 and J3 have worm gears that should hold the arm without power. We test that in the lab
   - The angle sensors sit on the output shafts, so there's no homing drive
4. **Pins and messages:** Check our pin list, and list every message in and out.
   - Check `include/pins.h` and add the missing pins: enable and motor power sensing. Tell Kyle about every change
   - Give one example of each message
5. **What to write:** List what we need to write, in order, and how we test each part later.
   - Say how to test each part on a laptop, with a loose board, and in the robot
   - Put it all in one file, `plan.md` in `firmware/arm`. Two to four pages

## What I need from you

- A plan, two to four pages: `firmware/arm/plan.md`
- The checked pin list

## Links

- [AR4 arm firmware](https://github.com/Annin-Robotics/ar4_ros_driver)
- [moveo_ros, to compare](https://github.com/jesseweisberg/moveo_ros)
- [grblHAL for the Teensy 4, to compare](https://github.com/grblHAL/iMXRT1062)
- [Our pin list](../../firmware/arm/include/pins.h)
- [What our arm firmware has to do](../../docs/notes/rover.md#firmware-and-software-on-the-robot)
- [Setup guide](../../docs/setup.md)
- [How to get your stuff on GitHub](../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Board | Teensy 4.1 |
| Motors | three steppers, J1 to J3 |
| Angle sensors | one AS5048A on the output shaft of each joint |
| End switches | six, two for each joint |
| No command | stop and lock after 0.2 s |
| Stop button | its contact opens: stop and lock. The same when the motors have no power |
| Sensor and step count differ | by more than 2°: stop, hold, report. The 2° is a guess |

## You're done when

- `plan.md` is two to four pages and says how our arm differs from the AR4
- The table compares the AR4 with the two others
- The plan lists what to write, in order, with a test for each part
- Every signal has a pin, also enable and motor power sensing, and every message has an example

## Not part of your task

- Writing firmware. That starts once we have the parts. The code in this folder is just a frame that builds
- The wrist joint J4 and the gripper. They're servos with their own driver

Stuck? Ask Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
