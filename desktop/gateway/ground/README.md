# Bridge to rover and mule

A ROS 2 package, `hive_gateway`. One process for each robot: it joins the robot's own network, copies the listed topics to the desktop, and passes on the robot's commands.

- **Rover:** domain 11, address 127.0.0.1:8811. **Mule:** domain 12, address 127.0.0.1:8812.
- **What may cross:** [`topics.json`](../../../contracts/gateway/topics.json) and nothing else.
- **Rules for every bridge:** [the README one folder up](../README.md).

What to build is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s1
