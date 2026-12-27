# Shared perception

One picture of the world that every robot and the Executive read: objects, robots, places, how they relate, and who saw what when.

| Folder | What it does |
|---|---|
| `world/` | The world store: takes observations, decides which belong to the same object, answers questions |
| `filters/` | Finds things in pictures and point clouds with plain filters: red and box-sized groups |
| `map/` | The live map: sends the boxes, the robots and the pictures to the 3D map in the app |

- **Pages:** [`../../contracts/perception/`](../../contracts/perception/) and the ROS messages in it.
- **Starts from:** [OpenCV](https://github.com/opencv/opencv) 4.11.0 (Apache-2.0, the newest that works with NumPy 1), [Open3D](https://github.com/isl-org/Open3D) 0.20.0 (MIT), [NumPy](https://github.com/numpy/numpy) 1.26.4 (BSD-3-Clause), [Foxglove SDK](https://github.com/foxglove/foxglove-sdk) 0.34.0 (MIT) for the live map, SQLite.

## Rules

- The world changes only when something was observed. A sent command changes nothing.
- Every fact keeps who saw it, when, and from where. "Red" from the drone stays when the rover later sees the same box in gray.
- An answer says how old it is. An old fact is never handed out as a fresh one.
- No printed markers on robots or boxes.

## Test

`uv run pytest desktop/perception`.
