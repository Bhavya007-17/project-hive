# Drone wiring and flight settings

Draw one wiring plan for the whole drone, and pick the settings that keep it safe.

Bhavya assigned this to Austin T. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e5

## Steps

1. **Setup:** Get the PX4 simulator running on your laptop.
   - Do steps 1, 3, 5, 6 and 7 of the setup guide
   - Step 7 builds PX4 v1.18.0 and starts its drone `gz_x500_vision`
2. **Power:** Draw the battery, the motor controller, the motors and the two 5 V regulators.
   - Battery to motor controller is 10 AWG without a fuse
   - Two 20 AWG lines with 5 A fuses go to the regulators
3. **Signals:** Draw the flight controller, the Raspberry Pi 5, the radio and the cameras.
   - The gimbal and the buzzer go in too
   - Make a wire list with size, plug and length. Use the columns of `hardware/mule/wiring/wires.csv`
4. **Current check:** Add up the current on the 5 V side and on the USB ports.
   - Compare the USB ports and the fan of the Raspberry Pi 5 with their shared 1.6 A. Count the Wi-Fi adapter too
   - Do the same for each regulator
5. **Settings list:** List every PX4 setting we change, with one line on why.
   - They go into `hive.params`. Each line gets a comment with its reason
   - The README next to it has a table of every loss and what the drone does about it
6. **Try it:** Load the settings in the simulator, cut one thing at a time, watch the drone.
   - Write the test in Python, `test_params.py`: load the file, take off, cut one thing, record
   - With your settings PX4 only takes off while a ground station is connected
   - So the test plays one and sends its heartbeat once a second
   - Ask for 3 m/s and measure how fast it really flies. Do the same up and down

## What I need from you

- The wiring plan (KiCad and PDF) and `wires.csv` in `hardware/drone/wiring/`
- The settings file `robots/drone/px4/hive.params`, with its test

## Links

- [PX4 safety settings](https://docs.px4.io/main/en/config/safety.html)
- [PX4 v1.18.0](https://github.com/PX4/PX4-Autopilot/tree/v1.18.0)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| No more commands | the drone reacts after 1.0 s: COM_OF_LOSS_T 1.0, COM_OBL_RC_ACT 4 |
| Data link lost | after 5 s it lands: COM_DL_LOSS_T 5, NAV_DLL_ACT 3 |
| Pilot's radio lost | after 0.5 s it lands: COM_RC_LOSS_T 0.5, NAV_RCL_ACT 3 |
| Speed limit in PX4 | 1.0 m/s to the side, 0.5 m/s up and down, tilt at most 20°. It's above Hive's own cap |
| Hive's cap | 0.8 m/s to the side, 0.4 m/s up and down. The gateway keeps it, so it's not in your file |
| Position | from the camera, no GPS, no compass: EKF2_EV_CTRL 11, EKF2_HGT_REF 3 |
| Never used | the flight modes Hold and Return |
| Serial ports | TELEM1 and UART4 to the Raspberry Pi 5, USART6 receiver, UART7 ESC. All four are taken |

## Sizes for each part

- [Draw the wiring plan](../../../docs/notes/drone.md#draw-the-wiring-plan)
- [USB current on paper](../../../docs/notes/drone.md#usb-current-on-paper)
- [PX4 settings for flying with no GPS and no compass](../../../docs/notes/drone.md#px4-settings-for-flying-with-no-gps-and-no-compass)
- [PX4 settings for losses and the kill switch](../../../docs/notes/drone.md#px4-settings-for-losses-and-the-kill-switch)
- [PX4 speed and tilt limits](../../../docs/notes/drone.md#px4-speed-and-tilt-limits)
- [Fly the settings in the simulator](../../../docs/notes/drone.md#fly-the-settings-in-the-simulator)

## You're done when

- The test runs without a screen and passes for lost commands, radio, data link, position and a low battery
- On a lost link or a low battery the drone lands. With no position it sinks and drifts. It never flies home
- It never drops, except by the kill switch
- Asked for 3 m/s, the drone never flies faster than the limit in the file
- KiCad's electrical rules check ends with 0 errors, and every wire is in the list

## Not part of your task

- Flashing the flight controller. That waits for the lab
- The simulated drone with our cameras. I'm building that
- The program that sends flight commands. Thomas B. writes it

Stuck? Ask Anna or Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
