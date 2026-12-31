# Version 1

One typed goal, and the real drone, rover and mule bring one red box home. Target: May 8, 2027.

## The mission

Six boxes stand anywhere on the floor, one red and five gray. Home is a square of tape. A person types the goal and approves the plan. After that nobody gives a command.

This is one way it can go. Nobody writes this order into code: the Executive gets the goal and facts about the robots and works out the order, again after every failure.

1. The rover drives a lap and maps where the boxes stand. It can't tell their color.
2. The drone finds the red one, matches it to a box on the rover's map and lands.
3. A person swaps the drone's battery and puts the mule on the square.
4. The rover drives to the red box.
5. The box gets from the rover onto the mule. A box in the jaws falls when the rover drives, so the mule has to come.
6. The mule carries it home.
7. The drone flies again. Its picture has to show the red box on the mule, inside the square.

Only one robot moves at a time, a hovering drone doesn't count. The box is a 127 mm cube, the mule's deck is 217.9 mm high.

## The robots

| Robot | Job | Sees with |
| --- | --- | --- |
| Drone | Searches, the only one that sees color | Depth and color camera, color camera pointing down |
| Rover | Grabs and loads the box | 4D LiDAR, gray wrist camera |
| Mule | Carries the box | 2D LiDAR |

They run ROS 2 Jazzy with Fast DDS, the drone's flight controller runs PX4 1.18.0. The AI models run on campus.

## Rules

- A sent command is no proof. A task is done when fresh sensor data shows it.
- A robot stops by itself when commands stop: the wheels after 0.5 s, the motor board after 0.2 s.
- The rover and the mule have a red button that cuts motor power. The drone has a pilot with a kill switch.
- After a stop, a robot stays still until a person re-arms it in the app.
- Somebody watches whenever a real robot moves.
- The gateway caps the speed: rover 0.3 m/s, mule 0.4 m/s, drone 0.8 m/s. These are first guesses, tests will change them.
- One way to do each job, no backups. When it fails, Hive says so and waits.
- Every number has a source: code, a measurement or a stated margin.

## Not in version 1

Charging, the arm station, driving outdoors, several robots moving at once, other vision models than plain filters, and the list of past missions.

## Dates

| Until | What works |
| --- | --- |
| January 19 | Everyone's first task |
| April 1 | The mule drives to a goal |
| April 17 | The drone finds the red box, the rover picks it |
| April 24 | The rover hands the box to the mule |
| May 8 | The whole mission |

Everything after January is an estimate. It depends on the orders and on the university's written OK for the robots' Wi-Fi.

## Addresses

For anyone who works on the network or a gateway.

| Computer | Id | Address | ROS domain |
| --- | --- | --- | --- |
| Hive computer, one Linux desktop | | 10.42.0.1 | 42 |
| Wi-Fi access point | | 10.42.0.2 | |
| Rover | `rover-01` | 10.42.0.11 | 11 |
| Mule | `mule-01` | 10.42.0.12 | 12 |
| Drone | `drone-01` | 10.42.0.13 | 13 |
| Arm station, later | `station-01` | 10.42.0.14 | |

ROS names take an underscore, `/drone_01/`. Domain 42 never leaves the Hive computer.

| Program on the Hive computer | Address |
| --- | --- |
| Hive app | `127.0.0.1:8780` |
| Executive | `127.0.0.1:8788` |
| Robot agents | `127.0.0.1:8801` rover, `8802` mule, `8803` drone |
| Gateways | `127.0.0.1:8811` rover, `8812` mule, `8813` drone |
| Composer | `127.0.0.1:8789` |
| Fleet status | `127.0.0.1:8787` |
| Live map | `127.0.0.1:8765` |
