# Simulations

Build the demo room and all three robots on my laptop, so our code can practice the mission before the real robots exist.

Bhavya is doing this one. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s9

## Steps

1. **Set up:** Install the tools and start two ready-made robots to see that everything works.
   - Windows: run `wsl --install -d Ubuntu-24.04`, then `tools/setup-ros.sh` in Ubuntu. Don't work under `/mnt/c`
   - Get the `jazzy` branch of `rosbot_ros` and build it the way its README says
   - Run `ros2 launch rosbot_gazebo simulation.yaml robot_model:=rosbot_xl configuration:=manipulation`, then drive it
   - Get PX4 v1.18.0 with the commands in part 7 of the setup guide. Plan an hour and 10 GB of disk space
   - In the PX4 folder, run `make px4_sitl gz_x500_depth`. That starts the example drone with a depth camera
2. **The arena:** Build the demo room by January 9, because every robot needs it.
   - Build the floor, the walls, the home square, the blue landing pad, one red box and five gray boxes
   - Let a seed number decide where the boxes go, so the same number always gives the same room
   - Paint the gray boxes so a gray camera sees them exactly as bright as the red one
   - Keep all boxes and the rover's parking spot inside one view of the drone
   - Write a test that builds 200 rooms and checks every distance
3. **The mule:** Describe the mule in one file in `robots/mule/`, shared with the real mule, then drive it.
   - Put in the frame, four wheels, deck, 2D LiDAR and motion sensor. Mark every size we still have to measure
   - Run `diff_drive_controller` at 100 Hz. Enter braking as negative numbers, because Jazzy rejects positive ones
   - Let one launch switch, `sim`, pick simulation or real robot. Only the motor plug-in changes
   - Drive a square through `/mule_01/autonomous/cmd_vel`, then let Nav2's `collision_monitor` stop it at a wall
   - Add errors to the wheel odometry. Our programs never get the simulator's perfect positions
4. **The rover:** Describe the base, arm, gripper and sensors in one file, then move every part.
   - Put sizes that aren't final at the top as named values, so each change happens in one place
   - Add controllers for the four wheels, the joints J1 to J4 and the gripper
   - Add the 3D LiDAR, leaning 45° forward, and the gray wrist camera
   - When commands end, the wheels stop and the arm holds its place
5. **Pick up a box:** Write one script that lifts a box off the floor and sets it on a deck.
   - Plan the arm's motion with MoveIt 2. The script already knows where the box is
   - Let a small helper hold the box in the gripper, because Gazebo can't judge a grip
   - Start with a plain deck at 217.9 mm, then set the box on the mule
   - Try five random places in reach, then let the rover drive to the box first
   - Record a short video of one pick
6. **The drone:** Fly a model of our drone with the real PX4 code and land it on the blue pad.
   - Give the example our size and weight, a front camera for color and depth, and a fixed color camera looking down
   - Copy the odometry plug-in from `x500_vision`. Our drone flies without GPS and `x500_depth` doesn't have it
   - Script one flight with MAVSDK: up to 2.25 m, hover 20 seconds, 1 m to the side, back, land on the pad
   - Send a heartbeat once a second from the script. PX4 only takes off while a ground station is connected
   - Fly a search pattern over the boxes and record a short video
7. **One goal through it all:** Start all robots with one command, then bring the red box home from one typed goal.
   - Write one launch file for the arena and all three robots, with a window and without one
   - Plug in the gateways, agents, Executive and app as they get ready. They stay the same as for the real robots
   - Only three things may exist just for the simulation: the grip helper, the scorer and the launch switch
   - Type the goal, approve the plan once and watch the red box reach the home square
   - Write a README with the one command, what should happen, camera pictures and what the simulation can't show

## What comes out of it

- The arena, mule, rover and drone, all started with one command
- One description file each for the mule and the rover that the real robots use too
- Tests that pass, and a README anyone can follow
- Two short videos in my pull request, one pick and one flight, as `.mp4` up to 10 MB each

## Links

