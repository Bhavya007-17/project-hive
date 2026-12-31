# On the drone: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/drone. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Computer

### Onboard computer: Raspberry Pi 5

The Pi 5 is the drone's own computer. It reads both cameras, works out where the drone is, and passes messages between the flight controller and Wi-Fi. Its software is the stack a bought drone would ship with, and the team sets it up. Hive installs nothing on it. The Pi 5 is on hand; the Wi-Fi adapter is still to buy.

**Where it runs:** Raspberry Pi 5 on the top deck, not over the flight controller. CPU only, four cores at 2.4 GHz.

**How it works**

1. Install Ubuntu 24.04 for arm64 and the ROS 2 Jazzy packages. Raspberry Pi OS has no Jazzy packages.
2. Build OpenVINS, the Micro XRCE-DDS Agent, px4_msgs and mavlink-router from source.
3. Set the ROS 2 network number to 13 (ROS_DOMAIN_ID), the name space to /drone_01 and the frame prefix to drone_01/, all as launch settings.
4. Turn the built-in Wi-Fi off (dtoverlay=disable-wifi). Use one USB Wi-Fi adapter with its antenna outside the propeller circles, power save off, access point fixed, region US.
5. Connect TELEM1 of the flight controller (pads T1, R1) to header pins 8 and 10 of the Pi 5 (overlay uart0-pi5, /dev/ttyAMA0). Turn off the login console on that port. mavlink-router uses it and serves UDP port 14550.
6. Connect UART4 of the flight controller (pads T4, R4) to header pins 7 and 29 (overlay uart2-pi5; check the device name, expected /dev/ttyAMA2). The Micro XRCE-DDS Agent uses it. Keep that link on the Pi only (UXRCE_DDS_PTCFG 1).
7. Keep the clock in step with the desktop through chrony. Drivers stamp each picture when it is taken.
8. Publish the drone's fixed frames with robot_state_publisher.
9. Start everything at boot, then run the bench test before the first flight.

**Rules**

- Nothing from Hive runs on this computer.
- One radio only.
- All USB devices together stay under 1.6 A.
- Settings are part of the drone's own stack. A change after approval means the robot is checked again.
- Picked to fill a gap: no packet size limit for ROS 2 at the start. The limit of 1400 bytes (FASTDDS_BUILTIN_TRANSPORTS) is set only if the network test shows lost big packets.
- The one Raspberry Pi 5 goes to the drone. If the Jetson on hand is not an Orin or a Thor, the rover gets this Pi 5 and a second one is bought for the drone.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Address | 10.42.0.13, drone-01 |  |
| ROS 2 network number | 13 |  |
| Power under full load | 8 to 10 W | guess |
| USB limit | 1.6 A in total | checked |
| Depth camera draw | at most 0.69 A | checked |
| Wi-Fi adapter size and draw | 87 x 29 x 12 mm without antennas; at most 2.7 W (0.54 A at 5 V) | checked |
| Adapter driver in the Raspberry Pi kernel | mt7921u is in the Ubuntu 24.04 kernel 6.8 for the Pi 4 and Pi 5 | checked |
| Serial pins of the Pi 5 | uart0-pi5: GPIO 14 and 15, header pins 8 and 10. uart2-pi5: GPIO 4 and 5, header pins 7 and 29 | checked |

**When something fails**

| If | Then |
| --- | --- |
| The Pi 5 crashes or loses power | PX4 loses its position, then descends. The pilot takes over. |
| Wi-Fi drops | The drone still knows its place, because tracking runs on board. PX4 lands by itself. |
| The Jetson on hand is not an Orin or a Thor, so the rover cannot use it | The rover takes this Pi 5, and the team buys a second Pi 5 for the drone. |
| OpenVINS does not build on Ubuntu 24.04 with Jazzy | Its makers test only up to Ubuntu 22.04, and two changes for Jazzy wait unmerged (pull requests 500 and 556). Build it first; if it fails, take over the changes from one of them. |

**It is done when:** All programs start at boot, the desktop sees the drone's topics and telemetry, and the bench test passes.

**Still open**

