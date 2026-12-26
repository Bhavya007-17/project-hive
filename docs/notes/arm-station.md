# Fixed arm station: notes for every job

The website shows what to do and what is pending: https://bhavya007-17.github.io/project-hive/#arm. This page keeps the details: every size, where it comes from, and why the job exists.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Checks on paper

### Choose the arm: the five-joint draft or the rover's worm-gear design

Compare the old five-joint draft with the rover's decided arm on one page. Judge five things: reach to the mule's deck, torque at the shoulder, holding with the power off, number of parts to make, and cost. Done when the page names one design and the reason.

- **Why:** The draft was turned down for the rover because its weight could tip the rover forward. A fixed arm can be bolted down, so the draft is still possible here. Using the rover's design again would save design work and spare parts.
- **Waits for:** The first demo.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft | 5 joints, each with a planetary gearbox and a lock solenoid; belts at J2 to J4; 3 NEMA 17 and 2 NEMA 23 motors | worked out |
| Rover's arm | 4 joints: J1 on a belt, J2 and J3 on 40:1 worm gears, J4 on a servo; 3 NEMA 17 motors | checked |
| Shoulder torque over the deck | Draft 5.5 to 5.9 N·m, rover's arm 0.79 N·m; both with guessed masses | guess |
| Cost of the parts | Draft about 700 to 1,200 dollars, rover's arm about 600 to 900 dollars | guess |
| Moving mass with a box | Draft 4.1 to 4.4 kg, rover's arm 1.22 kg | guess |

### Write down the station's task and the destination

Choose the destination (a table, a shelf or a bin) and write down its height above the floor and its size. Write down how the mule parks: which side faces the arm and how far away. Done when a sketch seen from above and one from the side show the mule, the arm, the box and the destination with all distances.

- **Why:** The reach, the height of the stand and the camera view all depend on it.
- **Waits for:** The first demo.
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Box | 127 mm cube | checked |
| Box weight, calculated | About 0.24 kg; weigh a printed one | worked out |
| Mule deck | 217.9 mm above the floor, no front lip | checked |
| Cargo zone on the old mule drawing | Its near edge is 50.8 mm behind the deck's front edge; read it again from the signed mule drawing | worked out |
| Destination and parking distance | Not decided: choose them in this job | measure it |

### Set up the CAD file for the chosen design

Copy the chosen arm into a new Fusion file and leave the old file as it is. Set the real material on every body, define every joint with its limits, and add the 127 mm box, the mule's deck, the destination and the floor. Done when every joint moves in the file and stops at its limits.

- **Waits for:** The choice of the arm and the station's task.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft file | 113 components, 324 bodies, no joints defined, everything set to "Steel" | worked out |
| Box in the draft | 152.4 mm cube: replace it with 127 mm | worked out |

### Reach study: can the arm reach the deck and the destination?

Place the mule's deck, the box and the destination around the chosen arm in the CAD. Find the height of the stand at which the gripper reaches the box from above and the destination, with every joint at least 10° away from its end. Write down the joint angles for rest, over the box, at the box, over the destination and at the destination, and check that no pose hits the mule.

- **Why:** The draft has no stand and no joint limits, so nobody knows yet whether it reaches the deck.
- **Waits for:** The new CAD file and the station's task.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: joint centers | J2 to J3 about 340 mm, J3 to J4 about 281 mm (scaled from the side picture) | worked out |
| Draft: J4 to the center of the box, hand pointing down | About 382 mm (scaled from the side picture) | worked out |
| Center of the box on the deck | 281.4 mm above the floor (217.9 + 63.5) | worked out |
| Distance to each joint's end | At least 10° (a proposal) | guess |
| Mule outline on its old drawing | About 686 × 559 mm; take the new one from the signed mule drawing | worked out |

### Torque check with real masses

List the weight of every motor, gearbox, link and the gripper from data sheets, and set the real material on every CAD body. Work out the torque at each joint in its worst pose with the box, and multiply by 1.5 for movement. Done when a table shows for each joint the torque needed, the motor, the gear ratio and the torque available, and the last is larger.

- **Why:** The old torque numbers use guessed weights and joint distances of 300/300 and 450/413 mm, not the ones in the draft.
- **Waits for:** The reach study.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Box weight, calculated | About 0.24 kg; weigh a printed one | worked out |
| Factor for movement | 1.5 | guess |
| Draft: torque at J2 / J3 when it holds the box over the deck | 5.5 to 5.9 / 2.2 to 2.3 N·m (guessed masses and link lengths) | guess |
| Draft: torque at J2 in a pick from the floor | 10.2 to 13.4 N·m | guess |
| Real weights | Read from the data sheets | measure it |

### Plan how each joint holds the box when the power goes off

