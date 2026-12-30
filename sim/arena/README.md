# The room

The room in Gazebo Harmonic: floor, four walls, the taped home square (2.0 m), the taped spot where the drone starts and lands (1.0 m), one red box and five gray boxes.

```
ros2 run hive_sim_arena make_room --seed 7 --out <folder>
```

This writes `hive_arena.sdf` (the world) and `room.json` (the places of the six boxes). The same seed always gives the same two files.

World frame: x forward, y left, z up, zero in the middle of the home square. All places and sizes are named values at the top of `hive_sim_arena/rooms.py` and `hive_sim_arena/world.py`. The ones marked "guess" wait for the real room.

## Start

```
ros2 launch hive_sim_arena room.launch.py seed:=7 gui:=false
```

This builds the room, starts Gazebo with it and passes on Gazebo's clock. The robots come from their own start files, in a second terminal: `ros2 launch mule_bringup mule.launch.py sim:=true controller_domain:=11`. `domain` is the ROS domain of the Gazebo server (default `11`), `folder` is where the two files go (default: a new temporary folder).

With its window (`gui:=true`) it has been run only as a part of `everything.launch.py`, see [`sim/bringup`](../bringup/).

## Rules for the boxes

A box may stand anywhere on the floor inside the walls. Only its distances count: centers are at least 0.65 m apart, and a box is at least 0.5 m from the walls, the home square and the drone's spot. Rover and mule start inside the home square. Boxes may stand in a row.

Nothing keeps a way free for a robot. Worked out for the rooms 1 to 200, with the robots at their start places: from its start the rover always finds a way to at least one side of the red box, in 151 rooms to all four, in the worst one to only one. For this the rover was a disc of 0.35 m radius, as much as its wheels need for a turn, and a side counts when the disc gets to the place 0.506 m straight before it, where the arm can pick.

## Colors

In a gray picture made from a color picture (0.299 red + 0.587 green + 0.114 blue), every face of a gray box is as bright as the same face of the red box, within 2 of 255. Don't use Gazebo's own gray format `L8`: it takes only the red channel, so the red box is five times brighter there.

## Test

`tools/test-ros.sh hive_sim_arena` measures 200 rooms in the written files and compares simulated pictures of a red and a gray box. It also tries the topic check on a pretend robot, and with a stand-in for Gazebo whether the launch file removes its temporary folder and what the reader of the true places understands. `test_simulation.py` checks with small stand-in programs that the tests end everything they have started. `test_driving.py` starts Gazebo with the simulated mule and measures it with the true places: it stands, drives a square, stands still within 1.0 s after the last command (1.3 s in a turn) and stops before a wall. `test_wheel_board.py` tests the lock of the wheels, first alone and then on the simulated mule. `test_mule_topics.py` holds the topics of the standing mule against `contracts/gateway/topics.json`. It must end with `0 errors, 0 failures`.

| Test | ROS domain |
|---|---|
| `test_colors.py` | 81 |
| `test_topic_check.py` | 83 |
| `test_room_launch.py` | 84 |
| `test_driving.py` | 97 |
| `test_mule_topics.py` | 75 for Gazebo and the controllers, 98 for the mule |
| `test_wheel_board.py` | 100 |

The mule drives at most 0.4 m/s straight and turns at most 1.0 rad/s on the spot. Told to do both at once it does about 0.24 m/s and 0.6 rad/s, because no wheel turns faster than 4.97 rad/s (`site/notes/software/mule.md`).

## True places

`hive_sim_arena.true_places` reads where Gazebo really has the boxes and robots. Only the tests, the scorer and the rover's grip helper may use it, never a program of a robot.

```python
with TruePlaces(env={"GZ_PARTITION": "..."}) as truth:
    place = truth.of("red_box")  # x_m, y_m, z_m, yaw_rad, tilt_rad in the world. None: not there yet
```

A box may lie on any of its six sides: its tilt counts from the nearest side, and its yaw is the direction of a side that points sideways. When Gazebo's program that tells the places has ended, `of` raises an error and does not give the last place again.

## Wheel board

`hive_sim_arena/wheel_board.py` stands in for the wheel board of rover and mule. Their launch files start it only with `sim:=true`, between the obstacle stop and the wheel controller. How to re-arm and how to press the button is in the [README of the simulation](../README.md#the-wheels-start-locked).

Its rules come from `site/notes/software/rover.md` and `mule.md`: it opens only when the button is out for 0.5 s, the last speed command is zero or older than 0.5 s (then the wheel controller asks for zero by itself), and the wheel data is at most 0.2 s old and shows every wheel under 0.05 rad/s.

## Topic check

`hive_sim_arena.topic_check` compares one running robot with `contracts/gateway/topics.json`: name, type, delivery setting and rate. The tests of all three robots use it:

```python
frames = ["mule_01/base_link", "mule_01/fl_wheel"]
results = check_topics(topics_file, "mule_01", domain, frames, skip={"scan": "no LiDAR here"})
assert not [row for row in results if row[1] == "wrong"]
```

- It prints every row, the skipped ones with the reason. A name in `skip` that is not in the list is an error.
- `delivery` instead of `ok` or `silent`: the row is right, but a sender has another delivery setting (best effort, reliable, transient local) than the row says. A test decides whether it knows that sender. How many messages a sender keeps is not checked, ROS does not tell it over the network.
- Rates are measured in simulation time from the time stamps and may be 10 % off (our guess). In `tf` each frame counts alone, in diagnostics each driver.
- `frames` are the child frames that have to come in `tf`. A missing one makes the row wrong.
- A topic that is silent at the start or the end of the measurement is wrong, whatever its rate was before.
- Rows without a rate: a topic whose last message is kept for late listeners (`tf_static`, `robot_description`) must give one, otherwise it is wrong. A topic that speaks only on a change (`collision_monitor_state`) is `silent` when nothing came: a sender with the right type is there, but nobody has seen a message. That is not a failure and not an `ok`.
- For rows that the desktop sends, it checks that the robot listens, not the rate.
- Exactly one program may send `/clock` in the domain. With none or two the check stops with an error that names them, because two clocks make a healthy robot look wrong.
