# The demo room

The room of the demo in Gazebo Harmonic: floor, four walls, the home square (2.0 m), the blue landing pad (1.0 m), one red box and five gray boxes.

```
ros2 run hive_sim_arena make_room --seed 7 --out <folder>
```

This writes `hive_arena.sdf` (the world) and `room.json` (the places of the six boxes). The same seed always gives the same two files.

World frame: x forward, y left, z up, zero in the middle of the home square. All places and sizes are named values at the top of `hive_sim_arena/rooms.py` and `hive_sim_arena/world.py`. The ones marked "guess" wait for the real room.

## Rules for the boxes

- Centers are at least 0.65 m apart, and a box is at least 0.5 m from the walls, the home square, the pad, and the rover at its parking spot and at the handoff place.
- No three boxes stand in one line within 0.10 m with gaps that are equal within 0.10 m.
- The drone sees all boxes and the parking spot in one picture from (1.0, 0, 2.25), and each box is at least 12 pixels wide.
- The straight way from the rover's parking spot to the red box is free.

## Colors

In a gray picture made from a color picture (0.299 red + 0.587 green + 0.114 blue), every face of a gray box is as bright as the same face of the red box, within 2 of 255. Don't use Gazebo's own gray format `L8`: it takes only the red channel, so the red box is five times brighter there.

## Test

`tools/test-ros.sh hive_sim_arena` measures 200 rooms in the written files and compares simulated pictures of a red and a gray box. It must end with `0 errors, 0 failures`.

| Test | ROS domain |
|---|---|
| `test_colors.py` | 81 |
