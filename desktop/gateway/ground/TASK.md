# Bridge to the ground robots

Write the program that passes commands to a robot, brings its data back, and stops it when the link drops.

Bhavya assigned this to Adam E. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s1

## Steps

1. **Two networks:** Show that one C++ program can sit in both ROS networks at once.
   - Do steps 1, 5 and 6 of the setup guide first
   - Everything hangs on this, so start with the smallest test of it
   - The two networks search for other programs in different ways. Can one program use both?
   - If the answer is no, stop and tell me. Then the design changes
2. **Pass on topics:** Pass on every topic on the list, under its Hive name.
   - Read domain_bridge and the list of topics. Yours are marked `11 > 42` (rover) and `12 > 42` (mule)
   - Subscribe once and publish under the robot's name, without unpacking the message
   - Coordinate frames get the robot's name in front
3. **Watch the link:** Stop the robot when nothing comes in for one second.
   - Judge the link by the age of the wheel odometry
   - When it's lost: report `link_lost` and stop sending, even zero speed. The robot then stops by itself
   - After that no command gets through until someone arms the robot again. We call that "latched"
4. **Drive commands:** Send them 20 times a second, never faster than the limit.
   - Only send while the robot has a permit. Its agent renews it every second, and that's the heartbeat
   - A permit is the right to move. One robot gets it for 3 s at a time
   - The gateway also starts latched. After a start or a stop, only an arm command opens it
5. **Web addresses:** Serve the state, the stop, the permit and the command that arms the robot again.
   - Use cpp-httplib and the list of web addresses
   - The state you report has to fit the page `gateway_state`
   - Write the README, with the result of the two-network test and how you measured it

## What I need from you

- The program with its tests
- A README that says how to start it

## Links

- [domain_bridge](https://github.com/ros2/domain_bridge)
- [List of topics](../../../contracts/gateway/topics.json)
- [Web addresses](../../../contracts/gateway/routes.json)
- [cpp-httplib](https://github.com/yhirose/cpp-httplib)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Your package | one C++ ROS 2 package called `hive_gateway` |
| Robot networks | rover: ROS domain 11 at 10.42.0.11. Mule: domain 12 at 10.42.0.12 |
| Hive network | domain 42, on its own computer only |
| Web addresses | 127.0.0.1:8811 for the rover, 127.0.0.1:8812 for the mule |
| Link | checked every 50 ms. Over 0.3 s late ("amber"), over 1.0 s lost, good again after 2.0 s without a gap |
| Speed cap | mule 0.4 m/s and 1.0 rad/s, rover 0.3 m/s and 0.75 rad/s |
| Permit | ends 3 s after the last renewal |
| After a stop | zero speed 20 times a second |
| State | once a second and at every change |

## You're done when

- `tools/test-ros.sh hive_gateway` passes. The tests play the robot, so you don't need a simulation
- Every topic on the list arrives exactly once on Hive's side, and no other topic gets across
- When the robot's data ends, the gateway is latched after 1.0 s and sends no more drive commands
- After a stop nothing gets through before the arm command. A test tries it at full speed
- 1,000 random commands go in, and nothing faster than the cap comes out

## Not part of your task

- The bridge to the drone. Thomas B. has that. The drone speaks another language
- Driving by hand from the app, and the calibration steps. Those come later
- Finding a way around obstacles

Stuck? Ask me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
