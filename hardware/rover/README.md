# Rover hardware

A four-wheel base with a four-joint arm and a gripper that picks a 127 mm box off the floor.

| Folder | What is in it |
|---|---|
| `base/` | Frame, decks, electronics bay, LiDAR bracket |
| `arm/` | The four joints with links, gears and encoders. J2 and J3 have worm gears |
| `gripper/` | The gripper and the wrist camera mount |
| `mounts/` | Mounts for the electronics of the rover and the mule |
| `wiring/` | Power, stop circuit, signals and wire list |

The wheel modules are in [`../mule/wheel-module/`](../mule/).

Jobs, parts and screw holes: https://bhavya007-17.github.io/project-hive/#rover
Fusion: `ROVER / 00_Master / Hive_R3_Master` for the base and the sizes of the arm and the gripper. `ROVER / Hive_650` is an older arm that we do not build.