- [List of topics](../contracts/gateway/topics.json)
- [About the simulation folder](../sim/README.md)
- [ROSbot simulation, `jazzy` branch](https://github.com/husarion/rosbot_ros/tree/jazzy)
- [ROS 2 controllers](https://github.com/ros-controls/ros2_controllers)
- [Simulated motors, `gz_ros2_control`](https://github.com/ros-controls/gz_ros2_control)
- [PX4 v1.18.0](https://github.com/PX4/PX4-Autopilot/tree/v1.18.0)
- [PX4 in Gazebo](https://docs.px4.io/main/en/sim_gazebo_gz/)
- [MAVSDK for Python, first flight](https://mavsdk.mavlink.io/main/en/python/quickstart.html)
- [Setup guide](../docs/setup.md)
- [How to get your stuff on GitHub](../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Boxes | one red and five gray cubes of 127 mm |
| Box distances | centers at least 0.65 m apart, boxes at least 0.5 m from walls and other things |
| Never in a line | no three boxes in one line within 0.10 m with gaps that are equal within 0.10 m |
| Room | walls within about 4 m of the search area, home square 2.0 m on each side |
| Landing pad | 1.0 × 1.0 m, strong blue, white ring and H with 80 mm strokes, center at least 1.5 m from the home square |
| Package names | `hive_sim_arena` with the mule in it, `hive_sim_rover`, `hive_sim_drone` |
| Wheel controller | 100 Hz, starts braking 0.5 s after the last command, 0.6 s at most |
| Mule sizes | wheel radius 96.5 mm, wheels 571.5 mm apart left to right and 355.6 mm front to rear, deck at 217.9 mm |
| Mule speed | 0.4 m/s and 1.0 rad/s. Speeds up with 0.5 m/s² and 1.5 rad/s², brakes with 1.0 m/s² and 1.5 rad/s² (our guess) |
| Mule turning factor | start with 1.34 like the ROSbot, we measure the real one later |
| Mule sensors | LiDAR 10 turns a second, wheels and motion sensor 50 times a second |
| Rover base | 160 mm between front and rear wheels, wheels 101.6 mm in diameter, frame about 0.55 m wide |
| Rover speed | 0.3 m/s and 0.75 rad/s, our guess |
| Rover arm | J2 to J3 175 mm, J3 to J4 250 mm, J2 to the wrist flange 411 mm at most |
| Shoulder of the arm | J2 sits 20 mm in front of the J1 axis and 240 mm above the floor |
| Gripper | opens from 107 to 147 mm, middle of the grip 120 mm from the wrist flange |
| Middle of the box from the J1 axis | 363 mm for a box on the floor, 342 mm for a box on the deck |
| Rover sensors | LiDAR about 12 clouds a second, gray camera 640 × 400 with 10 pictures a second |
| Drone | motors 438 mm apart side by side, about 620 mm across, about 2.8 kg with the gimbal |
| Drone cameras | Front 848 × 480, looks 30° down, down camera 728 × 544, both 5 a second. Depth 424 × 240, once a second |
| Drone top speed | 0.8 m/s to the side, 0.4 m/s up and down, our guess. PX4's own limits are 1.0 and 0.5 m/s |
| Flight script | `mavsdk` 4.7.0 like Thomas, address `udpin://0.0.0.0:14540`. Older guides don't fit this version |
| PX4 flight modes we never use | Hold and Return. Stopping MAVSDK's Offboard mode switches to Hold, so land instead |
| ROS domains and names | rover 11 `/rover_01`, mule 12 `/mule_01`, drone 13 `/drone_01`, our own programs 42 |

## Sizes for each part

- [Robot description and drive controller settings](../docs/notes/mule.md#robot-description-and-drive-controller-settings)
- [Simulated twin that runs the same launch file](../docs/notes/mule.md#simulated-twin-that-runs-the-same-launch-file)
- [One robot description for the rover](../docs/notes/rover.md#one-robot-description-for-the-rover)

## It's done when

- One command starts the arena and all three robots, also on a second laptop, with a window and without one
- `tools/test-ros.sh` ends with `0 errors, 0 failures`, and 200 rooms keep all distances with no boxes in a line
- Red and gray boxes look equally bright to a gray camera, and all topics match the list in name, type and rate
- Wheels stand still 1.0 s after the last command (1.3 s in a turn), the arm holds, 5 of 5 picks end on the deck
- The drone hovers 20 s within 0.2 m of 2.25 m, sees the pad in its down camera and lands on it 5 times out of 5

## Working with the others

- CAD from Nischay R., Sungwoo C., John, Alex B. and Benjamin D.: use our numbers here until January 18
- PX4 settings from Austin T.: fly with the example's own settings, then load `hive.params` at every start
- Adam E.'s and Thomas B.'s gateways, Vivian W.'s agent: use my own scripts first. The typed goal can come after January 19

## Not part of this task

- How well a camera sees, a gripper grips or the Wi-Fi works. We test that on the real robots
- The PX4 settings are Austin T.'s, the program that flies the real drone is Thomas B.'s
- Finding the red box in a picture. That's Aryan P.'s
- Pretty shapes. Plain boxes and cylinders are fine until the real CAD is in

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
