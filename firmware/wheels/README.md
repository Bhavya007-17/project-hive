# Wheel firmware

Holds the speed of four wheels on the rover and the mule, and stops them when something is wrong.

- Who: Adam W., [Plan the wheel control](https://bhavya007-17.github.io/project-hive/#tasks/e1)
- Flowchart: [On the mule](https://bhavya007-17.github.io/project-hive/#software/mule), [On the rover](https://bhavya007-17.github.io/project-hive/#software/rover)
- Test: `pio test -e native`. Build for the board: `pio run`
- Board: Raspberry Pi Pico 2, talks to the robot's computer over USB with micro-ROS
- Motors: four 42PG-775 with encoders on two Cytron MDD20A drivers, 20 kHz PWM and direction
- Starts from [linorobot2_hardware](https://github.com/linorobot/linorobot2_hardware), branch `jazzy`, commit 3d18632. Stops and faults follow [rosbot-firmware](https://github.com/husarion/rosbot-firmware) 2.5.0. Both are Apache-2.0

It has to:

- Brake and stay stopped when no command came for 0.2 s, when a wheel stalls, turns the wrong way or runs too fast, or when the red button is pressed. Keep the cause and send it
- Start again only on an arm command, with the red button out, the wheels still and the last command at zero

So far there is only a frame that builds. It keeps every motor off.
