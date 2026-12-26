# Arm joints 1 to 3

Finish the three big joints of the arm in Fusion, so we can print them and order the parts.

Bhavya assigned this to John. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m1

## Steps

1. **Poses:** Build a simple skeleton of the arm and check that it reaches everything.
   - Make your own file in the HIVE project. Sizes: `ROVER / 00_Master / Hive_R3_Master`. If a size differs, use this page
   - The arm in there is only a list of parameters, so draw the bodies new. Don't copy the arm in `Hive_650`
   - Draw joints J1 to J4 as axes, the two links and the box
   - Move it to the floor pick, to the mule's deck 50, 70 and 95 mm away, and folded behind the LiDAR (parking pose)
   - Put the joint angles of each pose in a table. The elbow stays between 97° and 150°
2. **Turntable:** Model the turntable and the belt drive that spins the arm (joint 1).
   - You need the turret plate, its bearings, the belt drive and the motor
   - It sits 162.5 mm from the rover's left face
3. **Shoulder and elbow:** Model the housings for the two worm gear sets and their bearings (joints 2 and 3).
   - The distance between worm and wheel decides if the gear runs or jams, so put a tolerance on it
   - Hold the worm shaft with a bearing at each end
4. **Links:** Model both links, the elbow's crank and rod, and the rod that keeps the gripper level.
   - Shoulder to elbow is 175 mm, elbow to wrist 250 mm. The rod that turns the elbow is 175 mm and starts at the base
   - Your part ends at the wrist flange. Everything after it is Alex's
5. **Motors and sensors:** Add mounts for the motors, the angle sensors and the end switches.
   - Each angle sensor sits on the output shaft, not on the motor
   - Make the screw holes parameters. Anna is still picking the exact parts
6. **Strength and clashes:** Check that the joints are strong enough and that nothing hits anything.
   - Give every body its real material and read the weight of each link
   - Work out the torque at J1 to J3 at the longest reach, with the box. Do J1 early: Anna needs it before January 9
   - Write it next to what the motor and the gear can give
   - Run Fusion's interference check in every pose
   - Export the files, list every bearing, screw and gear with its part number, and write the README

## What I need from you

- Your parts, in the HIVE Fusion project
- STEP files and drawings on GitHub
- A list of the gears, belt, shafts, bearings, screws and inserts, with part numbers

## Links

- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Links | 175 mm shoulder to elbow, 250 mm elbow to wrist |
| Reach | at most 411 mm, straight from the shoulder J2 to the wrist flange |
| Shoulder J2 | 20 mm in front of the axis of J1, 240 mm above the floor |
| Floor pick | flange 363 mm from the axis of J1 and 197 mm high. Reach 346 mm |
| Place on the deck, gap 50 mm | flange 342 mm from the axis of J1 and 415 mm high. Reach 366 mm |
| Release above the deck | flange 425 mm high. Reach 371 mm at a gap of 50 mm, 389 mm at 70 mm, 411 mm at 95 mm |
| Worm and wheel | 40:1, module 1.5, axes 42.5 mm apart. Worm bore 10 H7, wheel bore 12 H7 |
| Motors of J1 to J3, our first idea | NEMA 17, 42.3 mm square, 48 mm long, shaft Ø5 mm, four M3 holes on a 31 mm square |
| Belt of J1 | HTD 3M. J1 is 162.5 mm from the rover's left face |

## Sizes for each part

- [Arm poses and joint angles in the CAD](../../../docs/notes/rover.md#arm-poses-and-joint-angles-in-the-cad)
- [Arm links, crank, rod and leveling linkage](../../../docs/notes/rover.md#arm-links-crank-rod-and-leveling-linkage)
- [Turret plate and the belt drive for J1](../../../docs/notes/rover.md#turret-plate-and-the-belt-drive-for-j1)
- [Housings for the J2 and J3 worm sets](../../../docs/notes/rover.md#housings-for-the-j2-and-j3-worm-sets)
- [Mounts for the J2 and J3 steppers](../../../docs/notes/rover.md#mounts-for-the-j2-and-j3-steppers)
- [Mounts for the three joint angle sensors and the six end switches](../../../docs/notes/rover.md#mounts-for-the-three-joint-angle-sensors-and-the-six-end-switches)
- [List every bearing in the arm](../../../docs/notes/rover.md#list-every-bearing-in-the-arm)

## You're done when

- Fusion's interference check finds no clash in the floor pick, the three deck poses and the parking pose
- The reach is at most 411 mm in every pose. At the 95 mm gap it's right at the limit
- At J2 and J3 the gear gives at least 1.5 times the torque that the loaded arm needs
- Every bearing, shaft, screw and gear in the model has a part number in the list

## Working with the others

- Gripper and wrist from Alex B.: count 0.69 kg at the wrist flange for gripper, camera, servos and box. It's a guess
- Motors, angle sensors and end switches from Anna, with size and holes, by January 9. Tell Anna first what torque J1 needs
- Alex B. posts the flange's screw holes by January 8, so use those. On January 18 put in the real weight and redo the torque

## Not part of your task

- The wrist joint J4 and the gripper. Alex B. has those
- The rover's frame and decks. I'm doing those, so send me the holes your turntable needs in the deck
- Printing and ordering. We do that once the drawings are final

Stuck? Ask Clark first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
