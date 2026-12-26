# Find the drone parts

Find the exact parts we still need for the drone, so I can order them.

Bhavya assigned this to Austin T. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e11

## Steps

1. **Batteries:** Start here and find one more battery that matches the one we have.
   - 6 cells (6S), 6000 mAh, 100C, with a plain XT90 plug and a 7-pin balance plug. Ours is 50C and sold out
   - At most 163 × 55 × 54 mm, with the maker's plus and minus counted in
   - Has to handle about 167 A, the draw with all four motors at full throttle
   - Compare the weights. Ours is 757 g, and our weight plan goes up to 817 g
   - Check that the shop ships lithium batteries to Virginia
2. **Voltage regulators:** Find two small boards that turn battery voltage into 5 V.
   - Input: 18 to 25.2 V. Pick one rated well above that, because plugging in the battery can cause a voltage spike
   - One feeds the Raspberry Pi 5: 5 V and 5 A without a break, also when it's warm
   - One feeds the two gimbal motors: 5 V and at least 3 A
   - Two of the same kind is easiest. The drawing has room for 25.4 × 25.4 mm, 9.5 mm tall, 7 g each
   - Look for screw holes, and note how much current is left when the board gets hot
3. **Radio for the pilot:** Find the remote and the small receiver that sits on the drone.
   - Both use 915 MHz and the same radio system. That keeps them clear of 2.4 GHz noise from USB 3
   - If the remote can't send on 915 MHz itself, add the plug-in module that can. It needs a 2-position kill switch
   - The receiver runs on 5 V and speaks CRSF, so it works with our flight controller
   - When the signal is lost, the receiver has to go silent. Repeating the last command isn't OK
   - Receiver about 20 × 13 × 3 mm and 1 g. Check if the remote comes with batteries and an antenna
4. **Power cables and fuses:** Find the battery lead, two fuse holders and the power lead for the Raspberry Pi 5.
   - Battery lead: 10 AWG silicone wire with the XT90 half that fits our battery. Plain, not the anti-spark kind
   - No fuse in the battery lead. If it blows in flight, the drone drops
   - Two inline holders for small ATM blade fuses, 20 AWG wire, 5 A fuses, all rated above 25.2 V
   - Pi lead: USB-C plug with open wire ends, 18 AWG, under 15 cm, good for 5 A. Get one spare
5. **USB and signal cables:** Find the camera cable and the small wires between the boards.
   - RealSense to Raspberry Pi 5: USB-C to USB-A, USB 3 speed, shielded, 0.3 m or shorter
   - A right-angle plug at the camera is best. A plug that locks with two M2 screws is a plus
   - Two serial links from the flight controller to the Pi's 40-pin header, in 26 to 28 AWG silicone wire
   - One link starts at a 6-pin JST-SH plug with 1.0 mm pitch, the other at solder pads
   - The first pin of that 6-pin plug carries 9 V. It must never reach the Pi, so leave that wire out
6. **Cooler, cards and buzzer:** Find the small things for the two computers.
   - Cooler with a fan, made for the Raspberry Pi 5, with the small 4-pin fan plug. About 14 mm tall or less
   - Card for the flight controller: microSD, 32 GB at most, known for writing without pauses
   - Card for the Raspberry Pi 5: microSD, 32 GB or more, marked A1 or A2
   - Buzzer: 5 V, two wires, and it beeps by itself when it gets power. Our board only turns it on and off
7. **Spare propellers:** Find four sets of the same propellers we already have.
   - 9 inch across with 4.5 inch pitch. One set is two clockwise and two counterclockwise
   - They sit on a 5 mm shaft. The hub has to be 7.5 to 12 mm thick, or the nut can't hold it
   - We don't know yet if ours have two or three blades, so list one of each kind and don't mix them
   - Two blades weigh about 9 g, three about 18 g. I order them after we've looked at ours in the lab

## What I need from you

- The filled list for the drone in `hardware/parts/drone/parts.csv`
- For each part: maker, number, shop link, price, size, screw holes, weight and data sheet
- A second choice for each part, and one line on why you picked the first
- The total price for the drone parts

## Links

- [Our first ideas (section "To buy")](../../../docs/notes/drone.md)
- [The parts we have, with sizes and plugs](../../../docs/notes/parts.md)
- [Kakute H7 flight controller: pins and plugs](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/pinout)
- [Motor controller data sheet](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf)
- [Raspberry Pi 5 product brief](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf)
- [Motor data sheet, with the propeller shaft](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf)
- [RealSense data sheet](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf)
- [PX4: which radios work](https://docs.px4.io/v1.18/en/getting_started/rc_transmitter_receiver.html)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Battery voltage | 18 V empty, 25.2 V full |
| Battery current | about 20 A in hover, peaks of 65 to 80 A, about 167 A at full throttle, all worked out |
| Room for the battery | 163 × 55 × 54 mm inside |
| Weight of the whole drone | about 2.8 kg or less. Each extra 0.4 kg costs about 2 minutes of hover |
| Raspberry Pi 5 | 5 V and 5 A over USB-C. All its USB ports and the fan share 1.6 A |
| Flight controller, 5 V pads | 1.5 A at most. They feed the receiver and the buzzer, never the Pi or the gimbal motors |
| Receiver port | `USART6` on the flight controller, `CRSF` |
| Buzzer pads | `5V` and `Z-` on the flight controller |
| Motor shaft | 5 mm thick, 16 mm long, M5 thread on the top 8.5 mm. The nut needs at least 4 mm of it |
| Our first ideas for this list cost | about $460 to $470, partly our guess |
| Money for all robots together | at most $5,000 |

## You're done when

- Every row in the list is filled in, with the weight in grams
- A data sheet or maker's page proves the key number of each part, like volts, amps or size
- Every part is in stock at a shop that ships to Virginia, on the day you checked
- Every part has a second choice and one line on why
- Benjamin has the size, weight and screw holes of each part on the drone by January 9

## Working with the others

- Benjamin needs the sizes of the regulators, battery, receiver and fuse holders by January 9 to draw the holes
- Megha picks the gimbal motors by January 8. Then check that 5 V and your regulator's current fit them
- Kyle looks for the same kind of battery for the mule and the rover. Agree with Kyle on one pack for all robots

## Not part of your task

- Ordering. Send me your list and I'll order it through the university. That takes 1 to 2 weeks
- The gimbal and its camera. Megha has those. The battery pad and the landing pad are Benjamin's
- The Wi-Fi adapter. Adam W. finds it, and we buy it after the university says yes
- Loose 10, 18 and 20 AWG wire. It's on the supplies list for all robots

Stuck? Ask Anna or Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
