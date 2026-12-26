# On the mule: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/mule. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Computer

### Onboard computer and motor controller

Two small boards split the work. The Raspberry Pi 4 runs Ubuntu 24.04 and ROS 2 Jazzy, the robot software framework, and talks to the desktop over Wi-Fi. The Pico 2 is a microcontroller: it counts wheel turns and sets motor power 100 times a second, and it keeps braking correctly even if the Pi hangs. Nothing from Hive runs on either board. Hive reads what they publish.

**Where it runs:** Under the deck. The Pi 4 and Pico 2 are part of the robot, not part of Hive.

**How it works**

1. Install Ubuntu 24.04 Server and ROS 2 Jazzy on the Pi 4, with a heatsink and fan.
2. Set the fixed address 10.42.0.12, host name mule-01 and ROS domain 12. Set Fast DDS as the ROS 2 messaging layer.
3. Fit one USB Wi-Fi adapter with its antenna above the aluminum deck. Turn the Pi built-in radio off with dtoverlay=disable-wifi, turn power saving off, lock it to the one Hive access point and set the US radio region.
4. Install chrony, which keeps the clock in step with the Hive desktop.
5. Connect the Pico 2 and the LiDAR by USB. Give each a fixed device name with a udev rule, a Linux setting that recognises a USB device.
6. Wire the Pico to the two motor drivers, four encoders, the motion sensor, the stop loop and the battery divider.
7. Write one launch file that starts the whole robot stack, with the robot name, frame prefix and ROS domain as arguments.
8. Run the obstacle check on the bench and record processor load, delay and temperature before any floor run.

**Rules**

- No Hive software goes on this computer.
- The radio, LiDAR and Pico share 1.2 A of USB power.
- Encoder signals must be 3.3 V at the Pico pins.
- The robot programs do not wait for the clock at start-up. Hive's own checks on the desktop refuse to arm the mule until the clock is right.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Pi 4 supply | 5.1 V, 3 A; it gets 5.0 V ±4 % | checked |
| Pi 4 slows itself down at | 80 to 85 °C | checked |
| Obstacle check load, target | 99 % of checks within 20 ms, using at most 25 % of one core | guess |
| Shared USB current limit | 1.2 A | checked |
| Wi-Fi adapter size and draw | 87 x 29 x 12 mm without antennas; at most 2.7 W (0.54 A at 5 V) | checked |
| Adapter driver in the Raspberry Pi kernel | mt7921u is in the Ubuntu 24.04 kernel 6.8 for the Pi 4 and Pi 5 | checked |

**When something fails**

| If | Then |
| --- | --- |
| The Pi hangs or crashes | The Pico hears no commands and brakes within 0.2 s. |
| The Pi reports low voltage | Shorten or thicken the 5 V wires; do not drive until the warning is gone. |
| The clock is 20 ms or more off | Hive refuses to arm the mule. |

**It is done when:** The Pi runs the full stack for 30 minutes with no low-voltage or heat warning, and pulling the USB cable to the Pico stops the wheels.

**Still open**

