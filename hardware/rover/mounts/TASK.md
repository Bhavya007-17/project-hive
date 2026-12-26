# Mounts for the electronics

Give every board, fuse and button on the rover a printed mount. The mule uses the same ones.

Bhavya assigned this to Clark. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/m9

## Steps

1. **Motor drivers:** Draw trays for the wheel motor drivers and the three arm motor drivers.
   - Start with the four trays of the wheel drivers. They're the same on both robots
   - The lines under "Sizes for each part" further down have the screw holes
2. **Small boards:** Draw carriers for the wheel controller, the arm controller and the motion sensor.
   - Our first ideas are a Pico 2, a Teensy 4.1 and a BNO085
   - Adam W. and Anna are still picking, so make the holes parameters
3. **Power:** Draw the battery cradle and the mounts for breaker, fuses and regulators.
   - The battery needs slots for its straps
   - Leave the exact holes of the breaker as parameters
4. **Computer and stop:** Draw trays for the Jetson and the Pi 4, the red button and the stop board.
   - Leave the exact holes of the Jetson as parameters. We read its label after January 19
   - The mule has two red buttons, the rover has one
5. **Fit check:** Put them all on a plain plate, check them, and export.
   - Take a plate of 457 × 457 mm for the mule and one of about 550 × 360 mm for the rover
   - Every mount needs a print file, and the README says which way up to print it
   - On January 18 try them in the real frames and write in your issue what doesn't fit

## What I need from you

- The mounts, in the HIVE Fusion project
- Print files on GitHub
- A list of the screws and inserts

## Links

- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Wheel motor driver | 4 holes on 73.66 × 83.82 mm |
| Battery | inside at least 163 × 55 × 54 mm, strap slots of 20 mm |
| Jetson, if it is an Orin Nano kit | 103 × 90.5 × 34.8 mm, holes on 86 × 58 mm |
| Main breaker, our first idea | 2 holes Ø6.6 mm on a diagonal, about 56.6 mm along and 27 to 28 mm across |
| Stop button | hole Ø22.3 mm |

## Sizes for each part

- [Trays for the two MDD20A motor drivers](../../../docs/notes/rover.md#trays-for-the-two-mdd20a-motor-drivers)
- [Mounts for the three stepper drivers](../../../docs/notes/rover.md#mounts-for-the-three-stepper-drivers)
- [Carrier for the Pico 2 on the interface and stop board](../../../docs/notes/rover.md#carrier-for-the-pico-2-on-the-interface-and-stop-board)
- [Pad for the BNO085 motion sensor](../../../docs/notes/rover.md#pad-for-the-bno085-motion-sensor)
- [Carrier board and mount for the Teensy 4.1](../../../docs/notes/rover.md#carrier-board-and-mount-for-the-teensy-41)
- [Tray for the Jetson](../../../docs/notes/rover.md#tray-for-the-jetson)
- [Cradle for the 6S battery](../../../docs/notes/rover.md#cradle-for-the-6s-battery)
- [Wall for the main breaker, reachable from outside](../../../docs/notes/rover.md#wall-for-the-main-breaker-reachable-from-outside)
- [Panel hole for the red stop button](../../../docs/notes/rover.md#panel-hole-for-the-red-stop-button)
- [Mount for the stop board](../../../docs/notes/rover.md#mount-for-the-stop-board)
- [Mounts for the four Pololu regulators](../../../docs/notes/rover.md#mounts-for-the-four-pololu-regulators)
- [Mounts for the two fuse blocks](../../../docs/notes/rover.md#mounts-for-the-two-fuse-blocks)
- [Trays for the two motor drivers](../../../docs/notes/mule.md#trays-for-the-two-motor-drivers)
- [Tray for the Raspberry Pi 4](../../../docs/notes/mule.md#tray-for-the-raspberry-pi-4)
- [Carrier for the Pico 2](../../../docs/notes/mule.md#carrier-for-the-pico-2)
- [Pad for the BNO085 motion sensor](../../../docs/notes/mule.md#pad-for-the-bno085-motion-sensor)
- [Battery cradle with strap slots](../../../docs/notes/mule.md#battery-cradle-with-strap-slots)
- [Bracket for the main breaker](../../../docs/notes/mule.md#bracket-for-the-main-breaker)
- [Mounts for the two fuse blocks](../../../docs/notes/mule.md#mounts-for-the-two-fuse-blocks)
- [Stop-button pods at the rear corners](../../../docs/notes/mule.md#stop-button-pods-at-the-rear-corners)
- [Place for the stop board and the stop plug](../../../docs/notes/mule.md#place-for-the-stop-board-and-the-stop-plug)
- [Mounts for the three regulators](../../../docs/notes/mule.md#mounts-for-the-three-regulators)

## You're done when

- Fusion's interference check finds no clash on the plate, and none in the frames that are in by January 18
- A screwdriver reaches every screw, and every plug has room
- Every mount has a print file, and the README says which way up to print it

## Working with the others

- Boards, sensors, breaker, fuses and buttons: the electrical team posts size and screw holes by January 9
- Frames from Nischay R. and me: use the plain plates. Compare the holes with Nischay's floor tiles later

## Not part of your task

- The frames, the decks and the LiDAR mounts. Nischay R. does the mule's, I'm doing the rover's
- Contactor, current sensor clip, lights, antenna, covers. Shaashwat M. does the mule's, the rover's come later

Stuck? Ask John first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
