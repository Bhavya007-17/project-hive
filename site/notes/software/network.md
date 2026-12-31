# Network and gateways: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/network. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Wi-Fi

### One lab access point, one radio each

All robots talk to the Hive desktop through one access point that the team controls. It is a plain bridge: it moves frames between the radio and one cable to the desktop. Each robot has its own Wi-Fi password, tied to its radio. The access point does not pass anything from one robot to another. Each robot has one radio of the same type, with an antenna outside its body.

**Where it runs:** OpenWrt One access point at 10.42.0.2, one cable to the desktop's robot0 port (10.42.0.1). One USB radio on each robot.

**How it works**

1. Broadcast the network name hive-lab on 5 GHz channel 149, 80 MHz wide (HE80), country US. The 2.4 GHz radio is off.
2. Accept only WPA3-SAE with protected management frames required (ieee80211w 2).
3. Check that a robot's password comes from its own MAC: one line sae_password=\<password\>\|mac=\<MAC\> per robot. The OpenWrt option "key" stays empty, because a key there would work from any MAC.
4. Block traffic between robots (isolate 1).
5. Turn needed multicast into unicast (multicast_to_unicast 1) and wake sleeping clients at every beacon (dtim_period 1).
6. Do not kick quiet or weak clients: max_inactivity 0, disassoc_low_ack 0, uapsd 0.
7. Bridge all frames over one Ethernet cable to the desktop port robot0. DHCP, NAT and forwarding on the access point are off.
8. Once a second, let the desktop read signal, bit rate, idle time and retries for each robot over SSH.

**Rules**

- One radio per robot. No second link.
- Onboard radios are off where the USB adapter is used (Raspberry Pis: dtoverlay=disable-wifi; Jetson: blacklist its Realtek Wi-Fi driver).
- Power save is off on every robot radio, and the radio is locked to the access point's 5 GHz MAC. These are settings in the robot's own Wi-Fi connection.
- A radio that cannot hold WPA3 moves the whole network to one weaker mode, WPA2. There is never a mix.
- Every robot radio is set to the US radio rules and keeps its factory MAC, because its password is tied to that MAC.
- Load no USB Bluetooth driver on the robots (blacklist btusb). The adapter also has Bluetooth, which Hive does not use.
- The access point's hardware offload stays off, as OpenWrt ships it: wed_enable, flow_offloading and flow_offloading_hw are not set.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Channel | 149, 5 GHz, 80 MHz |  |
| Allowed power on this channel | 30 dBm, against 23 dBm on channels 36 to 48 | checked |
| Delay with power save on, Raspberry Pi 4 | 175 to 1457 ms |  |
| Pass mark for the drone's signal | at least -65 dBm, retries under 10%, no gap over 300 ms in 30 min | guess |
| Wi-Fi adapter size and draw | 87 x 29 x 12 mm without antennas; at most 2.7 W (0.54 A at 5 V) | checked |

**When something fails**

| If | Then |
| --- | --- |
| One robot radio cannot hold WPA3 for 30 minutes | The project lead decides on one weaker mode for the whole network. |
| The drone's range test fails | The antenna moves or another adapter model is picked, and the test runs again. |
| The access point's hardware offload skips the isolation | The isolation test on two laptops shows it before robots join. The other layers still hold. |

**It is done when:** Every robot radio holds its own WPA3 link for 30 minutes, and two clients on the network cannot reach each other.

**Still open**

