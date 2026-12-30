# Firmware

Code for the small boards on the robots. Nobody writes it yet, the boards aren't here. Until January 19 we plan it.

| Folder | What it does | Who |
| --- | --- | --- |
| [wheels](wheels) | Drives the wheels of the rover and the mule | [Adam W.](https://bhavya007-17.github.io/project-hive/#tasks/e1) |
| [gimbal](gimbal) | Keeps the drone's down camera level | [Megha D.](https://bhavya007-17.github.io/project-hive/#tasks/e6) |

- Board: Raspberry Pi Pico 2
- Test on your laptop: `pio test -e native`. Build for the board: `pio run`
- The drone's flight controller runs PX4, its settings go into [robots/drone](../robots/drone)
- The servos of the rover's arm bring their own controllers

Rules:

- Everything that decides something is plain C++ in `lib/`, so the tests run on a laptop. Everything that touches a pin stays in `src/`
- Every pin is in `include/pins.h`, the same as on the wiring plan
- No motion after power-up. The board starts stopped and waits for a command to arm
- When commands stop, the motors stop
- Nobody flashes a board that sits in a robot without someone next to it who knows that robot
