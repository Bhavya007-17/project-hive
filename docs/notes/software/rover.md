# On the rover: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/rover. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Computer

### Jetson: the rover's computer

The rover has three computers. An NVIDIA Jetson runs the rover's own ROS 2 software. A Raspberry Pi Pico 2 controls the wheels in real time, so a hung Jetson still stops the rover within 0.2 seconds. A Teensy 4.1 steps the three large arm motors. Hive's own code, the AI models and shared perception do not run here.

**Where it runs:** On the rover. Jetson: ROS 2 programs. Pico 2: wheel firmware. Teensy 4.1: arm firmware.

**How it works**

1. Read the Jetson's model from its label. An Orin or a Thor is used; any older model is replaced by a Raspberry Pi 5.
2. Install JetPack 7.2.1 (Ubuntu 24.04) from a USB drive onto an NVMe disk, then ROS 2 Jazzy with Fast DDS.
3. Switch the onboard Wi-Fi off: blacklist rtl8822ce and rtl8852ce in /etc/modprobe.d. Fit one USB Wi-Fi adapter with its antenna outside the shell. Turn its power saving off, lock it to our access point, and set the region to US.
4. Give the Jetson's Ethernet port 192.168.1.2/24 with no gateway. Only the LiDAR sits on it.
5. Set the clock with chrony before any camera program starts.
6. Pico 2: one core runs the wheel loop 100 times a second; the other talks to the Jetson over USB.
7. Pico 2: count four encoders, drive two motor drivers, read the gyro, and watch the stop button and the battery.
8. Teensy 4.1: step the motors of J1 to J3 and read their output-shaft encoders.
9. Give each small controller a fixed USB name, and repeat the Pico 2's time sync while it runs, because it otherwise syncs only once per connection.
10. Build the adapter's driver (mt7921u, with its helpers mt76-usb and mt792x-usb) from NVIDIA's own kernel source for this JetPack, and install it. Build it again after each kernel update.
11. An Orin Nano kit has four USB-A ports, but the rover has five USB devices. Plug the servo adapter into the USB-C port, which can also act as host. The Wi-Fi adapter may draw 0.54 A, just over the 0.5 A listed per port: test it with all devices running.

**Rules**

- Nothing from Hive is installed here. This is the rover's own software, as a bought robot would ship it.
- Each motor speed pin has a 4.7 kΩ resistor to ground, so a dead or starting controller means brake.
- After any reset the wheel controller starts locked: the wheels stay braked until the operator re-arms.
- The Pico 2 and the Teensy get 5 V from both USB and the power rail. The two must be kept apart: a Schottky diode into VSYS on the Pico 2, and the cut link between VUSB and VIN on the Teensy.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Wheel loop | 100 Hz | checked |
| Motor signal | 20 kHz | worked out |
| Hardware watchdog on the Pico 2 | 0.25 s | worked out |
| Jetson power | about 25 W | guess |
| Rover address and ROS domain | 10.42.0.11, domain 11 |  |
| Adapter driver in the Jetson kernel | missing in JetPack 7.2.1: only the card version (mt7921e) is there | checked |
| Jetson's own Wi-Fi | a plug-in card in the M.2 Key-E slot (Orin Nano kit) | checked |
| Drivers of the Jetson Wi-Fi cards | rtl8822ce and rtl8852ce | checked |
| USB limit of an Orin Nano kit | 0.5 A for a USB-A port in the supply table; the switch of each pair cuts at 3 A | checked |
| Jetson supply | we give 12 V; an Orin Nano kit accepts 9 to 20 V | checked |

**When something fails**

| If | Then |
| --- | --- |
| The Jetson hangs or its USB cable comes out | The Pico 2 brakes within 0.2 s and stays locked. The Teensy stops the arm steps within 0.2 s. |
| The Jetson is older than Orin | The rover uses a Raspberry Pi 5. The one on hand is planned for the drone, so the project lead moves it to the rover or buys another. |
| The Pico 2 firmware hangs | Its watchdog restarts it in the locked state. |

**It is done when:** The Jetson boots, joins the network, its clock is in step, and both small controllers answer over USB.

**Still open**

