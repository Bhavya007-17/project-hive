# Figure out how to run the wheel motors

Find out what the wheel controller has to do, which open firmware we can start from, and what's left to write. Mule and rover share it. No code yet.

Bhavya assigned this to Adam W. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e1

## Steps

1. **Read linorobot2:** Note what this open-source wheel firmware already does for us.
   - Read linorobot2_hardware, branch `jazzy`, commit `3d18632`
   - Look at the motors, the encoders, the motion sensor and the messages
2. **Compare:** Put it next to the ROSbot firmware in one small table.
   - Take rosbot-firmware 2.5.0
   - Compare board, control loop, stop rules, messages and license
3. **Stop rules:** List every case where the wheels have to brake and lock.
   - "Lock" means the wheels stay off until a person arms the robot again. Add each limit and what ends the lock
   - The cases are in the wheel firmware notes of the mule and the rover (see Links). Skip F7, that one is for the arm
4. **Pins and messages:** Check our pin list, and list every message in and out.
   - Check `include/pins.h` against both robots' notes and wire lists (`hardware/mule/wiring`, `hardware/rover/wiring`)
   - Pin wrong? Tell Ayush (mule) or Kyle (rover)
   - Give one example of each message
5. **What to write:** List what we need to write, in order, and how we test each part later.
   - Say how to test each part on a laptop, with a loose board, and in the robot
   - Put it all in one file, `plan.md` in `firmware/wheels`. Two to four pages

## What I need from you

- A plan, two to four pages: `firmware/wheels/plan.md`
- The checked pin list

## Links

- [linorobot2 firmware](https://github.com/linorobot/linorobot2_hardware/tree/3d18632)
- [ROSbot firmware](https://github.com/husarion/rosbot-firmware)
- [Our pin list](../../firmware/wheels/include/pins.h)
- [What our wheels have to do: mule](../../docs/notes/mule.md#firmware-and-software-on-the-robot)
- [What our wheels have to do: rover](../../docs/notes/rover.md#firmware-and-software-on-the-robot)
- [Setup guide](../../docs/setup.md)
- [How to get your stuff on GitHub](../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Board | Raspberry Pi Pico 2, the same program for the mule and the rover |
| Wheel loop | 100 times a second, motor signal 20 kHz |
| Messages | `_motors/cmd` and re-arm in. `_motors/feedback`, `_imu/data`, base state and stop state out |
| No command | brake and lock after 0.2 s. The board's own watchdog acts after 0.25 s |
| Licenses to flag | arduino-pico LGPL-2.1, the encoder library LGPL-3.0 |

## You're done when

- `plan.md` is two to four pages and lists what to write, in order, with a test for each part
- The table compares linorobot2 with the ROSbot firmware
- Every case of stop and lock is listed, with its limit and what opens it again
- Every pin is checked against the notes and both wire lists, and every message has an example

## Not part of your task

- Writing firmware. That starts once we have the parts. The code in this folder is just a frame that builds
- The wiring drawings. Ayush B. does the mule, Kyle H. the rover

Stuck? Ask Anna first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
