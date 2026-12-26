# Gripper, wrist and camera mount

Finish the gripper, the wrist joint and the camera bracket in Fusion.

Bhavya assigned this to Alex B. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m3

## Steps

1. **Gripper:** Scale the gripper so its jaws close on a 127 mm box.
   - Make your own file in the HIVE project. Sizes: `ROVER / 00_Master / Hive_R3_Master`. If a size differs, use this page
   - The gripper in there is only a list of parameters, so draw it new. Don't copy the one in `Hive_650`
   - Draw the 127 mm box and the floor as a reference
   - It needs longer guide rods, wider travel and soft TPU pads on the jaws
   - Keep the idea: one servo drives two parallel jaws
2. **Servo pockets:** Make the pockets for the gripper servo and the wrist servo.
   - Leave room to adjust. The size of the 12 V version isn't confirmed
   - Anna is still picking the servos, so make the pocket sizes parameters
3. **Wrist joint:** Model the joint that turns the gripper (joint 4).
   - A servo turns the gripper about the vertical axis
   - Add a hard stop at the end of the travel
   - Give the camera cable and the servo cable a loop, so they never wind up
4. **Camera bracket:** Model the bracket that holds the gray camera above the jaws.
   - Make the hole pattern a parameter, because we still have to measure the real camera board
   - Draw the camera's cone of view and check what it sees
   - The camera sits about 50 mm to the side, never on the shoulder side
5. **Fit check:** Pick up the box in the model, then try it all on John's arm on January 18.
   - Move the jaws and the wrist through their whole travel and look for clashes
   - Work out the grip force you need early and tell Anna before January 9. Then compare it with what the servo gives
   - Read the weight of the wrist and the gripper and tell John
   - Export the files, list the parts with their numbers, and write the README

## What I need from you

- Your parts, in the HIVE Fusion project
- STEP files and drawings on GitHub
- A list of the guide rods, their bearings, the pads, screws and inserts

## Links

- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Jaws | 147 mm open, 107 mm closed and empty, 20 mm travel for each jaw |
| Force | about 5 N for each jaw. It assumes a friction of 0.5, which is a guess |
| Wrist flange to the middle of the grip | 120 mm |
| Fingertips at the pick | 10 mm above the floor |
| Servo, our first idea | 45.2 × 24.7 × 35 mm for the 7.4 V version |
| Camera board | 38 × 38 mm. Holes on 34 × 34 or 28 × 28 mm: keep both possible |
| Camera view | 70° |

## Sizes for each part

- [Rescale the gripper in the CAD](../../../docs/notes/rover.md#rescale-the-gripper-in-the-cad)
- [Wrist joint J4](../../../docs/notes/rover.md#wrist-joint-j4)
- [Pockets for the wrist servo and the gripper servo](../../../docs/notes/rover.md#pockets-for-the-wrist-servo-and-the-gripper-servo)
- [Bracket for the wrist camera on the gripper](../../../docs/notes/rover.md#bracket-for-the-wrist-camera-on-the-gripper)

## You're done when

- In the model the jaws open to 147 mm and close to 107 mm without a clash
- The wrist turns 120° to each side, and the cables stay clear
- A picture from the camera's position shows both fingertips and the top of the box
- The servo gives at least twice the force that holds a 0.24 kg box

## Working with the others

- Arm from John: draw a flat plate as the wrist flange, 120 mm above the middle of the grip
- Make its screw holes a parameter and post them in your issue by January 8, so John draws the same
- Servos and camera from Anna, with size and screw holes, by January 9

## Not part of your task

- The joints J1 to J3 and the links. John has those
- The servo's software
- Printing and ordering. We do that once the drawings are final

Stuck? Ask John or Clark first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
