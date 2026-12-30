# Fixed arm station: notes for every job

The website shows what to do and what is pending: https://bhavya007-17.github.io/project-hive/#arm. This page lists what the station needs, nothing more.

The station keeps its own, separate five-joint arm, not the SO-ARM-102 of the rover. It comes after the first demo, and nobody builds it before then. Every number is a draft; the key lists on the website say how sure each one is.

## Checks on paper

### Write down the station's task and the destination

- Choose the destination: table, shelf or bin
- Write down its height and size
- Write down which side the mule parks and how far
- Sketch it from above and from the side
- **Waits for:** The first demo and the final mule drawing.

### Can the arm reach the deck and the destination?

- Find a stand height that fits deck and destination
- Keep every joint at least 10° from its end
- Write down the joint angles of each pose
- Check that no pose hits the mule
- **Waits for:** The station's task and the final mule drawing.

### Torque check with real masses

- Work out the worst torque per joint with the box
- Multiply by 1.5 and check each motor gives more
- **Waits for:** The reach study.

### How the stand is fixed to the floor or a table

- Choose floor or table
- Work out tipping with the arm out and the box held
- Pick bolts, clamps or a base that holds 2 times that
- Ask before drilling into a university floor
- **Waits for:** The torque check (it gives the mass).

### Controller, computer, power and stop button

- Draw one wiring diagram of the whole station
- The red button cuts only the motor power
- Write voltage and highest current on every branch
- Check that the controller has enough pins
- **Waits for:** The torque check.

## Holes and mounts

### Holes for the arm on the stand

- Draw the holes between turret base and stand
- Draw the holes in the foot of the stand
- Use at least 4 holes in each set, evenly spread
- Keep J1 drive, turning part and cable exit free
- **Waits for:** The fixing plan.

### Turntable and its motor

- Draw the seat for the turntable bearing
- Draw the mounts for the ring gear and the motor
- Take bearing and gear sizes from the data sheets
- **Waits for:** The torque check.

### Gripper on the last joint

- Bolt the gripper to the last joint
- Add a hole for the motor and camera cables

### Wrist camera bracket

- Draw a printed camera bracket on the gripper
- Screw the board on at its 4 corner holes
- Leave room for plug, cable bend and focus finger
- Check that jaw tips and box are in the 70° view
- **Waits for:** The camera.

## Parts to make

### Buy or make the five gearboxes

- Read ratio, teeth and bearing sizes in the CAD
- Decide per joint: buy a gearbox or make this one
- List the part number, or draw every gear and housing
- **Waits for:** The torque check.

### Upper arm, forearm and wrist

- Split the arm into parts we can print or machine
- Add screws, bearing seats and ribs
- Check the bending with the torque check loads
- Make a drawing or print file for every part
- **Waits for:** The torque check.

## Wiring

### Wire the power supply, main switch and fuses

- Wire supply, main switch and fuses
- The relay goes only into the motor branch
- Never open the supply or wire mains voltage
- Measure 5 V and 12 V before connecting a board
- **Waits for:** The wiring diagram and the parts.

### Wire the red button and the relay

- Wire the relay coil through the red button
- Wire the second contact to the controller
- Put a surge clamp on the coil, never a plain diode
- Put the button where nobody reaches past the arm
- **Waits for:** The wiring diagram and the parts.

### Wire the motors, sensors and end switches

- Wire motors, drivers, sensors and end switches
- Give each solenoid its own switch and surge clamp
- Fuse each branch, label both ends of each wire
- Check every wire with a meter before power on
- **Waits for:** The wiring diagram and the parts.

## Firmware and software on the robot

### Controller code: steps, angles, limits and stop

- Write firmware for steps, angles, switches, limits
- Stop on the stop input or 0.2 s without a command
- Stay stopped until someone re-arms it in the app
- **Waits for:** The wiring diagram.

### ROS 2 driver and model of the arm

- Write the arm model (URDF) from the CAD
- Write the driver for joint commands and angles
- Set up MoveIt 2 to avoid stand, deck, destination
- **Waits for:** The CAD file with joints and real weights.

### Take the box off the mule and put it down

- Pick: over the box, down, grip, check, up
- Place: over the spot, down, release, up
- Stop and say why when "held" fails
- Run it in simulation first, then on the real arm
- **Waits for:** The reach study and the arm's driver.

## On the bench, after 19 January

### Test one joint on a plate first

- Bolt one complete shoulder joint to a plate
- Hang the test weight on a lever
- Lift it up and down without skipped steps
- Cut the power: it must hold for 10 minutes
- **Waits for:** The parts of one joint.

### Test the red button and a lost connection

- Start slow, no box, one person at the stop button
- Press stop mid-move: it must hold and stay off
- Pull the USB cable: it must stop within 0.2 s
- Cut the network: it must hold within 0.5 s
- **Waits for:** The built arm and the firmware.

### Hold test with the power off

- Keep hands and feet out from under the arm
- Put the box in the gripper, arm in its worst pose
- Press stop and wait 10 minutes
- Check that the box is held and measure the sag
- **Waits for:** The built arm.

### Test the "held" proof and the hand-over from the mule

- Grip the box, nothing, an object of another width
- Check that only the box gives "held"
- Lift the box off the mule's deck
- Confirm it with another robot's camera
- **Waits for:** The built arm, the gripper action and a finished mule.