Write down for each joint and for the gripper what holds it when the stop button cuts the motor power: a worm gear, a lock pin or a brake motor. For a lock pin, work out how far the joint can sag before the pin finds its next hole, and what happens when the stop comes during a movement. Done when no joint that carries weight and no jaw depends on motor power, or the plan says which part stays powered.

- **Why:** The arm must not drop the box on a stop. The maker does not guarantee that a worm gear locks by itself, so it needs the test too.
- **Waits for:** The torque check.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: lock solenoids | 5, one per joint | worked out |
| Draft: gripper drive | Lead screw; whether it holds without power is not tested | measure it |
| Hold test | 10 minutes without motor power, in the worst pose, with the box | worked out |

### Draw the area the arm can reach and keep people out of it

Draw the largest circle the arm, the gripper and the box can reach, seen from above. Place the keep-out line outside it, and check that the stop button, the electronics box and the place for the watcher are outside too. Done when the drawing shows all of them with distances.

- **Why:** No part of the station is safety-rated, so the distance protects people.
- **Waits for:** The reach study.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: joint centers | J2 to J3 about 340 mm, J3 to J4 about 281 mm (scaled from the side picture) | worked out |
| Draft: J4 to the jaw tips | About 442 mm (scaled from the side picture) | worked out |
| Largest reach | Measure in the CAD with all joints stretched out | measure it |

### Plan how the stand is fixed to the floor or a table

Choose floor or table. Work out the tipping moment: the weight of each part times its distance from the edge of the base, with the arm stretched out and the box in the gripper. Then choose bolts, clamps or a heavier base so that the holding moment is at least 2 times the tipping moment, and ask before drilling into a university floor.

- **Why:** The draft shows only the turret disc with the J1 drive below it. It cannot stand on a floor or table without a stand.
- **Waits for:** The torque check (it gives the mass).
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: turret disc | Round, Ø304 mm, about 43 mm thick | worked out |
| Draft: J1 drive below the turret disc | About 100 mm (scaled from the side picture) | worked out |
| Holding moment against tipping moment | At least 2 (a chosen margin) | guess |
| Weight of the arm | From the torque check | measure it |

### Plan the wrist camera and its view

Choose where the camera sits on the arm so that both jaw tips and the box are in its picture, and draw its view cone in the CAD. Choose the camera cable length with a loop at each joint. Write down which robot's camera checks the box after the release, and from where.

- **Waits for:** The arm choice.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Arducam B0332 picture | 1280 × 800, monochrome, 70° wide | checked |
| B0332 board | 38 × 38 mm; 5 V, at most 200 mA | checked |
| Camera cable | 1 m as standard; 2, 3 or 5 m as an option | checked |

### Plan the controller, the computer, the power and the stop chain

Draw one wiring diagram with the power supply, main switch, fuses, contactor, stop button, motor drivers, regulators, controller, Raspberry Pi 4, camera and lock solenoids. The contactor cuts only the motor branch; the controller and the computer stay on. Write the voltage and the highest current on every branch, and check that the controller has enough pins.

- **Waits for:** The torque check and the hold plan.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Draft: motors | 6: five joints and the gripper | worked out |
| Controller signals for 6 step/direction drivers | 18 (step, direction and enable for each) | worked out |
| Controller signals for the rest | 5 angle sensors, 10 end switches, 5 solenoids, stop input: count the pins | measure it |
| Voltage and current of the motor supply | From the motors and drivers chosen | measure it |

## Holes and mounts

### Holes that fix the arm to the stand and the stand to the ground

Draw two sets of holes: one that bolts the turret base to the stand, and one in the foot of the stand for the floor or table. Use at least 4 holes in each, evenly spread. Leave free the opening for the J1 drive, the turning part and the cable exit.

- **Waits for:** The fixing plan.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: turret disc | Round, Ø304 mm, about 43 mm thick | worked out |
| Clearance hole, if 1/4-20 screws are used | Ø6.76 mm (0.266 in) | worked out |
| Number, position and screw size | From the fixing plan | measure it |

### Turret bearing seat and J1 ring gear mount

Draw the seat for the turret bearing, the mount for the 94-tooth ring and the mount for the J1 motor with its gearbox. Take the bearing seat from the bearing's data sheet and the distance between ring and pinion from the gear data. This job is for the draft; with the rover's design, copy its turret plate and belt.

- **Waits for:** The torque check.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: turret bearing | 78 mm; read in the CAD what is measured | worked out |
| Draft: J1 ring | 94 teeth, 192 mm | worked out |
| Holes for a NEMA 17 motor | 4 × Ø3.4 mm on a 31 mm square, pilot Ø22 mm, M3 screws | worked out |

### Motor and gearbox mounts at J2 to J5

