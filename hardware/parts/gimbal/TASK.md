# Find the gimbal and camera parts

Find the exact motors, controller, motion sensor and camera for the drone's gimbal, so I can order them and Logan can draw around them.

Bhavya assigned this to Megha D. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e12

## Steps

1. **Motors with a sensor:** Start with two small motors that know their own angle, one for each way to tilt.
   - They must run on 5 V and take a 3.3 V signal. Both together should stay under 3 A, even when blocked (our guess)
   - They turn at least 20° to each side and keep up when the drone tilts 15° each way every two seconds
   - Aim for twice the strength they need. For a first estimate, take the moving weight times its distance to the axis
   - Small servos have the sensor inside, but they're only our first idea. Other motors are fine too
   - If your motors need their own driver board, add it to the list with its price and weight
2. **Controller board:** Find the small board that reads the motion sensor and moves both motors.
   - It needs one signal output per motor, an I2C port for the motion sensor and two spare pins for it
   - It gets its power and sends its data over USB, from a USB 2 port of the Raspberry Pi 5
   - It has to feed the motion sensor with 3.3 V. The motors get their own 5 V supply, never from this board
   - Your other task plans the code for this board, so pick one that works for both
3. **Motion sensor:** Find the sensor that sits on the camera plate and tells us where the camera really points.
   - It should work out roll and pitch by itself, without a compass
   - It needs a new reading at least every 20 ms, over I2C at 3.3 V
   - Look for screw holes and a plug for the wires, because it moves with the camera. The wires stay under 30 cm (our guess)
   - Check that there's free code to read it with the board you picked
4. **Down camera:** Find the color camera that looks straight down from the gimbal.
   - It must see color and take the whole picture at once (global shutter), so shaking doesn't bend the picture
   - It must plug into the camera port of the Raspberry Pi 5. Look for its image sensor in the camera list in the links
   - We need to set exposure, gain and color by hand
   - The drone runs Ubuntu 24.04. Write it down if the maker only promises Raspberry Pi OS
   - Note the delivery time. Our first idea was sold out at one shop and about 3 weeks away at another
5. **Lens and holder:** Find a wide lens that fits the camera, and the holder that puts it at the right height.
   - The view should be about 84° × 68° on this camera. Lens pages often give the angle for another sensor size, so check
   - It needs a filter that blocks infrared from about 650 nm up, in the lens or in the camera
   - The holder has to match the thread and height of the lens and the screw holes of the camera board
   - It should focus at about 0.8 m, and you should be able to lock the focus
   - If a camera comes with the right lens already on it, skip the extra lens and holder
6. **Cables and gray card:** Find the camera ribbon, the USB cable for the controller and one gray card.
   - The ribbon has 22 pins at 0.5 mm on the Raspberry Pi 5 side. The other end has to match your camera
   - It bends with every move of the gimbal. We only found 150 mm so far, so a longer one that fits would help
   - Check on which side the ribbon has its contacts at both ends
   - The USB cable is 0.3 m or shorter, with USB-A for the Raspberry Pi 5 and your controller's plug on the other end
   - The gray card is flat, matte and 18 % gray. We use it to set the colors under the lights of the arena

## What I need from you

- The gimbal list `hardware/parts/gimbal/parts.csv`, with the exact part in each row
- A shop link, price, size, weight, screw holes and data sheet for each part
- A second choice for each part, and one line why you picked the first
- Sizes that Logan can draw the gimbal around

## Links

- [Our first ideas (section "To buy")](../../../docs/notes/drone.md)
- [Pins the controller needs](../../../firmware/gimbal/include/pins.h)
- [Raspberry Pi 5 product brief](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf)
- [Cameras that work with the Raspberry Pi (search for "camera module")](https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README)
- [Raspberry Pi camera guide](https://www.raspberrypi.com/documentation/accessories/camera.html)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Voltage for the motors | 5 V, give or take 4 %, from their own regulator |
| Motor travel | at least 20° to each side on both axes |
| How well the camera stays level | within 3° of level while the drone tilts 15° each way every two seconds |
| Motor size in Logan's drawing now | 19.74 × 8.34 × 23.25 mm, about 4 g each. Other sizes are fine if Logan knows by January 8 |
| Strength of our first idea | 0.8 kg cm per motor, from shop pages |
| Weight of the whole gimbal | about 100 g with motors, camera and sensor (our guess) |
| USB power left on the Raspberry Pi 5 | about 0.37 A for controller, motion sensor and fan together |
| Camera port of the Raspberry Pi 5 | 22 pins, 0.5 mm apart |
| Camera board in Logan's drawing now | 38 × 38 mm |
| Camera picture | at least 1,000 pixels across (our guess) |
| View of the camera | about 84° × 68°. Logan keeps 94° × 78° free, so stay inside that |
| Floor the camera sees | about 4.0 × 3.0 m from 2.25 m up |
| Path of the camera ribbon | up to 130 mm long, loops included (our guess) |
| Our first ideas for this list cost | about $172, without the motors and the USB cable |
| Money for all robots together | at most $5,000 |

## You're done when

- Every row of your list is filled, and each part has a second choice
- A data sheet proves the key number of each part, like the voltage of the motors or the view of the lens
- Each part ships to Virginia, and its stock or delivery time is written down with the day you checked
- The plugs match from end to end: camera, ribbon, Raspberry Pi 5, controller, sensor and motors
- Logan has the motor sizes by January 8 and all the others by January 9

## Working with the others

- Put the motors' size, weight, screw holes and current in your issue by January 8, the rest by January 9, for Logan and Austin
- Logan works out how strong the motors have to be. Use your own estimate until then, and check your pick when you have the number

## Not part of your task

- Ordering. Send me your list and I'll order it through the university. That takes 1 to 2 weeks
- Drawing the gimbal and finding its rubber dampers. Logan C. does that
- The 5 V supply for the motors, its fuse and the wiring plan. Austin T. does those
- The code for the gimbal. You plan that in your other task

Stuck? Ask Anna or Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
