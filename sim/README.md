# Simulation

Plays the robots in Gazebo until they are built. Hive's code and the robots' settings are the same as on the real ones.

- Who: Bhavya D., [Simulations](https://bhavya007-17.github.io/project-hive/#tasks/s9)
- Flowchart: [Simulation](https://bhavya007-17.github.io/project-hive/#software/twin)
- Start it: [`bringup`](bringup)
- Test: `tools/test-ros.sh`, one run at a time on a computer that does nothing else
- It tests logic and stops. It proves nothing about seeing, gripping or Wi-Fi

Rules:

- Topic names and ROS domains are those of the real robots: rover 11, mule 12, drone 13
- So never run it on the Hive computer together with the real robots
- Boxes never stand in a grid: 0.65 m between their centers, 0.5 m to the walls
- Red and gray have the same brightness, so a gray camera can't tell them apart
- Only the grip helper, the scorer and the tests may read the simulator's true positions