Draw the plate or pocket that holds each motor and its gearbox: NEMA 23 at J2 and J3, NEMA 17 at J4 and J5. Take the holes from the data sheet of the motor chosen. Leave room to reach every screw and to pull the plug.

- **Why:** In the draft the J3 motor sits at the elbow, so J2 has to lift it. The torque check may move it down.
- **Waits for:** The torque check and the choice of motors.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: NEMA 23 size motor | 57 mm square, 115.6 mm long with the rotor | worked out |
| Draft: NEMA 17 size motor | 42.3 × 50 mm | worked out |
| Holes for a NEMA 17 motor | 4 × Ø3.4 mm on a 31 mm square, pilot Ø22 mm, M3 screws | worked out |
| Holes for a NEMA 23 motor | From the data sheet of the model chosen | measure it |

### Belt pulleys and belt tension at J2 to J4

Choose the belt and the pulleys for J2, J3 and J4 and work out the distance between the shafts from the belt length. Give each belt a way to set its tension: slots for the motor plate or a movable roller.

- **Waits for:** The torque check.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Belts in the draft | 3 (J2, J3, J4) | worked out |
| Belt pitch, width and tooth counts | Read from the CAD, then from the belt data sheet | measure it |

### Lock solenoid pockets and pin holes

Draw a pocket for each lock solenoid and the holes its pin enters. The pin must lock the joint's output side, so that a slipping belt or gearbox cannot let the arm fall. Space the holes so that the sag stays below the value in the hold plan. Skip the joints that hold with a worm gear.

- **Waits for:** The hold plan.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: lock solenoids with pins | 5 | worked out |
| Pocket, pin size and pin travel | From the data sheet of the solenoid chosen | measure it |
| Spacing of the pin holes | From the hold plan | measure it |

### Magnet and sensor board mounts on each joint output shaft

Draw a mount at each joint's output shaft for the magnet and, facing it, the sensor board. Center the magnet on the shaft and set the gap from the sensor's data sheet. Keep steel parts away from the magnet.

- **Waits for:** The choice of the angle sensor.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Sensors | 5, one per joint | worked out |
| Air gap and board holes | From the data sheet of the sensor chosen | measure it |

### End switches at each joint

Draw a mount for two small switches per joint and the bump that presses each one. Place them so that the switch opens before the joint reaches its hard stop.

- **Waits for:** The reach study and the choice of the switch.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Switches | 10, two per joint | guess |
| Switch holes and travel | From the switch chosen | measure it |
| Joint limits | From the reach study | measure it |

### Tool plate and gripper mount at J5

Draw the joint between J5 and the gripper. Keep the draft's tool changer only if the station needs more than one tool; otherwise use a plain bolted plate. Add a hole for the motor, sensor and camera cables.

- **Waits for:** The arm choice.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: gripper | 96 × 240 × 215.5 mm | worked out |
| Draft: J5 connection | Quick-change receptacle with pogo pins and a twist-lock plate | worked out |
| Screw pattern | Read in the CAD | measure it |

### Wrist camera bracket

Draw a printed bracket on the gripper body that holds the camera board on its four corner holes with M2 screws. Leave room for the 4-pin plug, the bend of the cable and a finger on the lens to focus it. Done when both jaw tips and the box are inside the 70° view in the CAD.

- **Waits for:** The camera plan.
- **Supplies:** M2 insert 94459A120 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Board | 38 × 38 mm | checked |
| Corner holes in the board | 4 × Ø2.6 mm on a 34 × 34 mm square | checked |
| Hole for M2 insert 94459A120 | Ø3.3 × 5.0 mm deep, wall at least 1.3 mm | worked out |

### Mount for the stop button

Draw a panel or small box for the stop button, outside the keep-out line and in plain view, with its label plate.

- **Waits for:** The drawing of the arm's area.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Hole | Ø22.3 (+0.4/0) mm with a 3.2 mm notch, 24.1 mm across hole and notch | checked |
| Panel | 0.8 to 6 mm thick; 4 mm printed wall | checked |
| Space | At least 55 mm free behind the panel; the head stands 32 mm out | checked |

### Electronics box

Draw a box beside the stand for the Raspberry Pi 4, the controller on its carrier board, the motor drivers, the two regulators, the contactor, the stop board, the main switch and the fuses. Add air openings at the drivers, a cable exit for each cable, and a lid that opens without moving the arm.

