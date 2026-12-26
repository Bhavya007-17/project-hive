# Shared perception: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/perception. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Receive pictures

### Receive every camera and LiDAR stream

Shared perception starts from the streams the robots already publish. Nothing from Hive runs on a robot. A gateway on the desktop (one small program per robot) copies each chosen topic from the robot to the Hive bus and puts the robot name in front. Cameras arrive as JPEG images. Depth arrives as a losslessly packed depth image. The LiDARs arrive as plain ROS messages. Everything downstream reads the desktop copy, so each stream crosses the Wi-Fi only once.

**Where it runs:** Hive desktop. The robots only publish what their own software already publishes.

**How it works**

1. Read the stream card of each topic. It says if the camera sees color or only gray, the encoding, the lens numbers and the frame name.
2. Subscribe on the Hive bus (ROS domain 42) to the copies under /drone_01/, /rover_01/ and /mule_01/. Use best effort and keep only the newest messages.
3. For cameras, take only the "compressed" and "compressedDepth" topics. Never subscribe to a raw image topic over Wi-Fi.
4. Drone: color at 848x480 and 5 pictures a second, the down camera at 728x544 and 5 a second, depth at 424x240 and at most 1 a second.
5. Rover: the full LiDAR cloud at about 12 messages a second, its motion sensor, and the gray wrist camera at 640x400 and 10 a second.
6. Mule: the 2D scan at 10 turns a second, plus its wheel odometry.
7. Check that each stamp is a capture time from a clock that is in sync. Mark late or unsynced data instead of using it.
8. Unpack JPEG and depth on the desktop, then hand the frames to the keyframe step and the red gate, and the scans to the map and the pose steps.

**Rules**

- Each stream crosses the Wi-Fi once. Everyone else reads the desktop copy.
- No raw images on the Wi-Fi.
- JPEG quality never goes under 80.
- Nothing from Hive is installed on a robot.
- The plan is to keep the Wi-Fi under half of its air time.
- While the drone is landed, its camera streams are thinned. The worst case of 62 % of the air time is reached only if it streams in full while landed.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Drone color camera | 848x480, JPEG quality 80, 5 per second, 1.4 to 8.7 Mbit/s | guess |
| Drone down camera | 728x544, JPEG quality 80, 5 per second, 1.4 to 8.5 Mbit/s | guess |
| Drone depth | 424x240, at most 1 per second, 0.7 to 1.9 Mbit/s | guess |
| Rover LiDAR cloud | 12.3 messages per second, 17.5 Mbit/s | guess |
| Rover LiDAR motion sensor | 500 per second as planned, 1.3 Mbit/s. The mapper has no fixed rate, so 200 should also run; its accuracy is not tested | guess |
| Rover wrist camera | 640x400 gray, JPEG quality 80, 10 per second, 1.3 to 3.9 Mbit/s | guess |
| Mule 2D LiDAR | 10 scans per second, 0.5 Mbit/s | guess |
| Whole fleet | about 25 Mbit/s normal, 44 worst; 31% to 62% of the air time | guess |
| Cap for each robot | drone 20, rover 25, mule 2 Mbit/s | guess |
| Clock target | about 5 ms within one robot, 10 to 20 ms between robots | worked out |

**When something fails**

| If | Then |
| --- | --- |
| Wi-Fi drops packets | One cloud is split into about 115 packets, and one lost packet loses the whole cloud: about 11% of clouds at 0.1% packet loss, 69% at 1%. The map waits for the next cloud. |
| A robot clock is not in sync | Its frames are marked and not used as proof, and the robot cannot be armed. |
| A stream stops | The world store lets its facts grow stale. Nothing is made up in its place. |
| A robot publishes only raw images | The stream is refused and listed as a gap for the robot's builder. |
| The rover loads the mule while the drone streams | This is the busiest moment. The worst case uses 62% of the air time, over the planned half. It has to be measured on the bench. |

**It is done when:** With all robots on, every listed topic arrives on the Hive bus at its planned rate, its stamps are within the clock limit, and the measured Wi-Fi load stays inside the budget.

**Still open**

