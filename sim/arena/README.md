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

## Test

`tools/test-ros.sh hive_sim_arena` measures 200 rooms in the written files. It must end with `0 errors, 0 failures`.