- **Waits for:** The power and controller plan.
- **Supplies:** M2.5 insert 94459A768 × 8; M2 insert 94459A120 × 6; M4 lock nut 93625A150 × 2; M4 washer 93475A230
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Raspberry Pi 4 | 4 × M2.5 on 58 × 49 mm; inserts in holes Ø4.0 × 5.0 mm deep | worked out |
| Carrier board for the Teensy 4.1 | 4 × M2.5; place the holes yourself, it is our own board | worked out |
| Regulators (Pololu D36V50F5 and F12) | 3 × Ø2.18 mm each on a 25.4 mm board; M2 screws | checked |
| Contactor | 2 × M4, 46.2 mm apart, bolted through with washers and lock nuts; 58.0 mm tall and 30 mm free above it | checked |
| Motor drivers, stop board, supply | Measure each one | measure it |

### Cable ways through the joints

Draw the way of the motor, sensor, solenoid, gripper and camera cables from J5 down to the electronics box. Give each joint a cable guide and a loop long enough for its full travel. No joint may turn endlessly.

- **Waits for:** The CAD with joints defined.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Cables | Motor, angle sensor, end switches, solenoid, gripper, camera | worked out |
| Loop length at each joint | Measure in the CAD at both ends of the travel | measure it |

## Parts to make

### Buy or make the five gearboxes

Read the gear ratio, tooth counts and bearing sizes of the draft's gearboxes in the CAD. Decide for each joint whether to buy a gearbox or make this one. Then list the part number, or draw every gear, carrier and housing.

- **Why:** Only needed if the draft is chosen.
- **Waits for:** The torque check.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: gearboxes | 5, each with two planetary stages | worked out |
| Ratio and tooth counts | Read in the CAD | measure it |
| Torque needed | From the torque check | measure it |

### Make the stand

Draw and build the stand that carries the arm at the height from the reach study. It needs an open space under the turret for the J1 drive, a cable exit and the two sets of fixing holes. Use metal, not printed parts, for everything that carries the arm.

- **Why:** The drawing can be made at home; a university shop cuts the plates.
- **Waits for:** The fixing plan and the hole drawing.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Height | From the reach study | measure it |
| Draft: turret disc | Round, Ø304 mm, about 43 mm thick | worked out |
| Draft: J1 drive below the turret disc | About 100 mm (scaled from the side picture) | worked out |
| Material and thickness | From the fixing plan | measure it |

### Upper arm, forearm and wrist

Turn the draft's outer shapes into parts that can be made: split them where they open for the motors and belts, and add screws, bearing seats and ribs. Check the bending with the loads from the torque check. Done when every part has a drawing or a print file and fits the printer or the shop's machine.

- **Why:** Printed plastic slowly bends under a constant load, so check the parts that hold the arm's weight first.
- **Waits for:** The torque check and the motor mounts.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: upper arm | 508 mm tall | worked out |
| Draft: forearm | 413 mm long | worked out |
| Material and wall thickness | From the bending check | measure it |

### Gripper with a gap and force reading

Change the gripper so that the controller can read the jaw gap and the grip force: for example an angle sensor on the gripper screw for the gap and the motor current for the force. Resize the jaws and the soft pads for the 127 mm box. Done when the open gripper has at least 10 mm of room on each side of the box and closes to less than 127 mm.

- **Why:** "Held" must be proved by measurements. Counting motor steps is wrong as soon as the motor skips one, and a limit switch alone shows no force.
- **Waits for:** The arm choice.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Box | 127 mm cube | checked |
| Rover's gripper for the same box | 147 mm open, 107 mm closed | worked out |
| Draft: gripper opening | About 240 mm, drawn for a 152.4 mm cube | worked out |
| Draft: jaws | 2, each 80 × 30 × 170 mm | worked out |
| Draft: sensors for gap and force | None | worked out |

### Covers for gears and belts

Draw covers for the J1 ring, the belts and the gripper gears, so that no finger, hair or cable gets in. Each cover comes off with screws and lets you reach the belt tension.

- **Waits for:** The finished arm parts.
- **Supplies:** M3 insert 94459A140
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Hole for M3 insert 94459A140 | Ø4.0 × 6.7 mm deep, wall at least 1.6 mm | worked out |
| Outline | From the finished CAD | measure it |

### List of all parts to make

Make one table from the finished CAD with every printed and cut part: name, count, material, wall thickness, inserts and screws. Add the print file or the drawing for each. Printed parts are PLA or PETG. Done when the table and the CAD hold the same parts.

- **Why:** A university shop cuts the plates, and it needs finished drawings.
- **Waits for:** The drawings of all parts.
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Draft: bodies in the CAD | 324, bought parts included | worked out |

## Wiring

### Wire the power supply, main switch, fuses and regulators

Wire the low-voltage side: supply, main switch, fuses, then one branch through the contactor to the motor drivers and one directly to the regulators. Do not open the supply or wire mains voltage. Measure 5 V and 12 V at the regulators before you connect a board.

