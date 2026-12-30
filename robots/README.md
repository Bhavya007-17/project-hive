# Robots

The software on each robot's own computer, as a bought robot would come with. Hive adds no code of its own here.

| Folder | Runs on | ROS domain |
| --- | --- | --- |
| [drone](drone) | Raspberry Pi 5 and the flight controller | 13 |
| [rover](rover) | NVIDIA Jetson | 11 |
| [mule](mule) | Raspberry Pi 4 | 12 |

- `<robot>_description` is the robot model, the simulation uses it too
- `<robot>_bringup` starts everything on the robot
- Topics that leave a robot are in [topics.json](../contracts/gateway/topics.json)
- Every robot stops by itself when commands stop, without Hive
- Use released packages. Write code only where none does the job
- Test: `tools/test-ros.sh <package>`