- RAM size of the Pi 4 boards on hand.
- Whether a Pi 4 runs the obstacle check fast enough; a bench test decides.
- Power draw of the Wi-Fi adapter against the 1.2 A USB limit; measure it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [mt76 (mt7921u)](https://github.com/openwrt/mt76) | Linux driver for the Wi-Fi adapter | The one in the Ubuntu 24.04 kernel | GPL-2.0 as the Linux kernel driver (the separate mt76 project file says BSD-3-Clause); the adapter firmware is a closed file (flag) |  | None |
| [chrony](https://github.com/mlichvar/chrony) | Clock sync to the desktop | 4.5-1ubuntu4 | GPL-2.0 (flag: a separate system service, not linked into our code) |  | Settings only: desktop as the one time source |
| [chrony maxdelay filter](https://github.com/mlichvar/chrony) | Drops time samples whose round trip took over 40 ms, so Wi-Fi delays do not bend the clock |  | GPL-2.0 |  | maxdelay 0.04 in chrony.conf |
| [rmw_fastrtps_cpp](https://github.com/ros2/rmw_fastrtps) | ROS 2 messaging layer over Fast DDS | 8.4.6 | Apache-2.0 |  | None; set RMW_IMPLEMENTATION and ROS_DOMAIN_ID=12 |

### Its own drive software

This is the software a bought robot of this kind would ship with. A speed command passes through a command gate, an obstacle check and a drive controller, which works out the four wheel speeds. The controller runs in ros2_control, the standard ROS 2 layer between controllers and motors. The simulated mule runs the same chain, with only the last piece swapped.

**Where it runs:** On the Pi 4, on the mule. It is the robot stack, not Hive code.

**How it works**

1. twist_mux takes the one autonomy command input and drops it if it goes quiet for 0.5 s.
2. The obstacle check slows or stops the command.
3. The drive controller limits speed and acceleration, then works out left and right wheel speeds.
4. The hardware plug-in sends four wheel speeds to the Pico at 100 Hz.
5. The plug-in reads wheel feedback back. If it is older than 0.2 s, it reports an error and the controller stops.
6. The controller publishes wheel odometry; other nodes publish joint states, the motion sensor and the robot description.
7. For simulation, a launch option loads the Gazebo plug-in instead of the real one. Nothing else changes.
8. A small stop program turns the stop and reset calls into a brake or re-arm order for the Pico, and publishes the stop state. After old wheel data, reset first switches the drive plug-in and its controllers on again.

**Rules**

- There is one command input. No gamepad input.
- The controller max_deceleration value must be zero or negative in this ROS version, or it is rejected.
- Everything starts under the name /mule_01.
- The mule's own software knows nothing of Hive's rights (who may move, who may use the deck) and zones. The desktop checks them before a command goes out.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Speed limits | 0.4 m/s forward, 1.0 rad/s turning | guess |
| Acceleration and braking | 0.5 and 1.0 m/s²; turning 1.5 and 1.5 rad/s² | guess |
| Controller rate | 100 Hz | worked out |
| Controller command timeout | 0.5 s |  |
| After a drive error | the plug-in goes to "unconfigured" and can be switched on again without a restart | checked |

**When something fails**

| If | Then |
| --- | --- |
| Commands stop | The gate and the controller time out at 0.5 s and the mule ramps to a stop. |
| The Pico goes silent | The patched plug-in reports an error and the controllers switch off. No restart is needed: Re-arm brings them back. If that fails, Re-arm is refused and the app shows "wheel data missing". |
| The gate, obstacle check, controller or USB agent crashes | Commands stop reaching the wheels, so a timeout stops the mule. The mule's own system service starts the program again, and the mule reports a fault, which latches a stop. |
| The Pi clock is wrong | Command age is read from the time stamp, so the timeout shifts. That is why Hive checks the clock before arming. |

**It is done when:** The same launch file drives the simulated mule and the real mule on a stand. Killing the gate, the obstacle check, the controller or the USB agent each stops the wheels.

**Still open**

- No mule stack code has been written yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Command gate with a timeout | 4.5.0 | Apache-2.0 |  | Settings only: one input, 0.5 s, stamped commands |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Speed command to wheel speeds, and wheel odometry | 4.43.1 | Apache-2.0 |  | Settings only: two left and two right wheels, limits, skid factor |
| [controller_manager](https://github.com/ros-controls/ros2_control) | Runs the controllers | 4.50.0 | Apache-2.0 |  | None |
| [rosbot_hardware_interfaces](https://github.com/husarion/rosbot_ros) | Plug-in between ros2_control and the Pico topics | 1.1.1 | Apache-2.0 |  | Patch: report an error when wheel feedback is older than 0.2 s, and forget the last wheel message on an error, so switching on again waits for fresh data. Set the mule joint names |
| [joint_state_broadcaster](https://github.com/ros-controls/ros2_controllers) | Publishes wheel positions | 4.43.1 | Apache-2.0 |  | None |
| [robot_state_publisher](https://github.com/ros/robot_state_publisher) | Publishes the robot description and fixed transforms | 3.3.4 | BSD-3-Clause |  | None |
| [xacro](https://github.com/ros/xacro) | Builds the robot description file | 2.2.0 | BSD |  | Write the mule description |
| [gz_ros2_control](https://github.com/ros-controls/gz_ros2_control) | Simulated motors for the twin | 1.2.20 | Apache-2.0 |  | Used in simulation only |
| [micro-ROS-Agent](https://github.com/micro-ROS/micro-ROS-Agent) | Joins the Pico to ROS 2 on the Pi | jazzy branch; pin one commit | Apache-2.0 |  | None; serial over USB |
| [husarion_ugv_ros](https://github.com/husarion/husarion_ugv_ros) | Pattern for the stop topic and the stop and reset services | 2.3.2 | Apache-2.0 |  | Copy the names and behavior into the small stop program |

### Work out how far it has moved

Odometry is a running estimate of how far the robot has moved since it started. Skid-steer wheels slip sideways in every turn, so wheel counts alone give a poor heading. An extended Kalman filter, a standard way to combine noisy sensors, takes speed from the wheels and turning from the gyro. The estimate still drifts, so the desktop corrects it against the map.

**Where it runs:** On the Pi 4. The map correction runs on the Hive desktop.

**How it works**

1. Mount the motion sensor level at the center of the base, away from the motors and the contactor.
2. The motion sensor fuses its own gyro and accelerometer into an orientation. The magnetometer stays off, because indoor steel bends it.
3. The drive controller turns wheel speeds into forward and turning speed, with a skid correction factor.
4. The Kalman filter takes forward speed from the wheels and turning rate from the gyro.
5. It publishes the combined estimate and the transform from the odometry frame to the mule body.
6. At onboarding, drive a measured square and spin ten turns, then set the skid factor from the error.
7. The desktop matches the laser scan to the map and corrects the remaining drift.
8. In simulation, compare the estimate with and without the gyro.

**Rules**

- Never treat odometry as the true position; the map correction decides that.
- The skid factor is measured on this mule, not copied from another robot.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Gyro heading drift | about 0.5° a minute, so about 5° in 10 minutes |  |
| Skid factor on similar robots | 1.34 (ROSbot) and 1.5 (Panther) | checked |
| Motion sensor rate | 50 Hz | guess |

**When something fails**

| If | Then |
| --- | --- |
| A wheel spins in place | Distance is wrong for a moment; the laser match corrects it. |
| The heading drifts over a long run | The desktop map match corrects it. |
| Only the motion sensor stops | The heading is no longer known, because the wheels' own turn rate is not in the filter. The mule reports STALE_SENSOR, the running drive is stopped, and no new drive starts until the sensor is back. |

**It is done when:** After a measured 2 x 2 m square, the estimated end point and the taped one agree within the limit set at onboarding.

**Still open**

- Skid factor and pass limit; both come from the calibration run.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [robot_localization](https://github.com/cra-ros-pkg/robot_localization) | Runs the Kalman filter node | 3.8.4 | Apache-2.0 in package.xml, BSD in the LICENSE file |  | Settings only: which sensor values to use |
| [Extended Kalman filter (ekf_node)](https://github.com/cra-ros-pkg/robot_localization) | Fuses wheel speed and gyro turning rate | 3.8.4 | Apache-2.0 in package.xml, BSD in the LICENSE file |  | Wheel forward speed plus gyro yaw rate; wheel yaw only if tests show no slip |
| BNO085 game rotation vector | Orientation from gyro and accelerometer, fused inside the sensor chip |  | Closed firmware in the chip (flag) |  | Magnetometer off |
| [imu_sensor_broadcaster](https://github.com/ros-controls/ros2_controllers) | Publishes the motion sensor as a ROS topic | 4.43.1 | Apache-2.0 |  | Settings only |
| [rosbot_hardware_interfaces](https://github.com/husarion/rosbot_ros) | Its motion-sensor plug-in brings the Pico readings into ros2_control | 1.1.1 | Apache-2.0 |  | Set the sensor name |

## Motors

### Wheel-control firmware on the Pico 2

Firmware is the program inside the microcontroller. This one counts the wheel encoders, compares the real speed with the asked speed and corrects the motor power. That correction is a PID loop. It also watches for stalled, reversed or runaway wheels and for silence from the Pi, and brakes by itself. It starts from linorobot2 firmware, with safety rules ported from Husarion.

**Where it runs:** On the Pico 2, under the deck.

**How it works**

1. Fork linorobot2_hardware on its jazzy branch and set up the pico2 build.
2. Remove its own steering maths, because the Pi does that. The firmware takes four wheel speeds and nothing else.
3. Core 1 runs every 10 ms: count encoders, run PID for each wheel, check the wheels, check the command age, write PWM at 20 kHz. Power rises from zero to full in at least 0.5 s; it can drop at once.
4. Core 0 talks to the Pi through micro-ROS, a small ROS 2 client for microcontrollers, over USB. It re-syncs its clock with the Pi on a timer.
5. Publish wheel position and speed at 100 Hz, the motion sensor at 50 Hz, and the base state and stop state at 50 Hz.
6. Brake and latch (stay stopped until the operator re-arms) if no new command comes for 0.2 s, if a wheel stalls, turns the wrong way or runs too fast, or if the stop loop opens. Record the cause.
7. Feed the hardware watchdog only while both cores are fresh. If either stops, the chip resets and the motors brake.
8. At start-up and after every reset, hold all motor signals low before anything else, and wait for re-arm.
9. Read the battery voltage. Warn at 21.0 V and stop motion at 19.8 V. This stop brakes and locks like the others, because the voltage rises again when the motors rest. A short dip while the motors start must not trip it.

**Rules**

- No command for 0.2 s means brake and latch.
- Speed limits on each wheel hold here even if the Pi asks for more.
- After a reset the motors stay braked until the operator re-arms.
- Commands from the Pi use best-effort delivery on both ends, or the Pico never receives them.
- Picked to fill a gap: on the bench, the measured wheel speed must stay within 5 % of the commanded speed.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Wheel loop | 100 Hz | worked out |
| Command timeout | 0.2 s | worked out |
| Hardware watchdog | 0.25 s; fed only if the wheel loop is under 50 ms old and the USB loop under 500 ms | worked out |
| Wheel speed clamp | 4.97 rad/s | worked out |
| Stall trip | 60 % power with under 0.3 rad/s for 0.5 s | guess |
| Counts per wheel turn | 5,520 or 6,256 | worked out |
| Overspeed trip | 6.5 rad/s for 0.2 s | guess |
| Wrong-direction trip | 50 % power or more while turning 0.6 rad/s or faster the other way, for 0.1 s | guess |
| Motor signal frequency | 20 kHz | worked out |
| Battery under 19.8 V before the mule stops | 2 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| One encoder dies | Its wheel looks stalled, the monitor trips and the mule brakes. |
| The USB link drops | Brake at 0.2 s. The Pi marks the drive as failed. |
| A core hangs | The watchdog resets the chip and the motors brake. |

**It is done when:** On a stand, each wheel holds 2 rad/s within 5 %, and unplugging USB, one encoder or killing the micro-ROS agent (the USB link program on the Pi) each stops all wheels within 0.3 s.

**Still open**

- PID gains; tuned on the bench.
- The motion sensor has no hardware proof on this chip yet; try it on the bench first.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [linorobot2_hardware](https://github.com/linorobot/linorobot2_hardware) | Base firmware: PID, encoders, micro-ROS | jazzy branch; the plan was checked against 3d18632 (2026-12-08). Pin one commit | Apache-2.0 |  | Remove kinematics, serve three wheel topics, add watchdogs, wheel monitor and stop pins |
| [rosbot-firmware](https://github.com/husarion/rosbot-firmware) | Source of the command timeout, task watchdog and wheel monitor | 2.5.0 (2026-11-24) | Apache-2.0 |  | Port those three parts only; the rest is for an STM32 chip |
| [micro_ros_platformio](https://github.com/hippo5329/micro_ros_platformio) | micro-ROS client on the Pico |  | Apache-2.0 |  | Pin one commit |
| [micro-ROS-Agent](https://github.com/micro-ROS/micro-ROS-Agent) | Runs on the Pi and joins the Pico to ROS 2 | jazzy branch; pin one commit | Apache-2.0 |  | None; serial over USB |
| [arduino-pico](https://github.com/earlephilhower/arduino-pico) | Arduino support for the Pico 2 | 6.5.0 is the newest release | LGPL-2.1 (flag: copyleft library in the firmware) |  | None |
| [pico-examples quadrature_encoder](https://github.com/raspberrypi/pico-examples) | Counts encoder edges in the PIO hardware, so no pulse is missed |  | BSD-3-Clause |  | Four copies, one per wheel; set the pins |
| [SparkFun BNO080 library](https://github.com/sparkfun/SparkFun_BNO080_Arduino_Library) | Reads the BNO085 motion sensor | 1.1.12 | MIT |  | Ask for the game rotation vector and gyro at 50 Hz |
| [Wheel monitor](https://github.com/husarion/rosbot-firmware) | Trips on stall, wrong direction or overspeed only after a set time, so one bad reading does not stop the mule |  | Apache-2.0 |  | Limits set for these motors and wheels |

## In and out

### What commands it accepts

The mule accepts very little on purpose. Hive sends a forward speed and a turning speed 20 times a second. If the commands stop, the mule stops. Two services trigger and reset its software stop. Planned driving, creep moves and manual driving from the app all come through this same input, so the same limits always apply.

**Where it runs:** Topics and services on the mule, ROS domain 12. The sender is the gateway on the Hive desktop.

**How it works**

1. Hive sends a stamped speed command to /mule_01/autonomous/cmd_vel. The name is a plan; the real one is read at onboarding. Only forward speed and turning speed are used.
2. Hive has already cut the speed to the lowest of four limits: the code, the current speed level, the stopping distance and the project lead setting.
3. The gate on the mule accepts it and starts a 0.5 s timer.
4. The obstacle check and the drive controller act on it.
5. If the timer runs out, the mule ramps to a stop.
6. A call to hardware/e_stop_trigger stops it and latches. A call to hardware/e_stop_reset clears that, and only the operator may cause it.

**Rules**

- The mule never moves while the rover holds the deck lease.
- Only one robot moves at a time.
- Manual driving uses the same input, at 0.1 m/s and 0.3 rad/s.
- Only the operator can cause a reset.
- A reset is refused if commands are not zero or the clock is 20 ms or more off.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Command rate | 20 Hz; never under 10 Hz | worked out |
| Speed levels | 0.1, 0.2, 0.3 and 0.4 m/s | guess |
| Turning levels | 0.3, 0.5, 0.75 and 1.0 rad/s | guess |
| Stop from 0.4 m/s after commands end | about 0.28 m; limit 0.3 m | worked out |
| Command timeout | 0.5 s |  |
| Way in one gap of commands, with braking | 26 mm at 0.05 m/s, 0.12 m at 0.2 m/s, 0.28 m at 0.4 m/s | worked out |

**When something fails**

| If | Then |
| --- | --- |
| Wi-Fi drops | No command for 0.5 s, so the mule ramps to a stop. |
| A command asks for too much speed | The controller clamps it. |
| A command arrives while the stop is latched | It is ignored; the mule stays still. |

**It is done when:** Hive drives the mule at 0.1 m/s through this input, and cutting Wi-Fi stops it within 0.3 m.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [geometry_msgs](https://github.com/ros2/common_interfaces) | TwistStamped, the speed command message | 5.3.8 | Apache-2.0 |  | None |
| [std_srvs](https://github.com/ros2/common_interfaces) | Trigger, the stop and reset call | 5.3.8 | Apache-2.0 |  | None |
| [husarion_ugv_ros](https://github.com/husarion/husarion_ugv_ros) | Pattern for the stop topic and services | 2.3.2 | Apache-2.0 |  | Copy the names and behavior; write a small node for the mule |

### What it publishes

These are the ROS 2 topics the mule sends, all under /mule_01. Hive reads them over Wi-Fi and installs nothing on the robot. Each message carries the time it was measured, on a clock synced to the desktop. The whole set is small, about 1.1 Mbit/s, because the mule has no camera.

**Where it runs:** Published on the mule in ROS domain 12, read by the gateway on the Hive desktop.

**How it works**

1. Publish /mule_01/scan at 10 Hz.
2. Publish /mule_01/diff_drive_controller/odom at 50 Hz and /mule_01/odometry/filtered.
3. Publish the moving and fixed transforms, with frame names starting mule_01/.
4. Publish the robot description, wheel states and motion sensor.
5. Publish /mule_01/hardware/e_stop, true while a stop is latched. This message is only true or false. The cause, and which button is still pressed, go out in the base state.
6. Publish the base state (base/state), the obstacle-stop state (collision_monitor_state) and the battery voltage (battery/battery_status). These names are a plan; the real ones are read at onboarding.
7. Send sensor streams best effort: a lost message is skipped, not sent again.

**Rules**

- Every message is stamped when it was measured.
- A missing stop state is shown as unknown, never as fine.
- The mule never claims that a box is on its deck.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Total data | 1.1 Mbit/s | worked out |
| Wi-Fi airtime | 4.0 % typical, 4.5 % worst | worked out |
| Scan and odometry rates | 10 Hz and 50 Hz | worked out |
| Data limit for the mule | 2 Mbit/s | guess |

**When something fails**

| If | Then |
| --- | --- |
| A stream goes quiet | Hive marks the data stale. At 1.0 s without data it marks the mule lost and latches a stop. |
| The clock drifts | Hive refuses to arm it until the clock is back within 20 ms. |

**It is done when:** The desktop receives every listed topic at its rate for 10 minutes with under 2 Mbit/s in total.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [sensor_msgs](https://github.com/ros2/common_interfaces) | Scan, motion sensor, joint and battery messages | 5.3.8 | Apache-2.0 |  | None |
| [Fast DDS](https://github.com/eProsima/Fast-DDS) | Carries the topics over Wi-Fi | 2.14.8 | Apache-2.0 |  | None on the robot |
| [diff_drive_controller](https://github.com/ros-controls/ros2_controllers) | Publishes the wheel odometry | 4.43.1 | Apache-2.0 | The mule's own computer, ROS 2 Jazzy | Settings only: publish at 50 Hz. |

## Stopping

### Stop before hitting something

A ready-made ROS 2 node watches the laser scan and every speed command. If something is inside the stop zone it sends zero. If the mule would hit something within about a second, it slows down. It runs on the mule itself, so it still works when Wi-Fi is slow. It cannot see behind the mule or above the laser slice.

**Where it runs:** On the Pi 4, on the mule.

**How it works**

1. Take the footprint of the mule plus 5 cm as the stop zone at creep speed. Use a different zone for forward, reverse and turning. Each covers only its own side, so a stopped mule can still back away.
2. Make the forward zone longer as speed rises, to cover the stopping distance.
3. When a command arrives, check the newest scan against the zone.
4. Something inside the zone: send zero speed.
5. Something reached within 1 s at this speed: slow down so it is not.
6. Scan older than 0.3 s: send zero speed.
7. Publish the state, so Hive can say why the mule stopped.
8. Pass the bench test for load and delay before any floor run.
9. Add one more forward zone for docking, the footprint plus 2 cm, used only at 0.05 m/s or less.

**Rules**

- Nobody turns the check off with its toggle service.
- Reverse and turning in place are at creep speed only; the laser does not see behind.
- The check runs only when a command arrives, so the timeouts must stop a silent robot.
- Hive refuses a reverse or a turn in place unless the map shows the space is clear.
- The slow-down check uses the mule's real outline, not a circle around it. Inside such a circle every command becomes zero, also the one that backs away.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Margin around the footprint | 0.05 m | guess |
| Time before contact | 1.0 s | worked out |
| Scan age limit | 0.3 s | worked out |
| Obstacle to zero speed, target | at most 0.2 s | guess |
| Zone ahead while docking | 0.02 m, only at 0.05 m/s or less | guess |
| Why the slow-down check uses no circle | a circle of about 0.44 m would stop the mule about 190 mm before its deck edge meets an obstacle | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The scan stops | Zero speed until it returns. |
| Something is lower or higher than the laser slice | The mule does not see it. A landed drone may be missed too, so the map and the one-robot-moves rule keep them apart. |
| The mule is stuck inside its own stop zone | It stays stopped and reports "path blocked". The Executive looks again. After a touch, only the project lead resumes. |

**It is done when:** At 0.4 m/s the mule stops before touching a 127 mm box in its path, 20 times out of 20.

**Still open**

- Load on the Pi 4 is a guess of 10 to 25 ms a cycle.
- The docking zone of 2 cm is smaller than the error of a C1 LiDAR (about 3 cm). It does not prevent contact until the LiDAR is calibrated at close range. The filter that hides the mule's own body must not hide the rover's side.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [nav2_collision_monitor](https://github.com/ros-navigation/navigation2) | The obstacle check node | 1.3.14 | Apache-2.0 |  | Settings only: zones, times, the scan topic, and base_shift_correction on |
| [VelocityPolygon stop zone](https://github.com/ros-navigation/navigation2) | Picks the stop zone by direction and speed | 1.3.14 | Apache-2.0 |  | Zones from the measured footprint plus 5 cm |
| [Approach circle](https://github.com/ros-navigation/navigation2) | Slows the mule to keep 1 s before contact | 1.3.14 | Apache-2.0 |  | time_before_collision 1.0 s |

### Physical stop and command timeout

The mule stops itself in two ways. Pressing either red button opens the contactor and removes motor power, and no program is involved. Silence also stops it: the Pico brakes after 0.2 s without orders from the Pi, and the drive software ramps to a stop after 0.5 s without commands from Hive. At 1.0 s Hive marks the mule lost and holds it stopped. After a pressed button, the 0.2 s stop or the 1.0 s stop, the operator must re-arm it in the app. A gap in the Hive commands under 1.0 s does not lock: the mule drives on when they return. These are ordinary parts, not safety-rated ones.

**Where it runs:** Buttons at the two rear corners. Logic in the Pico. Re-arm button in the Hive app.

**How it works**

1. Wire one contact of each button in series in the 12 V coil circuit of the contactor. Pressing either opens it within about 10 ms.
2. The Pico sees the open loop and brakes at once, before the contactor finishes opening.
3. The second contact on each button goes to a resistor ladder, so the Pico can tell which button was pressed.
4. The computers stay on. The mule publishes that it is stopped and why.
5. Someone twists the button out. The mule stays stopped.
6. The operator presses re-arm in the app. Hive sends zero speed for 0.3 s, then calls the reset.
7. The Pico re-arms only if the loop has been closed for 0.5 s, both buttons are out, the motor side is off if the contactor was opened, the wheels are still and commands are zero.
8. After re-arm, the motor side must reach battery level within 0.1 s. If not, the Pico reports that the contactor did not close.

**Rules**

- Releasing a button never starts motion.
- The stop buttons need no software to work.
- Silence between the Pi and the Pico for 0.2 s, or a lost link for 1.0 s, also needs the operator to re-arm. A shorter gap in the Hive commands does not.
- STOP ALL and the timeouts brake the motors and keep the motor power on. Only the red button, or a mule that moves although it is stopped, opens the contactor.
- Picked to fill a gap: the light on the robot shows its state: green for armed, amber for waiting, red for stopped, blinking blue for a lost link.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Contactor opens in | within 10 ms | checked |
| Timeouts in order | 0.2 s Pico, 0.5 s drive software, 1.0 s Hive marks it lost | worked out |
| Wheels count as still under | 0.05 rad/s | guess |
| Clock limit to re-arm | 20 ms |  |
| Light count | 84 | guess |

**When something fails**

| If | Then |
| --- | --- |
| The contactor welds shut | Motor bus still live 2 s after a stop: report a weld fault and refuse to re-arm. |
| A stop wire breaks | The loop opens, so the mule stops. It reports an open loop. |
| The button sense wire breaks | The stop still works; the mule reports a sense fault. |
| A button contact sticks closed | The Pico sees a press while the loop stays closed and reports a stuck contact. |
| Motor power goes before the wheels stop | The wheels may coast. Measure the stopping distance on the floor. |

**It is done when:** Each button cuts the motor side even with the Pi switched off. The measured stop from 0.4 m/s is written down. Releasing a button causes no motion.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [pico-examples ws2812](https://github.com/raspberrypi/pico-examples) | Drives the light strip |  | BSD-3-Clause |  | Colors for each state |