- **Waits for:** The wiring diagram and the parts.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| 5 V regulator | 5.5 to 50 V in, 5.5 A out | checked |
| 12 V regulator | 13.3 to 50 V in, 4.5 A out | checked |
| Fuses | From the currents in the wiring diagram | measure it |

### Wire the stop button and the contactor

Run the 12 V coil circuit of the contactor through one normally-closed contact of the stop button, so that a press cuts the motor power without software. Wire the second contact to the controller. Put a P6KE18CA surge clamp across the coil, not a plain diode: a diode makes the contactor open later. Put the button where a person reaches it without reaching past the arm.

- **Waits for:** The wiring diagram and the parts.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Button | IDEC XW1E-BV402M-R: 2 NC contacts, M3 terminals, wire up to 16 AWG | checked |
| Panel hole | Ø22.3 (+0.4/0) mm with a 3.2 mm notch; panel 0.8 to 6 mm thick; at least 55 mm free behind it | checked |
| Leads of the surge clamp | At most 30 mm | worked out |

### Wire the motors, sensors and end switches

Wire each motor to its driver and each driver to the controller (step, direction, enable). Wire the angle sensors, the end switches and the lock solenoids; each solenoid needs its own switch and a surge clamp. Fuse each branch, label both ends of every wire, and check every connection with a meter before the power goes on.

- **Waits for:** The wiring diagram and the parts.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Draft: motors | 6 | worked out |
| Fuses and wire sizes | From the currents in the wiring diagram | measure it |

## Firmware and software on the robot

### Set up the Raspberry Pi 4

Install Ubuntu 24.04 and ROS 2 Jazzy. Set the clock service chrony to follow the Hive desktop, and give the station its own ROS_DOMAIN_ID, a number that keeps its messages apart from the other robots'. Done when the desktop sees the station's joint angles and the clocks agree.

- **Why:** The set-up can be done at home; the test with the desktop needs the lab network.
- **Waits for:** The network choice.
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Clock source | The Hive desktop, 10.42.0.1 | checked |
| ROS_DOMAIN_ID already in use | 11 rover, 12 mule, 13 drone | checked |
| Memory of the Raspberry Pi 4 | Read it on the board | measure it |

### Controller firmware: step pulses, angles, limits and stop

Write the controller firmware: step pulses, reading the angle sensors and end switches, and a limit for each joint. It stops and stays stopped when the stop input opens, or when no command comes for 0.2 s; only a re-arm from the Hive app clears that. Start from the rover arm's firmware, a changed copy of ar4_ros_driver (MIT license), if the station also uses a Teensy 4.1.

- **Why:** It can be written and built on a laptop. The test needs the controller and one motor.
- **Waits for:** The choice of the arm and the wiring diagram.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Time without a command until it stops | 0.2 s | worked out |
| Joint angle against counted steps | Stop when they differ by more than a limit; set the limit on the bench | measure it |
| Draft: motors to drive | 5 joints and the gripper | worked out |

### ROS 2 driver and model of the arm

Write the URDF, the file that describes the arm's links, joints, limits and weights, from the CAD. Write the ros2_control driver that sends joint commands to the controller and reads the joint angles back. Set up MoveIt 2, the software that plans arm movements, with the stand, the mule's deck and the destination as things to avoid.

- **Why:** Most of it can be tested in a simulation.
- **Waits for:** The CAD file with joints and real weights.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Joint angles | From the angle sensors on the joints, not from counted steps | worked out |
| Length of one movement step sent to the arm | At most 0.5 s | checked |

### Gripper action with the "held" proof

Run the gripper with parallel_gripper_action_controller from ros2_controllers and set allow_stalling to true. Report "held" only when all three are true: the jaws stopped, the gap fits the box, and the measured force is above the limit. A stop must never open the gripper.

- **Waits for:** The choice of the gripper sensor.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Gap that counts as the box | 124 to 128 mm (127 mm, −3 / +1 mm) | worked out |
| Force limit | Set on the bench with the real box | measure it |

### Wrist camera driver

Run the camera with the usb_cam driver and publish compressed pictures at 10 per second. List the formats on the real camera and choose one. Done when the pictures arrive on the Hive desktop with the time of capture in each message.

- **Waits for:** The camera.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Frame rate | 10 per second | worked out |
| Pixel formats on the data sheet | MJPG and YUY2 | checked |

### Report the stop state and re-arm only from the app

Publish whether the stop button is pressed and whether the station is armed. STOP ALL from the Hive app makes the arm hold its pose with the power on. After any stop the station stays off until a person re-arms it in the app; releasing the button is not enough.

- **Waits for:** The firmware and the driver.
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Re-arm | Only from the Hive app | checked |
| Stop state | Read from the button's second contact | worked out |

### Start-up check and camera calibration

