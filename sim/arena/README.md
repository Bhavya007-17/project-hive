# The demo room

The room of the demo in Gazebo Harmonic: floor, four walls, the taped home square (2.0 m), the taped spot where the drone starts and lands (1.0 m), one red box and five gray boxes.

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

- Centers are at least 0.65 m apart, and a box is at least 0.5 m from the walls, the home square, the drone's spot, and the rover at its parking spot and at the handoff place.
- No three boxes stand in one line within 0.10 m with gaps that are equal within 0.10 m.
- The drone sees all boxes and the parking spot in one picture from (1.0, 0, 2.25), and each box is at least 12 pixels wide.
- The rover cannot turn the hand of its arm, so it has to stand square to a side of the box. Its ways are free, with 0.16 m on each side of the rover: from the parking spot straight toward the red box, from 0.80 m before the box to the place 0.75 m straight before a side of it, from there up to the box and back to the parking spot. Where two sides look nearly the same from the parking spot, this holds for both. Its obstacle stop reaches 0.05 m beyond its side and 0.006 m more when the rover is turned a little, and 0.10 m is for driving beside its lane. The simulated rover drove at most 0.076 m beside it (measured in 8 drives in 6 rooms). Worked out for 200 rooms, not measured, it is at most 0.094 m.
- These lanes do not keep the rover's wider stop zone for turning free, which reaches 0.4 m from its middle. A test in `sim/rover` drives all ways of 200 rooms by calculation, and no box gets into a zone.

## Colors

In a gray picture made from a color picture (0.299 red + 0.587 green + 0.114 blue), every face of a gray box is as bright as the same face of the red box, within 2 of 255. Don't use Gazebo's own gray format `L8`: it takes only the red channel, so the red box is five times brighter there.

## Test

`tools/test-ros.sh hive_sim_arena` measures 200 rooms in the written files and compares simulated pictures of a red and a gray box. It also tries the topic check on a pretend robot, and with a stand-in for Gazebo whether the launch file removes its temporary folder and what the reader of the true places understands. `test_simulation.py` checks with small stand-in programs that the tests end everything they have started. `test_driving.py` starts Gazebo with the simulated mule and measures it with the true places: it stands, drives a square, stands still within 1.0 s after the last command (1.3 s in a turn) and stops before a wall. `test_mule_topics.py` holds the topics of the standing mule against `contracts/gateway/topics.json`. It must end with `0 errors, 0 failures`.

| Test | ROS domain |
|---|---|
| `test_colors.py` | 81 |
| `test_topic_check.py` | 83 |
| `test_room_launch.py` | 84 |
| `test_driving.py` | 97 |
| `test_mule_topics.py` | 75 for Gazebo and the controllers, 98 for the mule |

## True places

`hive_sim_arena.true_places` reads where Gazebo really has the boxes and robots. Only the tests, the scorer and the rover's grip helper may use it, never a program of a robot.

```python
with TruePlaces(env={"GZ_PARTITION": "..."}) as truth:
    place = truth.of("red_box")  # x_m, y_m, z_m, yaw_rad, tilt_rad in the world. None: not there yet
```

A box may lie on any of its six sides: its tilt counts from the nearest side, and its yaw is the direction of a side that points sideways. When Gazebo's program that tells the places has ended, `of` raises an error and does not give the last place again.

## The mule's two trips

Two programs, in the mule's ROS domain, while the simulated mule runs. Each drives only by the mule's own sensors and ends with exit code 0 only when these confirm the place.

```
ROS_DOMAIN_ID=12 ros2 run hive_sim_arena mule_to_rover
ROS_DOMAIN_ID=12 ros2 run hive_sim_arena mule_home
```

- `mule_to_rover`: from the start place straight to the rover at the handoff place. The mule stops 0.30 m before it, measures the gap with its LiDAR, goes on at 0.04 m/s and measures again, until the gap between deck and rover is 0.07 m (0.01 m more or less).
- `mule_home`: backward at 0.1 m/s to the place where the mule started.
- The rover looks at the mule. The mule's LiDAR sees the flat front of the rover's frame, 0.109 m over the floor. Nothing of the rover reaches farther to the front, except the LiDAR above the mule's deck.

## Topic check

`hive_sim_arena.topic_check` compares one running robot with `contracts/gateway/topics.json`: name, type and rate. The tests of all three robots use it:

```python
frames = ["mule_01/base_link", "mule_01/fl_wheel"]
results = check_topics(topics_file, "mule_01", domain, frames, skip={"base/state": "no wheel board"})
assert not [row for row in results if row[1] == "wrong"]
```

- It prints every row, the skipped ones with the reason. A name in `skip` that is not in the list is an error.
- Rates are measured in simulation time from the time stamps and may be 10 % off (our guess). In `tf` each frame counts alone, in diagnostics each driver.
- `frames` are the child frames that have to come in `tf`. A missing one makes the row wrong.
- A topic that is silent at the start or the end of the measurement is wrong, whatever its rate was before.
- Rows without a rate: a topic whose last message is kept for late listeners (`tf_static`, `robot_description`) must give one, otherwise it is wrong. A topic that speaks only on a change (`collision_monitor_state`) is `silent` when nothing came: a sender with the right type is there, but nobody has seen a message. That is not a failure and not an `ok`.
- For rows that the desktop sends, it checks that the robot listens, not the rate.
- Exactly one program may send `/clock` in the domain. With none or two the check stops with an error that names them, because two clocks make a healthy robot look wrong.
