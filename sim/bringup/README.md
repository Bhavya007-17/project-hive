# Start and scorer of the simulation

## Scorer

`hive_sim_bringup.scorer` says whether the red box is delivered. `score(track)` takes the true positions of at least the last second and returns four checks. The box is delivered when all four are ok:

| Check | Rule |
|---|---|
| Box in the home square | the middle of the box is inside |
| Box on the mule's deck | gap at most 0.03 m, at least 90 % of the box over the deck |
| Box stands still, mule stands still | below 0.005 m/s and 0.017 rad/s for the last 1.0 s |

- The rules are the checks `in_zone`, `on` and `still` of `contracts/executive/lists.json` with the start values of their margins. A test compares the numbers.
- A missing position or a track that is too short is an error.
- The scorer uses the simulator's true positions. No robot program may read its output.

Not here yet: the program that reads the positions from Gazebo, and the launch file for everything. The rules were tested on made-up positions only.

## Test

`tools/test-ros.sh hive_sim_bringup`. It must end with `0 errors, 0 failures`.