Write the start-up check: read all angle sensors and refuse to move when a joint is outside its limits. Write the routine that finds where the camera sits on the gripper by looking at a printed marker from several arm poses. Done when it gives the same camera position twice in a row within the limit you set.

- **Why:** Both can be written and tried in a simulation; the real values need the built arm.
- **Waits for:** The arm's driver.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Camera position on the gripper | Result of the routine | measure it |

### Pick and place from the mule deck to the destination

Write the sequence: rest, over the box, down, grip, check "held", up, over the destination, down, release, up, rest. If "held" fails, stop and report the reason. Run it in the simulation first, then with the real arm.

- **Waits for:** The reach study, the driver and the gripper action.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Joint angles of each pose | From the reach study | measure it |
| Release height above the surface | 10 mm, as on the rover | worked out |

## On the bench, after 19 January

### Test one joint on a plate first

Bolt one complete joint (the shoulder) to a plate: motor, gearbox, belt, angle sensor and lock. Hang a weight on a lever that gives the torque from the torque check, move it up and down, then cut the power. Passed when it lifts the load without skipped steps and holds it for 10 minutes.

- **Why:** A mistake in one joint is cheap to fix before five are built. The rover's arm is built on a plate first for the same reason.
- **Waits for:** The parts of one joint.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Test torque | From the torque check, times 1.5 | measure it |
| Hold time | 10 minutes | worked out |

### Test the stop button and a lost connection

Start without the box and at low speed. Press the stop button during a movement: the motors must lose power, the arm must hold, and releasing the button must not start it again. Then pull the USB cable between the computer and the controller: the arm must stop within 0.2 s. Last, cut the network: the arm must finish at most its last 0.5 s step and hold. One person stands within 1 m of the button in every test.

- **Waits for:** The built arm and the firmware.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| USB cable pulled: stop within | 0.2 s | worked out |
| Network cut: hold within | 0.5 s | worked out |
| Watcher at the button | Within about 1 m | worked out |

### Hold test with the power off

Put the box in the gripper, move the arm to its worst pose and press the stop button. Wait 10 minutes. Passed when the box is still held and no angle sensor shows a sag above the value in the hold plan. Keep hands and feet out from under the arm.

- **Waits for:** The built arm.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Time | 10 minutes | worked out |
| Box | 127 mm cube | checked |
| Allowed sag | From the hold plan | measure it |

### Speed and accuracy test

Move each joint through its full range at three speeds with the box, slowest first. Write down skipped steps, motor temperature and noise. Then run the whole pick and place 10 times at each speed and measure how far the box lands from the target.

- **Waits for:** The passed hold test and stop test.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Clean runs per speed | 10 | checked |
| Landing error and motor temperature | Measure | measure it |

### Parking marks for the mule

Tape the mule's parking place on the floor beside the stand, with a line for its front edge and one for its side. Drive the mule in 10 times and measure how far it stops from the marks. Done when the arm reaches the box in all 10.

- **Waits for:** The built arm and a finished mule.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Parking place | From the reach study | measure it |
| Parking error | Measure it in the 10 runs | measure it |

### Test the "held" proof and the hand-over from the mule

Close the gripper on the box, on nothing, and on an object of another width. Only the box may give "held". Then lift the box from the mule's deck and let another robot's camera confirm it.

- **Waits for:** The built arm, the gripper action and a finished mule.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Gap that counts as the box | 124 to 128 mm | worked out |

## To buy

These are first ideas, not the final picks. Nobody orders anything for the station before the first demo.

Prices are in US dollars, for the whole count, without shipping. Check each one before you order.