- Which Jetson is it?
- The built Wi-Fi driver is not tried on the Jetson yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| NVIDIA JetPack | Operating system and drivers of the Jetson | 7.2.1 (L4T r39.2.1) | NVIDIA license, free to use (flag) | Jetson Orin or Thor | Settings only. |
| [micro-ROS Agent](https://github.com/micro-ROS/micro-ROS-Agent) | Links the Pico 2 to ROS 2 over USB serial | jazzy branch, 5.0.2 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Nothing in its code. A start file and a fixed USB device name. |
| [chrony](https://github.com/mlichvar/chrony) | Keeps the rover clock in step with the Hive desktop | Ubuntu 24.04 package | GPL-2.0 (flag: separate system service, not linked into our code) | Jetson, Ubuntu 24.04 | Settings: the desktop is the time source. |

### The rover's own software

This is the software a bought rover would ship with. The team writes and sets it up once, and Hive only talks to it. ros2_control is a ROS 2 framework that runs one controller for the wheels, one for the arm and one for the gripper. It keeps the limits and time limits inside the robot. The same settings run in the simulation twin; only the hardware driver is swapped.

**Where it runs:** Jetson, CPU, ROS 2 Jazzy, domain 11. Arm path planning (MoveIt) runs on the Hive desktop.

**How it works**

1. Start chrony and wait until the clock is in step.
2. Start the robot model publisher with one model for base, arm, gripper, LiDAR and camera.
3. Start the controller manager at 100 Hz with the wheel, arm and gripper controllers and the state publishers.
4. Start the link to the Pico 2, the arm driver, the servo driver, the LiDAR driver and the camera driver.
5. Wheels: limit the speed command, turn it into four wheel speeds and send them to the Pico 2.
6. Arm: follow a path of at most 0.5 s, then hold the last point. Cancel a goal if no new one arrives in 0.5 s.
7. Gripper: go to the asked gap and report a stall.
8. On a stop: cancel arm and gripper goals and hold. Never switch the arm drivers off. After old wheel data, reset first switches the wheel plug-in and its controllers on again; no restart.

**Rules**

- Nothing from Hive runs here.
- The base drives only with the arm folded; the arm moves only with the base stopped.
- A stop never switches off the arm's drivers or its torque.
- Each limit is kept in two places: the controller and the small controller's firmware.
- The 0.5 s rule is for the arm only. The gripper has no such timeout, so a held box is never dropped. Planned arm paths go out in pieces of 0.5 s.
- The rover's own software knows nothing of Hive's rights (who may move, who may use the mule's deck) and zones. The desktop checks the right to the deck and the keep-out zones before a command goes out.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Top speed | 0.3 m/s straight and 0.75 rad/s on the spot | guess |
| Speeding up and braking | 0.5 and 1.0 m/s² | guess |
| Wheel speed clamp in the Pico 2 | 1.2 x the cap | worked out |
| Arm speed | at most half of what each motor can do | guess |
| Arm path tolerance | 0.1 rad | guess |
| Arm path length and command timeout | 0.5 s | worked out |
| After a wheel error | the plug-in goes to "unconfigured" and can be switched on again without a restart | checked |

**When something fails**

| If | Then |
| --- | --- |
| The controller program dies | The Pico 2 brakes and the Teensy stops stepping, both within 0.2 s. |
| The arm hits something | The path tolerance is broken. The controller stops the path and holds. |
| The servo driver restarts | The stock driver would release the grip. Our patch keeps the torque on. |
| Wheel data is older than 0.2 s | The wheel plug-in reports an error and the wheel controllers switch off. Re-arm brings them back. If that fails, Re-arm is refused and the app shows "wheel data missing". |

**It is done when:** All controllers are active, all topics arrive at their rates, and every fault was tripped once on the bench.

**Still open**

- The rover's final joint limits, from the finished CAD model of the arm.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [controller_manager (ros2_control)](https://github.com/ros-controls/ros2_control) | Loads the controllers and runs them 100 times a second | 4.50.0 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings file only. |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Turns a speed command into four wheel speeds, limits it, stops on silence, and gives wheel odometry | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings file only: wheel names, wheel radius, spacing, limits, 0.5 s timeout. |
| [joint_trajectory_controller](https://github.com/ros-controls/ros2_controllers) | Moves the four arm joints along a short path and holds the last point | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings: joints, 0.1 rad path tolerance, 0.5 s goal time. We add a 0.5 s command timeout beside it. |
| [parallel_gripper_action_controller (package parallel_gripper_controller)](https://github.com/ros-controls/ros2_controllers) | Moves the jaws and reports a stall | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings: gripper joint, allow_stalling true. |
| [joint_state_broadcaster](https://github.com/ros-controls/ros2_controllers) | Publishes the position and speed of every wheel, arm and gripper joint | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only. |
| [imu_sensor_broadcaster](https://github.com/ros-controls/ros2_controllers) | Publishes the gyro data as a ROS topic | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only. |
| [rosbot_hardware_interfaces](https://github.com/husarion/rosbot_ros) | Carries wheel speeds and gyro data between ros2_control and the Pico 2 | 1.1.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Fork it for one patch: report an error when wheel feedback is older than 0.2 s, and forget the last wheel message on an error, so switching on again waits for fresh data. |
| [micro-ROS Agent](https://github.com/micro-ROS/micro-ROS-Agent) | Links the Pico 2 to ROS 2 over USB serial | jazzy branch, 5.0.2 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Nothing in its code. A start file and a fixed USB device name. |
| [ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver) | Teensy firmware and ros2_control driver for the three stepper joints | last commit 2026-06-09 | MIT | Teensy 4.1, Jetson, ROS 2 Jazzy | Fork it: three joints, encoders on the output shafts, no homing move, 0.2 s command timeout, stop latch and motor-power sensing. |
| [feetech_ros2_driver](https://github.com/ros-physical-ai/feetech_ros2_driver) | ros2_control driver for the wrist and gripper servos | 0.2.2 in apt; we need main | BSD-3-Clause | Rover Jetson, CPU, ROS 2 Jazzy | Fork main with two patches: add an effort reading, and keep torque on at start and at shutdown. |
| [robot_state_publisher](https://github.com/ros/robot_state_publisher) | Publishes the robot model and the position of every part | 3.3.4 | BSD-3-Clause | Rover Jetson, CPU, ROS 2 Jazzy | We write one URDF (robot model file) for base, arm, gripper, LiDAR and camera. |
| [xacro](https://github.com/ros/xacro) | Builds the robot model file from templates | 2.2.0 | BSD | CPU, ROS 2 Jazzy | We write the templates; one switch selects the simulation twin. |
| [gz_ros2_control](https://github.com/ros-controls/gz_ros2_control) | Runs the same controllers in the Gazebo simulation twin | 1.2.20 | Apache-2.0 | Desktop, Gazebo | One switch in the robot model replaces the hardware driver. |
| [rmw_fastrtps (Fast DDS)](https://github.com/ros2/rmw_fastrtps) | The ROS 2 messaging layer on the rover | 8.4.6 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only: ROS_DOMAIN_ID 11. |
| [chrony](https://github.com/mlichvar/chrony) | Keeps the rover clock in step before the stack starts | Ubuntu 24.04 package | GPL-2.0 (flag: separate system service, not linked into our code) | Jetson, Ubuntu 24.04 | Settings: the desktop is the time source. |

### Work out how far it moved

When the rover turns, its wheels slide sideways, so wheel counts alone give a wrong heading. A gyro measures turning without slip. An extended Kalman filter, which weighs each sensor by how much it can be trusted, joins the two. The result is smooth but drifts slowly. The shared map corrects it on the desktop.

**Where it runs:** Counting on the Pico 2. The filter runs on the Jetson CPU.

**How it works**

1. The Pico 2 counts the encoders and sends wheel angle and speed 100 times a second.
2. It reads the BNO085 gyro every 20 ms, so 50 times a second. The magnetic compass is not used indoors.
3. diff_drive_controller turns wheel speeds into wheel odometry.
4. The Kalman filter takes forward speed from the wheels and turn rate from the gyro.
5. At onboarding, drive a measured square and ten full spins. Set the wheel radius and the slip factor from them.

**Rules**

- Wheel radius and slip factor are measured, never typed in.
- No compass indoors.
- Picked to fill a gap: the wheels' own turn rate stays out of the filter, as on the mule. The gyro gives the turn rate, because the wheels slip sideways in every turn.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Gyro rate | 50 Hz | guess |
| Heading drift | about 0.5 degrees per minute | worked out |
| Slip factor on similar robots | 1.34 (ROSbot) and 1.5 (Panther) | checked |
| Time stamp error | under 10 ms | worked out |
| Error allowed after a 2 x 2 m square | 0.20 m and 5 degrees | guess |
| Error allowed after ten turns on the spot | 10 degrees | guess |

**When something fails**

| If | Then |
| --- | --- |
| The gyro stops | The heading is no longer known, because the wheels' own turn rate is not in the filter. The rover reports STALE_SENSOR, the running drive is stopped, and no new drive starts until the gyro is back. |
| Wheel feedback is older than 0.2 s | The hardware driver reports an error, so old numbers do not look healthy. |

**It is done when:** After the measured square, the estimate ends close to the real position and the ten spins match.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [robot_localization (EKF)](https://github.com/cra-ros-pkg/robot_localization) | Extended Kalman filter: fuses wheel speed and gyro into one smooth motion estimate | 3.8.4 | package.xml says Apache-2.0, the LICENSE file says BSD | Rover Jetson, CPU, ROS 2 Jazzy | Settings file only: start from the ROSbot one; use forward wheel speed and gyro turn rate. |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Turns a speed command into four wheel speeds, limits it, stops on silence, and gives wheel odometry | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings file only: wheel names, wheel radius, spacing, limits, 0.5 s timeout. |
| [imu_sensor_broadcaster](https://github.com/ros-controls/ros2_controllers) | Publishes the gyro data as a ROS topic | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only. |
| [rosbot_hardware_interfaces](https://github.com/husarion/rosbot_ros) | Carries wheel speeds and gyro data between ros2_control and the Pico 2 | 1.1.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Fork it for one patch: report an error when wheel feedback is older than 0.2 s, and forget the last wheel message on an error, so switching on again waits for fresh data. |
| [rp2040-encoder-library](https://github.com/gbr1/rp2040-encoder-library) | Counts the wheel encoders in the Pico hardware | 0.2.0 | LGPL-3.0 (flag: copyleft library in the firmware) | Pico 2 | Only our pin pairs. The quadrature_encoder.pio example in pico-examples (BSD-3-Clause) can do the same job. |
| [SparkFun BNO080 Arduino Library](https://github.com/sparkfun/SparkFun_BNO080_Arduino_Library) | Reads the BNO085 gyro | v1.1.12 is the newest release | MIT | I2C on the Pico 2 | Nothing. Update time 20 ms. |
| BNO085 game rotation vector | The gyro chip's own built-in fusion of gyro and accelerometer, without the compass | in the chip | Closed chip firmware (hardware part) | BNO085 | Nothing. We choose this output. |

## Motors

### Wheel firmware on the Pico 2

The same firmware as on the mule, with the rover's own numbers. The small controller counts the wheel turns, holds each wheel at its speed and measures the tilt of the robot. It brakes and locks by itself when no command comes, when a wheel is blocked or when the stop circuit opens.

**Where it runs:** Pico 2 on the rover, connected to the Jetson over USB.

**It is done when:** All rules pass their tests on a laptop, and the firmware builds for the Pico 2 with the settings of the rover.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [linorobot2_hardware](https://github.com/linorobot/linorobot2_hardware) | Base of the Pico 2 firmware: encoders, motor output, gyro | jazzy branch, commit 3d18632 | Apache-2.0 | Raspberry Pi Pico 2, PlatformIO | Fork it. Remove its wheel maths, serve three topics, use our pin map, add the safety rules. |
| [rosbot-firmware](https://github.com/husarion/rosbot-firmware) | Source of the safety logic: command watchdog and wheel monitor | v2.5.0 | Apache-2.0 | Written for an STM32F4, so it is ported, not flashed | Port its watchdog and wheel checks to the Pico 2 with our time limits. |
| [micro_ros_platformio (hippo5329 fork)](https://github.com/hippo5329/micro_ros_platformio) | micro-ROS inside the Pico 2 firmware | pin one commit | Apache-2.0 | PlatformIO | Pin the commit. |
| [arduino-pico](https://github.com/earlephilhower/arduino-pico) | Arduino core for the Pico 2 | 6.5.0 is the newest release | LGPL-2.1 (flag: copyleft library in the firmware) | Pico 2 | Nothing. |
| [rp2040-encoder-library](https://github.com/gbr1/rp2040-encoder-library) | Counts the wheel encoders in the Pico hardware | 0.2.0 | LGPL-3.0 (flag: copyleft library in the firmware) | Pico 2 | Only our pin pairs. The quadrature_encoder.pio example in pico-examples (BSD-3-Clause) can do the same job. |
| [SparkFun BNO080 Arduino Library](https://github.com/sparkfun/SparkFun_BNO080_Arduino_Library) | Reads the BNO085 gyro | v1.1.12 is the newest release | MIT | I2C on the Pico 2 | Nothing. Update time 20 ms. |
| [pico-sdk](https://github.com/raspberrypi/pico-sdk) | Raspberry Pi's base library for the Pico 2, used under arduino-pico | the one inside arduino-pico | BSD-3-Clause | Pico 2 | Nothing. |

### Arm firmware on the Teensy 4.1

The Jetson sends one target angle for each joint. The firmware ramps every motor up and down, compares the steps it made with the real angle, and stops a joint that did not move as far as it should. The wrist and the gripper are servos with their own controller.

**Where it runs:** Teensy 4.1 on the rover, connected to the Jetson over USB.

**It is done when:** A jammed joint stops within 3 degrees in the test, and after a stop nothing moves without a new start command.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver) | Teensy firmware and ros2_control driver for the three stepper joints | last commit 2026-06-09 | MIT | Teensy 4.1, Jetson, ROS 2 Jazzy | Fork it: three joints, encoders on the output shafts, no homing move, 0.2 s command timeout, stop latch and motor-power sensing. |

### Do the jaws hold the box?

Sending a close command does not prove that a box is held. The rover's own readings must show it. Three signs must agree, all from a fresh reading: the jaws stopped moving, the gap matches the box size, and the servo is pushing. This proves only that something of the box's size is in the jaws. Before the pick counts as proved, the agent also checks a wrist picture taken after the lift. That the box is red, or that it stands on the mule, is proved elsewhere.

**Where it runs:** The readings come from the Jetson. The comparison runs in the rover's agent on the Hive desktop.

**How it works**

1. Close the jaws with the gripper action. It is allowed to end in a stall.
2. Read the stall flag from the action's result.
3. Read the jaw gap and the effort from a new joint reading taken after the close.
4. Compare the gap with 127 mm: at most 3 mm less or 1 mm more.
5. Compare the effort with the threshold found on the bench.
6. All three pass: held. Any one fails: not held.

**Rules**

- All three signs must pass.
- An old reading never counts.
- Only one "held" proof is built: the one this gripper supports.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Gap window | 127 mm, minus 3 to plus 1 mm | worked out |
| Stall | slower than 0.001 for 1 s (default) | checked |
| Effort threshold | set on the bench | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The jaws close on nothing | The gap reads about 107 mm, so the answer is no. |
| Another object of the same size is held | This check cannot tell. The camera look and the world store (shared perception's record of objects and facts) must. |
| The driver gives no effort | The driver patch is missing. The check cannot pass. |

**It is done when:** With the real box the check says yes, and with empty jaws it says no, on every bench trial.

**Still open**

- The effort threshold with the real box.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [parallel_gripper_action_controller (package parallel_gripper_controller)](https://github.com/ros-controls/ros2_controllers) | Moves the jaws and reports a stall | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings: gripper joint, allow_stalling true. |
| [feetech_ros2_driver](https://github.com/ros-physical-ai/feetech_ros2_driver) | ros2_control driver for the wrist and gripper servos | 0.2.2 in apt; we need main | BSD-3-Clause | Rover Jetson, CPU, ROS 2 Jazzy | Fork main with two patches: add an effort reading, and keep torque on at start and at shutdown. |
| [joint_state_broadcaster](https://github.com/ros-controls/ros2_controllers) | Publishes the position and speed of every wheel, arm and gripper joint | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only. |

## In and out

### What commands the rover accepts

The rover has a small, fixed set of inputs. The gateway on the desktop is the only thing in Hive that may use them. Speed commands expire after 0.5 seconds, so the rover never keeps driving on an old one. There is no joystick input; manual driving comes from the app through the same input.

**Where it runs:** Jetson, ROS 2 topics, actions and services on domain 11.

**How it works**

1. Wheels: a speed with a time stamp (TwistStamped) on the rover's own autonomy input, planned as /rover_01/autonomous/cmd_vel. The real name is read at onboarding.
2. Only forward speed and turn rate are used. The other fields are ignored.
3. The command gate (twist_mux) drops the input when it is silent for 0.5 s.
4. Arm: a joint path (FollowJointTrajectory action) of at most 0.5 s.
5. Gripper: a gap to reach (ParallelGripperCommand action).
6. Stop: hardware/e_stop_trigger. It needs no answer from anyone else.
7. Reset: hardware/e_stop_reset. It is refused while the last speed command is not zero, so the gateway first sends zeros for 0.3 s.

**Rules**

- Hive adds no input of its own to the rover.
- A command without a fresh time stamp has no effect.
- Hive gives no motion while the rover's own timeout is off.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Speed command timeout | 0.5 s |  |
| Command rate | 20 Hz | worked out |
| Arm path length | at most 0.5 s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| Commands stop arriving | After 0.5 s the wheels brake to zero. The arm finishes its short path and holds. |
| The clocks differ | Fresh commands look old and the wheels stay still. Re-arm is refused at 20 ms or more. |

**It is done when:** Each input was tested: a command moves the rover, and silence stops it in 0.5 s.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Command gate: passes the newest command and drops an input that is silent for 0.5 s | 4.5.0 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only: one input, the autonomy input, with a 0.5 s timeout. |
| [joint_trajectory_controller](https://github.com/ros-controls/ros2_controllers) | Moves the four arm joints along a short path and holds the last point | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings: joints, 0.1 rad path tolerance, 0.5 s goal time. We add a 0.5 s command timeout beside it. |
| [parallel_gripper_action_controller (package parallel_gripper_controller)](https://github.com/ros-controls/ros2_controllers) | Moves the jaws and reports a stall | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings: gripper joint, allow_stalling true. |
| [control_msgs](https://github.com/ros-controls/control_msgs) | Message types of the arm and gripper goals | 5.11.0 | BSD-3-Clause | ROS 2 Jazzy | Nothing. |

### What the rover publishes

These are the streams that everything else in Hive reads. They are the rover's own ROS 2 topics, on its own network domain. The rover's gateway, the one desktop program that reads and commands the rover, subscribes once to each and passes it on under /rover_01/. Pictures leave the rover compressed. The full LiDAR cloud is the largest stream.

**Where it runs:** Jetson, ROS 2 topics on domain 11, best effort for sensor data.

**How it works**

1. LiDAR cloud on unilidar/cloud, about 12.3 per second.
2. LiDAR motion data on unilidar/imu, 500 per second (200 if the mapping accepts it).
3. Wrist pictures as JPEG, 640x400, 10 per second.
4. Wheel odometry from the wheel controller, 50 per second, and the filtered odometry.
5. Joint states for wheels, arm and gripper, with position, speed and effort.
6. The robot model on /robot_description, and part positions on /tf and /tf_static.
7. The stop state on hardware/e_stop (true or false), 50 per second. The cause goes out in the base state (a status message of the wheel base, planned as base/state), because this message has no room for it.
8. The battery state.

**Rules**

- Every message carries its capture time. The LiDAR cloud carries the computer's receive time.
- Pictures are never sent raw.
- The stop state reads "unknown" when the link is down, never "false".
- Topic names are a plan, such as diff_drive_controller/odom, wrist/image_raw/compressed and battery/battery_status. The Composer reads the real ones when the rover joins.
- Picked to fill a gap: the rover's LiDAR sends 500 motion readings a second. 200 would save about 6 points of the channel's time. It is taken only if the simulation check shows an equally good map.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| LiDAR cloud | 17.5 Mbit/s | guess |
| LiDAR motion data | 1.3 Mbit/s | guess |
| Wrist camera | 1.3 to 3.9 Mbit/s | guess |
| Odometry, positions and joints | about 150 messages per second, 0.5 Mbit/s | guess |
| Rover's Wi-Fi cap | 25 Mbit/s | guess |
| Clock error allowed for driving | under 20 ms |  |
| Stop state rate | 50 per second | guess |

**When something fails**

| If | Then |
| --- | --- |
| The state stream is older than 0.3 s | The gateway shows amber. After 1.0 s it marks the link lost, and motion stays locked. |
| A time stamp is wrong | Facts land in the wrong place on the map: 10 ms is about 8 cm at 5 m in a fast turn. |

**It is done when:** Every stream arrives on the desktop at its planned rate, each with a correct time stamp.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rmw_fastrtps (Fast DDS)](https://github.com/ros2/rmw_fastrtps) | The ROS 2 messaging layer on the rover | 8.4.6 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only: ROS_DOMAIN_ID 11. |
| [unilidar_sdk2 (unitree_lidar_ros2)](https://github.com/unitreerobotics/unilidar_sdk2) | Driver of the Unitree L2: publishes the point cloud and motion data | v2.0.10 (2025-03-10) | LICENSE file BSD-3-Clause, but package.xml says GPLv3, and the core is a closed prebuilt library, free to use (flag both) | Jetson (aarch64). Its README covers only Ubuntu 20.04 and Foxy; a Jazzy build is untested | Patch: remove the doubled motion-data read and the driver's own frame broadcast. Keep use_system_timestamp true. |
| [usb_cam](https://github.com/ros-drivers/usb_cam) | Reads the wrist camera over USB | 0.8.1 | BSD | Rover Jetson, CPU, ROS 2 Jazzy | Settings only: 1280x800, 10 pictures a second, pixel format yuyv2rgb, once the bought camera shows that it offers them. image_proc halves the picture to 640x400. |
| [image_transport_plugins](https://github.com/ros-perception/image_transport_plugins) | Packs each camera picture as JPEG | 4.0.7 | BSD-3-Clause | Rover Jetson, CPU, ROS 2 Jazzy | Setting: jpeg_quality 80 (the default is 95). |
| [joint_state_broadcaster](https://github.com/ros-controls/ros2_controllers) | Publishes the position and speed of every wheel, arm and gripper joint | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only. |
| [robot_state_publisher](https://github.com/ros/robot_state_publisher) | Publishes the robot model and the position of every part | 3.3.4 | BSD-3-Clause | Rover Jetson, CPU, ROS 2 Jazzy | We write one URDF (robot model file) for base, arm, gripper, LiDAR and camera. |
| [robot_localization (EKF)](https://github.com/cra-ros-pkg/robot_localization) | Extended Kalman filter: fuses wheel speed and gyro into one smooth motion estimate | 3.8.4 | package.xml says Apache-2.0, the LICENSE file says BSD | Rover Jetson, CPU, ROS 2 Jazzy | Settings file only: start from the ROSbot one; use forward wheel speed and gyro turn rate. |
| [chrony](https://github.com/mlichvar/chrony) | Keeps the rover clock in step with the Hive desktop | Ubuntu 24.04 package | GPL-2.0 (flag: separate system service, not linked into our code) | Jetson, Ubuntu 24.04 | Settings: the desktop is the time source. |

## Stopping

### Stop for obstacles

This is the last check before the wheels. It runs on the rover itself, so it works when Wi-Fi is slow. The program looks for LiDAR points inside a zone around the body, and the zone grows with speed. It changes only the wheel command. People driving from the app pass through it too, and nobody can switch it off.

**Where it runs:** Jetson, CPU, between the command gate and the wheel controller.

**How it works**

1. Take the newest command from the command gate.
2. Pick the zone for this movement: forward, backward or turning on the spot.
3. Look for LiDAR points inside the stop zone. Count only points from 0.05 m above the floor up to 0.1 m above the rover, so the floor does not count. The folded arm sits behind the LiDAR, out of its view.
4. Also work out the time to a collision at this speed. Slow down when it is under 1.0 s.
5. If the LiDAR data is too old, stop.
6. Pass on the command: unchanged, slower, or zero.
7. Publish the decision, so the gateway can show why the rover stopped.

**Rules**

- Nobody turns this check off, manual driving included.
- Each zone covers only its own side, so a stopped rover can still back away.
- When the way clears, the agent tries again by itself. After a touch or a person's stop, only the project lead resumes.
- The rover reverses only at creep speed (0.1 m/s), and only where the map shows the floor behind it clear, like the mule.
- Ahead of the rover the creep zone is the outline plus 0.10 m, so that a 127 mm box is seen in time.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Stop zone at creep speed | the outline plus 0.05 m | guess |
| Time to collision | 1.0 s | worked out |
| Obstacle to zero command | at most 0.2 s | guess |
| Processor use | at most 25 % of one core | guess |
| Processing time | at most 20 ms in 99 % of cases | guess |
| Parking gap that stays outside the stop zone | 50 to 95 mm from the mule's deck | worked out |
| Nearest floor point the LiDAR sees | 0.16 to 0.20 m ahead, so outside the 0.05 m zone | guess |
| Where a 127 mm box drops out of view | 0.06 to 0.10 m ahead, before it reaches the 0.05 m zone | guess |
| Height band | 0.05 m (min_height) to the rover's height plus 0.1 m (max_height) | guess |
| Oldest LiDAR data before the rover stops | 0.5 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| The LiDAR stops or lags | Old data means stop. |
| An obstacle is behind the rover and low | The LiDAR is blind there, below 39 degrees. The mule's rule applies: reverse only at creep speed and only where the map shows clear floor. |
| No command arrives | This program checks only when a command comes. The 0.5 s timeouts stop the wheels. |

**It is done when:** In the twin and on the floor, the rover stops at least 0.05 m from a box ahead at creep speed.

**Still open**

- The 0.10 m zone ahead still needs its test in the twin. The box center must stay at least 344 mm from the arm's base.
- A slow-down circle around the whole rover would reach about 0.15 m ahead of its front edge and stop the last creep to the box. So the check uses the rover's real outline. The twin has to test it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Nav2 collision_monitor](https://github.com/ros-navigation/navigation2) | Obstacle filter on the wheel command: slows or stops the rover when the LiDAR sees something in its zones | 1.3.14 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings only: stop zones, approach time, the LiDAR topic, its longest allowed age, and base_shift_correction on (corrects for the rover's own motion since the scan). |

### Red button and command timeouts

The rover can stop itself in three ways. A red button cuts power to the wheels and the three large arm motors with no software involved. The rover's own software stop holds everything still. And each layer stops by itself when commands stop coming. In every case the arm keeps its load: the worm gears are expected to hold the shoulder and elbow (a bench test must prove it), and the servos stay powered.

**Where it runs:** Button and contactor: wiring only. Locks: Pico 2 and Teensy. Software stop: Jetson.

**How it works**

1. Press: contact 1 opens the contactor. Wheels and J1 to J3 lose power. No software is needed.
2. Contact 2 tells the Pico 2 that the button is pressed.
3. Contact 3 opens the servo data line, so the wrist and jaws keep their last goal.
4. Contact 4 tells the Teensy, which stops stepping and locks.
5. The Pico 2 sets the brake at once, turns its own enable signal off and locks.
6. Silence from the Jetson for 0.2 s: the Pico 2 brakes and locks; the Teensy stops the arm.
7. Silence from Hive for 0.5 s: the wheel controller brakes to zero.
8. Releasing the button changes nothing. Only the operator re-arms, in the app.
9. Re-arm: the gateway checks the clock and sends zero speed for 0.3 s, then calls the rover's reset. The Pico 2 also checks: loop closed for 0.5 s, button released, motor bus dead if the contactor was opened, wheels still, commands zero.
10. After re-arm the Teensy sets its step counters from the shaft encoders. Nothing moves until a new command, and the mission stays paused until the project lead resumes it.

**Rules**

- Releasing the button, a restart or a returning link never re-arms the rover.
- The gripper never opens on a stop.
- The physical stop never depends on software.
- STOP ALL in the app keeps motor power on. Only the red button, or a rover that moves although it is stopped, opens the contactor.
- The wrist and jaw servos keep their power on a physical stop, so that the box does not fall.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Small controller timeout | 0.2 s | worked out |
| Rover's own command timeout | 0.5 s |  |
| Contactor release | within 10 ms | checked |
| Travel after a lost link at 0.4 m/s | at most 0.3 m | worked out |
| Re-arm: loop closed | 0.5 s | worked out |
| Zero speed sent before the reset | 0.3 s |  |
| Clock error at which re-arm is refused | 20 ms or more |  |
| Wheels count as still | below 0.05 rad/s | worked out |
| Blocked wheel | at least 60 % drive but under 0.3 rad/s, for 0.5 s | guess |
| Wheel turning the wrong way | at least 50 % drive and 0.6 rad/s backwards, for 0.1 s | guess |
| Wheel too fast | 1.3 x the wheel speed clamp, for 0.2 s | guess |
| Alarm: stopped rover moves | over 0.02 m/s for 0.2 s, or an arm joint over 1 degree | guess |
| Way after the motor power is cut | 0.02 to 0.10 m at 0.2 m/s, 0.08 to 0.40 m at 0.4 m/s; braked to coasting | guess |

**When something fails**

| If | Then |
| --- | --- |
| The button is pressed just after a wrist or jaw goal | That goal still finishes. The safety work must accept this. |
| The wire, plug or fuse of the stop loop breaks | The contactor opens and the wheels lock, as with a press. The cause reads "loop open", not "button pressed", because a second contact still reads released. |
| The contactor opens while driving | The motor drivers lose power and the wheels may coast. Measure the distance. |
| The firmware sees a stall, a wrong direction or an overspeed | The wheels brake and lock, with the cause reported. |
| The stopped rover still moves | The gateway sees it in the rover's own readings and raises the alarm STOP_NOT_HELD. The alarm is only a warning over Wi-Fi. The rover's own motor board also opens the contactor by itself. |

**It is done when:** Bench test: a press kills the motor bus, the box stays up, a release moves nothing, and the app shows the cause.

**Still open**

- The stopping distance after the contactor opens.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rosbot-firmware](https://github.com/husarion/rosbot-firmware) | Source of the safety logic: command watchdog and wheel monitor | v2.5.0 | Apache-2.0 | Written for an STM32F4, so it is ported, not flashed | Port its watchdog and wheel checks to the Pico 2 with our time limits. |
| [ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver) | Teensy firmware and ros2_control driver for the three stepper joints | last commit 2026-06-09 | MIT | Teensy 4.1, Jetson, ROS 2 Jazzy | Fork it: three joints, encoders on the output shafts, no homing move, 0.2 s command timeout, stop latch and motor-power sensing. |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Turns a speed command into four wheel speeds, limits it, stops on silence, and gives wheel odometry | 4.43.1 | Apache-2.0 | Rover Jetson, CPU, ROS 2 Jazzy | Settings file only: wheel names, wheel radius, spacing, limits, 0.5 s timeout. |
| [husarion_ugv_ros](https://github.com/husarion/husarion_ugv_ros) | Pattern for the stop topic and the stop and reset services | 2.3.2 | Apache-2.0 | Read only; not run on the rover | We write a small program with the same names: hardware/e_stop, e_stop_trigger, e_stop_reset. |
