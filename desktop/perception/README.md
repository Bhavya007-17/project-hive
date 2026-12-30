# Shared perception

One map of what all robots see.

| Folder | What it does | Who |
| --- | --- | --- |
| [world](world) | Remembers what the robots saw | [Allison Z.](https://bhavya007-17.github.io/project-hive/#tasks/s4) |
| [filters](filters) | Finds the red box in pictures | [Aryan P.](https://bhavya007-17.github.io/project-hive/#tasks/s8) |
| [map](map) | Sends the map to the app | [Shaashwat M.](https://bhavya007-17.github.io/project-hive/#tasks/s11) |
| not there yet | Puts all robots on one map and ties red to a box | [Open, nobody has it yet](https://bhavya007-17.github.io/project-hive/#tasks/s12) |

- Flowchart: [Shared perception](https://bhavya007-17.github.io/project-hive/#software/perception)
- Test: `uv run pytest desktop/perception`
- Formats: [contracts/perception](../../contracts/perception)

Rules:

- Only something a robot saw changes the map. A sent command changes nothing
- Every fact keeps who saw it, when and from where. "Red" stays when the rover sees the same box in gray
- Every answer says how old it is
- No printed markers on robots or boxes
