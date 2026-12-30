# Gimbal firmware

Keeps the drone's down camera level and reports where it really points.

- Who: Megha D., [Plan the gimbal control](https://bhavya007-17.github.io/project-hive/#tasks/e6)
- Flowchart: [On the drone](https://bhavya007-17.github.io/project-hive/#software/drone)
- Test: `pio test -e native`. Build for the board: `pio run`
- Board: Raspberry Pi Pico 2, talks to the drone's Raspberry Pi 5 over USB
- Parts: a BNO085 motion sensor on the camera plate, two small servos on their own 5 V supply

It has to:

- Keep the camera pointing straight down while the drone tilts
- Send the measured angle with a time stamp. PX4 only knows the angle it asked for
- Hold the middle position and say so when the sensor is silent

So far there is only a frame that builds. It sends no pulse to a servo.
