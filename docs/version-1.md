# Version 1

Version 1 is the real drone, rover and mule delivering one red box to home base from one typed goal. The target is May 8, 2027.

The website shows every block and its state: https://bhavya007-17.github.io/project-hive/#software. The numbers and failure cases of each block are in [`site/notes/software/`](../site/notes/software/). This page is the short form.

## The mission

Six boxes of the same size stand on the floor: one red, five gray. Home base is a square of tape. A person types "bring the red box to home base", reads the plan and approves it. After that nobody gives a command.

1. The rover drives a lap, maps the room and lists the boxes.
2. The drone takes off, searches the floor for red and ties the red it sees to one box in the rover's map. Then it lands.
3. A person swaps the drone's battery and puts the mule on the square. Both are steps of the approved plan.
4. The rover drives to the red box. The mule parks beside it.
5. The rover grips the box and loads it onto the mule. The gripper's readings and a new picture prove each step.
6. The mule carries the box to home base.
7. The drone flies again. One new color picture must show the red box, on the mule, inside the square.

Only one robot moves at a time.

## The robots

| Robot | What it does | What it senses |
|---|---|---|
| Drone | Searches from the air. The only robot that sees color | RealSense depth and color camera, a color camera on a small gimbal that points down, motion sensor |
| Rover | Drives to the box, picks it up, loads it | 4D LiDAR, wrist camera in gray, wheel encoders, motion sensor |
| Mule | Carries the box | 2D LiDAR, wheel encoders, motion sensor |
| Arm station | Not part of the first demo. Its tab lists what it would need | |

The box is a cube of 127 mm. The mule's deck is 217.9 mm above the floor.

## Where the software runs

Every robot has its own stack, the one a bought robot of its kind would come with: drivers, position tracking, controllers and its own stops. No Hive code runs on a robot.

Hive runs on one Linux desktop:

| Part | Job | Address on the desktop |
|---|---|---|
| Executive | Turns the goal into a plan, checks it, hands out tasks, tracks and recovers | 127.0.0.1:8788 |
| Agents, one per robot | Decide each step of a task and prove its result | 127.0.0.1:8801 rover, 8802 mule, 8803 drone |
| Gateways, one per robot | The only way to a robot: speed caps, one mover at a time, stop and latch | 127.0.0.1:8811 rover, 8812 mule, 8813 drone |
| Shared perception | One picture of the world: objects, robots, places, and who saw what when | on the Hive bus |
| Composer | Turns a robot's code into its description and its limits | 127.0.0.1:8789 |
| Fleet status | One line of state per robot for the app | 127.0.0.1:8787 |
| Live map | Feeds the 3D view | 127.0.0.1:8765 |
| App | The browser page for all of it, behind one front door | 127.0.0.1:8780 |

Models run on the campus (ARC LLM API, HokieAI), not on the robots.

## Names and addresses

| Robot | Id | Address | ROS domain | Topics begin with |
|---|---|---|---|---|
| Rover | `rover-01` | 10.42.0.11 | 11 | `/rover_01/` |
| Mule | `mule-01` | 10.42.0.12 | 12 | `/mule_01/` |
| Drone | `drone-01` | 10.42.0.13 | 13 | `/drone_01/` |
| Arm station | `station-01` | 10.42.0.14, reserved | none yet | `/station_01/`, reserved |

- The desktop is 10.42.0.1. The access point is 10.42.0.2.
- The Hive bus is ROS domain 42 and stays on the desktop. Hive's own topics begin with `/hive/`.
- Ids use a hyphen. ROS names use an underscore, because ROS allows no hyphen.
- All robots use ROS 2 Jazzy with Fast DDS. The drone's flight controller runs PX4 1.18.0.

Every topic, web address and message is in [`contracts/`](../contracts/).

## Rules that hold everywhere

- **A sent command is not proof.** A task is done only when fresh sensor data shows it.
- **One right to move.** The Executive gives it to one robot at a time. A drone that holds its hover does not count as moving.
- **Stops do not need Hive.** Each robot stops by itself when commands stop: the wheels after 0.5 s, the motor board after 0.2 s. The rover and the mule have a red button that cuts motor power. The drone has a pilot with a kill switch.
- **After a stop, a person re-arms** the robot in the app. Nothing starts again on its own.
- **A person watches** whenever a real robot moves.
- **Limits are in code, outside the model.** The gateway caps the speed: rover 0.3 m/s, mule 0.4 m/s, drone 0.8 m/s. These caps are first guesses and are raised or lowered after tests.
- **No backups.** There is one path for each job. When it fails, Hive says so and waits.
- **Every number has a source:** read from code, measured by a robot, or a stated margin.

## Not in version 1

- Charging and charging stations
- The fixed arm station
- Other vision models than the plain filters
- Work outdoors
- Several robots moving at once
- The list of past missions with replay; missions are recorded from the start

## Dates

| Until | What |
|---|---|
| January 19, 2027 | Everyone's first tasks: drawings, wiring plans, the exact parts to buy, research on the boards, and software that works on a laptop |
| April 1 | The mule drives to a goal |
| April 17 | The drone finds the red box, the rover picks it |
| April 24 | Handoff and carry |
| May 8 | The whole mission |

The dates after January are estimates. They depend on the orders, which take 1 to 2 weeks once the parts lists and drawings are final, and on a written OK from the university for the robots' Wi-Fi.