- Memory size of the Pi 5.
- Weight of the Wi-Fi adapter: the maker does not state it. Weigh it before the mount is drawn.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rmw_fastrtps_cpp](https://github.com/ros2/rmw_fastrtps) | Carries ROS 2 messages (Fast DDS) | 8.4.6 (Jazzy) | Apache-2.0 | ROS 2 Jazzy | Nothing. It is the Jazzy default. Discovery stays on. |
| [mavlink-router](https://github.com/mavlink-router/mavlink-router) | Passes MAVLink between the flight controller and Wi-Fi | v4 (2024-02-13), last commit 2026-10-23 | Apache-2.0 | Raspberry Pi 5, one serial port | Only its settings file: the serial port at 921600 baud, a UDP server on 0.0.0.0:14550, and TcpServerPort=0. |
| [Micro XRCE-DDS Agent](https://github.com/eProsima/Micro-XRCE-DDS-Agent) | Passes the position from ROS 2 to PX4 over the second serial link | v2.4.3, the version PX4 v1.18 names for Jazzy (3.x is for newer ROS 2) | Apache-2.0 | Raspberry Pi 5, one serial port | Nothing in its code. We write a start-up service with the serial port and speed. |
| [px4_msgs](https://github.com/PX4/px4_msgs) | Message types PX4 understands | v1.18.0, branch release/1.18 | BSD-3-Clause | ROS 2 Jazzy | Nothing. The branch must match the PX4 version. |
| [OpenVINS](https://github.com/rpng/open_vins) | Works out the drone's position on this computer | v2.7 (2023-06-20), last commit 2025-11-30 | GPL-3.0 (copyleft, flag). It runs as its own process, so it does not reach Hive code | Raspberry Pi 5 CPU, RealSense D455 with its motion sensor, Ubuntu 24.04, ROS 2 Jazzy | Start from config/rs_d455 (one camera, 848x480). Set try_zupt: true. Put in the measured camera calibration. |
| [realsense-ros (realsense2_camera)](https://github.com/realsenseai/realsense-ros) | Reads the depth camera | 4.59.2 (Jazzy) | Apache-2.0 | RealSense D455 on USB 3, ROS 2 Jazzy | Only settings: stream sizes, infrared off, motion sensor joined, exposure and white balance fixed, computer time on. |
| [camera_ros](https://github.com/christianrauch/camera_ros) | Reads the down camera | 0.8.1 (Jazzy) | MIT | Arducam B0445 on the Pi 5's camera port | Only settings: 5 Hz, fixed exposure and color, JPEG quality 80, use_node_time false. |
| [image_transport_plugins](https://github.com/ros-perception/image_transport_plugins) | Makes JPEG and compressed depth | 4.0.7 (Jazzy) | BSD-3-Clause | Pi 5 CPU; the Pi 5 has no hardware video encoder | Only settings: jpeg_quality 80 (the Jazzy default is 95). realsense-ros does not install it, so the drone's own stack must list it. |
| [robot_state_publisher](https://github.com/ros/robot_state_publisher) | Publishes where each camera sits on the body | 3.3.4 (Jazzy) | BSD-3-Clause | ROS 2 Jazzy | We write the drone's frame description. The camera poses in it come from calibration, not from the CAD. |
| [chrony](https://github.com/mlichvar/chrony) | Keeps the Pi 5's clock in step with the Hive desktop | Ubuntu 24.04's own package | GPL-2.0 (a separate program, not linked) | Ubuntu 24.04 | Only its settings: the desktop is the time server. |

### Does the Pi 5 keep up?

Nobody has published how fast the chosen position tracking runs on a Pi 5 with one camera. So the team tests it before flying, with all drivers and image compression running at once. The propellers are off. If the test fails, the project lead picks the next step; there is no ready backup.

**Where it runs:** On a bench, propellers off, on the drone's own Pi 5. Load is read over SSH with the tools already there.

**How it works**

1. Run the D455, the down camera (left out of the first run, because it takes about three weeks to arrive; the test is repeated with it), OpenVINS, the bridge, both links and JPEG at 5 to 10 Hz together for 20 minutes.
2. Check that OpenVINS updates at 20 Hz or more and drops no frames.
3. Check that the position reaches PX4 at 30 to 50 Hz.
4. Check that total processor load stays under 80 % and the Pi does not slow down from heat.
5. Check that the camera's back stays under 50 °C and that no projector dots show in the color picture.
6. With a USB power meter, check that all USB devices together stay under 1.6 A at flight load.
7. Carry the drone by hand around a loop. It must end within 1 % of the path length from where it started.
8. Pass: hover on a tether, then hover free with the pilot.

**Rules**

- No flight before this test passes.
- A failed test goes to the project lead. No backup is prepared.
- Picked to fill a gap: any USB-C meter that shows volts and amps up to 5 A will do.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Tracking rate | 20 Hz or more | worked out |
| Position rate into PX4 | 30 to 50 Hz | checked |
| Processor load | under 80 % | worked out |
| Run time | 20 min | worked out |
| Loop error | within 1 % of the path | guess |
| Two-camera tracking on a Pi 5 | 50.2 ms per frame |  |
| USB draw at flight load | under 1.6 A | checked |

**When something fails**

| If | Then |
| --- | --- |
| The Pi 5 is too slow or too hot | The project lead decides: for example a lighter tracker or another computer. |

**It is done when:** All limits hold for 20 minutes and the hand-carried loop closes.

**Still open**

- One-camera timing of OpenVINS on a Pi 5 is not published.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [OpenVINS](https://github.com/rpng/open_vins) | The tracking under test: its rate and its drift | v2.7 (2023-06-20), last commit 2025-11-30 | GPL-3.0 (copyleft, flag). It runs as its own process, so it does not reach Hive code | Raspberry Pi 5 CPU, RealSense D455 with its motion sensor, Ubuntu 24.04, ROS 2 Jazzy | Start from config/rs_d455 (one camera, 848x480). Set try_zupt: true. Put in the measured camera calibration. |
| [realsense-ros (realsense2_camera)](https://github.com/realsenseai/realsense-ros) | Feeds the front camera during the test | 4.59.2 (Jazzy) | Apache-2.0 | RealSense D455 on USB 3, ROS 2 Jazzy | Only settings: stream sizes, infrared off, motion sensor joined, exposure and white balance fixed, computer time on. |
| [camera_ros](https://github.com/christianrauch/camera_ros) | Feeds the down camera during the test | 0.8.1 (Jazzy) | MIT | Arducam B0445 on the Pi 5's camera port | Only settings: 5 Hz, fixed exposure and color, JPEG quality 80, use_node_time false. |
| [image_transport_plugins](https://github.com/ros-perception/image_transport_plugins) | Adds the JPEG load | 4.0.7 (Jazzy) | BSD-3-Clause | Pi 5 CPU; the Pi 5 has no hardware video encoder | Only settings: jpeg_quality 80 (the Jazzy default is 95). realsense-ros does not install it, so the drone's own stack must list it. |
| [Micro XRCE-DDS Agent](https://github.com/eProsima/Micro-XRCE-DDS-Agent) | Carries the position to PX4, where its rate is checked | v2.4.3, the version PX4 v1.18 names for Jazzy (3.x is for newer ROS 2) | Apache-2.0 | Raspberry Pi 5, one serial port | Nothing in its code. We write a start-up service with the serial port and speed. |
| [mavlink-router](https://github.com/mavlink-router/mavlink-router) | Runs the second link during the test | v4 (2024-02-13), last commit 2026-10-23 | Apache-2.0 | Raspberry Pi 5, one serial port | Only its settings file: the serial port at 921600 baud, a UDP server on 0.0.0.0:14550, and TcpServerPort=0. |

### Knows where it is, on board

There is no GPS indoors, and steel and motor current upset a compass. So the drone works out its place from its front camera and motion sensor. This is called visual-inertial odometry: it follows points in the picture and joins them with the measured motion. Everything runs on the drone, so it can hold its place and land when Wi-Fi is down. The result drifts slowly; Hive corrects that on the desktop.

**Where it runs:** Raspberry Pi 5 on the drone, CPU. OpenVINS and the bridge are two separate programs. EKF2 runs on the flight controller.

**How it works**

1. Place the drone on its taped start spot, facing the spot's heading mark, before tracking starts. Heading is measured from there.
2. OpenVINS starts at rest. This needs try_zupt: true; without it, OpenVINS waits for a jerk.
3. Find up to 200 corner points in each picture and follow them from picture to picture.
4. Join the points with the motion data in a sliding-window Kalman filter. Points that do not fit are refused.
5. Publish the result, odomimu, at the motion sensor's rate.
6. Our bridge node turns it into PX4's axes (north-east-down, front-right-down), keeps its error estimate (covariance) and thins it to 30 to 50 Hz.
7. It goes out as VehicleOdometry on /fmu/in/vehicle_visual_odometry, through the Micro XRCE-DDS Agent and UART4.
8. PX4's EKF2 joins it with its own motion sensor and holds position, height and heading.
9. PX4 sends its position, the error and a reset counter to the desktop in the MAVLink message ODOMETRY, 30 times a second.

**Rules**

- No GPS, no compass, no flow sensor.
- Do not give PX4 a global origin. Hold, Return and the geofence then never run.
- The camera must not move against the body.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Rate into PX4 | 30 to 50 Hz | checked |
| Camera input | 848x480 at 30 Hz, one camera | checked |
| Motion data | 200 Hz or more | worked out |
| PX4 gives up the position after | 5 s without vision (EKF2_NOAID_TOUT) | checked |
| Camera poses kept | 11 | checked |
| Two-camera error on a test set | 0.144 m |  |

**When something fails**

| If | Then |
| --- | --- |
| Tracking stops in flight | PX4 can hold for up to 5 s, then descends and drifts. The pilot takes over in Altitude mode. |
| The floor is plain | Tracking has too few points. The arena may need textured mats or tape. |
| The drone hovers very still | Distance from one camera gets less sure. The camera's tilt and the zero-velocity step help. Check a hover log. |
| Propeller shake reaches the camera | Balance the propellers, keep the mount short and stiff, and check the noise in a hover log. |

**It is done when:** The position reaches PX4 at 30 to 50 Hz, and a tethered hover stays in place with Wi-Fi off.

**Still open**

- If the arena floor has enough texture.
- Speed of one-camera OpenVINS on a Pi 5. It is the drone's only position source and has never been timed. The review asks for this bench test before any other drone work.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [OpenVINS](https://github.com/rpng/open_vins) | Works out position and heading from one camera and the motion sensor | v2.7 (2023-06-20), last commit 2025-11-30 | GPL-3.0 (copyleft, flag). It runs as its own process, so it does not reach Hive code | Raspberry Pi 5 CPU, RealSense D455 with its motion sensor, Ubuntu 24.04, ROS 2 Jazzy | Start from config/rs_d455 (one camera, 848x480). Set try_zupt: true. Put in the measured camera calibration. |
| [MSCKF (sliding-window Kalman filter)](https://github.com/rpng/open_vins) | Joins point tracks with motion data. Keeps the last 11 camera poses | Inside OpenVINS v2.7 | GPL-3.0 (copyleft, flag) | Raspberry Pi 5 CPU | Nothing at first. The ready D455 settings are the start. |
| [Chi-squared gate](https://github.com/rpng/open_vins) | Refuses point tracks that do not fit the estimate | Inside OpenVINS v2.7 | GPL-3.0 (copyleft, flag) | Raspberry Pi 5 CPU | Nothing at first (up_msckf_chi2_multipler 1, up_slam_chi2_multipler 1). |
| [Zero-velocity update](https://github.com/rpng/open_vins) | Notices that the drone stands still and stops drift. Also lets tracking start at rest | Inside OpenVINS v2.7 | GPL-3.0 (copyleft, flag) | Raspberry Pi 5 CPU | Set try_zupt: true. The ready settings have it off. |
| [FAST corners with KLT tracking](https://github.com/rpng/open_vins) | Finds up to 200 corners per picture and follows them | Inside OpenVINS v2.7 | GPL-3.0 (copyleft, flag) | Raspberry Pi 5 CPU | Nothing at first (num_pts 200, fast_threshold 30, 4 threads). |
| [px4_msgs](https://github.com/PX4/px4_msgs) | The VehicleOdometry message | v1.18.0, branch release/1.18 | BSD-3-Clause | ROS 2 Jazzy | Nothing. The branch must match the PX4 version. |
| [Micro XRCE-DDS Agent](https://github.com/eProsima/Micro-XRCE-DDS-Agent) | Carries the position to PX4 over UART4 | v2.4.3, the version PX4 v1.18 names for Jazzy (3.x is for newer ROS 2) | Apache-2.0 | Raspberry Pi 5, one serial port | Nothing in its code. We write a start-up service with the serial port and speed. |
| [EKF2 (extended Kalman filter)](https://github.com/PX4/PX4-Autopilot) | Last join of camera position and motion on the flight controller | Inside PX4 v1.18.0 | BSD-3-Clause | Runs on the flight controller | EKF2_EV_CTRL 11 and EKF2_HGT_REF 3. |

## Flying

### Flight controller running PX4

The flight controller is a small board that keeps the drone level hundreds of times a second. It runs PX4, an open autopilot. It joins its own motion sensor with the position from the onboard computer, and it lands by itself when a link is lost. A second board under it, the motor controller, drives the four motors. Both boards are on hand.

**Where it runs:** Kakute H7 v1.5 on the drone's top deck, motor controller below it. Both use a 30.5 x 30.5 mm hole square on rubber grommets.

**How it works**

1. Read the motor controller's firmware. If it is not AM32, flash AM32 first, while Betaflight is still on the flight controller.
2. Flash the PX4 bootloader, then PX4 v1.18.0, build holybro_kakuteh7_default. Fit a 32 GB high-endurance microSD card for logs.
3. Wire the ports: TELEM1 to the Pi 5 for MAVLink at 921600 baud; UART4 (GPS1) to the Pi 5 for position; USART6 from the radio receiver; UART7 from the motor controller. Then set SER_TEL1_BAUD 921600, GPS_1_CONFIG 0, UXRCE_DDS_CFG 201 and SER_GPS1_BAUD 921600.
4. Clean the motion sensor data with PX4's gyro and accelerometer filters.
5. Join motion data and camera position in EKF2, PX4's Kalman filter (a method that weighs each source by how sure it is).
6. Compare the target with the estimate and work out the four motor speeds.
7. Send them to the motors with DShot600, or BDShot600 if motor speed should come back (DSHOT_MOT_POLn 14).
8. Start disarmed. The motors turn only after the desktop gateway (the one Hive program that commands the drone) has read every safety setting back and found it right.
9. Test in order: one motor on a thrust bench, the simulator (gz_x500_vision), a hover on a tether, then free flight with the pilot.

**Rules**

- PX4 starts disarmed.
- Never use PX4's Hold or Return mode. They need a global position, which this drone does not have.
- No PX4 geofence is loaded.
- Change parameters only on the bench, then have the robot checked again.
- SYS_VEHICLE_RESP and MPC_XY_VEL_ALL stay negative. At 0 or above, PX4 silently rewrites the speed caps.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Serial link to the Pi 5 | 921600 baud |  |
| Height and position source | EKF2_EV_CTRL 11, EKF2_HGT_REF 3 | checked |
| Speed cap across, in PX4 | 1.0 m/s (MPC_XY_VEL_MAX) | guess |
| Speed cap up and down, in PX4 | 0.5 m/s | guess |
| Largest tilt | 20 degrees (MPC_TILTMAX_AIR) | guess |
| Landing speed | 0.6 m/s (MPC_LAND_SPEED) | guess |
| Gyro low-pass | 40 Hz, PX4 default | checked |
| Accelerometer low-pass | 30 Hz, PX4 default | checked |
| Pilot and cruise speed, in PX4 | 1.0 m/s (MPC_VEL_MANUAL, MPC_XY_CRUISE) | guess |
| Largest acceleration across | 2 m/s² (MPC_ACC_HOR) | guess |
| PX4 defaults that must change | TELEM1 runs at 57600 baud, and the GPS driver takes UART4 | checked |

**When something fails**

| If | Then |
| --- | --- |
| The camera position stops | After 5 s PX4 can no longer hold place. It descends and drifts. The pilot takes over in Altitude mode. |
| A setting differs from the agreed list | The gateway refuses to arm and names the setting. |
| The flight controller itself freezes | No software stop works. With AM32, the motor controller switches the motors off after 0.5 s without a signal, and the drone falls. |

**It is done when:** PX4 reports armed only after the settings check, and a tethered hover holds place with the pilot ready.

**Still open**

- Which firmware the motor controller on hand runs.
- If vibration needs the notch filters. A hover log decides.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [PX4 Autopilot](https://github.com/PX4/PX4-Autopilot) | Flies the drone and holds the failsafes | v1.18.0 (2026-11-24) | BSD-3-Clause | Holybro Kakute H7 v1.5 and a microSD card | A parameter file: camera position on, GPS and compass off (SYS_HAS_GPS 0, SYS_HAS_MAG 0), no home point (COM_HOME_EN 0), speed caps and loss actions. No code changes. |
| [AM32](https://github.com/am32-firmware/AM32) | Runs on the motor controller | v2.22 (2026-11-07), target AM32_TEKKO32_4IN1_F421 | GPL-3.0 (copyleft, flag). It stays on the motor controller | Tekko32; an Artery AT-LINK programmer if the board has BLHeli_32 | Nothing in its code. Set the motor poles to 14. |
| [EKF2 (extended Kalman filter)](https://github.com/PX4/PX4-Autopilot) | Joins the motion sensor with the camera position into one estimate | Inside PX4 v1.18.0 | BSD-3-Clause | Runs on the flight controller | EKF2_EV_CTRL 11 (use vision for position, height and heading), EKF2_HGT_REF 3 (height from vision), EKF2_OF_CTRL 0, EKF2_GPS_CTRL 0. |
| [EKF2 vision gate](https://github.com/PX4/PX4-Autopilot) | Refuses a camera position that is too far from what the filter expects | Inside PX4 v1.18.0 | BSD-3-Clause | Runs on the flight controller | The design does not change it. PX4's default, EKF2_EVP_GATE, is 5 standard deviations. |
| [Gyro low-pass filter](https://github.com/PX4/PX4-Autopilot) | Removes fast shaking from the turn-rate data | Inside PX4 v1.18.0 | BSD-3-Clause | Runs on the flight controller | The design does not change it. PX4's default, IMU_GYRO_CUTOFF, is 40 Hz. |
| [Turn-rate change low-pass filter](https://github.com/PX4/PX4-Autopilot) | Smooths the fast correction term of the controller | Inside PX4 v1.18.0 | BSD-3-Clause | Runs on the flight controller | The design does not change it. PX4's default, IMU_DGYRO_CUTOFF, is 20 Hz. |
| [Accelerometer low-pass filter](https://github.com/PX4/PX4-Autopilot) | Removes shaking from the acceleration data | Inside PX4 v1.18.0 | BSD-3-Clause | Runs on the flight controller | The design does not change it. PX4's default, IMU_ACCEL_CUTOFF, is 30 Hz. |
| [Gyro notch filters](https://github.com/PX4/PX4-Autopilot) | Can cut out one narrow frequency, such as motor hum | Inside PX4 v1.18.0 | BSD-3-Clause | Runs on the flight controller | Off by default in PX4 (IMU_GYRO_DNF_EN 0). The design does not say if we need them; a flight log shows it. |
| [Betaflight](https://github.com/betaflight/betaflight) | The firmware the flight controller ships with. Used once, to pass the AM32 files through to the motor controller | The one already on the board | GPL-3.0 (copyleft, flag). PX4 replaces it before the first flight | Kakute H7 on USB | Nothing |
| [PX4 Flight Review](https://github.com/PX4/flight_review) | Opens a flight log and plots vibration, tracking, position estimate and power | no releases; pin a commit | BSD-3-Clause | Hive desktop, CPU only, Python 3. Not on the drone. | Nothing in its code. We run it on our own desktop, so the flight logs stay in the lab, and read the vibration plots before we decide on the notch filters. |

### Its own failsafes and kill switch

The drone protects itself without help from Hive. PX4 watches its links and lands when one goes quiet. The pilot can cut all motors, and then the drone falls; that is the last resort. In flight no stop works without software, because the kill switch runs in firmware. On the ground, pulling the battery plug is the stop that needs no software. The app says this openly.

**Where it runs:** PX4 on the flight controller. The kill switch is on the pilot's transmitter.

**How it works**

1. No targets for 1.0 s: land (COM_OF_LOSS_T 1.0, COM_OBL_RC_ACT 4).
2. No heartbeat from the desktop: land, in every mode except Land (NAV_DLL_ACT 3, COM_DL_LOSS_T 5). PX4 v1.18.0 first waits 2.5 s and counts the 5 s from there, so it lands at most about 7.5 s after the last heartbeat. Four simulated flights: 6.4 to 6.8 s.
3. No pilot radio for 0.5 s: land (NAV_RCL_ACT 3, COM_RC_LOSS_T 0.5).
4. Battery critical: land (COM_LOW_BAT_ACT 2).
5. Position lost: after 5 s descend with drift. The pilot takes over in Altitude mode.
6. Kill switch: all motors off at once and the drone falls. Flip it back within 5 s to undo; after that PX4 disarms.
7. On the ground: pull the XT90 battery plug.
8. Report: HEARTBEAT shows MAV_STATE_FLIGHT_TERMINATION. The app shows "physical stop pressed" and blocks re-arming.
9. Also set and checked: COM_HOME_EN 0, COM_RC_IN_MODE 0, COM_RCL_EXCEPT 0, COM_DLL_EXCEPT 0, COM_FAIL_ACT_T 5, GF_ACTION 5 with no geofence loaded, CBRK_FLIGHTTERM 121212, CP_DIST -1, MAN_OVERRIDE_SPD above 0.

**Rules**

- Every lost link means land.
- The kill switch is only for when a fall is safer than flight.
- Hive never uses PX4's Hold mode as a stop.
- After an unplanned landing, no ground robot moves until the drone is landed and disarmed, or the pilot has it, and the project lead resumes.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Targets lost | 1.0 s, then land | checked |
| Desktop heartbeat lost | 5 s, then land. PX4 v1.18.0 first waits 2.5 s, so it lands at most about 7.5 s after the last heartbeat | checked, 6.4 to 6.8 s in four simulated flights |
| Pilot radio lost | 0.5 s, then land. While nobody moves the sticks, PX4 v1.18.0 passes the radio on only every 0.3 s and counts from there. So it lands 0.15 to 0.7 s after the last message, and a short gap in the radio can be enough | read in PX4's source, 0.45 to 0.70 s seen in five simulated flights |
| Undo time of the kill switch | 5 s | checked |
| Wait before a loss action | COM_FAIL_ACT_T 5 s, no delay in this setup | checked |
| Energy of a fall from 2.5 m | about 61 J at 2.5 kg; about 66 J at the planned 2.68 kg | worked out |
| Motors off after the motor signal is lost | 0.5 s, with AM32 on the motor controller | checked |

**When something fails**

| If | Then |
| --- | --- |
| The flight controller freezes | The kill switch may not work. The motor signal stops, and AM32 switches the motors off after 0.5 s, so the drone falls. Check it once on the bench with the propellers off. |
| The battery plug is pulled | The drone goes silent, and the app shows "unknown". |
| The drone descends without a position | It drifts out of its clear circle. The pilot steers it. |

**It is done when:** In the simulator and then on the bench, each lost link starts a landing in its time, and the kill switch shows in the app.

**Still open**

- The safety values are start values. No test has confirmed them yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [PX4 Autopilot](https://github.com/PX4/PX4-Autopilot) | Runs every loss rule and the kill switch | v1.18.0 (2026-11-24) | BSD-3-Clause | Holybro Kakute H7 v1.5 and a microSD card | One parameter file with the values in the steps. The gateway reads it back before every arming. |
| [ExpressLRS](https://github.com/ExpressLRS/ExpressLRS) | Runs the radio link in the transmitter module and in the receiver | 4.1.0 (2026-07-17). Do not use 4.2.0-RC1, a test release | GPL-3.0 (copyleft, flag). It runs only on the radio parts | RadioMaster XR1 Nano and Bandit Micro 915 MHz | Only build options: the region FCC_915 and our own binding phrase. |
| [PX4 simulator with gz_x500_vision](https://github.com/PX4/PX4-Autopilot) | Tests every loss rule before a real flight | v1.18.0 | BSD-3-Clause | Linux desktop CPU, Gazebo | Load our parameter file after start. The simulator's own defaults differ from ours. |

### PX4 settings of our drone

PX4 is ready-made, but its factory settings do not fit indoors: no GPS, a low ceiling and a drone that must land and never fly home. The file says what each setting is and why, and a test flight in the simulation proves each failsafe.

**Where it runs:** In the repository under robots/drone/px4. Loaded into the flight controller once, then compared before every flight.

**It is done when:** In the simulation the drone lands by itself when the link or the position is lost, or when PX4 calls the battery critical, once for each case.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [PX4 Autopilot](https://github.com/PX4/PX4-Autopilot) | Flies the drone and holds the failsafes | v1.18.0 (2026-11-24) | BSD-3-Clause | Holybro Kakute H7 v1.5 and a microSD card | A parameter file: camera position on, GPS and compass off (SYS_HAS_GPS 0, SYS_HAS_MAG 0), no home point (COM_HOME_EN 0), speed caps and loss actions. No code changes. |

## In and out

### What commands the drone accepts

The drone flies in PX4's Offboard mode, in which it follows targets from outside. Hive sends small position targets, never motor speeds. A position target is safe when it gets old: the drone stays there. An old speed target would keep it moving. Every command comes from one program, the drone's gateway on the desktop.

**Where it runs:** Arrives by Wi-Fi at UDP port 14550 on the Pi 5, goes through mavlink-router and TELEM1, and is obeyed by PX4.

**How it works**

1. Before arming, the gateway reads the safety settings back. It refuses to arm if one differs, a geofence is loaded, the radio is unhealthy or the kill switch is on.
2. Arm, then take off in Offboard mode with rising position targets. PX4's own Takeoff is not used, because it ends in Hold.
3. Follow position targets at 20 Hz: a place and a heading in the drone's own frame.
4. The gateway caps speed at 0.8 m/s across and 0.4 m/s up or down. PX4 has its own, slightly higher caps.
5. The gateway refuses a target that is too near a wall, the ceiling or a thing that the robots have seen, or that lies where nobody has looked yet. Nobody types a flight area.
6. Land: PX4 comes straight down where it is, then disarms.
7. Holding still means sending the present place as the target, for at most 120 s.
8. STOP ALL in the air: hold the present place, and Land after 120 s. Below 0.5 m: Land at once. On the ground and armed: disarm. If the pilot is flying, nothing changes.

**Rules**

- Only the gateway commands the drone.
- Hold with position targets, never with speed targets.
- The drone takes off, lands and waits only over clear floor. A short look may pass over boxes, never over a robot or a person.
- Below 0.5 m only while taking off or landing.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Target rate | 20 Hz |  |
| Speed across | 0.8 m/s | guess |
| Speed up or down | 0.4 m/s | guess |
| Distance to seen walls and ceiling | 0.5 m from a wall, 0.75 m under the ceiling, at least 0.5 m up | guess |
| Longest hover on hold | 120 s |  |
| Clear circle under the drone | 1.0 m radius | guess |
| Speed when driven by hand in the app | 0.25 m/s across, 0.2 m/s up or down | guess |
| Speed steps, across / up or down | 0.25 / 0.2, then 0.5 / 0.3, then 0.8 / 0.4 m/s | guess |
| Gateway stops sending targets after | 0.7 s without a reply from the drone | worked out |
| Overshoot when stopped at 0.8 m/s | about 0.3 m (0.24 to 0.40) | guess |

**When something fails**

| If | Then |
| --- | --- |
| The drone does not answer the gateway for 0.7 s | The gateway stops sending targets. After 1.0 s more without targets, PX4 lands. |
| Targets stop for 1.0 s | PX4 lands by itself. |
| A target is too near a wall, or lies where nobody has looked | The gateway refuses it and says why. |
| The pilot has taken over | The gateway stops sending targets. Nothing Hive sends moves the drone. |

**It is done when:** In the simulator, a request for 3 m/s flies at 0.8 m/s or less, and a target too near a wall is refused.

**Still open**

- How the gateway gets the walls and the ceiling. The front camera sees the walls ahead, and the rover's LiDAR maps the room. Which of them the gateway asks before the first flight is not decided.
- How far the drone overshoots when stopped at 0.8 m/s. Worked out as 0.24 to 0.40 m. The simulator has to confirm it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [mavlink-router](https://github.com/mavlink-router/mavlink-router) | Brings commands from Wi-Fi to the flight controller | v4 (2024-02-13), last commit 2026-10-23 | Apache-2.0 | Raspberry Pi 5, one serial port | Only its settings file: the serial port at 921600 baud, a UDP server on 0.0.0.0:14550, and TcpServerPort=0. |
| [PX4 Autopilot](https://github.com/PX4/PX4-Autopilot) | Follows the targets in Offboard mode | v1.18.0 (2026-11-24) | BSD-3-Clause | Holybro Kakute H7 v1.5 and a microSD card | Speed, tilt and landing caps in the parameter file. No code changes. |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Sends the targets; it runs on the desktop, not on the drone | 4.7.0 | BSD-3-Clause | Ubuntu 24.04 desktop | We write the gateway program around it. |
| [Setpoint clamp and wall check](https://github.com/mavlink/MAVSDK) | Shrinks or refuses a target before it is sent | Our own code in the gateway, on MAVSDK 4.7.0 | BSD-3-Clause (MAVSDK) | Desktop CPU | All of it is ours: speed caps, distance to walls and the 120 s limit. |

### What the drone publishes

Hive only reads what the drone's own software sends. Pictures go out as ROS 2 topics, already compressed, because raw pictures do not fit on Wi-Fi. Flight state goes out as MAVLink, a small message format for drones. A topic that nobody reads uses no Wi-Fi.

**Where it runs:** Made on the Pi 5 and the flight controller. Leaves over the drone's USB Wi-Fi adapter.

**How it works**

1. Front color: 848x480, JPEG quality 80, 5 Hz.
2. Down color: 728x544, JPEG quality 80, 5 Hz. This is half the sensor size.
3. Depth: 424x240 as compressedDepth (lossless, 16-bit, millimeters), at most 1 Hz. The driver sets the depth and color sizes separately (depth_module.depth_profile, rgb_camera.color_profile).
4. Frames of the body and cameras on /tf_static, and /robot_description, with the prefix drone_01/.
5. MAVLink HEARTBEAT: flight mode, armed or not, and "flight termination" when the kill switch is on.
6. MAVLink RC_CHANNELS (20 Hz) for the switches, SYS_STATUS for radio health, plus position.
7. Each picture carries the time it was taken. MAVLink messages get the desktop's time on arrival.

**Rules**

- Raw pictures and raw depth never cross Wi-Fi.
- JPEG quality stays at 80.
- PX4's own ROS 2 topics (/fmu/...) stay on the Pi.
- Topic names are a plan, such as /drone_01/front/color/image_raw/compressed. The Composer reads the real ones when the drone joins.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Front color | 1.4 Mbit/s normal, 8.7 worst | guess |
| Down color | 1.4 Mbit/s normal, 8.5 worst | guess |
| Depth | 0.7 Mbit/s normal, 1.9 worst | guess |
| JPEG quality | 80 |  |
| Telemetry rate | 20 to 50 Hz | worked out |
| Telemetry late | amber after 0.3 s, lost after 1.0 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| The content filter, which lets at most one depth picture a second cross Wi-Fi, does not work | Depth crosses at the camera's lowest rate, several a second, and uses more Wi-Fi. |
| No telemetry for 1.0 s | The desktop shows amber after 0.3 s and marks the drone lost at 1.0 s. PX4 lands it by itself. |

**It is done when:** The desktop receives all three picture streams at their set rate and fresh telemetry.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [image_transport_plugins](https://github.com/ros-perception/image_transport_plugins) | JPEG for both color streams, compressedDepth for depth | 4.0.7 (Jazzy) | BSD-3-Clause | Pi 5 CPU; the Pi 5 has no hardware video encoder | Only settings: jpeg_quality 80 (the Jazzy default is 95). realsense-ros does not install it, so the drone's own stack must list it. |
| [realsense-ros (realsense2_camera)](https://github.com/realsenseai/realsense-ros) | Source of the front color and depth topics | 4.59.2 (Jazzy) | Apache-2.0 | RealSense D455 on USB 3, ROS 2 Jazzy | Only settings: stream sizes, infrared off, motion sensor joined, exposure and white balance fixed, computer time on. |
| [camera_ros](https://github.com/christianrauch/camera_ros) | Source of the down color topic | 0.8.1 (Jazzy) | MIT | Arducam B0445 on the Pi 5's camera port | Only settings: 5 Hz, fixed exposure and color, JPEG quality 80, use_node_time false. |
| [mavlink-router](https://github.com/mavlink-router/mavlink-router) | Sends telemetry on UDP port 14550 | v4 (2024-02-13), last commit 2026-10-23 | Apache-2.0 | Raspberry Pi 5, one serial port | Only its settings file: the serial port at 921600 baud, a UDP server on 0.0.0.0:14550, and TcpServerPort=0. |
| [robot_state_publisher](https://github.com/ros/robot_state_publisher) | Publishes the body and camera frames | 3.3.4 (Jazzy) | BSD-3-Clause | ROS 2 Jazzy | We write the drone's frame description. The camera poses in it come from calibration, not from the CAD. |
| [DDS content filter on header.stamp](https://github.com/eProsima/Fast-DDS) | Lets only one depth picture a second leave the drone. The desktop asks for it | 2.14.8 (package fastrtps in Jazzy) | Apache-2.0 | ROS 2 Jazzy on both ends | Nothing on the drone. The desktop gateway sets the filter when it subscribes. Not tested yet. |

## Camera

### Gimbal control on the Pico 2

A motion sensor on the camera plate tells a Pico 2 how the camera is tilted. The Pico 2 turns two small servos against it and reports the measured angle to the Raspberry Pi 5, because a picture is only useful when Hive knows where the camera looked.

**Where it runs:** Pico 2 on the drone, connected to the Raspberry Pi 5 over USB.

**It is done when:** In the model of the gimbal the camera stays within 3 degrees of level while the drone tilts 15 degrees each way every two seconds.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [arduino-pico](https://github.com/earlephilhower/arduino-pico) | Arduino core for the Pico 2 | 6.5.0 is the newest release | LGPL-2.1 (flag: copyleft library in the firmware) | Pico 2 | Nothing. |
| [SparkFun BNO080 Arduino Library](https://github.com/sparkfun/SparkFun_BNO080_Arduino_Library) | Reads the BNO085 gyro | v1.1.12 is the newest release | MIT | I2C on the Pico 2 | Nothing. Update time 20 ms. |
| [pico-sdk](https://github.com/raspberrypi/pico-sdk) | Raspberry Pi's base library for the Pico 2, used under arduino-pico | the one inside arduino-pico | BSD-3-Clause | Pico 2 | Nothing. |
