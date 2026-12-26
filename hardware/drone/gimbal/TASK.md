# Camera gimbal

Finish a small gimbal that keeps the down camera level while the drone tilts.

Bhavya assigned this to Logan C. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m5

## Steps

1. **Real sizes first:** Draw every part the gimbal carries with its real size.
   - Look at the old gimbal in `DRONE / Drone Assembly 10/13/2026` and note what stays
   - Draw the camera, the lens, the motors, the motion sensor and the Pico 2 in your own design file
2. **Top plate:** Hang the gimbal from the body on soft rubber dampers.
   - Find four soft silicone damper balls for a gimbal of about 100 g, and send me the link so I can order them
   - The plate carries the Pico 2 and the first motor
3. **Two axes:** Model the seats of the two motors and the arms between them.
   - Put both axes through the balance point of what they carry
   - That way the motors only have to steer, not lift
4. **Camera plate:** Put the camera and the motion sensor on one plate.
   - Make the camera's hole pattern a parameter
   - Leave a hole for the lens
   - Mark on the plate which side of the picture is up
5. **Range check:** Turn both axes to both ends and let the top plate sway.
   - Nothing can touch, and nothing can get into the picture
   - Draw the camera ribbon and the motor wires with a loop at each axis
6. **Strength and export:** Work out the torque each motor needs, then export.
   - Multiply weight by distance, compare it with what the motor gives, and send Megha D. the number right away
   - Write down how to put it together, step by step
   - Export the files, list the parts with their numbers, and write the README

## What I need from you

- The gimbal, in the HIVE Fusion project
- STEP and print files on GitHub
- The hole pattern and the lowest point, for Benjamin's body and legs

## Links

- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Holes to the body | 4 on a circle of Ø50.8 mm |
| Motors, our first idea | small servos of 19.74 × 8.34 × 23.25 mm, 4.1 g, 0.8 kg·cm. Keep 0.3 mm of play |
| Camera board | 38 × 38 mm. Its holes are not published: keep 34 × 34 and 28 × 28 mm possible |
| Lens hole | Ø22 mm |
| Motion sensor | 4 holes Ø2.5 mm on 20.32 × 17.78 mm |
| Pico 2 | 4 holes Ø2.1 mm on 11.4 × 47 mm |
| Camera ribbon | 150 mm long, so its path is at most about 130 mm with its loops |

## Sizes for each part

- [Gimbal: damped top plate](../../../docs/notes/drone.md#gimbal-damped-top-plate)
- [Gimbal: servo seats and arms](../../../docs/notes/drone.md#gimbal-servo-seats-and-arms)
- [Gimbal: camera plate](../../../docs/notes/drone.md#gimbal-camera-plate)
- [Mounts for the Pico 2 and the motion sensor](../../../docs/notes/drone.md#mounts-for-the-pico-2-and-the-motion-sensor)

## You're done when

- Both axes turn at least 20° to each side, and the interference check finds no clash at any end
- With 3 mm of sway in every direction nothing touches the body
- 94° × 78° around the lens stays clear in every position. The camera itself sees 83.8° × 67.7°
- Each motor gives at least twice the torque it needs

## Working with the others

- Motors from Megha D. by January 8, the other parts by January 9. The picks are in the issue of task e12
- Until then use the size of our first idea. Make length, width, height and screw holes parameters
- On January 18 check that the parameters match the real motor, and check both axes again

## Not part of your task

- Picking the motors and the camera. Megha D. does that
- The drone's body and legs. Benjamin D. has those

Stuck? Ask John or Clark first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
