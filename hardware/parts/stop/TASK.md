# Find the stop parts

Find the exact parts that cut the motor power on the mule and the rover when someone hits a red button.

Bhavya assigned this to Ayush B. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/e9

## Steps

1. **Red stop buttons:** Find three big red buttons, two for the mule and one for the rover.
   - Pressed, it stays in and opens its contacts. You turn or pull it to let it out
   - The rover's button needs 4 contacts that open when pressed. The mule's need 2 each
   - One contact switches the 12 V coil of the big relay. The others carry only about 0.5 to 3.4 mA at 3.3 to 5 V
   - Look for "direct opening action" in the data sheet. It means the press itself forces the contacts apart
   - Pick one button family for both robots, so the hole is the same everywhere
2. **Name plates:** Find a yellow emergency stop plate for each of the three buttons.
   - It sits under the button head, so its hole has to match the button's 22 mm size
   - It has to stick out past the button head, so you can still read it
   - Check that button, plate and panel together stay within the panel thickness the button allows
3. **Contactor:** Find the big relay that cuts the motor power, one for each robot, the same model.
   - Open without power, one main contact, made for DC at 30 V or more. It closes only while its 12 V coil has power
   - It carries at least 50 A nonstop, like the breaker. Look for 100 A, because four stalled motors pull about 98 A
   - Keep the coil near 0.5 A. On the rover it shares a 12 V supply with the Jetson and the LiDAR
   - It has to open within 10 ms. Check the time in the data sheet
   - Lower is better. The rover has only about 30 mm above its plate, so check if it may lie on its side
4. **12 V supply for the coil:** Find one small regulator that turns the mule's battery voltage into a steady 12 V.
   - The battery swings from 18 to 25.2 V, and braking motors can lift it to about 26.2 V
   - It feeds only the contactor coil, so 0.5 A is the minimum. Go higher if your coil needs more
   - A finished little board with screw holes and solder pads is what we want
   - The rover doesn't need one. Its coil runs from a 12 V supply that Kyle finds
5. **Switch and spike parts:** Find the small parts around the coil, one set for each robot.
   - Electronic switch: the wheel controller turns it on through 270 Ω. It carries the coil current. No signal means off
   - Spike absorber: sits across the coil, works in both directions, does nothing at 12 V. Get one spare per robot
   - 12 V plus the absorber's clamping voltage has to stay below what the switch can take
   - Don't use a plain diode across the coil. It makes the contactor open much more slowly
   - Braking diode across the contactor: 10 A, 100 V or more, standard silicon, no Schottky type
6. **Sensing parts and plug:** Find the parts that tell the wheel controller what happened, and the stop plug.
   - Optocoupler with a small signal diode, one set per robot. It runs from 12 V through 2.2 kΩ
   - Resistors with 1 % tolerance in the values listed below. A mixed box is fine. The 1 W resistor has its own row
   - One small Schottky diode per robot. It feeds 5 V to the wheel controller
   - Stop plug: one keyed 2-pin pair per robot, with a wire bridge in one half. Pulling it stops the robot
   - The wiring plan shows an XT30 there. Pick a type nobody can mix up with the battery's XT90 plug

## What I need from you

- Your `parts.csv`, with one exact part and a second choice for every row
- In each row: maker, part number, shop link, price, size, screw holes, data sheet
- One line in each row on why you picked it
- A list I can order from

## Links

- [Our first ideas for the mule, under To buy](../../../docs/notes/mule.md)
- [Our first ideas for the rover, under To buy](../../../docs/notes/rover.md)
- [Mule wire list, the stop circuit is wires M16 to M25](../../../hardware/mule/wiring/wires.csv)
- [Data sheet of our motor driver](https://www.farnell.com/datasheets/4726006.pdf)
- [Data sheet of the wheel controller](https://datasheets.raspberrypi.com/pico/pico-2-datasheet.pdf)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Battery | 18 V empty, 25.2 V full |
| Most the motor drivers can take | 30 V |
| Main breaker and wire | 50 A, 10 AWG with ring lugs. The contactor carries at least that |
| Stop circuit | 12 V, 1 A fuse, 20 AWG wire |
| Hole for the button | 22.3 mm with a 3.2 mm notch, that's what our mounts are planned for |
| Wall and room behind the button | 4 mm wall on the mule, 55 mm deep inside, cable out the side |
| Our first contactor idea | 58 mm tall, plus 30 mm free above it. Two M4 holes, 46.2 mm apart |
| Wheel controller signal pin | 3.3 V, 12 mA at most |
| Size of the stop board | about 50 × 70 mm, our guess. The small parts get soldered onto it |
| Resistors | 270 Ω, 470 Ω, 1 kΩ, 2.2 kΩ, 4.7 kΩ, 10 kΩ, 20 kΩ, 30 kΩ, 100 kΩ |
| Extra resistor | 2.2 kΩ for 1 W, one per robot |
| Money | Our first ideas cost about 313 to 328 dollars. All robots together get 5,000 dollars at most |

## You're done when

- Every row in `parts.csv` is filled in and has a second choice
- For each part, you can point to the line in the data sheet that proves its key number
- Each part is in stock at a shop that ships to Virginia
- Coil, 12 V supply, button contact and electronic switch fit together on paper, in volts and amps
- Someone else can open each link and land on exactly that part

## Working with the others

- Clark needs the hole and depth of all three buttons by January 9, so start there. I need the rover contactor's size and holes
- Shaashwat needs size and screw holes of the mule's contactor by January 9. Clark needs those of the mule's 12 V supply
- Nischay needs the screw holes of the mule's contactor and 12 V supply by January 9, for the floor tiles

## Not part of your task

- Ordering. Send me your list and I'll order it through the university. That takes 1 to 2 weeks
- Blank boards, pins and screw terminals. Adam W. finds those. Kyle finds the fuses and their holders
- Safety-rated parts. We only need a plain stop that works without software
- The mounts and the soldering. Clark and Shaashwat draw the mounts, and we solder in the lab after January 19

Stuck? Ask Anna or Adam W. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