- Nothing has been tested yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [OpenWrt](https://github.com/openwrt/openwrt) | Runs the access point | 25.12.7 | GPL-2.0. The Wi-Fi firmware inside is a closed blob, free to use (flag) | An OpenWrt One access point | Edit /etc/config/wireless with the options in the steps, set the address to 10.42.0.2/24, turn DHCP, NAT and forwarding off, and allow SSH and the web page only from 10.42.0.1. |
| [hostapd](https://w1.fi/cgit/hostap/) | Checks each robot's WPA3 password against its MAC | The one inside OpenWrt 25.12.7 | BSD-3-Clause | Runs on the access point | One sae_password line per robot. The exact OpenWrt spelling is checked on the bench. |
| [Access point client isolation (ap_isolate)](https://w1.fi/cgit/hostap/) | Filter: drops frames from one robot to another | The one inside OpenWrt 25.12.7 | BSD-3-Clause | Runs on the access point | Set option isolate 1 in the OpenWrt wireless file. |
| [mt7921u](https://github.com/openwrt/mt76) | Linux driver of the robot's USB radio | The driver in the robot's own Linux kernel | GPL-2.0 driver in Linux; the radio firmware is a closed blob (flag) | A USB 3 port | Nothing |
| [iw and ubus](https://github.com/openwrt/openwrt) | Read signal, bit rate, idle time and retries of each robot on the access point | The ones inside OpenWrt 25.12.7 | GPL-2.0 | Runs on the access point | Nothing. A small desktop program runs "iw dev \<interface\> station dump" and "ubus call hostapd.\<interface\> get_clients" over SSH once a second. |

### Fixed addresses and one id per robot

Every robot has one id, and every other name follows from it. The desktop gives each known radio the same address every time. An unknown radio gets no address. This is one source of truth, so no two robots can clash and a new robot can join without restarting the others.

**Where it runs:** Hive desktop: dnsmasq on robot0 (10.42.0.1, UDP port 67). The Composer owns the id. The robot's own launch settings carry the domain, namespace and frame prefix.

**How it works**

1. Rover: id rover-01, address 10.42.0.11, ROS domain 11, namespace /rover_01, frame prefix rover_01/.
2. Mule: id mule-01, address 10.42.0.12, ROS domain 12, namespace /mule_01, frame prefix mule_01/.
3. Drone: id drone-01, address 10.42.0.13, ROS domain 13, namespace /drone_01, frame prefix drone_01/. Its MAVLink id is read from its heartbeat (default 1).
4. Station, reserved: id station-01, address 10.42.0.14, namespace /station_01.
5. Desktop: 10.42.0.1 on robot0. Access point: 10.42.0.2. Local domain name: hive.lan.
6. At a join, the desktop writes three entries for the robot: its password line on the access point, its dnsmasq dhcp-host line, and its MAC and IP pair in the firewall.
7. dnsmasq hands out the fixed address with a 12 h lease. It gives no router and no DNS server, so robots have no way to the internet.

**Rules**

- Host names use a hyphen (rover-01). ROS names use an underscore (rover_01).
- A new radio means a new MAC, so the robot must join again. Its id stays the same.
- NetworkManager's connection sharing is never used on the desktop, because it uses the same address range.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Robot network | 10.42.0.0/24 |  |
| ROS domains | rover 11, mule 12, drone 13, Hive bus 42 |  |
| Address lease | 12 h | worked out |
| Time to join | under 5 s, with no restart of another gateway (target) |  |

**When something fails**

| If | Then |
| --- | --- |
| An unknown device connects | It gets no address, and the firewall drops it. |
| The VT VPN pushes a route that covers 10.42.0.0/24 | The robot network would have to move. That is the project lead's decision. |

**It is done when:** Each robot always gets its own address, and its topics appear under its own namespace.

**Still open**

- Whether the VT VPN pushes a route that clashes with 10.42.0.0/24.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [dnsmasq](https://thekelleys.org.uk/gitweb/?p=dnsmasq.git) | Gives each known MAC its fixed address | 2.91 (Ubuntu 24.04 updates) | GPL-2.0 or GPL-3.0. A system tool, not linked into Hive code | Ubuntu 24.04 | We write /etc/dnsmasq.d/hive-robot.conf: interface robot0, bind-interfaces, a static-only range, and one dhcp-host line per robot. |

### Wi-Fi budget for each stream

All robots share one radio channel, so every stream needs a limit. The rule is to keep the load under half of the channel's time in use. Small packets cost much time even when they carry little data, so time counts, not only Mbit/s. All figures are estimates until they are measured on the real robots. The normal case fits; the worst case does not yet.

**Where it runs:** A table in the desktop's settings. The rates are settings of each robot's own drivers.

**How it works**

1. Drone color camera: 848x480 JPEG quality 80, 5 Hz. 1.4 Mbit/s normal, 8.7 worst.
2. Drone down camera: 728x544 JPEG quality 80, 5 Hz. 1.4 normal, 8.5 worst.
3. Drone depth: 424x240 compressedDepth, at most 1 Hz. 0.7 normal, 1.9 worst.
4. Drone MAVLink, both ways: 0.1 normal, 0.2 worst.
5. Rover LiDAR cloud: full, 12.3 Hz, about 163 KB each, 17.5 Mbit/s. Rover LiDAR motion sensor: 500 Hz, 1.3 Mbit/s.
6. Rover wrist camera: 640x400 JPEG quality 80, 10 Hz. 1.3 normal, 3.9 worst. Rover odometry, frames and joints: 0.5.
7. Mule LiDAR: 10 Hz, 0.5. Mule odometry, frames and wheels: 0.5.
8. Commands to each ground robot: 20 Hz, 0.01.
9. Set rates and sizes in the robot's own camera and LiDAR drivers. This saves the most.
10. Check each robot against its cap on the desktop with ros2 topic bw.

**Rules**

- Raw images and raw depth never cross Wi-Fi.
- A topic that nobody reads on the desktop does not cross Wi-Fi.
- Keep the channel under 50% busy.
- Expect whole LiDAR clouds to be lost now and then. Readers must cope with that.
- Picked to fill a gap: the rover's LiDAR sends 500 motion readings a second. 200 would save about 6 points of the channel's time. It is taken only if the simulation check shows an equally good map.
- Picked to fill a gap: the drone's camera streams are thinned while it is landed, because the worst case would use more than half of the channel's time.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Whole fleet, normal | about 25 Mbit/s, 31% of the channel's time | guess |
| Whole fleet, worst | about 44 Mbit/s, 62% of the channel's time | guess |
| Cap per robot | drone 20, rover 25, mule 2 Mbit/s | guess |
| LiDAR clouds lost | about 11% at 0.1% packet loss, about 69% at 1% | checked |
| Rover LiDAR motion sensor | 500 Hz costs about 10.5% of the channel's time; 200 Hz saves about 6 points | worked out |
| Desktop limits for split packets | ipfrag_time 3 s, ipfrag_high_thresh 134217728 bytes | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The channel is over 50% busy in the floor test | Rates go down at the robot's own drivers. |
| The filter for depth does not work | Drone depth crosses at the camera's lowest rate, which is several Hz, and the table changes. |
| Too many LiDAR clouds are lost | A test decides whether the rover's stack sends smaller packets (max_msg_size=1400B). |

**It is done when:** With all three robots streaming, each stays under its cap and the access point shows the channel under 50% busy.

**Still open**

- Every figure waits for a measurement on the real cameras and LiDARs.
- The mule's LiDAR model is not confirmed, so its driver may change.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [image_transport_plugins](https://github.com/ros-perception/image_transport_plugins) | Turns camera images into JPEG and depth into small files on the robot | 4.0.7 (Jazzy) | BSD-3-Clause | The robot's own computer, CPU | Nothing in its code. The robot's builder installs it with the camera drivers and sets jpeg_quality to 80 (the default is 95). |
| [realsense-ros](https://github.com/realsenseai/realsense-ros) | The drone's color and depth camera driver, where size and rate are set | 4.59.2 (Jazzy) | Apache-2.0 | RealSense camera on USB 3 | Settings only: the color and depth profiles, set by the drone's builder. |
| [camera_ros](https://github.com/christianrauch/camera_ros) | The drone's down camera driver; makes its own JPEG | 0.8.1 (Jazzy) | MIT | Raspberry Pi 5 camera port | Settings only: size 728x544, 5 Hz, quality 80. |
| [DDS content filter on header.stamp](https://github.com/eProsima/Fast-DDS) | Filter: cuts drone depth to 1 Hz before it is sent | 2.14.8 (package fastrtps in Jazzy) | Apache-2.0 | CPU only | A filter on header.stamp in the gateway's subscription. Not tested yet. |
| [unilidar_sdk2](https://github.com/unitreerobotics/unilidar_sdk2) | The rover LiDAR's driver, where its cloud and motion sensor rates are set | v2.0.10 | BSD-3-Clause, but it ships a closed library, free to use (flag) | Unitree L2 LiDAR on the rover's Ethernet port | Settings only, by the rover's builder. |
| [usb_cam](https://github.com/ros-drivers/usb_cam) | The rover wrist camera's driver, where size and rate are set | 0.8.1 (Jazzy) | BSD | A USB camera | Settings only, by the rover's builder: 640x400 at 10 Hz. |
| [rplidar_ros](https://github.com/Slamtec/rplidar_ros) | The mule LiDAR's driver | 2.1.0 from the Jazzy packages | BSD-2-Clause | Slamtec RPLIDAR on USB | Settings only, by the mule's builder. |
| [ros2 topic bw](https://github.com/ros2/ros2cli) | Measures the size per second of a stream on the desktop | 0.32.14 (Jazzy, package ros2topic) | Apache-2.0 | ROS 2 Jazzy, CPU only | Nothing |

## To the robots

### One gateway per robot

Each robot has one gateway program on the desktop. It joins the robot's own ROS 2 network over Wi-Fi and copies the listed topics to the desktop's internal bus. It is also the only program that writes to the robot. So each stream crosses Wi-Fi once, robots stay apart, and nothing from Hive runs on a robot.

**Where it runs:** Hive desktop, CPU. One systemd service per robot, under its own gateway user.

**How it works**

1. Start as hive-gw@\<id\>, one process per robot, always in the latched state.
2. Open a robot-side ROS 2 context: the robot's own domain (11, 12 or 13), Fast DDS, the robot's IP as the only peer, no multicast listening.
3. Open a second context on the Hive bus: domain 42, desktop only.
4. Subscribe once to each listed topic. For images, only the compressed and compressedDepth topics.
5. Pass each message on without unpacking it, renamed into the robot's namespace, for example /rover_01/.
6. For /tf and /tf_static, add the prefix to each frame name. A name that already has the prefix passes unchanged.
7. Publish velocity commands at 20 Hz, each with a time stamp, on the robot's own autonomy input.
8. Watch the age of the robot's odometry every 50 ms. Over 0.3 s is amber. Over 1.0 s is lost: latch, stop sending motion and report link_lost.
9. The link is back after 2.0 s without a gap over 0.3 s. Then call the robot's own software stop and wait for the operator to re-arm.
10. Call the robot's own services from the robot-side context: the clock probe and the read at join.
11. Serve its state on 127.0.0.1 (8811 rover, 8812 mule, 8813 drone) as /v1/feed: once a second and on every change.

**Rules**

- Nothing from Hive runs on a robot.
- The gateway is the only writer to its robot.
- One reader per topic on the robot side, however many programs read it on the desktop.
- A topic that is not on the list does not cross.
- Adding a topic restarts only that robot's gateway.
- Latched means the gateway lets no motion through until the operator re-arms.
- A gap under 1.0 s does not latch. The robot stops on its own command timeout and moves on when the link returns.
- A gateway for real robots refuses a simulated robot, and a gateway for the simulation refuses a real one.
- Motion passes only while the robot's agent sends its heartbeat and holds the right to move. If either ends, the gateway cancels the drive.
- A ground gateway also asks the robot for a reply a few times a second. After 1.0 s without one it latches, so a robot that no longer hears the desktop is marked lost.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Network ports to the robots | from 10150 (rover), 10400 (mule), 10650 (drone) | worked out |
| Command rate | 20 Hz on the robot's autonomy input | worked out |
| Feed | once a second and on every change |  |
| Watchdog and restart | 3 s, then a restart after 0.5 s | guess |
| Link states | amber over 0.3 s, lost over 1.0 s, back after 2.0 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| The gateway crashes or hangs | systemd restarts it. It starts latched, so nothing moves until the operator re-arms. |
| Two contexts with different settings do not work in one process | The bench test shows it first. The gateway design must then change; the project lead decides. |
| Wi-Fi drops | The robot stops on its own command timeout. After 1.0 s the gateway latches. Fast DDS finds the robot again by itself; how long that takes is not measured yet. |

**It is done when:** Every listed topic appears once on the Hive bus under the robot's namespace, and the access point counts one copy on Wi-Fi.

**Still open**

- Two contexts with different discovery settings in one process are untested. This is the first bench test.
- The exact Fast DDS profile.
- Whether the content filter really cuts the radio load.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [domain_bridge](https://github.com/ros2/domain_bridge) | Copies topics between the robot's domain and the Hive bus | 0.5.0 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We use it as a C++ library inside our gateway and write the topic list per robot. Its settings file covers topics only, so we write the service calls and the command path ourselves. |
| [Fast DDS](https://github.com/eProsima/Fast-DDS) | Carries the data over Wi-Fi as unicast UDP | 2.14.8 (package fastrtps in Jazzy) | Apache-2.0 | CPU only | We write an XML profile: the robot's IP as the only first peer, no multicast listening, larger socket buffers. The exact file is written at the bench. |
| [rmw_fastrtps_cpp](https://github.com/ros2/rmw_fastrtps) | Connects ROS 2 to Fast DDS on both sides | 8.4.6 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | Nothing in its code. RMW_IMPLEMENTATION=rmw_fastrtps_cpp on every Hive service. |
| [rclcpp](https://github.com/ros2/rclcpp) | The two ROS 2 contexts, the command publisher and the service clients (GenericClient) | 28.1.24 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | Nothing in its code. We write the gateway with it. |
| [TF prefixer (from tf_namespace_bridge)](https://github.com/husarion/tf_namespace_bridge) | Adds the robot's prefix to frame names on /tf and /tf_static, and lets names pass that already have it | 0.1.0 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We copy its logic into the gateway and add one check. The original always adds the prefix, so a prefixed frame would get it twice. |
| [DDS content filter on header.stamp](https://github.com/eProsima/Fast-DDS) | Filter: thins a stream at the robot by its time stamp, so skipped frames never cross Wi-Fi | 2.14.8 (package fastrtps in Jazzy) | Apache-2.0 | CPU only | We set a filter on header.stamp in the gateway's subscription. It runs on the robot only if the reader uses no multicast and the writer has infinite liveliness. Not tested yet. |
| [twist_mux](https://github.com/ros-teleop/twist_mux) | Picks one command among manual, agent and navigation inputs before the gateway | 4.5.0 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | We write its settings: /hive/\<ns\>/cmd_vel_manual, _agent and _nav, each with a 0.5 s timeout. |
| [systemd](https://github.com/systemd/systemd) | Starts each gateway and restarts it | The Ubuntu 24.04 system package | LGPL-2.1 or later. A system tool, not linked into Hive code | Ubuntu 24.04 | We write hive-gw@.service: Type=notify, WatchdogSec=3, Restart=always, RestartSec=0.5. |
| [cpp-httplib](https://github.com/yhirose/cpp-httplib) | The gateway's HTTP server and event feed | v0.72.0 (2026-12-18) | MIT | CPU only | Nothing in its code. We write the routes. Each open event stream holds one thread; the pool may grow to at least 32 by default. |

### The Hive bus on the desktop

All Hive programs on the desktop share one ROS 2 bus. The gateways put the robots' data on it. Shared perception, the agents and the recorders read from it. It is limited to the desktop itself, so a robot cannot see it and a new reader adds no Wi-Fi traffic.

**Where it runs:** Hive desktop, CPU, on 127.0.0.1, UDP ports from 17900.

**How it works**

1. Set the same three values on every Hive service: RMW_IMPLEMENTATION=rmw_fastrtps_cpp, ROS_DOMAIN_ID=42, ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST.
2. Keep robot data under the robot's namespace, for example /rover_01/.
3. Keep Hive's own topics under /hive/\<ns\>/ and /hive/world/.
4. Read sensor topics as best effort and keep only the newest messages.
5. Send world changes on /hive/world/changes: reliable, last 100 kept, each with a sequence number. A reader that missed some asks /hive/world/since.

**Rules**

- No robot is on this bus.
- The bus has no access check in version 1. The desktop holds team accounts only.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Domain | 42 |  |
| Ports | from 17900 (7400 + 250 x 42) | worked out |
| World changes kept | 100 |  |

**When something fails**

| If | Then |
| --- | --- |
| Someone outside the team gets a desktop account | The bus must get an access rule first. The project lead revisits this before the desktop is shared. |

**It is done when:** Every Hive program sees every robot's topics on domain 42, and no packet of the bus leaves the desktop.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Fast DDS](https://github.com/eProsima/Fast-DDS) | Carries the bus | 2.14.8 (package fastrtps in Jazzy) | Apache-2.0 | CPU only | Nothing in its code. On a desktop-only participant its transport setting is ignored. |
| [rmw_fastrtps_cpp](https://github.com/ros2/rmw_fastrtps) | Connects ROS 2 to Fast DDS | 8.4.6 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | Nothing in its code. Three environment values, the same for every Hive service. |

### MAVLink link to the drone

The drone's flight controller, PX4, speaks MAVLink, a small message format for drones. A MAVLink router on the drone's own computer passes these messages between the flight controller and Wi-Fi. The drone's gateway on the desktop connects to that router. It sends position targets and reads telemetry. The drone's camera images do not use this link; they come through its ROS 2 link.

**Where it runs:** Hive desktop, CPU, inside hive-gw@drone-01. The router runs on the drone's Raspberry Pi 5 and belongs to the drone's own software.

**How it works**

1. The flight controller sends MAVLink 2 over its serial port TELEM1 (UART1, pads T1 and R1) at 921600 baud to the Raspberry Pi 5. PX4 starts this port at 57600, so SER_TEL1_BAUD must be set.
2. The drone's own router listens on UDP port 14550.
3. The gateway connects with MAVSDK to udpout://10.42.0.13:14550, as ground station id 245, component 190. It sends heartbeats first, so the router learns where the desktop is.
4. Read the drone's failsafe settings. Refuse Offboard, the mode in which PX4 follows outside targets, if PX4 waits over 1.0 s after lost targets (COM_OF_LOSS_T), if its action then is not Land, or if its action on a lost radio remote is Return.
5. Send position targets at 20 Hz, only from the gateway's own control loop.
6. Send time requests at 10 Hz and watch the replies, to measure the link in both directions.
7. Stop sending targets after 0.7 s without a reply, and at once when PX4 reports a flight mode the gateway did not command.
8. Mark the drone lost after 1.0 s without telemetry. When the link is back, do not change the flight mode. The operator re-arms after landing.
9. Hold by sending the current position as the target. After 120 s from the first latch, stop the targets and command Land.
10. Stamp each incoming message with the desktop clock on arrival.
11. Put position with error and reset counter, height, landing state, flight mode and failsafe events on the drone's state feed (GET /v1/feed, port 8813), five times a second while it is armed. Its agent reads them there.

**Rules**

- Only the drone's gateway sends to port 14550.
- Only Hive sends ground station heartbeats in flight. QGroundControl is for the bench: disarmed, over USB, with the gateway stopped.
- Messages are not signed in version 1. PX4 1.18 signs every link or none, and the drone's own software would then need the key too.
- The gateway feeds the heartbeat. The agent never does.
- Never command PX4's Hold mode, and never call MAVSDK's Offboard stop, which does the same. In Hold mode PX4 no longer reacts to lost targets.
- Never answer PX4's own time requests, so PX4 does not get a second clock.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Address and port | 10.42.0.13:14550, UDP |  |
| Position targets | 20 Hz, about 1.56 kB/s | worked out |
| Time requests | 10 Hz | worked out |
| Link load | 0.1 to 0.2 Mbit/s | guess |
| Serial link on the drone | 921600 baud |  |
| Drone marked lost after | 1.0 s without telemetry | worked out |
| Targets stop after | 0.7 s without a time reply | guess |
| Longest hold | 120 s from the first latch |  |

**When something fails**

| If | Then |
| --- | --- |
| The failsafe settings do not fit | The gateway refuses Offboard and says why. PX4 1.18 as shipped does not fit, because a lost radio remote makes it fly back (Return). |
| No time reply for 0.7 s | The gateway stops sending targets, and PX4's own rule takes over. |
| A second ground station sends heartbeats | PX4 cannot tell them apart and would not notice that Hive is gone. So no second one is allowed. |

**It is done when:** The gateway gets telemetry and replies without a gap over 0.3 s, and the drone's settings are read and fit.

**Still open**

- The failsafe values have not been tried in the simulator yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [MAVSDK](https://github.com/mavlink/MAVSDK) | Connects to the drone, reads telemetry and settings, sends targets | 4.7.0, as the Python package `mavsdk` | BSD-3-Clause | CPU only | We write the control loop in the gateway and send targets through its MavlinkDirect plugin, not through its Offboard plugin. The Python package has no heartbeat watchdog, so test what the drone does when the gateway hangs. |
| [mavlink-router](https://github.com/mavlink-router/mavlink-router) | The drone's own router between the flight controller and Wi-Fi | Last tag v4 (2024-02-13); master still moves slowly (flag the maturity) | Apache-2.0 | The drone's own Raspberry Pi 5 | Hive changes nothing. The drone's builder sets a UDP server on 0.0.0.0:14550 and TcpServerPort=0. |
| [ARK-OS](https://github.com/ARK-Electronics/ARK-OS) | Example of a ready-made drone computer setup that ships this router with the right settings | v1.6.0 | MIT | An ARK companion board | Copy its router settings as a model. It is an example, not a choice. |
| [PX4 Autopilot](https://github.com/PX4/PX4-Autopilot) | The flight controller's firmware | v1.18.0 | BSD-3-Clause | Holybro Kakute H7 with a microSD card | Hive writes no parameter. The drone's builder sets them, and Hive only reads them. |
| [QGroundControl](https://github.com/mavlink/qgroundcontrol) | Setup and checks on the bench only | 5.1.5 (2026-10-01) | Apache-2.0 or GPL-3.0 | A laptop or desktop and a USB cable. No GPU. | Nothing in its code. Use it only with the drone disarmed, over USB, with the gateway stopped. |

## Between programs

### Link between Executive and agents

The Executive and the robots' agents run on the same desktop. They talk over plain HTTP, and each agent sends its news back on one open event stream (server-sent events). Every attempt has an id that the Executive picks. So the same goal sent twice counts once, and a lost answer can be asked for again. This link never crosses Wi-Fi and never carries a stop.

**Where it runs:** Hive desktop, CPU, 127.0.0.1 only: agents on 8801 (rover), 8802 (mule), 8803 (drone), 8804 reserved (station). The Executive is on 8788.

**How it works**

1. Send a goal: PUT /v1/attempts/{attempt_id}. The answer is 201 with "submitted", or "rejected" with a reason.
2. Same id and same content again: 200 with the stored record. Same id with other content: 409.
3. Follow GET /v1/events, one ordered stream: hello, status, proof, heartbeat, bye.
4. The agent sends a heartbeat every second: its mode, current attempt, skill states, yield state and model state.
5. The agent asks for help with the status input_required and a reason: retriable, unsure or awaiting_grant. The Executive replies with POST /v1/attempts/{id}/answer.
6. Give a shared resource with PUT /v1/grants/{grant_id}. Take it back with POST /v1/grants/{grant_id}/revoke.
7. Cancel with POST /v1/attempts/{id}/cancel. A 202 reply means "recorded", not "stopped".
8. After a lost connection, reconnect every second with Last-Event-ID, list the live attempts, then send PUT /v1/session.

**Rules**

- An attempt id is never used twice.
- A silent agent makes an attempt "unknown", never "failed".
- One live goal per robot. A second one is rejected as busy.
- The Executive always asks. An agent never calls back.
- A stop never uses this link.
- The agent's heartbeat says nothing about the robot's Wi-Fi. That comes from the gateway.
- A restarted agent reports its half-finished attempt and waits.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Heartbeat | every 1 s |  |
| Agent counts as silent after | 3 s | guess |
| Cancel recorded within | 1 s | worked out |
| Watchdog for a hung agent | 10 s, then a restart after 2 s | guess |

**When something fails**

| If | Then |
| --- | --- |
| An agent crashes | Its connection closes at once. The Executive marks agent_down and its attempts unknown. |
| An agent hangs | After 3 s without an event it is agent_silent. systemd restarts it after 10 s. |
| The Executive restarts | It reconnects, reads the live attempts and sends its session. It sends no goal again. |

**It is done when:** Each agent's stream is open, its last event is under 3 s old, and every attempt has one known state.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [FastAPI](https://github.com/fastapi/fastapi) | Serves each agent's requests and its event stream | 0.168.4 | MIT | CPU only, Python 3.12 | We write the ten routes and the event stream with its EventSourceResponse. Refuse a foreign Origin or Host. |
| [Uvicorn](https://github.com/Kludex/uvicorn) | Runs the FastAPI app, one worker per process | 0.58.0 | BSD-3-Clause | CPU only, Python 3.12 | Nothing in its code. Bind to 127.0.0.1 only. |
| [HTTPX](https://github.com/encode/httpx) | The Executive's client: sends requests and reads the streams | 0.29.0 | BSD-3-Clause | CPU only, Python 3.12 | We write one client per agent with a 3 s read timeout and a reconnect every second. |
| [httpx-sse](https://github.com/florimondmanca/httpx-sse) | Reads the event stream on the Executive's side (picked to fill a gap) | 0.4.3 | MIT | CPU only, Python 3.12 | Nothing in its code. |
| [Pydantic](https://github.com/pydantic/pydantic) | Checks every message against a strict schema | 2.14.3 | MIT | CPU only | We write the hive.goal, status, proof, heartbeat, grant and observe schemas, with extra="forbid". |
| [systemd](https://github.com/systemd/systemd) | Starts each agent and restarts one that hangs | The Ubuntu 24.04 system package | LGPL-2.1 or later. A system tool, not linked into Hive code | Ubuntu 24.04 | We write hive-agent@.service: Type=notify, WatchdogSec=10, Restart=on-failure, RestartSec=2, at most 3 starts in 300 s. |

### Browser to Hive link

The app has one address, served by a small web server called Caddy on the desktop. Caddy passes each request to the right Hive service. For real-robot missions and manual driving, the operator uses the desktop's own screen. A laptop can watch from elsewhere through an SSH tunnel, an encrypted connection that needs a desktop account.

**Where it runs:** Hive desktop, CPU, service hive-caddy on 127.0.0.1:8780. The tunnel enters on the campus port campus0, TCP 22.

**How it works**

1. Bind Caddy to 127.0.0.1:8780, HTTP/1.1, no TLS.
2. Send /api/exec/\* to the Executive (8788) and /api/composer/\* to the Composer (8789).
3. Send /api/gw/rover-01/\*, /api/gw/mule-01/\* and /api/gw/drone-01/\* to the gateways (8811, 8812, 8813).
4. Send all other /api/\* paths to the fleet service (8787).
5. Send /ws/door2 to the live feed server (8765) as a WebSocket. Serve /lichtblick/ as files.
6. Keep one event stream per browser in a SharedWorker, which all tabs share. This leaves connections free for short requests such as STOP.
7. From a laptop: ssh -N -L 8780:127.0.0.1:8780 with ServerAliveInterval=2 and ServerAliveCountMax=3, then open http://localhost:8780.

**Rules**

- Real-robot missions and all manual driving run at the desktop's own screen.
- A laptop never joins hive-lab. It uses a VT wired port during missions.
- Always write 127.0.0.1, never localhost, as a target in Caddy or the tunnel.
- Caddy's settings change only between missions. A reload leaves event streams open but closes the map WebSocket after 5 minutes. Leave grace_period unset: the manual says a set value can cut event streams.
- No camera feed as a plain web image stream. Each one would hold a connection.
- Each service refuses a request that comes from another website, and accepts only localhost or 127.0.0.1 as the address in the request.
- The app has no login. Access comes from the desktop account.
- Off campus, only the laptop runs the VT VPN, then the same tunnel.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Front door | 127.0.0.1:8780 |  |
| Connections a browser allows | 6 per address, shared by all tabs | checked |
| Dead tunnel noticed after | about 6 s (3 checks, 2 s apart) |  |
| No open app view | 10 s |  |
| One camera feed | 1 to 2 Mbit/s on the wired side, nothing on Wi-Fi | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The laptop or the tunnel dies | Both ends close within about 6 s. After 10 s with no open app view, the Executive suspends the mission and stops every robot through its gateway. |
| Caddy crashes | systemd restarts it after 0.5 s. The physical stops need no software. |

**It is done when:** The app opens at localhost:8780, port 8780 does not answer from campus, and a STOP request never waits behind other requests.

**Still open**

- Whether VT lets SSH in to the desktop from its wired ports and Wi-Fi.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Caddy](https://github.com/caddyserver/caddy) | The one front door; sends each path to its service | v2.11.9 | Apache-2.0 | CPU only | We write the Caddyfile: a bind line, the routes above, stream_close_delay 5m on the WebSocket route, and its admin port moved to a local socket file. |
| [OpenSSH](https://github.com/openssh/openssh-portable) | The tunnel from a laptop | The Ubuntu 24.04 system package | BSD-style | Laptop and desktop | Desktop: ClientAliveInterval 2, ClientAliveCountMax 3, keys only, team accounts only. Laptop: the command in the steps, plus ExitOnForwardFailure=yes. |
| [Foxglove SDK](https://github.com/foxglove/foxglove-sdk) | Sends live map and camera frames to the browser over a WebSocket | 0.34.0 | MIT | CPU only | Shared perception writes this server. It binds to 127.0.0.1:8765 and passes JPEG frames on unchanged. |
| [Lichtblick](https://github.com/lichtblick-suite/lichtblick) | Viewer for recordings and live feeds, served as files | 1.32.1 | MPL-2.0 | A browser | Nothing in its code. We place its web files under /opt/hive/www. |
| [systemd](https://github.com/systemd/systemd) | Restarts Caddy if it crashes | The Ubuntu 24.04 system package | LGPL-2.1 or later. A system tool, not linked into Hive code | Ubuntu 24.04 | We write hive-caddy.service: Restart=always, RestartSec=0.5. |

### Path to the campus AI models

The AI models run at Virginia Tech's computing center (ARC) or at an AI company. Only the desktop calls them, over its campus port. One key allows only a limited number of calls at once, so each Hive program has a fixed share. If the internet fails, there is no backup model: the agents and the mission wait.

**Where it runs:** Hive desktop, CPU: port campus0, inside each agent and the Executive. The models run at ARC or at a vendor.

**How it works**

1. Connect the desktop port campus0 to a registered VT wired port. It is the only way out. The desktop runs no VPN.
2. systemd hands the key to each service that calls models, as a protected file (LoadCredential=arc).
3. Before a call, the program takes one of its 4 places, and one of its 2 places for that model.
4. Send the request to llm-api.arc.vt.edu, port 443.
5. Stream the answer when it may be longer than 8,000 tokens. Otherwise ARC refuses it with error 413.
6. Give the places back when the answer is complete.

**Rules**

- Robots never reach the internet.
- The key belongs to the project lead. It is never shared, never in the repo and never in an environment variable.
- The services use the project lead's key only while the project lead runs the session.
- No backup model and no second key.
- The list of allowed sites is written down but not enforced in version 1.
- The address for HokieAI calls is the Endpoint URL shown in the project lead's HokieAI API project. The web page itself is hokie.ai.vt.edu.
- Picked to fill a gap: no paid vendor in version 1's main path. The one outside service is Google's Gemini Robotics-ER 2, only when asked for and only after the consent is recorded.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Calls at once | 4 per caller, 16 in total, of ARC's 20 |  |
| Calls at once on one model | 2 per caller, 8 in total, of ARC's 10 |  |
| Longest answer without streaming | 8,000 tokens | checked |
| Agent counts as quiet after | 3 min without a complete answer |  |

**When something fails**

| If | Then |
| --- | --- |
| ARC answers "too many requests" (429) | The share per program goes down. |
| The internet or ARC fails | The agent waits 3 minutes, asks once more, then holds and reports. A silent planner is asked once more too, then the mission is suspended. |

**It is done when:** Three agents and the planner can all call one model at the same time without a "too many requests" answer.

**Still open**

- Whether the ARC API answers from outside the VT network. It matters only for laptops.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| ARC LLM API | Virginia Tech's model service, in the OpenAI format | Live service | A VT service. Each model has its own license. | A personal key | Nothing |
| [HTTPX](https://github.com/encode/httpx) | Sends the model calls | 0.29.0 | BSD-3-Clause | CPU only, Python 3.12 | We wrap each call in two asyncio semaphores: 4 in flight in total and 2 per model. |
| [systemd](https://github.com/systemd/systemd) | Hands the key to the services without putting it in the environment | The Ubuntu 24.04 system package | LGPL-2.1 or later. A system tool, not linked into Hive code | Ubuntu 24.04 | We add LoadCredential=arc:\<key file\> to the units that call models. |

## Rules

### One clock for everything

Hive compares times from different robots all the time, for example to match a camera image with a robot's position. So all computers must share one clock. The standard service chrony does this. The desktop gives out time only after its own clock is right, because a wrong clock shared by all is worse than none.

**Where it runs:** Hive desktop: chronyd on 10.42.0.1, UDP port 123. On each robot: its own chrony, part of the robot's own software.

**How it works**

1. The desktop syncs to ntp-1.vt.edu, ntp-2, ntp-3 and ntp-4. With four servers, one bad server is out-voted.
2. hive-clock-ready waits for the first sync (chronyc waitsync 60 0.050 0 1).
3. hive-chrony-serve checks again with no time limit until the desktop is within 50 ms, then runs chronyc allow 10.42.0.0/24.
4. Each robot's own chrony asks 10.42.0.1 every 8 to 32 s, in interleaved mode (xleave).
5. The robot drops any time sample with a round trip over 40 ms.
6. A clock may jump only at boot (makestep 1.0 3). Later it only speeds up or slows down.
7. If campus time is lost, the desktop keeps serving its own time (local stratum 10), so the robots still agree with it.
8. Each robot stamps every sensor message at capture time with this clock.

**Rules**

- No time is served before the desktop itself is synced, also after a restart of chrony.
- The desktop never sleeps.
- The browser never compares its own clock with a time stamp. The desktop sends the age instead.
- While a robot is armed, never restart chrony, never run chronyc makestep, and never suspend the desktop. Each could make the clock jump.
- The rover's wrist camera driver starts after the clock is right, because it works out its time shift only once.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Desktop sync needed before it serves | within 50 ms | worked out |
| Robot asks for time | every 8 to 32 s | checked |
| Published accuracy | 95% of nodes within 1.6 ms on a light 5 GHz link |  |

**When something fails**

| If | Then |
| --- | --- |
| The campus link drops during a mission | The robots keep agreeing with the desktop. |
| The desktop starts without a campus link | It serves no time, and no robot can be armed. |

**It is done when:** The desktop is synced and serving, and chronyc clients on the desktop shows every robot asking for time.

**Still open**

- The real clock error over the lab's Wi-Fi has not been measured.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [chrony](https://github.com/mlichvar/chrony) | Keeps the desktop and the robots on one time | 4.5-1ubuntu4 (Ubuntu 24.04) | GPL-2.0. A system service, not linked into Hive code | Any Linux | We write the desktop's chrony.conf (bindaddress 10.42.0.1, cmdport 0, local stratum 10 distance 0.2). We give the robot's builder the text of the robot's chrony.conf (maxdistance 0.25). |
| [chrony maxdelay](https://github.com/mlichvar/chrony) | Filter: a time sample with a round trip over 40 ms is thrown away | 4.5-1ubuntu4 (Ubuntu 24.04) | GPL-2.0. A system service, not linked into Hive code | Any Linux | One value in the robot's chrony.conf: maxdelay 0.04. Tune it after the first Wi-Fi test. |
| [systemd](https://github.com/systemd/systemd) | Runs the two start services that hold back the time until it is right | The Ubuntu 24.04 system package | LGPL-2.1 or later. A system tool, not linked into Hive code | Ubuntu 24.04 | We write hive-clock-ready.service and hive-chrony-serve.service. |

### Is the robot's clock right?

A robot with a wrong clock stamps its data wrongly, and it may refuse every command. So the gateway measures each robot's clock itself instead of trusting a report. It asks a node on the robot a harmless question and reads the time stamp on the reply. The answer decides only whether the robot may be armed. It does not stop a running mission.

**Where it runs:** Hive desktop, CPU, inside each gateway, from its robot-side context.

**How it works**

1. Every 5 s, call get_parameters with an empty list about 10 times on one node of the robot.
2. For each reply, note the send time, the receive time and the reply's source_timestamp, which the robot's clock wrote.
3. Keep the call with the shortest round trip. Accept it only under 40 ms.
4. Offset = the robot's stamp minus the middle of send and receive. Bound = size of the offset plus half the round trip.
5. SYNCED: the bound is under 20 ms. DEGRADED: the bound is 20 ms or more, or a message arrives with a stamp later than its arrival time.
6. UNKNOWN: no accepted call for 15 s.
7. Beside this, watch every stream: receive time minus stamp, smallest value per 30 s. A jump over 10 ms or a negative value gives a warning and blocks arming.

**Rules**

- Arming is refused unless the desktop is synced and the robot is SYNCED.
- The limit applies to the bound, never to the offset alone.
- UNKNOWN is its own state. It does not mean the clock is wrong.
- A simulated robot passes as "sim", never as "synced".
- Picked to fill a gap: the second time source is a simple time request (ICMP timestamp) from the desktop to each robot, for 30 minutes. It adds nothing to the robot, but it reads only to 1 ms and crosses the same Wi-Fi.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Limit for arming | bound under 20 ms |  |
| Round trip accepted | under 40 ms | guess |
| UNKNOWN after | 15 s without an accepted call | guess |
| Clock error that blocks every command | 0.2 s, on robots with the Husarion command switch | checked |
| Free-running clock stays within 20 ms | about 11 min | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The clock goes bad during a mission | The mission goes on. The next arming is refused. |
| Wi-Fi is too slow for a good sample | The state becomes UNKNOWN and arming is refused. |

**It is done when:** Each robot shows SYNCED, DEGRADED or UNKNOWN, based on a sample under 15 s old.

**Still open**

- Whether the 20 ms limit is right needs a test against a second time source.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [rmw_fastrtps_cpp](https://github.com/ros2/rmw_fastrtps) | Puts the robot's time stamp on each service reply | 8.4.6 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | Nothing in its code. We write the probe that reads source_timestamp. |
| [Shortest-round-trip filter (clock probe)](https://github.com/ros2/rmw_fastrtps) | Filter: keeps the call with the shortest round trip of about 10, and rejects 40 ms or more | 8.4.6 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | The team writes this filter in the gateway. It rests on the reply stamp from this package. |
| [Stamp-jump monitor](https://github.com/ros2/rmw_fastrtps) | Filter: smallest delay per 30 s window for each stream; flags a jump over 10 ms or a stamp from the future | 8.4.6 (Jazzy) | Apache-2.0 | ROS 2 Jazzy, CPU only | The team writes this filter in shared perception's stream receiver. |
| [chrony](https://github.com/mlichvar/chrony) | chronyc clients shows whether a robot asks for time at all | 4.5-1ubuntu4 (Ubuntu 24.04) | GPL-2.0. A system service, not linked into Hive code | Any Linux | Nothing. It is a command on the desktop. |

### Who may talk to what

A plain ROS 2 robot obeys anyone who can reach it. So Hive decides who can reach what. The access point keeps strangers and other robots away. The desktop's firewall lets each robot use only its own address and ports, and lets only the gateways send to robots. Nothing is installed on a robot for this, so there is no encryption above the Wi-Fi itself.

**Where it runs:** Hive desktop: the kernel firewall, file /etc/nftables.conf. The access point does layer 2.

**How it works**

1. Layer 1: written permission from VT for the access point.
2. Layer 2: a closed WPA3 network, one password per robot tied to its MAC, and no traffic between robots.
3. Layer 3: the desktop firewall accepts a robot only with its own MAC and IP, and only for clock, address requests, ping and its own ROS ports.
4. Robot ports: rover UDP 10150 to 10399, mule 10400 to 10649, drone 10650 to 10899.
5. Layer 3, outgoing: only the gateway user may send to 10.42.0.0/24. Team members may also log in to a robot over SSH. The program that polls the access point runs as the gateway user.
6. Layer 4: a different ROS domain for each robot, so one gateway cannot match another robot.
7. Layer 5: only Hive's services and team members may open the local app ports (8765, 8780, 8787 to 8789, 8801 to 8804, 8811 to 8814).
8. From campus: SSH, only from known address ranges, only with a key, only team accounts. Ping is allowed at 5 per second. Nothing else.
9. Forwarding is off (net.ipv4.ip_forward=0), IPv6 is off on robot0, and packets with a false sender address are dropped (rp_filter=1). So no robot reaches campus or the internet.
10. The simulated robots run in hive-twin.target, which cannot run at the same time as the real hive.target. They use the same ROS domains as the real robots, 11, 12 and 13, so the same programs and settings are tested.
11. After every install, run ss -ltnup and look for a program that listens on all addresses.

**Rules**

- Robots never command each other.
- A robot's only writer is its own gateway.
- Hive's services never open SSH to a robot. Only people do.
- The real system and the simulation never run at the same time.
- Every program listens on 127.0.0.1 or 10.42.0.1. Anything else is a bug, except Fast DDS's own ports, which the firewall covers.
- Any program on the desktop can still reach the Hive bus. This is accepted for version 1, because the desktop holds team accounts only.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Robot ROS ports | rover 10150-10399, mule 10400-10649, drone 10650-10899 | worked out |
| Ping from a robot | at most 5 per second | worked out |
| Drafted rule file | loads without error in nftables 1.0.9 (Ubuntu 24.04), with stand-in addresses |  |

**When something fails**

| If | Then |
| --- | --- |
| A stranger joins with a stolen password | The password works only from its own MAC. With both, the stranger can stand in for that one robot while it is off. This is accepted for version 1. |
| Isolation on the access point fails | Someone already on the network could command a robot directly. The isolation test must pass first. |
| Someone jams the radio | Nothing here stops it. The link-loss rules act. |

**It is done when:** A laptop with a robot's password but another MAC cannot join, and a desktop program that is not a gateway cannot reach a robot.

**Still open**

- The address ranges for the wired ports, the building Wi-Fi and the VPN must come from NI&S.
- The rules load, but whether they block what they should is not tested.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [nftables](https://git.netfilter.org/nftables/) | Filter: drops every packet that is not on the list, in and out | 1.0.9-1build1 (Ubuntu 24.04) | GPL-2.0. A system tool, not linked into Hive code | Ubuntu 24.04 | We write /etc/nftables.conf: a set of MAC and IP pairs per robot, drop by default, no forwarding, and rules by user account (meta skuid). |
| [Access point client isolation (ap_isolate)](https://w1.fi/cgit/hostap/) | Filter: drops frames from one robot to another | The one inside OpenWrt 25.12.7 | BSD-3-Clause | Runs on the access point | Set option isolate 1 in the OpenWrt wireless file. |
| [systemd](https://github.com/systemd/systemd) | Keeps the simulated and the real system from running together | The Ubuntu 24.04 system package | LGPL-2.1 or later. A system tool, not linked into Hive code | Ubuntu 24.04 | We write hive-twin.target with Conflicts=hive.target. |
| [ss](https://git.kernel.org/pub/scm/network/iproute2/iproute2.git) | Lists every program that listens on the desktop | The Ubuntu 24.04 system package (iproute2) | GPL-2.0. A system tool, not linked into Hive code | Ubuntu 24.04 | Nothing |