| Part | Count | Product | What it is for | Order it | Price | Holes | Good to know |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Motors for J1, J4 and J5 | 3 | To choose. Stand-in: StepperOnline 17HS19-2004S1 (0.59 N·m holding torque, 2.0 A, 48 mm long), the motor chosen for the rover's arm. The draft's motors are 42.3 × 50 mm. | Turns the turret (J1), the wrist pitch (J4) and the tool roll (J5). | after the first demo | 30 | 4 × M3 on a 31 mm square, pilot Ø22 mm; thread at least 4.5 mm deep | The torque check decides the model. The price is an estimate. Full name: Stepper motors for J1, J4 and J5 (NEMA 17 size). |
| Stepper motors for J2 and J3 (NEMA 23 size) | 2 | To choose. The draft's motors are 57 mm square and 115.6 mm long with the rotor. | Moves the shoulder (J2) and the elbow (J3), the two joints that carry the most load. | after the first demo |  | Read the hole pattern from the data sheet of the model chosen | Buy only if the torque check asks for this size. The rover's worm-gear arm needs NEMA 17 motors only. |
| Two-stage planetary gearboxes | 5 | To choose. Read the ratio and the motor flange in the CAD. Nobody has written down whether the draft means bought or printed gearboxes. | One per joint. A planetary gearbox is a compact gear set that turns a fast, weak motor into a slow, strong joint. | after the first demo |  | Measure in the CAD |  |
| Belts and pulleys for J2, J3 and J4 | 3 + 6 | To choose. The draft does not give the belt pitch or width. | Carries the motor's turning to the joint, as the draft shows at J2, J3 and J4. | after the first demo |  |  | Count: 3 belts, 6 pulleys. |
| Gears for J1 and the gripper | 1 set | To choose or to make. The draft has a 94-tooth ring, 192 mm across, at J1 and two 18-tooth spur gears in the gripper; read the pinion in the CAD. | The ring turns the turret; the two small gears drive the gripper's lead screw. | after the first demo |  | Read in the CAD | Full name: J1 ring gear with its pinion, and two gripper gears; count: 1 ring, 1 pinion, 2 gripper gears. |
| Turret bearing and joint bearings | see CAD | To choose. The draft has a turret bearing marked 78 mm; read in the CAD whether that is the bore or the outside. | Lets J1 turn under the weight of the whole arm, and carries the other joint shafts. | after the first demo |  | No screw holes known: read the seat from the bearing's data sheet | Count: 1 turret bearing, others to count in the CAD. |
| Lock solenoids with lock pins | 5 | To choose. The draft has a small solenoid and a pin at every joint. | A solenoid is an electric magnet that pulls a pin. With the power off, the pin locks the joint, so the arm holds the box. | after the first demo |  | Read from the solenoid chosen | A pin locks only where it meets a hole, so the joint can sag to the next hole. Not needed on joints with a worm gear that passes the hold test. |
| Tool changer | 1 set | To choose or to make. The draft shows a quick-change receptacle with spring (pogo) index pins and a twist-lock tool plate. | Joins the gripper to J5. | after the first demo |  | Read in the CAD | A station with one gripper may not need it: a plain bolted plate is simpler. Full name: Tool changer: receptacle, tool plate and spring contacts. |
| Drivers for the small motors | 4 | To choose: at least 2 A per phase, step, direction and enable inputs, lower current at standstill, and an input range that covers the motor supply | Drives the motors of J1, J4, J5 and the gripper from the controller's step pulses. | after the first demo | 60 to 160 | Measure the boards | Full name: Step/direction drivers for the NEMA 17 motors. |
| Drivers for the big motors | 2 | To choose from the motor's rated current, which is on its label or data sheet | Powers J2 and J3. | after the first demo |  | Measure the boards | Full name: Step/direction drivers for the NEMA 23 motors. |
| Angle sensors | 5 | To choose. Stand-in: a breakout board with the ams AS5048A chip and its magnet, planned for the rover's arm. | Tells the controller the real angle of each joint, also right after power-up. Counting motor steps cannot do that. | after the first demo | 75 to 125 | Read from the board chosen | Full name: Absolute angle sensors (magnetic encoders) for the joint output shafts. |
| End switches | 10 | Any small micro switch, wired normally closed | Two per joint. They stop a joint before it hits its end. | after the first demo | 10 to 30 | Read from the switch chosen | The rover's arm uses two per geared joint; the count for five joints is worked out from that. |
| [Arm controller](https://www.sparkfun.com/products/16771) | 1 | Teensy 4.1, SparkFun DEV-16771 | Runs the arm's own firmware: step pulses for the drivers, encoder readings, stop input. | after the first demo | 31.5 | None on the board. It plugs into socket headers on a carrier board with 4 × M2.5 holes | Chosen for the rover's arm. Its firmware there drives three joints; the draft needs six motors. |
| Raspberry Pi 4 (the station's computer) | 1 | Raspberry Pi 4, already on hand: the second of the two, with no job today (memory size to read) | Runs the arm's ROS 2 software and the camera driver. | after the first demo | 0 | 4 × M2.5 on 58 × 49 mm | Nothing to buy. Nobody has tested whether it is fast enough for the arm software and the camera together. |
| Cooling for the Raspberry Pi 4 | 1 | Heatsink and 5 V fan, to choose | Keeps the computer from slowing down when it is hot. | after the first demo | 15 |  |  |
| Storage for the Raspberry Pi 4 | 1 | 64 GB A2 microSD card or a USB SSD, to choose | Holds the operating system and the arm software. | after the first demo | 15 to 40 |  |  |
| Network connection | 1 | To choose. Wi-Fi like the other robots, or an Ethernet cable to the robot network, since the station does not move | Connects the station to the Hive desktop. | after the first demo |  |  | A Wi-Fi adapter may only be bought after the university's written yes. |
| Mains power supply for the motors | 1 | To choose: a closed, certified supply with a plug, so nobody wires mains voltage. Its voltage and current follow from the motors and drivers. | Feeds the whole station. A station that stays in one place needs no battery. | after the first demo |  | Read from the supply chosen | This is a proposal; the power source is not decided. |
| 5 V regulator | 1 | Stand-in: Pololu D36V50F5, item 4091 (5.5 to 50 V in, 5.5 A), used on the rover | Feeds the Raspberry Pi 4 (and its camera), the controller and the angle sensors. | after the first demo | 44.95 | 3 × Ø2.18 mm for M2 screws | Its input range must cover the motor supply. |
| 12 V regulator | 1 | Stand-in: Pololu D36V50F12, item 4095 (13.3 to 50 V in, 4.5 A), used on the rover | Feeds the coil of the contactor, and the lock solenoids if they are 12 V parts. | after the first demo | 44.95 | 3 × Ø2.18 mm for M2 screws | Not needed if the motor supply itself gives 12 V. |
| Emergency stop button | 1 | IDEC XW1E-BV402M-R (40 mm head, push to lock, 2 NC contacts), DigiKey 1885-1002-ND | The physical stop: cuts the motor power without any software. | after the first demo | 50.65 | 1 × Ø22.3 (+0.4/0) mm with a 3.2 mm notch; panel 0.8 to 6 mm thick | An ordinary industrial button, not safety-rated. NC means normally closed: pressing it opens the contact. |
| Contactor for the motor power | 1 | Altran Magnetics ALEV100-B (100 A, 12 V coil), DigiKey 2040-ALEV100-B-ND | A heavy relay. The stop button cuts its coil, it opens, and the motors lose power. | after the first demo | 33.12 | 2 × M4, 46.2 mm apart, through-bolted | Chosen for the ground robots. Put it on the low-voltage side, after the power supply, never in the mains lead. Its terminals have a plus and a minus side. |
| Small parts of the stop circuit | 1 set | Panasonic AQV252G switch, Vishay P6KE18CA-E3/54 surge clamp (2, one is a spare), XT30 plug pair, PC817 opto-coupler with diode and resistors | Lets the software keep the motor power off until the station is re-armed, protects the contacts, and lets the controller read the state of the stop. | after the first demo | 9.22 to 11.22 |  | The rover's set, taken over as a pattern. Most of the prices are estimates. |
| Label plate for the stop button | 1 | IDEC HWAV-27, Ø60 mm, "Emergency Stop" | Marks the stop button. | after the first demo | 5 to 10 | Sits under the button's 22 mm collar |  |
| Main switch, fuse holders and fuses | 1 set | To choose after the motor currents are known | Switches the station on and protects each branch. | after the first demo |  | Measure |  |
| Wrist camera (monochrome) | 1 | Stand-in: Arducam B0332 (1280 × 800, monochrome) with the 2 m cable, the camera on the rover's wrist | Sees the box and the jaw tips from the arm itself. | after the first demo | 49.99 | 4 × Ø2.6 mm on a 34 × 34 mm square; 4 × Ø2.8 mm on a 28 × 28 mm square | The board has a 4-pin JST ZH plug, so a normal USB cable does not fit: order the camera's own cable. The price is an estimate. |
| Gripper motor and its lead screw | 1 | To choose. The draft names a NEMA 17 motor with a lead screw, 17E1KBK05-05; no data sheet was found. | Opens and closes the two jaws through two 18-tooth spur gears. | after the first demo |  | Read from the part chosen | Look the part up in the CAD before anybody orders it. The rover's gripper uses a servo that reports its position and load, which may be the better choice. |
| Sensor for the jaw gap and the grip force | 1 set | To choose in the job "Gripper with a gap and force reading" | Together with the stopped jaws it proves that the gripper holds the box. | after the first demo |  | Read from the sensor chosen |  |
| Metal for the stand and the arm | see CAD | To choose: aluminum plate, or the inch 80/20 rails that the team already uses | Carries the arm at the height the reach study gives. | after the first demo |  |  | Full name: Material for the stand and the metal arm parts; count: To count in the finished CAD. |

Product or price is still a guess for: Motors for J1, J4 and J5, Stepper motors for J2 and J3 (NEMA 23 size), Two-stage planetary gearboxes, Belts and pulleys for J2, J3 and J4, Gears for J1 and the gripper, Turret bearing and joint bearings, Lock solenoids with lock pins, Tool changer, Drivers for the small motors, Drivers for the big motors, Angle sensors, End switches, Cooling for the Raspberry Pi 4, Storage for the Raspberry Pi 4, Network connection, Mains power supply for the motors, Label plate for the stop button, Main switch, fuse holders and fuses, Wrist camera (monochrome), Gripper motor and its lead screw, Sensor for the jaw gap and the grip force, Metal for the stand and the arm.
