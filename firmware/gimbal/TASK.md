# Figure out how to run the gimbal

Work out what the gimbal firmware has to do, so we can write it later. No code yet.

Bhavya assigned this to Megha D. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e6

## Steps

1. **Wiring:** Draw how the motors, the motion sensor and the Pico 2 connect.
   - Check `include/pins.h` while you're at it
   - You can change the pins. Then change the file and the drawing together
   - Tell Austin T., who draws the drone's wiring
2. **Motion sensor:** Read the BNO085 guide and note what it sends and how often.
   - Look for the "game rotation vector"
   - Note over which wires it comes
3. **Control:** Sketch how a tilt of the drone turns into two motor angles.
   - The camera points straight down
   - Send the measured angle to the Raspberry Pi 5, never the wanted one
   - Send the time of the reading with it
4. **What to write:** List what we need to write, in order. Start from "What it must do" in the folder's README.
   - Say how to test each part on a laptop, with a loose board, and on the drone
   - Put it all in one file, `plan.md` in `firmware/gimbal`. Two to four pages

## What I need from you

- `firmware/gimbal/plan.md`, two to four pages, with both sketches

## Links

- [BNO085 guide](https://learn.adafruit.com/adafruit-9-dof-orientation-imu-fusion-breakout-bno085)
- [Our pin list](../../firmware/gimbal/include/pins.h)
- [Setup guide](../../docs/setup.md)
- [How to get your stuff on GitHub](../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Board | Raspberry Pi Pico 2. If you pick another board or motion sensor in your parts task, plan for that one |
| Travel | at least 20° to each side on both axes |
| Camera | points straight down |
| Why it matters | an error of 5° at a height of 2.25 m is about 0.20 m on the floor |

## You're done when

- One sketch shows the wiring, one shows how a tilt turns into two motor angles
- `plan.md` says what the motion sensor sends and how often
- `plan.md` is two to four pages and lists what to write, in order, with a test for each part

## Not part of your task

- Writing firmware. That starts once we have the parts. The code in this folder is just a frame that builds
- The gimbal's CAD. Logan C. has that
- Picking the motors. That's your other task

Stuck? Ask Anna or Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