- All stream sizes are guesses until a bench capture.
- Cutting drone depth to 1 per second relies on an untested message filter in Fast DDS.
- The exact camera and LiDAR models still need to be confirmed.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [domain_bridge](https://github.com/ros2/domain_bridge) | Copies chosen topics from a robot's ROS domain to the Hive bus and renames them | 0.5.0 | Apache-2.0 | CPU on the desktop | Used as a library inside the Hive gateway. We write the topic list per robot. |
| [image_transport_plugins](https://github.com/ros-perception/image_transport_plugins) | Packs and unpacks JPEG images and depth images | 4.0.7 | BSD-3-Clause | CPU. Also needed in each robot's own software, which ships it | Settings only: JPEG quality 80 on the robot side. |
| [cv_bridge](https://github.com/ros-perception/vision_opencv) | Turns ROS images into arrays for the filters | 4.1.0 | Apache-2.0 and BSD | CPU | Nothing. |
| [message_filters](https://github.com/ros2/message_filters) | Pairs color and depth frames that were taken at the same time | 4.11.18 | BSD-3-Clause | CPU | Choose the allowed time gap. |
| [rmw_fastrtps (Fast DDS)](https://github.com/ros2/rmw_fastrtps) | The messaging layer under ROS 2 on the robots and the desktop | 8.4.6 | Apache-2.0 | CPU | Settings profile only. |
| [unilidar_sdk2](https://github.com/unitreerobotics/unilidar_sdk2) | Driver of the rover's Unitree L2 LiDAR. Part of the rover's own software | 2.0.10 | BSD-3-Clause, but it ships one closed prebuilt library (flagged) | Rover computer | Settings: system time stamps on, motion sensor on, negative-angle mode on. |
| [realsense-ros](https://github.com/realsenseai/realsense-ros) | Driver of the drone's depth camera. Part of the drone's own software | 4.59.2 | Apache-2.0 | Drone computer, USB 3 | Settings: picture sizes, rates, fixed color gains, global time on. |
| [rplidar_ros](https://github.com/Slamtec/rplidar_ros) | Driver of the mule's RPLIDAR 2D LiDAR. Part of the mule's own software | 2.1.0 in the Jazzy packages; the source branch ros2 is at 2.1.4 | BSD-2-Clause | Mule computer | Settings: port and scan mode. |
| [chrony](https://github.com/mlichvar/chrony) | Keeps every robot clock in step with the desktop | 4.5 | GPL-2.0 (runs as its own program) | CPU | Settings file on the desktop and on each robot. |
| [camera_ros](https://github.com/christianrauch/camera_ros) | Driver of the drone's down camera, if it is a Raspberry Pi camera. Part of the drone's own software | 0.8.1 | MIT |  | Setting: use_node_time false, so the stamp is the start of the exposure. |
| [usb_cam](https://github.com/ros-drivers/usb_cam) | Driver of the rover's gray wrist camera. Part of the rover's own software | 0.8.1 | BSD |  | Start it only after chrony has synced the clock. |

### Keep the frames that matter

A keyframe is a stored camera picture that is worth looking at closely. Hive does not run its AI models on every picture. It keeps about one a second, and only when the robot has moved enough to see something new. Each keyframe is saved with its capture time and the camera position at that moment. Every later fact points back to the picture it came from. The same store answers "show me another robot's view" and "why do you think that?".

**Where it runs:** Hive desktop, CPU and disk.

**How it works**

1. Take the frames of the robot that is moving now. Skip the parked ones.
2. Keep a frame when at least one second has passed and the robot moved 0.1 m or turned 0.1 radian (about 6 degrees).
3. Always keep a frame at every detection, at every "look" step and at every proof.
4. Look up the camera's position at the capture time, not at the time of arrival.
5. Save the picture as a file and add one row to an SQLite table: robot, stream, color or gray, capture time, camera position, lens numbers and which filters ran.
6. Put it in the work queue. Proof frames (pictures taken to prove a check, such as "the box is on the deck") go first, then questions from agents, then background work.
7. Hand it to the detector.

**Rules**

- The proof frame is never dropped.
- Pictures from an earlier mission never count as proof in this one.
- A picture drawn from the map is not a camera picture and is never saved as one.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Keyframe rate | at most 1 per second for each camera | checked |
| Motion needed | 0.1 m or 0.1 radian | checked |
| Disk use | about 1.4 GB per hour for four cameras; the first demo has three | guess |
| Clock error effect | 10 ms at 90 degrees a second and 5 m is about 8 cm | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The camera position is missing for that time | Wait briefly for it. If it does not come, keep the picture but place nothing in the map from it. |
| The GPU falls behind | Background frames are dropped first. Proof frames stay. |

**It is done when:** After a test drive, each stored picture has a capture time and a camera position, and asking for the newest view of a target returns the right picture.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [SQLite](https://github.com/sqlite/sqlite) | Holds one row for each saved picture and answers "newest view of this target" | 3.45.1 in Ubuntu 24.04 | Public domain (SQLite) | CPU and disk | We write the frame picker, the table and the queries. |
| [OpenCV](https://github.com/opencv/opencv) | Decodes and saves the pictures | 4.6.0 in Ubuntu 24.04 (newest release is 5.1.0) | Apache-2.0 | CPU | Nothing. |
| [tf2 (geometry2)](https://github.com/ros2/geometry2) | Looks up where a sensor was at the moment a frame was taken | 0.36.23 | BSD-3-Clause | CPU | Nothing. We call it with the frame's own stamp. |
| [rtabmap_ros (its default limits only)](https://github.com/introlab/rtabmap_ros) | Source of the limits for dropping frames that show nothing new | 0.23.13 | BSD-3-Clause | CPU | We copy its default limits (1 per second, 0.1 m, 0.1 radian) into the picker. |

### Save the map and the recordings

Everything needed to look back at a mission goes into one folder. The fact log, key pictures, robot places and map are always kept. Raw camera and LiDAR data is too big for that, so a rolling buffer holds the last moments in memory and is written out only when something happens. The facts replay exactly, because the same code works out the picture again. Running the filters again on recorded pictures comes close but is not exact. A saved map is for looking back. The next mission starts empty.

**Where it runs:** Hive desktop, disk. The recorders are systemd services on the desktop. Nothing is recorded on a robot.

**How it works**

1. At mission start, make the mission folder and start two recorders.
2. Recorder 1, hive-rec-continuous: safety, robot state, odometry, transforms, gateway events and world changes, all the time.
3. Recorder 2, hive-rec-snapshot: ros2 bag record --snapshot-mode --max-cache-size 600000000 -s mcap, with the camera and cloud topics.
4. On an event such as a failed grasp or a stop, the Executive calls /hive_rec_snapshot/snapshot, and the buffer is written to disk.
5. Recorder 1 also records the Executive's events from /hive/executive/events, so that one timeline shows both.
6. At mission end, the Executive calls close_mission: stop the recorders, close the fact log with a last snapshot, and check every file.
7. Export the map shapes and the final picture, and write contents.json: every file with its size. This list is the proof that the mission is saved.
8. List the mission in the app, with a link that opens its recording in Lichtblick.

**Rules**

- A saved map or picture is never proof in a later mission.
- The Executive keeps its own log file, so the two writers never block each other.
- Raw sensor data is kept only around events.
- Each program that asks a model keeps its own file of model calls in this folder, with the pictures beside it.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Rolling buffer | 600 MB: about 74 s at 65 Mbit/s, about 5 min at 15 Mbit/s | guess |
| Steady recording | under 1 Mbit/s | guess |
| If everything raw were kept | 13 to 30 GB a mission | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The snapshot call comes too late | The first moments have left the buffer. Key pictures and facts are still there. |
| The program stops in the middle of a mission | The fact log is safe up to the last write, and the picture is rebuilt from it. |

**It is done when:** After a mission, the folder opens in the app, the facts replay to the same final picture, and one failed step has its raw data.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rosbag2 with MCAP storage](https://github.com/ros2/rosbag2) | Records the ROS 2 topics, with a rolling buffer for the big ones | 0.26.11 (Jazzy) | Apache-2.0 | CPU, disk, 600 MB of memory for the buffer | Settings only: two services with their topic lists. |
| [MCAP (Python)](https://github.com/foxglove/mcap) | Writes the Executive's events as a JSON channel | 1.7.0 | MIT | CPU | Hive writes a small copier from the Executive's log. |
| [SQLite](https://github.com/sqlite/sqlite) | The fact log is already a file; it is copied as it is | 3.45.1 in Ubuntu 24.04 (the laptop speed test used 3.50.4) | Public domain | CPU and disk | Close it with a WAL checkpoint, so that one file holds everything. |
| [Spark-DSG](https://github.com/MIT-SPARK/Spark-DSG) | Optional export of the final picture as a scene graph | 1.1.3 | BSD-2-Clause on GitHub; the Python package says BSD-3-Clause | CPU | Hive writes the exporter. Who saw what does not fit in it, so it is never the main record. |
| [Lichtblick](https://github.com/lichtblick-suite/lichtblick) | Opens the recordings for replay | 1.32.1 | MPL-2.0 (flag) | A browser with a GPU | Nothing |
| [systemd](https://github.com/systemd/systemd) | Runs the recorders on the desktop | The Ubuntu 24.04 system package | LGPL-2.1 or later. A system tool, not linked into Hive code | Ubuntu 24.04 | We write one service file for each recorder. |

## Know the place

### Home base sets the origin

Home base is a square of tape on the floor with an arrow on one side. The rover starts on it. Its start position becomes the zero point of the shared frame, named "hive", and its heading becomes the x direction. So nobody types in a position. Home base is also where the box must end up. The mule uses the same square later. The drone does not: it starts on its own pad and finds that pad by name with its color camera.

**Where it runs:** The lab floor and the Hive desktop.

**How it works**

1. A person tapes a square on the floor with an arrow on one side. 2.0 m on each side.
2. The rover is put on the square, facing along the arrow.
3. At mission start, Hive sets the shared frame "hive" to the rover's position at that moment. This is zero by definition.
4. Name the zone around it "home_base". Its size is the measured footprint of the robots that start there, plus a stated margin.
5. The rover drives off to map. The mule is put on the free square later, after the drone's first landing, and the arrow gives it a first guess of its heading.
6. The drone stands on its own pad, away from the square, facing the pad's heading mark. During the search flight it finds the "landing pad" by name, and the pad zone is what it saw plus a stated margin. In the first demo a plain check for the blue pad does this, without an AI model.
7. Save the frame and the zones with this mission.
8. Mark the free places on the square as slots, and give this map session its own id, so other parts can ask for them.
9. The pad's place comes from the rover's map, and the drone's first hover confirms its pose before the search starts.

**Rules**

- Nobody types in a position, a size or a zone.
- The arrow is only a first guess. The scan match gives the real heading.
- No printed markers on robots or boxes.
- If the drone has not found its pad by the end of the search, it flies back to the place where it took off, looks for the pad there, and lands there.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Hand placement error | about 2 cm and 2 to 3 degrees | guess |
| Effect of 3 degrees | 16 cm at 3 m | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The rover is placed crooked | The whole map is turned with it. That does no harm, but the tape itself then sits slightly off in the map. |
| The drone cannot find its pad | The camera looks for the pad during the search flight, so this shows only in the air. The drone reports it. Before take-off its start place comes from the match with the rover's map; without that match it stays on the ground. |

**It is done when:** At mission start the rover reads 0, 0 in the "hive" frame, and the home base zone exists without anyone typing a number. The landing pad zone is added when the drone has seen its pad during the search flight.

**Still open**

- How well the check for the landing pad works on real pictures has not been tested.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [tf2 (geometry2)](https://github.com/ros2/geometry2) | Publishes the shared "hive" frame that everything else is placed in | 0.36.23 | BSD-3-Clause | CPU | We write a small node that publishes the "hive" frame. |
| [OmDet-Turbo](https://github.com/om-ai-lab/OmDet) | Finds the "landing pad" by name in the drone's color picture | Swin-T weights | Apache-2.0 | NVIDIA GPU, 774 MiB | Prompt text only. |

### Build a fresh 3D map each mission

Every mission starts with an empty map. The rover maps first: its agent drives a lap while its tilted 3D LiDAR scans. GLIM turns the scans and the LiDAR's motion sensor into a smooth path. This is called LiDAR-inertial odometry. RTAB-Map then corrects that path when the rover sees a known place again, and writes the map. The result is a flat floor plan, a 3D block map and a point cloud. All of it runs on the CPU, so the graphics card stays free for the AI models. Robots are cut out of the scans first, so they do not become walls.

**Where it runs:** Hive desktop, CPU only.

**How it works**

1. Open a new map database for this mission.
2. Remove the rover's own body and arm from each cloud with robot_self_filter, using the rover's own model.
3. Remove the other robots with a box cut at their known positions.
4. Feed the cloud and the motion data to GLIM on the CPU. It straightens each scan and gives the rover's path.
5. Feed the straightened cloud (scan_cloud) and the path to RTAB-Map. It adds a map node about once a second and closes loops.
6. Write out the floor plan (occupancy grid), the 3D block map (OctoMap) and the cloud map, all in the "hive" frame.
7. Cut a flat slice from the 3D map at the height of the mule's LiDAR. The mule uses it to find itself.
8. Merge the drone's depth into the shared 3D layer with octomap_server, once the drone is placed in the map.
9. Draw the robots in their own layer, and record the map with the mission. Nav2, the filter server, the world store and the app read the same map.

**Rules**

- A new map for every mission. An old map is never loaded as truth.
- Points made up by an AI model never replace what a sensor measured.
- A restart of the rover's mapper ends the mission.
- Picked to fill a gap: GLIM is built in first. It changes only if the simulation check shows a better map from another tool.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Rover LiDAR | 64,000 points a second, 5.55 turns a second | checked |
| GLIM average path error | 0.088 m with loop closing (its own paper) |  |
| GLIM on one independent test | failed: error 26.92, others about 0.15 (the report gives no unit) |  |
| Map update | at most 1 per second, after 0.1 m or 0.1 radian | checked |
| Graphics memory | none; the map runs on the CPU | worked out |
| Rover position error | 3 to 5 cm and about 0.3 degrees | guess |
| Motion readings GLIM needs | at least 2 between two clouds; at 12.3 clouds a second, 200 readings give about 16 and 500 about 40 | worked out |

**When something fails**

| If | Then |
| --- | --- |
| GLIM drifts or breaks on this LiDAR | The simulation check shows it before the demo, and another tool from the same comparison is chosen. |
| The rover's mapper restarts in a mission | The mission ends and the next one maps again. GLIM cannot find itself in a saved map. |
| A box is moved | Its old blocks stay in the map until a sensor looks there again. The world store, not the map, knows where the box is. |
| A robot is not cut out | It leaves a false wall. Watch for this in the live map. |
| No tool keeps the heading error under 1 degree | The map plan needs a fix before the demo. |

**It is done when:** After one lap in simulation the start and end of the path meet, the heading error is under 1 degree, and the floor plan shows the walls and boxes but no robots.

**Still open**

- Whether 200 motion readings a second give an equally good map as 500. The simulation check tests it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [GLIM](https://github.com/koide3/glim) | LiDAR-inertial odometry: joins scans and motion data into the rover's path | 1.2.2 | MIT | CPU modules (a GPU is optional) | Settings: the CPU odometry config, the topic names and the place of the LiDAR to its motion sensor. |
| [glim_ros2](https://github.com/koide3/glim_ros2) | The ROS 2 node that runs GLIM | 1.2.2 | MIT | CPU | Launch file only. |
| [RTAB-Map](https://github.com/introlab/rtabmap) | The one mapper: loop closing, floor plan, 3D map and cloud map | 0.24.2 upstream; 0.23.14 in the Jazzy packages | BSD-3-Clause | CPU | Nothing. |
| [rtabmap_ros](https://github.com/introlab/rtabmap_ros) | Runs RTAB-Map in ROS 2 | 0.23.13 | BSD-3-Clause | CPU | Start from its lidar3d.launch.py. Set the input to GLIM's cloud and path, and a new database for each mission. |
| [octomap_server](https://github.com/OctoMap/octomap_mapping) | Shared 3D block map that also takes the drone's depth | 2.3.1 | BSD | CPU | Settings: cell size, frame and input topics. |
| [robot_self_filter](https://github.com/leggedrobotics/robot_self_filter) | Removes the rover's own body and arm from its LiDAR cloud | 1.1.0 | BSD-3-Clause | CPU, and the rover's URDF model | Settings: link list and padding, from the rover's own model. |
| [PCL (Point Cloud Library)](https://github.com/PointCloudLibrary/pcl) | Box cut filter for the other robots, and the height slice | 1.14.0 in Ubuntu 24.04 (newest release is 1.15.1) | BSD-3-Clause | CPU | We write a small node: a crop box per robot, and the slice at the mule's LiDAR height. |
| [rosbag2 (MCAP files)](https://github.com/ros2/rosbag2) | Records the map with the mission | 0.26.11 | Apache-2.0 |  | Settings: the list of topics to record. |

### Place the drone in the map

The drone holds itself steady with its own software and its own sensors. That keeps it safe without Wi-Fi, but its idea of where it is drifts. Hive corrects this on the desktop only. It takes a depth keyframe, turns it into 3D points and slides those points onto the rover's map until they fit. This is called registration. The difference is the drone's drift. Without this step the red box would be placed about 34 cm off, which is too far to tell similar boxes apart.

**Where it runs:** Hive desktop, CPU. Nothing is sent back to the flight controller.

**How it works**

1. Take the newest depth keyframe, at most one a second.
2. Turn it into 3D points and drop points beyond the camera's good range: 4 m for a D455, 2 m for a D435 type.
3. Cut out the other robots with a box at their known places.
4. Thin the points with a voxel filter (one point per small cube).
5. Start from the drone's own position plus the last correction.
6. Match the points to the rover's cloud map with small_gicp. Correct only x, y, height and heading. Gravity already gives the tilt.
7. Check the match score. Refuse a poor match and keep the last good correction.
8. Do the first match on the ground, before take-off. A wall or an object must be in view, farther than the camera's nearest range.
9. As a second check, find a parked ground robot in the depth picture and compare it with that robot's known place.
10. Send the correction, its error and its score to the frame keeper.

**Rules**

- The correction is never fed back into the flight controller over Wi-Fi.
- The drone must hold its position on its own if Wi-Fi stops.
- A first good match on the ground comes before take-off.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Red box error without this step | about 0.34 m | guess |
| Red box error with this step | about 0.11 m | guess |
| Red box error from straight above | about 0.10 m | guess |
| Drone position error with corrections | 5 to 8 cm and about 1 degree | guess |
| Depth picture | 424x240, at most 1 per second |  |
| Nearest depth at 848x480 | 0.35 m for a D455, 0.195 m for a D435 type | worked out |
| Good depth range (within 2%) | to 4 m for a D455, to 2 m for a D435 type | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The camera sees only flat floor | The match fixes only height and tilt. The place and heading are marked degraded until a wall or object is in view. |
| The match locks onto the wrong wall | The score and the check against a parked robot catch it, and the correction is refused. |
| Depth pictures stop | The error grows with time. The drone's sightings are no longer used to decide which box is red. |
| The rover is seen from straight above | Its outline looks the same turned by 180 degrees, so the outline alone cannot give its heading. |

**It is done when:** In simulation the corrected drone position stays within the planned 5 to 8 cm and about 1 degree of the true one while it searches, and a bad match is refused.

**Still open**

- The score limit for a good match has not been set.
- A depth picture of 424x240 has not been tried for this match.
- The drone's own position source is camera-based tracking, with no flow sensor. It is not timed on the drone's computer yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [small_gicp](https://github.com/koide3/small_gicp) | Point cloud registration: fits the drone's depth to the map | 1.0.0 | MIT | CPU | We write a node around it: starting guess, four-way correction, score limit and output. |
| [Voxel filter (small_gicp)](https://github.com/koide3/small_gicp) | Thins the points before the match | 1.0.0 | MIT | CPU | Choose the cube size. |
| [depth_image_proc](https://github.com/ros-perception/image_pipeline) | Turns a depth picture into 3D points | 5.0.13 | BSD | CPU | Launch settings only. |
| [PCL (Point Cloud Library)](https://github.com/PointCloudLibrary/pcl) | Range cut and box cut filters | 1.14.0 in Ubuntu 24.04 (newest release is 1.15.1) | BSD-3-Clause | CPU | We set the range and the robot boxes. |
| [Open3D](https://github.com/isl-org/Open3D) | Second check: fits a parked robot's outline in the depth picture | 0.20.0 | MIT | CPU | Uses the robot finder that we write for the frame keeper. |

### Place the mule in the map

The mule has wheels, wheel encoders and a flat 2D LiDAR, but no camera. Its own software adds up wheel motion, which slips when it turns in place. Hive corrects that on the desktop. Beluga AMCL keeps many guesses of where the mule could be, and drops the guesses that do not fit the scan. This is a particle filter. It compares the scan with a flat slice of the rover's 3D map, cut at the height of the mule's LiDAR. The tape square gives the first guess.

**Where it runs:** Hive desktop, CPU.

**How it works**

1. Wait until the rover has finished its map.
2. Take the slice of the map at the measured height of the mule's LiDAR.
3. Cut the other robots out of the scan with a polygon filter for each robot.
4. Ignore the scans while the mule still waits beside the arena. When the person has set it on the square and pressed Done, start the guesses around the tape square, facing along the arrow.
5. For each scan, move the guesses by the wheel motion, then weigh them by how well the scan fits the slice.
6. Take the best place and its error size.
7. Before the mule moves for the first time, the rover, parked facing home base 0.8 to 3 m away, uses its LiDAR to check that the mule is where it says it is.
8. Send the place and the error to the frame keeper.

**Rules**

- The mule does not move until its place has been checked by the rover.
- The mule's wheel odometry alone is never treated as its place in the map.
- Picked to fill a gap: this place in the map is not used for the last gap to the rover (error up to 0.2 m, gap 50 to 95 mm). The mule measures that gap directly with its LiDAR.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Error with a map that matches the room | 8.5 cm and 0.44 degrees (AMCL in simulation, not Beluga) |  |
| Error when the map is off | 33.7 cm and 2.7 degrees |  |
| Update | with each scan, 10 per second | worked out |
| Limit used in the simulation check | 0.2 m, and recovery after a 30 s stall | guess |

**When something fails**

| If | Then |
| --- | --- |
| The room looks the same from two places | The filter can lock onto the wrong one. The rover's own view of the mule catches it. |
| Wi-Fi stalls | The mule runs on wheel motion only, and its place is marked degraded. |
| The wheels slip a lot | The scan match corrects it. If the simulation shows this is not enough, a gyro on the mule is needed. |

**It is done when:** In simulation, on a slice of the rover's map, the mule's position error stays under 0.2 m and it recovers after a 30 second gap in the scans.

**Still open**

- Matching a flat scan to a slice of a 3D map has not been tested.
- The mule's exact LiDAR model needs to be confirmed.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Beluga AMCL](https://github.com/Ekumen-OS/beluga) | Particle filter that finds the mule in the map slice | 2.2.0 in the Jazzy packages | Apache-2.0 | CPU | Settings: skid-steer motion noise, scan topic, map topic and first guess from the tape. |
| [laser_filters](https://github.com/ros-perception/laser_filters) | Polygon filter that cuts other robots out of the 2D scan | 2.0.10 | BSD-3-Clause | CPU | We write a small node that moves the polygons with the robots. |
| [Nav2 map server](https://github.com/ros-navigation/navigation2) | Can save and serve the slice as a normal ROS map | 1.3.14 | Apache-2.0 (this package) | CPU | We write the slice maker that feeds it. |

### Keep every robot in one frame

Each robot tracks its own motion in its own frame, and that slowly drifts. Hive adds one correction per robot that ties its frame to the shared "hive" frame. A small Hive program, the frame keeper, is the only one that writes these corrections. With each it keeps the size of the likely error, where the correction came from and when. Everything that places an object in the map uses this. If the error grows too big, the robot's sightings are not used to decide which box is which.

**Where it runs:** Hive desktop, CPU.

**How it works**

1. Read each robot's own chain, from its odometry frame to its body, such as rover_01/odom to rover_01/base_link.
2. Take the newest correction for each robot: the map for the rover, the depth match for the drone, the scan match for the mule.
3. Publish the link from "hive" to each robot's odometry frame in the ROS frame tree (TF).
4. Publish the error size beside it, because the ROS frame tree cannot carry it.
5. Mark the link good, degraded or lost, and add its source and time.
6. If a correction jumps, send a "frame jumped" event, so other parts can place their objects again.
7. Work out the allowed match distance for each sighting from the error sizes. Do not use one fixed number.
8. Compare with what other robots see. The parked rover's LiDAR checks where the mule is before the mule moves.
9. Save every value, so a replay shows what was known at that time.

**Rules**

- Only the frame keeper writes the link from "hive" to a robot.
- No markers on robots.
- A correction never goes back into a robot's own flight or drive software.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Allowed match distance with the guessed errors | about 0.43 m (95%); worked out again for each sighting | guess |
| Drone correction | every 1 to 3 seconds | worked out |
| Effect of heading error | 7 cm at 4 m for 1 degree, 35 cm for 5 degrees | worked out |
| Link degraded: moving robot without a correction for | 6 s | guess |
| Link lost: moving robot without a correction for | 10 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| No correction for a while | The link is marked degraded, then lost. Tasks that need that robot's place wait or stop. |
| Two sources disagree | Keep the last good link, mark it degraded and ask for another look. |
| The robot's own odometry restarts | A jump event is sent and older sightings are placed again. |
| A robot locks onto the wrong place with full confidence | The mark can still say "good". This is the worst failure. A sighting by another robot is the cheapest check. |

**It is done when:** In simulation, each robot's place in the "hive" frame matches the true one within its stated error, and a replay gives the same values.

**Still open**

- Every error size is a guess until it is measured in simulation and on the floor.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [tf2 (geometry2)](https://github.com/ros2/geometry2) | The ROS frame tree that everyone reads | 0.36.23 | BSD-3-Clause | CPU | We write the frame keeper node on top. It publishes the links, errors, marks and jump events. |
| [tf_namespace_bridge](https://github.com/husarion/tf_namespace_bridge) | Adds the robot's name to its frame names | 0.1.0 | Apache-2.0 | CPU | Its logic is copied into the Hive gateway, so a name is never added twice. |
| [Match distance filter (Mahalanobis gate)](https://github.com/scipy/scipy) | Accepts a sighting only if it is close enough for the known error sizes | 1.18.1 | BSD-3-Clause | CPU | We write the test. It uses the error sizes from the frame keeper. |
| [Open3D](https://github.com/isl-org/Open3D) | Robot finder: fits each robot's outline to the drone's depth seen from above | 0.20.0 | MIT | CPU | We write the outline fit, using each robot's measured size. |
| [OpenCV](https://github.com/opencv/opencv) | Fits the smallest rectangle around a robot seen from above | 4.6.0 in Ubuntu 24.04 (newest release is 5.1.0) | Apache-2.0 | CPU | We write the fit around it. |

## See objects

### Is there red in this drone picture?

Only the drone sees color, so the fact "this box is red" can come only from here. The red gate is a plain color filter, not an AI model. It turns each picture into hue, saturation and brightness (HSV) and keeps the red pixels. It is cheap, so it runs on every drone color picture. On its own it proves only that something is red. A red box also needs the right shape: in the depth picture, the red patch must lie on a piece with the size and height of a box. The detector and its outline may support that, but they may not block it.

**Where it runs:** Hive desktop, CPU.

**How it works**

1. Check the stream card. If the camera is not a color camera, refuse, and answer "unknown: this sensor cannot see color".
2. Turn the picture into HSV with OpenCV.
3. Keep pixels in two hue ranges, because red sits at both ends of the hue scale (0 and 179). Also ask for enough saturation.
4. Clean up single pixels and count the red ones in each patch.
5. If there is a red patch, pass it on and ask for a keyframe now.
6. When the detector has cut out a box, run the same test on the pixels inside that outline only.
7. Run the same code with a blue range to find the landing pad. It must be strong blue, flat on the floor and about 1 m wide in the depth picture.
8. Write the answer with the picture it came from. "No red seen" is also an answer, with the area that was looked at.

**Rules**

- A gray camera can never claim a color. Code checks this, not a prompt.
- The drone camera's color gains and exposure are fixed and calibrated.
- Red pixels alone are never proof of a red box.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Runs at | 5 pictures a second, every drone color picture |  |
| Red hue ranges | near 0 and near 179, on a scale of 0 to 179 | checked |

**When something fails**

| If | Then |
| --- | --- |
| The light changes | Fixed gains keep red stable, but the limits must be set again if the lamps change. |
| JPEG blurs the color at box edges | This is tested on real drone pictures. If it flips answers at quality 80, the drone builder is asked for quality 90 or full color detail (4:4:4). |
| Something else is red | It does not have the size and height of a box, so it never becomes a red box. |

**It is done when:** On a set of real drone pictures from the lab, every red box is found, no gray box is called red, and a gray camera stream is refused.

**Still open**

- The hue and saturation limits are not set. They need real drone pictures.
- The effect of JPEG color loss on this test has not been measured.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [HSV red filter (OpenCV)](https://github.com/opencv/opencv) | Keeps the red pixels: two hue ranges plus a saturation floor | 4.6.0 in Ubuntu 24.04 (newest release is 5.1.0) | Apache-2.0 | CPU | We write the filter and its card, and set the limits on real drone pictures. |
| [Speckle filter (OpenCV open and close)](https://github.com/opencv/opencv) | Removes single red pixels | 4.6.0 in Ubuntu 24.04 | Apache-2.0 | CPU | Choose the size. |

### Find and outline objects

The filter server is one Python program on the desktop that runs all filters. Two AI models stay in the memory of its RTX 3060 graphics card. OmDet-Turbo finds things by name, such as "box", and draws a rectangle around each. SAM 2.1 turns a rectangle into an exact outline. The depth picture then gives each outline a place and size in 3D. LiDAR scans go through shape filters on the CPU instead. Each filter has a card that says what it may be used for, what it costs and how well it was tested.

**Where it runs:** Hive desktop. AI models on the RTX 3060 (12 GB), shape filters on the CPU.

**How it works**

1. At start, read all filter cards, check them against a schema and refuse a card that does not pass. Then load both models.
2. Take the next keyframe. Proof frames come first. An agent can also list the filters, run one, or ask to "find" something; plain code then picks the filter.
3. Run OmDet-Turbo with the object's name. Use a low score limit to suggest and a higher one to prove.
4. Run SAM 2.1 on the rectangles, one picture at a time, to get outlines.
5. For a color question, run the red test on the pixels inside the outline.
6. Lift each outline to 3D with the depth picture taken at the same moment.
7. For LiDAR, take out the floor, group the points left over, and fit a box to each group. Join several scans first, because one scan is thin.
8. Return the result with the robot, stream, filter, time, score and picture. Or return "unknown" with the reason.
9. Write it as an observation. If the filters cannot answer, pass the question to a heavier filter.

**Rules**

- A sighting that an agent asked for is a suggestion. Only a proof filter (one with a calibration record from the real robot, and a score above its limit for proof) can confirm it.
- A result says which filter, picture and time it came from.
- A gray camera is never asked about color.
- Test results from simulation do not count as proof that a filter works.
- In version 1 the operator's words may name only the kind of object, its color and its size.
- Nothing counts as proof without a calibration record for that filter, word, camera and set of weights. The record holds the pictures it was tested on, the result, and two score limits: one to suggest, a higher one to prove.
- The first demo runs only the plain filters of this program: the red test, the check for the blue pad, the box-sized groups from the depth picture and the LiDAR, and the outlines of the rover and the mule. The two AI models join after their test on the campus cluster.
- The first demo also needs plain tests on the gray wrist picture: where the deck is and whether it is empty, where the box is, and whether the gripper holds it. A filter that reads two kinds of sensor has one card for each kind.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| OmDet-Turbo | 58 ms per 1280x720 picture (RTX 5070 laptop) |  |
| SAM 2.1 small | 133 ms for 1 box, 178 ms for 12 boxes (same laptop) |  |
| One keyframe with 12 boxes on the RTX 3060 | 0.24 to 0.35 s | guess |
| Graphics memory with both models loaded | 2.6 to 3.0 GiB | worked out |
| Runs at | about 1 keyframe a second, moving robot only | worked out |
| Boxes found at score 0.3 | 7 of 36, on computer-made pictures |  |

**When something fails**

| If | Then |
| --- | --- |
| Boxes are missed | Known weak spot. The score limits must be set on real pictures, and the drone looks from another side. |
| Boxes stand in a dense stack | These models could not count them. The question goes to the heavier filters. |
| The graphics card runs out of memory | Heavier filters are unloaded first. The two core models stay. |
| A filter fails | It returns "unknown" with the reason. It never returns "nothing there". |

**It is done when:** On real lab pictures both models run together on the RTX 3060 in under half a second a keyframe, and the share of boxes found and the false alarms are measured and written on the cards.

**Still open**

- Both models have never been measured together on the RTX 3060.
- The score limits need real pictures.
- The model tests wait for access to the campus cluster.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [OmDet-Turbo (Swin-T)](https://github.com/om-ai-lab/OmDet) | Finds objects by name and draws rectangles | 115.4M parameters | Apache-2.0 | NVIDIA GPU, 774 MiB (676 MiB in half precision) | A wrapper in the filter server, the words to look for and two score limits. |
| [SAM 2.1 small](https://github.com/facebookresearch/sam2) | Cuts out the exact outline inside each rectangle | 2.1, hiera-small | Apache-2.0 | NVIDIA GPU, 1,240 MiB | A wrapper in the filter server. Single pictures only, never its video mode. |
| [Hugging Face Transformers](https://github.com/huggingface/transformers) | Loads and runs both models | 5.27.1 | Apache-2.0 | Python and PyTorch | Nothing. |
| [PyTorch](https://github.com/pytorch/pytorch) | Runs the models on the graphics card | 2.16.0 (newest on PyPI) | BSD-style | NVIDIA driver and CUDA (closed but free to use, flagged) | A memory cap for the process. |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks every filter card at start | 4.26.0 | MIT | CPU | We write the schema and one YAML card per filter. |
| [Patchwork++](https://github.com/url-kaist/patchwork-plusplus) | Splits the floor from the rest in a 3D LiDAR cloud | 1.4.1 | BSD-2-Clause | CPU | Settings for the LiDAR's height and tilt, and a small wrapper. |
| [Floor and wall plane fit (RANSAC)](https://github.com/isl-org/Open3D) | Finds flat surfaces: floor, walls and box tops | 0.20.0 | MIT | CPU | We write find_plane around it. |
| [Point grouping and box fit](https://github.com/isl-org/Open3D) | Groups points and fits the smallest box to each group | 0.20.0 | MIT | CPU | We write find_box, the obstacle list and match_exemplar (find more like this one). |
| [PCL (Point Cloud Library)](https://github.com/PointCloudLibrary/pcl) | Voxel and outlier filters for LiDAR clouds | 1.14.0 in Ubuntu 24.04 (newest release is 1.15.1) | BSD-3-Clause | CPU | Settings only. |
| [laser_segmentation](https://github.com/ajtudela/laser_segmentation) | Groups the points of the mule's flat scan | 3.0.4 in the Jazzy packages | Apache-2.0 | CPU | Settings only. |
| [net:cal (calibration-framework)](https://github.com/EFS-OpenSource/calibration-framework) | Turns raw model scores into honest chances | 1.4.0 on PyPI (1.3.6 is the newest GitHub release) | Apache-2.0 | CPU | We record one calibration for each filter, camera and set of weights. |
| [timm](https://github.com/huggingface/pytorch-image-models) | Holds the picture part (Swin-T) of OmDet-Turbo | 1.0.32 | Apache-2.0 |  | Nothing. |
| [PyYAML](https://github.com/yaml/pyyaml) | Reads the filter cards | 6.0.5 | MIT |  | Nothing. |

### Write an observation record

An observation is one thing one sensor saw at one moment. The rest of Hive is built on these records, so each carries its full history: robot, sensor, filter, picture, time and error. Only registered perception filters may write one. Agents, the Executive, the app and people cannot. Before a record is stored, code checks that the sensor could really see that property. A gray camera may report how bright a box is, never its color, so it can never overrule the drone's "red".

**Where it runs:** Hive desktop (Linux), CPU. A small Python writer library used by every filter, plus the check at the door of the world store. Nothing runs on a robot.

**How it works**

1. Fill in what was seen: kind (detection, attribute, relation, absence, pose or association), subject, object (for relations), property, value and its uncertainty.
2. Fill in who saw it: observer (robot id), stream (the sensor card id) and processor (filter name, version, weights hash, prompt).
3. Fill in why it ran: trigger is continuous or on_demand. For on_demand add the attempt (one try at a task, with its own id) that asked.
4. Fill in how sure: the filter's raw score, and the calibration record for this filter and camera. The store works out the confidence from it.
5. Fill in when: captured_at, the time the sensor took it. The store adds stored_at.
6. Fill in from where: sensor_pose in the shared frame at capture, and the frame version.
7. Fill in the evidence: the kept picture and the box in it, or the cut-out of the LiDAR points.
8. For an absence, also add the checked area cut to sensor range, the query, the detector threshold and the assumed chance of finding it.
9. Check the writer: a registered processor with its own credential. Check the shape against the schema.
10. Check ability: a confirmed color stream may write color and brightness; mono only brightness; depth and 3D LiDAR range, size and surfaces; a 2D LiDAR only shape and place in its scan plane.
11. Append the record to the store, or refuse it and log the reason.

**Rules**

- Only registered perception filters write observations.
- The color ability comes from the sensor card and a passed color test, not from the picture encoding alone.
- An AI model's opinion is stored as method = model_judgement. It never proves a relation and never overrules geometry.
- An absence counts only where the sensor could really have seen the object.
- The mule's flat LiDAR may not report "box on the mule deck".
- A finding counts as proof only with a calibration record from the real robot. One made in simulation never counts.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Record size | about 540 bytes |  |
| Peak rate | 200 records a second, about 390 MB an hour, before pictures | guess |
| LiDAR dwell for a floor box | 2 to 3 s, at least 30 points | worked out |
| Chance the box is still there after one miss, then two | 17%, then 4%, if the chance starts at 50%, the detector finds 80%, misses are independent and there are no false finds | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The sensor cannot see that property | The record is refused and the reason is logged. The fact does not change. |
| The capture time or sensor place is missing | The record is refused; a finding without a time or place cannot prove anything. |

**It is done when:** A replayed test mission writes valid records for every filter, and a "color" record from the mono wrist camera is refused.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks the shape of every record before it is stored | 4.26.0 (Ubuntu 24.04 has 4.10.3 as python3-jsonschema) | MIT | CPU | Write the Hive observation schema. Field names follow the W3C standards SOSA and PROV-O. |
| [vision_msgs](https://github.com/ros-perception/vision_msgs) | Standard ROS 2 messages for detections and boxes, used between a filter and the writer | 4.1.1 (Jazzy) | Apache-2.0 | ROS 2 Jazzy | Nothing. The writer adds the Hive fields it does not have, such as filter version and evidence. |
| [tf2_ros](https://github.com/ros2/geometry2) | Gives the sensor's place at the moment of capture | 0.36.23 (Jazzy) | BSD-3-Clause | ROS 2 Jazzy | Look the pose up at capture time and copy it into the record. tf2 keeps only 10 s and carries no error size, so the writer adds the error. |
| Sensor ability check | Refuses a property the sensor cannot see, such as color from a mono camera |  | Hive code; the idea of an observable property comes from the W3C SOSA standard |  | Build a small table from the sensor cards. A color filter on a mono picture returns "unknown", never "gray". |

### Plain filters for boxes and pads

For the first demo no AI model looks for the box. A color filter finds red and blue, a depth filter finds box-shaped things on the floor. Each find becomes a sighting with a position, a size and how sure the filter is. The AI models come after the demo.

**Where it runs:** Hive desktop, on the processor.

**It is done when:** On the test pictures the red box is found within 5 cm and a gray box is never called red.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Patchwork++](https://github.com/url-kaist/patchwork-plusplus) | Splits the floor from the rest in a 3D LiDAR cloud | 1.4.1 | BSD-2-Clause | CPU | Settings for the LiDAR's height and tilt, and a small wrapper. |
| [Floor and wall plane fit (RANSAC)](https://github.com/isl-org/Open3D) | Finds flat surfaces: floor, walls and box tops | 0.20.0 | MIT | CPU | We write find_plane around it. |
| [Point grouping and box fit](https://github.com/isl-org/Open3D) | Groups points and fits the smallest box to each group | 0.20.0 | MIT | CPU | We write find_box, the obstacle list and match_exemplar (find more like this one). |

### Heavier filters, only when asked

Some questions are too hard for the two small models: counting a dense stack, finding an unusual object, or measuring a box from close up. For these, an agent or a proof step asks for a heavier filter by name. Some run on the desktop. One is a Google model in the cloud, called Gemini Robotics-ER 2. It is off until a person records consent in the app, because it sends lab pictures to Google. A heavy filter only suggests. It never proves by itself that a task is done.

**Where it runs:** Hive desktop for the local filters. The cloud model runs at Google. LocateAnything-3B and MapAnything wait for tests on the campus cluster.

**How it works**

1. Take the request: which filter, which picture, what to look for, and how old the picture may be.
2. Check the filter's card. Refuse if the camera does not fit, for example a color question on a gray camera.
3. For a close-up box position, take the corners of its top face from the outline and solve the camera position from the box's measured size. This is called PnP.
4. For shapes, run plane, box, edge or "more like this one" filters on the CPU.
5. For a dense stack or an unusual object, ask the cloud model for points. First check that consent is recorded, and show the banner.
6. Turn the model's answer into normal picture positions. Gemini gives y before x, on a scale of 0 to 1000.
7. Place the result in the map with the camera position of that picture.
8. Return it as a suggestion, marked with the model that made it. If the call fails, report that. There is no backup model.

**Rules**

- The cloud model stays off until consent is recorded, with who and when. After that a banner says that lab pictures go to Google.
- A language or vision model alone never proves a task.
- No backup model. If the call fails, the agent says so and a person decides.
- Never run LocateAnything-3B on the project lead's laptop.
- Every model that loads on the desktop's graphics card first checks the free memory. The large ones stay out of the first demo.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Gemini, one object | 2.4 to 4.2 s |  |
| Gemini, stack of 30 boxes | 30 of 30 found, in all 3 calls that worked |  |
| Gemini requests that failed | 9 of 48, counted over ER 2 and Gemini Flash together; 8 were quota limits |  |
| Gemini price | \$1 in and \$5 out per million tokens until 2026-12-31, then double |  |
| LocateAnything-3B memory | 7.13 GiB for the weights; 11.71 GB peak on a 4K picture in fast mode (its model card) |  |
| MapAnything memory | 4.62 GiB, 6.18 GiB with 10 pictures |  |

**When something fails**

| If | Then |
| --- | --- |
| No consent is recorded | The cloud model is not called. The answer is "unknown: cloud model is off". |
| The cloud call fails or is too busy | The agent reports it and a person decides what to do. |
| A model does not fit in memory beside the two small ones | It runs on the campus cluster, or not at all. |

**It is done when:** Each heavy filter has a card with its tested cost and accuracy, the cloud call is blocked without consent, and every answer is stored as a suggestion.

**Still open**

- Does LocateAnything-3B fit on the RTX 3060 beside the two small models? This needs a test on the campus cluster.
- MapAnything is not used until its cluster test is done.
- Access to the campus cluster is blocked until the project lead's professor sets it up.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [SAM 2.1 small](https://github.com/facebookresearch/sam2) | Outline of one box that someone asked about | 2.1, hiera-small | Apache-2.0 | Already loaded on the GPU | Nothing more. It is the same loaded model. |
| [PnP pose filter (OpenCV, IPPE method)](https://github.com/opencv/opencv) | Box position from its four top corners in the gray wrist picture | 4.6.0 in Ubuntu 24.04 (newest release is 5.1.0) | Apache-2.0 | CPU, and the box's measured size | We write the corner finder and the wrapper. |
| [Edge filters (Canny and Hough)](https://github.com/opencv/opencv) | Finds edges and straight lines in a picture | 4.6.0 in Ubuntu 24.04 | Apache-2.0 | CPU | We write a card and a wrapper. |
| Gemini Robotics-ER 2 | Points at and counts objects in hard pictures | gemini-robotics-er-2-preview | Closed model behind an API | Internet, an API key and recorded consent | We write the prompt, the position converter and the consent check. |
| [google-genai (Python)](https://github.com/googleapis/python-genai) | Calls the Gemini API | 3.12.0 | Apache-2.0 | Internet | Nothing. |
| [LocateAnything-3B](https://github.com/NVlabs/Eagle) | Finds almost anything by description, on our own machine | 3.83B parameters | NVIDIA license, non-commercial; its language part has the Qwen Research License (both flagged) | NVIDIA GPU, 7.13 GiB (11.71 GB peak in fast mode) | Its code runs as it is. We write only a card and a wrapper in its own process. |
| [MapAnything](https://github.com/facebookresearch/map-anything) | Makes a dense 3D shape from several pictures | code 1.1.3 | Apache-2.0 (these weights) | NVIDIA GPU, 4.62 GiB, or 6.18 GiB with 10 pictures | A wrapper that places the result in the shared frame and marks it "made by a model". |
| [Open3D](https://github.com/isl-org/Open3D) | Shape filters: planes, boxes and "more like this one" | 0.20.0 | MIT |  | The same wrappers as in the filter server. |

## Remember

### Is this an object we already know?

Every new detection must be tied to an object in the map, or it makes a new one. This is the risky part of shared perception: a wrong tie puts "red" on a gray box, and nobody notices. The rule is strict. The place must fit within the measured errors of both sightings, the size must agree, and only one known object may fit. The tie is its own record, so it can be undone later without losing the observations. The first tie of "red" to a LiDAR cluster has a stronger rule of its own.

**Where it runs:** Hive desktop, CPU, inside the shared perception service.

**How it works**

1. Take the detection's place, size, class and error in the shared frame at capture time.
2. Add the errors of the detection and of the known object.
3. Compute the squared Mahalanobis distance (distance divided by error) to each known object.
4. Keep the objects inside the 99% gate: 9.21 or less, for two directions on the floor.
5. Drop objects whose size or class disagrees, or that something was seen to move.
6. One left: write an association record "track T is object O" with the confidence.
7. None left: make a new object. Two or more left: mark it ambiguous, store every candidate, and merge nothing.
8. When several detections come at once, solve all pairs together so that no object is used twice.

**Rules**

- Exactly one candidate inside the gate, or no tie.
- A tie is a record that can be reversed; the observations stay as they were.
- Never take the nearest object just because it is nearest.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| 99% gate | 9.21 (squared distance, two directions) | checked |
| Gate as a distance | about 0.43 m at the 95% level, with guessed errors | worked out |

**When something fails**

| If | Then |
| --- | --- |
| Two boxes fit | Nothing is tied. The case goes back as "look again". |
| A tie turns out wrong | The association is retracted and the picture is worked out again from the same observations. |

**It is done when:** In simulation with known truth, repeated looks at six boxes give six objects, and no tie joins two different boxes.

**Still open**

- The real error sizes are not measured yet; the gate distance uses guesses.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Mahalanobis gate (chi-square 99%)](https://github.com/scipy/scipy) | Rejects a match that is further away than the errors allow | 1.11.4 in Ubuntu 24.04 (newest release is 1.18.1) | BSD-3-Clause | CPU, Python 3.12 | Use chi2.ppf(0.99, 2) = 9.21 with the errors stored on each record. |
| [One-to-one matching (Hungarian method)](https://github.com/scipy/scipy) | Pairs several detections with several objects at once (linear_sum_assignment) | 1.11.4 in Ubuntu 24.04 (newest release is 1.18.1) | BSD-3-Clause | CPU, Python 3.12 | Give it only pairs that passed the gate. Leave a detection unpaired when two objects fit. |
| [NumPy](https://github.com/numpy/numpy) | Adds and rotates the error matrices | 1.26.4 in Ubuntu 24.04 (newest release is 2.5.5) | BSD-3-Clause | CPU | Nothing |

### The world store

The world store is one Python program on the desktop. It keeps every observation in one append-only file per mission and works out the current picture from it. A belief is one fact in that picture, such as "box B is red" or "box B is on the mule". It always names the observations behind it. The same code runs live and in replay, so anyone can ask what Hive believed at any moment and why. The store starts empty each mission. A command never changes a fact; only a new observation does.

**Where it runs:** Hive desktop, one Python process, CPU and disk, no GPU. One SQLite file per mission in WAL mode.

**How it works**

1. Open a new SQLite file for the mission. Enter the robots from their approved cards and home base at the origin.
2. Keep the zones with their source: home base with one slot per robot, a keep-out area around each parked robot, and the drone's flight volume.
3. Append each record with the next sequence number. Records are never edited or deleted.
4. Update the belief: entity, property (or subject, relation, object), value, confidence, status, support \[observation ids\], captured_at, derived_by (rule name and version).
5. Color, class, size, shape: add up calibrated evidence. They do not fade with time. If two able sensors strongly disagree, set contested and ask for a look.
6. Place, presence, relations: the newest able observation wins, weighted by its error. Past its max_age it becomes stale; the value is kept.
7. on(A, B): A's bottom is within the stated gap of B's top, and their outlines overlap enough. in(A, zone): A's center is inside the zone's outline.
8. held_by(A, gripper): Hive builds only the one proof the chosen gripper supports. With feedback: it stalls at a gap near the box width, plus a wrist picture after the grasp. Without: that picture, plus a lift into a fixed pose where the rover's LiDAR sees the box.
9. When a carrier moves after an observed on or held_by, set A's place to the carrier's place plus the seen offset, status predicted. The next real look replaces it.
10. An absence lowers "is here" only in the checked area. If a look at the old place shows the object gone, mark it as moved, with its new place unknown until a sensor sees it. Objects are never deleted.
11. Keep a coverage layer over the floor plan: which sensor saw which patch, and when. It comes from the place of each picture and from the absence records, and it starts empty each mission.
12. Store plans (paths, and the look and handoff spots the Executive has claimed) and expected results in their own tables. They never enter the picture.
13. Publish each change with its sequence number, and save a snapshot from time to time.
14. Answer two time questions from the log: where was it at time t, and what did Hive believe at time t?

**Rules**

- Five statuses: observed, predicted, stale, contested, declared.
- observed: a capable sensor saw it, and it is fresh enough.
- predicted: worked out by the carry rule. It is never proof.
- stale: older than its max_age, or older than the last stop. The value is kept.
- contested: two capable sensors strongly disagree. The Executive plans another look.
- declared: set at the start, such as "home base is the origin".
- Nobody types in a fact or a zone in version 1.
- A robot is never part of the fixed map. Robots have their own layer.
- Every margin is stored with an id and who set it.
- The zone "search_area" is the floor inside the walls of the rover's map. The store makes it during the mapping lap, with the source "observed"; nobody types it.
- Home base and its slots have the source "declared" and stay the same for the whole mission, because the approval of a plan counts them. No other zone gets that source: the search area, the landing pad and the area around a parked robot change with the work.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Belief update | 100 ms or less | guess |
| From sensor to belief | under 1 s for 95% of records | guess |
| One simple question | 0.24 to 0.32 ms (laptop) |  |
| Writing | 3,900 to 4,400 records a second (laptop, simple rules) |  |
| Rebuild from 200,000 records | 1.6 to 2.2 s (laptop, simple rules) |  |
| Save a snapshot every | 60 s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The program restarts | It loads the last snapshot and replays the records after it. The picture comes out the same. |
| A robot was stopped | Every older fact goes stale, and fresh looks are needed before work goes on. |
| Nobody saw the box being placed | The box stays where it was last seen and turns stale. It is not assumed to be on the mule. |

**It is done when:** Replaying a mission log twice gives the same picture both times. "Red" survives later mono looks at the same box.

**Still open**

- The speed with the real rules is not measured.
- max_age per property, and the gap and overlap margins, are stated by the team until measured.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [SQLite](https://github.com/sqlite/sqlite) | Holds the append-only log: one file per mission | 3.45.1 in Ubuntu 24.04 (the laptop speed test used 3.50.4) | Public domain | CPU and disk | Hive writes the tables: Mission, Entity, Observation, Association, Expectation, Intent, Zone, Competence, Margin, Belief, Coverage. Turn on WAL mode so readers do not block the writer. |
| [Shapely](https://github.com/shapely/shapely) | Outline overlap and "is it inside the zone" tests for on and in | 2.2.0 | BSD-3-Clause | CPU | Call it with the stated margins from the Margin table. |
| [Evidence sum for lasting facts](https://github.com/numpy/numpy) | Adds up calibrated scores for color, class and size (Bayes update) | 1.26.4 in Ubuntu 24.04 (newest release is 2.5.5) | BSD-3-Clause | CPU | Count only sensors that can see the property. |
| [Carry rule (carried_on@1)](https://github.com/ros2/geometry2) | Moves a loaded box with its carrier, marked predicted | 0.36.23 (Jazzy) | BSD-3-Clause | CPU | Multiply the carrier's pose by the observed offset. Link both source observations. |
| [rmf_traffic (data shape only)](https://github.com/open-rmf/rmf_traffic) | Model for how a planned path is written down | 3.3.3 (Jazzy) | Apache-2.0 | CPU | Copy the shape of its paths; add an expiry time and who wrote it. Do not link the library in version 1. |
| [VDA 5050 (zone shape only)](https://github.com/VDA5050/VDA5050) | Model for how a zone is written down: id, type, outline and optional speed limit | 3.0.1 | MIT | Nothing; it is a written standard | Copy the field names for the Zone table. Do not use its messages. |

### Is red tied to exactly one box?

The rover sees six equal boxes with its LiDAR and cannot see color. The drone sees which one is red. This step joins the two. It works inside one drone picture that shows the rover and all the boxes, so the drone's own position error drops out. It finds the red box's place measured from the rover, then asks which LiDAR cluster sits there. A second check compares the pattern of all the boxes. If both name the same cluster, red is tied to it. If not, the answer is "look again", never the nearest box.

**Where it runs:** Hive desktop, CPU, one shared perception service. It runs by itself when a fitting picture arrives; no agent chooses it.

**How it works**

1. Before: the rover stands still 1 to 2.5 m from the boxes, the drone hovers, and one color-and-depth picture holds the rover and all the boxes.
2. Make the red mask with two hue ranges, because red wraps around both ends of the hue scale. Get its 3D place from the drone's own depth.
3. Fit the floor plane in the depth picture. Cut out everything that stands above it and put a smallest rectangle around each piece.
4. Accept the red patch only if it lies on a piece with the box's size and height.
5. Find the rover by the size of its outline. Its rectangle fits two ways round, so use its wheel-odometry heading to choose.
6. Check 1: measure the red box's place from the rover, and compare with the rover's LiDAR clusters.
7. Check 1 passes when the nearest cluster is within 20 cm, and the second-nearest is at least twice as far plus 10 cm.
8. Check 2: turn and shift the whole pattern of boxes, with the rover as an anchor, until it best fits the LiDAR clusters. It needs at least 3 shared boxes.
9. Tie red to cluster k only if both checks pick the same cluster k.
10. Store the tie: red detection, map object, method, both results, distances left over and the time. Then store "object O is red, seen by the drone". The name the red thing had before the tie is taken back.
11. If a check fails, return "ambiguous" with a suggested new view: another side, or the rover closer.

**Rules**

- Both checks must name the same cluster.
- Never tie red to the nearest cluster by default.
- The rover never nudges a box to find out which one it is.
- A drone holding a hover does not count as moving.
- Picked to fill a gap: OmDet-Turbo is not part of this check in the first demo. Plain filters do the job, and AI vision models follow after the demo.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Nearest cluster | within 20 cm (the model's value, not measured on robots) |  |
| Second-nearest cluster | at least twice as far plus 10 cm |  |
| Wrong ties with both checks | 0 in 400 tries per case (below about 2%), with good rover detection | worked out |
| Wrong ties with check 1 alone | 1.7 to 5.8% with poor rover detection | worked out |
| Looks that give an answer | 54 to 78% with good rover detection | worked out |
| Test layout | 6 boxes, centers 0.65 m or more apart, random scatter |  |
| Looks that give an answer, poor rover detection | 25 to 35%, with about 1.1% wrong ties | worked out |
| Looks that give an answer when the red box may be hidden from the rover | 49 to 60% | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The checks disagree, or two clusters are close | Nothing is tied. The Executive gets "look again" and a suggested view. |
| The red box is hidden from the rover's LiDAR | The answer is "not visible to the rover", and the rover is moved. |
| It stays unclear after the allowed looks | The robots point and confirm: the rover drives up, and the drone looks at both. |

**It is done when:** 200 accepted ties in simulation with none wrong, then the same rules pass on the real floor.

**Still open**

- The numbers come from a model with a camera looking straight down. The real camera tilts 30 degrees and is untested.
- Finding the rover by its outline is a guess: rover and mule outlines must differ by more than about 15 cm.
- This check was worked out for a box of about 0.3 m. It must run again for the 127 mm cube.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Red mask (HSV, two hue ranges)](https://github.com/opencv/opencv) | Marks the red pixels in the drone picture | 4.6.0 in Ubuntu 24.04 (newest release is 5.1.0) | Apache-2.0 | CPU | Set the ranges from real pictures of the box, with the camera's white balance locked. The RealSense driver has a setting for that. |
| [Floor plane fit (RANSAC)](https://github.com/isl-org/Open3D) | Finds the floor in the drone's depth so that boxes stand out (segment_plane) | 0.20.0 | MIT | CPU | Set the distance limit from the camera's depth error. |
| [Point grouping (DBSCAN)](https://github.com/isl-org/Open3D) | Splits what stands above the floor into pieces (cluster_dbscan) | 0.20.0 | MIT | CPU | Tune so that boxes 0.65 m apart stay separate. |
| [Smallest rectangle (minAreaRect)](https://github.com/opencv/opencv) | Gives each piece a size and a heading | 4.6.0 in Ubuntu 24.04 (newest release is 5.1.0) | Apache-2.0 | CPU | Compare with the measured rover and box sizes. |
| [Two-nearest gate](https://github.com/scipy/scipy) | Accepts a cluster only when it is close and clearly closer than the next one | 1.11.4 in Ubuntu 24.04 (newest release is 1.18.1) | BSD-3-Clause | CPU | Limits: 20 cm, and twice as far plus 10 cm. |
| [CLIPPER](https://github.com/mit-acl/clipper) | Finds the box pattern that fits both views, for the second check | no release; build a fixed commit | MIT | CPU, CMake, C++ | Give it box centers and the rover as an anchor. With six boxes, trying every fit in plain Python also works; start with that. |
| [small_gicp](https://github.com/koide3/small_gicp) | Third vote beside the two checks: matches the drone's depth to the map | 1.0.1 | MIT | CPU | Use the drone's corrected place. It never replaces one of the two checks. |
| [OmDet-Turbo](https://github.com/om-ai-lab/OmDet) | Optional "is it a box" check on the red patch | Transformers 5.27.1 | Apache-2.0 | RTX 3060. Its speed and memory there are not measured yet | Prompt "box", without color words. |

### Point at the box and confirm

This is the last check when red could not be tied to one box from a distance. The rover drives to the likely box and stops just short of it. Then the drone hovers where one picture shows the gripper and the box. The distance between them is now so short that a small heading error hardly matters. If the box beside the gripper is red, the tie is made. If not, that box is ruled out. Only one robot moves at a time: the rover has stopped before the drone flies.

**Where it runs:** The check runs on the Hive desktop, CPU. The rover and the drone move only through tasks from the Executive.

**How it works**

1. The Executive sends the rover to the likely box. It stops 0.3 to 0.5 m short.
2. The rover gives up the right to move, and the drone gets it.
3. The drone hovers where the gripper and the box share one color picture.
4. Run the red mask and the box check on that picture.
5. Check that the red patch covers the box beside the gripper, not a box behind it.
6. Red: store the tie with method "point and confirm" and link the picture.
7. Not red: rule out this cluster and report it to the Executive.

**Rules**

- The rover never touches or nudges the box to test it.
- The rover stops before the drone flies.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Stop distance | 0.3 to 0.5 m short of the box |  |
| Error from a 6 degree heading mistake over 0.5 m | about 5 cm | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The box is not red | That cluster is ruled out, and the Executive chooses the next one or asks the operator. |
| The gripper is not in the picture | The drone moves to another view. Nothing is tied. |

**It is done when:** One picture shows the gripper and a red box side by side, and the tie links to that picture.

**Still open**

- A RealSense D455 measures no depth nearer than 0.52 m at 1280 x 720, and works best from 0.6 m. The drone must hover further away than that. The exact camera is not confirmed.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Red mask (HSV, two hue ranges)](https://github.com/opencv/opencv) | Checks that the box beside the gripper is red | 4.6.0 in Ubuntu 24.04 (newest release is 5.1.0) | Apache-2.0 | CPU | Same settings as the first red check. |
| [Point grouping (DBSCAN)](https://github.com/isl-org/Open3D) | Separates the gripper and the box in the drone's depth | 0.20.0 | MIT | CPU | Same settings as the binding step. |

## Answer

### Find an object by name

Any robot or the Executive can ask for an object by description. Plain code scores every object in the map against the wanted class, color and size. The answer is not just a place. It says whether the object was found, whether two look alike, or whether nobody has looked there yet. "Not seen" and "looked and not there" are different answers, because they need different next steps. No AI model sits on this path: the Executive fills in the fields itself.

**Where it runs:** Hive desktop, CPU, inside the world store's program.

**How it works**

1. Read the question: find_object(description, max_age, min_confidence). The description has class, attributes, relations, "nearest" or "largest", count and freshness.
2. In version 1, accept words for kind, color and size only.
3. Score every object on each condition, and keep the score per condition with its source.
4. Work out near, nearest and left of now, from the places. They are not stored.
5. Check the coverage layer: never seen, seen by a color camera, or seen only by mono or LiDAR, each with a time.
6. Pick one status: found, ambiguous, not_seen, seen_absent or stale.
7. Return the ranked objects: id, place, error, frame, time, score and reasons.
8. If it was not found, add suggested looks: which robot and sensor, from where, and why.

**Rules**

- found: one clear best object.
- ambiguous: two or more are close.
- not_seen: no match, and part of the area was not covered by a sensor that could tell.
- seen_absent: the area was covered recently and nothing matched. It carries the chance of a miss.
- stale: every matching fact is older than max_age.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Answer time | tens of ms | guess |
| Found: best score against the second | at least 2 times as high, else ambiguous | guess |

**When something fails**

| If | Then |
| --- | --- |
| Two boxes match | It returns ambiguous with both, and the view that would tell them apart. |
| Only a mono camera covered the area | It returns not_seen for a color question, not seen_absent. |

**It is done when:** With one red and five gray boxes: "red box" gives found, "box" gives ambiguous, "blue box" gives seen_absent after a full color look.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [SQLite](https://github.com/sqlite/sqlite) | Reads objects, facts and coverage from the mission file | 3.45.1 in Ubuntu 24.04 (the laptop speed test used 3.50.4) | Public domain | CPU and disk | Hive writes the queries. |
| [Object scoring](https://github.com/numpy/numpy) | Scores each object per condition and ranks them | 1.26.4 in Ubuntu 24.04 (newest release is 2.5.5) | BSD-3-Clause | CPU | Keep each condition's score and source, so that the answer can explain itself. |

### Typed questions and change feed

This is the door through which agents and the Executive read the world. They do not get raw access to the store. They ask from a fixed list of questions, each with typed inputs and outputs. Every answer says who saw it, when, how old it is and which version of the picture it came from. A change feed sends short notices, so nobody has to keep asking. Each notice is numbered, so a reader that misses one can ask for the rest. All of it stays inside the desktop; robots cannot reach it.

**Where it runs:** Hive desktop, CPU. ROS 2 services under /hive/world/ and the topic /hive/world/changes, on domain 42. The first four questions share the service query; the others have their own.

**How it works**

1. query, find_object(words, max_age, min_confidence): where is it, and how sure?
2. query, get_relations(object): what is it on, in, or held by?
3. query, get_robot_pose(robot): where is a robot, and what is the error? The answer names the log entry of that place, so a proof can cite it.
4. query, get_zone(name): the outline of a zone, such as home base with a slot for each robot.
5. get_view(target, taken_after, camera_kind, max_age): a stored picture of an object, a zone or a robot part.
6. watch(target, rate, until): repeat a view, once a second at most, until an end time. The pictures come on the topic /hive/world/views.
7. can_see(robot, stream, poses, targets): how many points or pixels would land on each target? One call takes many poses. coverage(area): how much was seen, is it free, and what stands in it?
8. free_spot(robot, plans to avoid): a free place to park, with clearance, path length and reasons.
9. propose_pose(robot, purpose, targets, limits): ranked places. The purpose is view, reach, beside, hover_view or face. The Executive's code picks one.
10. since(N): every change after number N. Kinds: created, updated, retracted.
11. Put on every answer: mission, map session, store version and time. Each fact in it has its age, observer, status and capture time.
12. For the Executive only: open_mission, close_mission, write_plan (paths, claimed places, expected results) and match (accept the red-to-box match). Plans are stored apart from the facts.

**Rules**

- Nothing here moves a robot or writes a fact. Only the Executive may write plans.
- A proof accepts only observed facts that are newer than the end of the action.
- Each reader states its own max_age.
- If a number is missing in the feed, the reader asks since(N).

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Answer time | tens of ms | guess |
| Change notice | 100 to 500 ms | guess |
| free_spot in Python | about 0.17 s (laptop, 20 m by 20 m grid) |  |
| can_see for a batch of places | about 1 s in total | guess |
| Notices kept for slow readers | 100 |  |

**When something fails**

| If | Then |
| --- | --- |
| A reader missed notices | The gap in the numbers shows it, and it asks since(N). |
| The answer is older than max_age | It is marked stale. The reader asks for a new look and does not act on it. |

**It is done when:** An agent and the Executive get the same answer, with the same version number, to each question, and a dropped notice is recovered.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rclpy](https://github.com/ros2/rclpy) | Serves the questions as ROS 2 services and sends the change feed | 7.1.13 (Jazzy) | Apache-2.0 | CPU, ROS 2 Jazzy | Hive writes the service types. The feed is RELIABLE, KEEP_LAST 100, with a number on each notice. |
| [Fast DDS (rmw_fastrtps_cpp)](https://github.com/ros2/rmw_fastrtps) | Carries the questions, answers and change notices between programs on the desktop | 8.4.6 (Jazzy) | Apache-2.0 | CPU | Settings only: RMW_IMPLEMENTATION=rmw_fastrtps_cpp, ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST. |
| [Line-of-sight check (RaycastingScene)](https://github.com/isl-org/Open3D) | Counts the points or pixels that would hit a target, for can_see | 0.20.0 | MIT | CPU | Build the scene from the map, the robots and the target. Answer many places in one call. |
| [Free-spot search](https://github.com/scipy/scipy) | Finds floor cells far enough from walls, boxes, robots and planned paths (distance transform) | 1.11.4 in Ubuntu 24.04 (newest release is 1.18.1) | BSD-3-Clause | CPU | Use the robot's measured outline plus the stated margin. |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Shows the same questions to an agent as read-only tools | 2.4.1 | MIT | CPU, Python 3.11 or newer (Ubuntu 24.04 has 3.12) | The agent runtime wraps the ROS 2 calls. Read tools only; no command goes through here. |

### Ask for another robot's view

A robot often needs another robot's eyes. The mule cannot see its own deck, so it asks for a view of "mule/deck". The question names a target, never a camera. If a fresh stored picture shows the target, it comes back with who took it, when and from where. If there is none, the answer lists which robots could see the target and from which places. Moving a robot is a command, so the agent then asks the Executive, and the Executive plans the look.

**Where it runs:** Hive desktop, CPU. Pictures are files on disk with an index table in SQLite.

**How it works**

1. Read get_view(target, taken_after, camera_kind, max_age). The target is an object, a zone such as home_base, or a robot part such as mule/deck.
2. Search the picture index for frames that cover the target and are new enough.
3. Check that the target was really in view and not hidden, with can_see.
4. Fresh picture: return it with robot, sensor, color or MONOCHROME, capture time, camera place and what it shows.
5. No fresh picture: say so, and run can_see for each robot that could look.
6. Suggest the best places, with the reason.
7. The agent sends the need to the Executive, which plans the look and the turn to move.
8. The new picture goes through the filters and lands in the store as new observations.
9. For watch, repeat at most once a second until the end time. It never starts a new stream on a robot.

**Rules**

- Agents ask for a target, never for another robot's camera.
- Moving a robot to look is a command and goes through the Executive.
- A drawn view and a picture from an earlier mission never count as proof.
- An unclear red box gets two extra looks. Then the rover points at a box and the drone checks its color.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Watch rate | once a second at most |  |
| Stored pictures | about one a second per camera, plus one per detection and look |  |
| Picture size | about 100 KB | guess |

**When something fails**

| If | Then |
| --- | --- |
| No robot can see the target from where it stands | The answer names the places that would work, and the Executive plans a move. |
| The allowed looks are used up | The robots point and confirm, or the Executive asks the operator. |

**It is done when:** The mule's agent asks for "mule/deck" and gets the drone's newest picture with its time, or a clear "no fresh view" with places to look from.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [SQLite](https://github.com/sqlite/sqlite) | Index of stored pictures: robot, sensor, time, camera place, lens, filters run | 3.45.1 in Ubuntu 24.04 (the laptop speed test used 3.50.4) | Public domain | CPU and disk | Hive writes the index table and the coverage query. |
| [Line-of-sight check (RaycastingScene)](https://github.com/isl-org/Open3D) | Tells whether a camera at a given place would see the target | 0.20.0 | MIT | CPU | Same scene as the can_see question. |

### Live map feed for the app

The operator sees the same picture as the robots. A small server beside the world store sends it to the browser over a WebSocket: objects with their status, robots, map shapes, point clouds, pictures and detection boxes. The browser draws it with Lichtblick, an open viewer shown inside the Hive app. The feed is read-only on purpose. The usual ROS bridge lets a browser publish commands by default, and that would go around the Executive. Hive's server offers no such ability.

**Where it runs:** Hive desktop, CPU, beside the world store. The browser runs on the desktop or on a wired laptop.

**How it works**

1. Start a Foxglove SDK server on 127.0.0.1:8765, with an empty list of abilities: no publishing, no services, no parameters.
2. On each change, send the object as a SceneUpdate, with a look per status: observed, predicted, stale, contested.
3. When an object is retracted, send a SceneEntityDeletion.
4. Send clouds and detections at a limited rate, and the robots' JPEG pictures unchanged.
5. Caddy passes the feed on at /ws/door2 on 127.0.0.1:8780.
6. The app shows Lichtblick at /lichtblick/ with a fixed layout that has no publish panel.
7. The small map in the app uses the same feed.
8. "Why?" on an object: the app asks Hive's fleet service (/api on 127.0.0.1:8787), which finds the stored picture behind the fact. The browser draws the box on it.

**Rules**

- Read only. No click on the map reaches a robot through this feed.
- A predicted object never looks like an observed one.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Feed address | 127.0.0.1:8765, seen by the browser as 127.0.0.1:8780/ws/door2 |  |
| Pictures | drone 5 a second, JPEG quality 80 |  |
| Look of each status | observed solid green; predicted see-through blue; stale gray; contested orange; declared white outline | guess |
| Objects and robots, at most | 10 a second | guess |
| Detections and clouds, at most | 5 and 2 a second | guess |

**When something fails**

| If | Then |
| --- | --- |
| The browser is slow | The server holds up to 1,024 messages per browser, then drops the oldest. The store and the robots are not affected. |
| The feed breaks | The app shows the map as old. The mission goes on, because no robot reads this feed. |

**It is done when:** The browser shows a box turning from observed to predicted while the mule carries it, and a publish attempt from the browser is refused.

**Still open**

- Lichtblick behind a sub-path is not tested.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Foxglove SDK (Python)](https://github.com/foxglove/foxglove-sdk) | The read-only WebSocket server, with ready message types for scenes, clouds and pictures | 0.34.0 | MIT | CPU, Python 3.10 or newer | Hive writes the step from beliefs to scene messages. Call start_server(host="127.0.0.1", port=8765, capabilities=\[\]). Leave remote access off; it needs Foxglove's own platform. |
| [Lichtblick](https://github.com/lichtblick-suite/lichtblick) | The open 3D and picture viewer shown inside the Hive app | 1.32.1 | MPL-2.0 (flag: changes to its own files stay open) | A browser with a GPU | Serve it at /lichtblick/ and give it a Hive layout without publish panels. No code change planned. |
| [Caddy](https://github.com/caddyserver/caddy) | One local web address for the app, the feed and the viewer | 2.11.9 | Apache-2.0 | CPU | Hive writes the Caddyfile: routes /ws/door2 and /lichtblick/, with stream_close_delay. |
| [Rate limit and thinning](https://github.com/isl-org/Open3D) | Thins clouds and limits how often each item is sent (voxel_down_sample) | 0.20.0 | MIT | CPU | Set the voxel size and the rate per message type. |
