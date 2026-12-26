# Rover with arm: notes for every job

The website shows what to do and what is pending: https://bhavya007-17.github.io/project-hive/#rover. This page keeps the details: every size, where it comes from, and why the job exists.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Checks on paper

### Tip check in the CAD with real materials and masses

Set the real material of every body (all 138 are 'Steel' now) and enter the maker's mass of each bought part. Run the tip check with the feet up at three poses: floor pick in front, floor pick at the side, deck place. It is done when all three ratios are written down; at 1.5 or more each, the four feet can go. The feet are the four small support feet under the old base. "Feet up" means that they do not touch the floor and carry nothing.

- **Why:** The check is static. Arm movement and braking cut the margin, so the rover drives only with the arm folded.
- **Waits for:** Nothing for the first pass. Repeat it with the masses from the job 'Weigh the parts'.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Ratio needed at every pose | 1.5 or more | checked |
| Model result with a 10.3 kg base, feet up | 3.31 front floor pick; 6.86 side floor pick; 8.08 deck place | worked out |
| Base mass for a ratio of 1.5 at the front floor pick | 4.7 kg (6.2 kg for a ratio of 2) | worked out |
| Box in the gripper | 0.24 kg | worked out |

### Arm poses and joint angles in the CAD

Link the real arm into the master, with L2 at 175 mm and L3 at 250 mm. Set three poses with the 127 mm box: floor pick, deck place (DECK_LEFT, yaw 90°) and release. At each pose, and with the elbow moved from 97° to 150°, check that the crank and rod do not jam and that the elbow clears the LiDAR.

- **Waits for:** Reading in the CAD which joint carries the NEMA 23. It is replaced: J1 to J3 all use NEMA 17.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Flange at the floor pick | r 363 mm, z 197 mm (70 mm above the box top) | worked out |
| Flange at the deck place | r 342 mm, z 415 mm; release at z 425 mm | worked out |
| Shoulder to flange | 346 mm floor pick; 366 mm deck; 371 mm release | worked out |
| Elbow inner angle | 107.5° floor pick; 118° to 121° deck place and release; 150° at the far end of the parking window | worked out |
| Elbow position at the floor pick | about r 161 mm, z 344 mm | worked out |
| Shoulder | 20 mm ahead of J1, at z 240 mm | checked |
| Elbow range to check | 97° (box at 340 mm) to 150° | worked out |

### LiDAR field of view against the rover's own parts

Draw the LiDAR's view as a cone in the CAD: apex at the optical center, 96° half-angle about the mount-face normal. Check that nothing of the rover sits inside the cone, the folded arm included. The arm must stow behind the LiDAR, under the 39° line, and inside the base outline. Redo the table of lowest rays once the real mount height is measured.

- **Waits for:** The measured LiDAR height (bench).
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Optical center above the mount face | about 44.5 mm | worked out |
| Cone half-angle (work mode 1) | 96° about the mount-face normal | checked |
| Lowest ray ahead / to the side / behind | 51° below horizontal / 8.5° below / 39° above | worked out |
| Tilt | 45° forward | checked |

### Rover and mule look different from above

Compare the two outlines from above. The robots must differ clearly, by more than about 15 cm, so the drone can tell them apart. The LiDAR wedge at the front and the folded arm at the rear also make the rover asymmetric. Check again after the base is widened.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Rover today | 362 × 325 mm | checked |
| Mule today | 686 × 559 mm | checked |
| Gap asked for | more than about 150 mm | guess |
| Gap after widening to about 0.55 m | about 200 mm on the short sides, about 135 mm on the long sides | worked out |

### Parking beside the mule: reach and wheel clearance

In the assembly, put the rover beside the mule's 217.9 mm deck with a 70 mm gap between the rover's left side and the deck's front edge. Repeat it at 50 mm and at 95 mm. At each gap check three things: the arm reaches the place spot (411 mm at the most), the rover clears the mule's front wheels, and the box center stays within 138 mm of J1 along the deck edge. Keep J1 162.5 mm from the rover's left face, also on the wider base.

- **Why:** The arm alone would allow a 30 mm gap. The obstacle stop keeps 50 mm free, so 50 mm is the lower limit.
- **Waits for:** The mule's finished CAD (due 19 January 2027).
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Gap, rover side to deck front edge | 70 mm; 50 to 95 mm allowed | worked out |
| J1 from the left (loading) face | 162.5 mm | worked out |
| Mule front wheels | 25 mm in front of the deck edge; 25 mm left over at a 50 mm gap | worked out |
| Box along the deck edge | up to 138 mm to either side of J1 | worked out |
| Cargo zone | starts 2 in (50.8 mm) behind the front edge; the box sits 15 mm inside it | worked out |
| Reach needed at a 70 mm gap | 389 mm of the 411 mm limit | worked out |

### Sheet: which wire and which fuse for every circuit

Make one table for the wall of the lab. For every circuit list the wire gauge, the fuse and the connector. The rule: the fuse may never be larger than the wire allows (FRC 2026 Table 8-4).

- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Main path and ground | 10 AWG silicone, 50 A breaker | worked out |
| Each MDD20A branch | 14 AWG pair, 25 A blade fuse | worked out |
| Stepper drivers, regulator inputs, servo rail | 18 AWG, 5 A blade fuse (servo rail 7.5 A) | worked out |
| Stop loop, bus sense, battery sense | 20 AWG with ferrules for the loop (1 A); 22 AWG for the sense wires | worked out |
| Stop ladder and encoders | 24 AWG twisted pair in its own cable; 24 AWG shielded, 6 cores | worked out |

### One wiring diagram of the rover from the wiring list

Draw the whole rover as one diagram from wires R1 to R34: pack, breaker, current sensor, fuse block 1, contactor, fuse block 2, the two MDD20As, the three stepper drivers, the four regulators, the Jetson, the LiDAR, the two servos, the stop loop, the ladder, the data-line contact and the Teensy stop input. Mark which wires the stop button cuts (everything behind the contactor) and which stay live (logic and the servo rail).

- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Wires in the list | R1 to R34 | checked |
| Contactor polarity | +A1 on the battery side, −A2 on the motor-bus side | checked |

### Sheet: every Pico 2 pin and what it does

Make one table of the Pico 2 pins so nobody wires from memory. Use the map in the sources. GP23 is 'do not use' on the Pico. Keep each PWM pin pulled down to ground with 4.7 kΩ.

- **Why:** Rover light-band data pin: not chosen in the research. Pick a free pin and write it here.
- **At home:** yes, a laptop is enough
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Encoder pairs | GP2/3, GP6/7, GP10/11, GP20/21 | worked out |
| Motor PWM / DIR | GP8/9, GP12/13, GP14/15, GP16/17 | worked out |
| Motion sensor I2C | GP4 and GP5 | worked out |
| Stop loop opto / ENABLE / ladder / bus / battery | GP18 / GP19 / GP26 / GP27 / GP28 | worked out |
| PWM pull-down | 4.7 kΩ on each of the 4 inputs | worked out |

### List every bearing in the arm

Open the CAD's bearing parameters. For each bearing in the arm write one row: joint, type, bore, outside diameter, width and count. Cover the J1 turret, both worm shafts, both worm wheel shafts, the crank, the leveling linkage and the gripper rods. The job is done when every joint has a row and the list is ready to order.

- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Bearing types in the CAD | 6905, 6201, 6001, 6801, 6000, 608, 6806, LM8UU | checked |
| Worm shaft bearings | 10 mm bore, 4 of them | guess |

## Holes and mounts

### Redraw the frame in inch 80/20 1010

Draw the frame again from 1 in 1010 rail with 1/4-20 hardware, about 0.55 m wide, in place of the metric 2020 frame. Keep the 160 mm wheelbase and put joint J1 162.5 mm from the left face. Join it with gussets or corner brackets and tap the rail ends. Nobody orders rail before the drawing is signed.

- **Why:** The frame series (1010) is a working assumption that the mule and the research share. Confirm it.
- **Waits for:** Nothing for the drawing. The label on the 80/20 hardware must confirm series 1010 before anybody orders rail.
- **Supplies:** Gusset 47065T216 or corner bracket 47065T236; Drop-in nut set 3136N405
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Rail | 1010, 1 in × 1 in, 1/4-20 slot hardware | worked out |
| Frame width | about 0.55 m | worked out |
| Axle line | about 462 mm | worked out |
| Wheelbase | 160 mm | checked |
| Closed gussets / corner brackets | McMaster 47065T216 (with their own M4 × 10 sets) / 47065T236 (with 1/4-20 × 1/2 in sets) | checked |
| Tap for rail ends | McMaster 2521A621, #7 drill, 1/4-20 into the Ø0.205 in center hole | checked |
| Clearance hole for 1/4-20 | 0.266 in | worked out |
| Screw length rule | length under the head must be less than the part thickness + 0.323 in | worked out |

### Delete the old parts from the CAD

Delete the charge port, the two 3S batteries, the 19 V and 12 V converters, the power button, the 127 mm 'mule block' and the 76.2 mm test cube. After the tip check passes, delete the four support feet under the base, their two drivers and their insert holes. Repair the 13 timeline items that Fusion marks as not healthy.

- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Feet holes | 4 × Ø6.4 | checked |
| Unhealthy timeline items | 13 of 74 | checked |
| Unwanted bodies | 2 packs of 3S, DC-DC 19 V and 12 V, charge port, power button at x −177.5 mm | checked |

### Deck plate and layout plate with their holes

Draw a 6 mm deck plate and a 3 mm layout plate for the electronics. The old limit leaves only 27 to 30 mm above the layout plate, but the contactor, a fuse block and the breaker are taller: raise the limit or put those parts lower. Print in PETG, and in PAHT-CF only where a plate touches a motor driver or the Jetson.

- **Why:** PAHT-CF here is for heat from the driver and the Jetson, which the research names.
- **Waits for:** The redrawn frame.
- **Supplies:** Drop-in nut set 3136N405; Nut 6000N501; Screw 97654A261
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Deck plate | 6 mm, z 120 to 126 mm | checked |
| Layout plate | 3 mm, at z 129 mm; top limit z 159 mm | checked |
| Contactor / fuse block / breaker height | 58.0 / 38.6 / 36.6 mm | checked |
| Thin plate screw | McMaster 97654A261 (3/8 in) with 6000N501 nuts | worked out |
| Thick plate screw | 1/2 in screw of set 3136N405 (part thicker than 0.177 in) | worked out |

### Room for four motors and couplings in the frame

Place the four motor plates on the rail so each motor sits behind its plate and each coupling sits outside its bearing cartridge. Leave Ø48 mm free round each coupling and a window for a hex key to both clamp screws. Check that the left and right motors, which are Ø42 × 135.5 mm, clear each other at the centerline and clear the battery and electronics. Leave a cable exit at the rear cap of each motor for the encoder wire.

- **Supplies:** Drop-in nut set 3136N405 × 8 to 16
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Motor body behind the plate | Ø42 × 135.5 mm | checked |
| Coupling body | Ø41.3 × 53 mm, Ø48 mm free space | checked |
| Plate to rail | 2 to 4 × 3136N405 nuts | worked out |
| Plate reaction | 32 N·m | worked out |

### Seats for the wheel bearings in the cartridge

Draw one printed cartridge per wheel with two seats for flanged 1/2 in hex-bore bearings. It is bolted to its bearing plate with four M5 through-bolts, no inserts, and the plate goes to the rail with 1/4-20 nuts. The coupling sits outside the cartridge. Draw a short test piece with one seat too, to tune the press fit.

- **Waits for:** The wheel and the axle length.
- **Supplies:** M5 × 20 screw 91292A128 × 16 (check the length against the plate and the cartridge); M5 washer 93475A240 × 32; M5 lock nut 93625A200 × 16
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Bearing | flanged, 1/2 in hex bore, 1.125 in outside diameter | checked |
| Seat distance | at least 25 mm apart; the mule uses about 51 mm | worked out |
| Cartridge bolts | 4 × M5 on a 40 mm square; holes Ø5.5; washers on both faces; DIN 985 lock nuts | worked out |
| Material | PETG (decided: printed parts stay PLA and PETG) | checked |

### Trays for the two MDD20A motor drivers

Print one tray per driver on standoffs near the battery. Four holes per board. Leave screwdriver reach to both long edges, 15 mm of open air above the board, and cover or recess the two test buttons on top: they run a motor at full speed with no software.

- **Why:** M2.5, not M3: an M3 screw may bind in a Ø3.0 hole.
- **Supplies:** M2.5 insert 94459A768 × 8; Standoff 98952A107 × 8; Screw 91292A010 × 8
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Board | 78.74 × 88.90 mm | checked |
| Holes | 4 × Ø3.0 through, on 73.66 × 83.82 mm | checked |
| Screw / standoff / insert | M2.5 × 6 (91292A010) into 10 mm standoffs 98952A107 on M2.5 inserts 94459A768 | worked out |
| Insert hole | Ø4.0 × 5.0 mm deep | checked |

### Carrier for the Pico 2 on the interface and stop board

Mount the Pico 2 on 3 to 5 mm standoffs. Keep the USB end clear for the cable bend and keep the BOOTSEL button reachable. Put the board within 150 mm of the MDD20As so the PWM wires stay short.

- **Supplies:** M2 insert 94459A120 × 4
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Board | 51 × 21 mm | checked |
| Holes | 4 × Ø2.1, on 11.4 × 47.0 mm | checked |
| Insert | M2, 94459A120, hole Ø3.3 × 5.0 mm | checked |

### Pad for the BNO085 motion sensor

Make a rigid pad near the turning center of the base, level, with the board's axes along the base frame (x forward). Keep it at least 100 mm from the motors and the power wires. Do not mount it on foam. Record the axes printed on the board.

- **Why:** Magnetic heading is not used, because motors and wires disturb it.
- **Supplies:** M2 insert 94459A120 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes | 4 × Ø2.5 plated, on 20.32 × 17.78 mm | checked |
| Board | 25.6 × 22.7 × 4.6 mm | checked |
| Distance to motors and power wires | at least 100 mm | guess |
| Insert and standoff | M2 insert 94459A120 on 3 mm standoffs | worked out |

### Carrier board and mount for the Teensy 4.1

The Teensy has no mounting holes. Draw a perfboard carrier with socket headers for it and four M2.5 holes, and the four M2.5 inserts under it. Leave the micro-USB end reachable. Keep the stop input (NC4) wire short.

- **Supplies:** M2.5 insert 94459A768 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Board | 60.96 × 17.78 mm | checked |
| Carrier holes | 4 × M2.5 (our own board) | worked out |
| Insert | M2.5, 94459A768, hole Ø4.0 × 5.0 mm | checked |

### Mounts for the three stepper drivers

Put the three DM320T drivers on the electronics plate with air around them. The CAD holds envelopes of 86 × 55 × 20 mm. Their hole pattern was not read, so take it from the real driver or its drawing before cutting. Use M3 inserts.

- **Waits for:** The driver in hand, and the driver's supply range (18 to 30 V or 10 to 30 V).
- **Supplies:** M3 insert 94459A140 (count after the pattern is known)
- **In the CAD:** partly there
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Envelope | 86 × 55 × 20 mm | checked |
| Holes | per the driver's drawing | measure it |
| Insert | M3, 94459A140, hole Ø4.0 × 6.7 mm | checked |

### Mount for the servo bus adapter

Put the Waveshare bus adapter on the electronics plate near the Jetson, with M2.5 inserts. It carries only data and ground, because its 5 A rating is below the 5.4 A of two locked servos. The data wire runs from the adapter through the stop button's third contact to the servos and is 0.5 m long at the most.

- **Waits for:** The adapter in hand.
- **Supplies:** M2.5 insert 94459A768 (count after the board is in hand)
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Holes | per board | measure it |
| Insert | M2.5, 94459A768 | worked out |
| Data wire, total | at most 0.5 m | worked out |
| Adapter rating | 5 A | [checked](https://docs.waveshare.com/Bus_Servo_Adapter_A/FAQ) |

### Tray for the Jetson

Print a tray on standoffs. Read the label first. If it is an Orin Nano developer kit, its board has 4 holes for M2.5 on 86 × 58 mm, and its outline is 103 × 90.5 × 34.77 mm. That is bigger than the block in the CAD (100 × 79 × 35 mm) and about 5 mm too tall for its place under the top deck, so raise the deck or move the Jetson. Leave 10 mm free at the fan, keep the motor drivers out of its warm air, and leave the USB, network and power sides and the card slot open. Print in PAHT-CF where the tray touches the Jetson.

- **Waits for:** The Jetson's label and a measured carrier.
- **Supplies:** M3 insert 94459A140 × 4; Standoff 98952A104 × 4
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit)

| Size | Value | How sure |
| --- | --- | --- |
| Outline, Orin Nano developer kit | 103 × 90.5 × 34.77 mm | checked |
| CAD block | 100 × 79 × 35 mm | checked |
| Holes | 4 × M2.5 on 86 × 58 mm for an Orin Nano developer kit; its board holes are 2.75 mm. Measure any other model | guess |
| Screw, standoff, insert | M2.5 × 6 into M2.5 inserts 94459A768, on 6 mm standoffs | worked out |
| Air at the fan intake | at least 10 mm | guess |

### Clip for the Wi-Fi adapter and holder for its antenna

Make a clip with a strap slot for the USB adapter, on a short USB extension in a USB 3.2 port. Take the antenna outside the shell and stand it upright above the top deck at the rear, outside the arm's sweep and the LiDAR cone. Hold the antenna base on one M3 insert. Keep the antenna away from USB 3 cables.

- **Waits for:** The university's written yes and the first adapter in hand.
- **Supplies:** M3 insert 94459A140 × 1
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Antenna holder | 1 × M3 insert 94459A140 | worked out |
| Adapter | ALFA AWUS036AXM (MT7921AUN) | worked out |

### Drawing of the LiDAR bracket

Draw a 3 mm 5052 aluminum sheet bent to 45° for the front edge of the top deck, with four holes for the LiDAR's screws and two to four slots to the frame. The manual shows the LiDAR from below, so mirror the hole pattern for the bracket's top face. Hold a 1:1 paper print against the real unit before anybody cuts metal.

- **Why:** Do not print this part. Plastic softens below the 85 °C the cover can reach, and it traps heat.
- **Supplies:** Screw 97654A261 × 2 to 4; Nut 6000N501 × 2 to 4; M3 × 8 A2 screws × 4 with washers
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Holes for the LiDAR | 4 × Ø3.4 on Ø51, turned 22.5° from the drawing's center line, 90° apart | checked |
| Center hole | none. The Ø60 mm circle in the maker's drawing is where the cover screws sit, not a collar. Look at the real unit once | worked out |
| Slots to the frame | 2 to 4 × Ø6.8 | worked out |
| Bracket screws into the LiDAR | M3 × 8, A2 stainless, with washers; 5 mm engaged in a 6 mm thread | worked out |
| Plate to the rail | 3/8 in flanged screws 97654A261 with 6000N501 nuts (3 mm is too thin for the 1/2 in screw) | worked out |
| Air on all four sides | at least 10 mm; bottom cover not enclosed; no PLA against it | worked out |

### Bracket for the wrist camera on the gripper

Draw a printed bracket that holds the camera beside the gripper, about 50 mm to the side, never on the shoulder side. It looks down along the jaws and sees both fingertips and the box top. Leave room for the ZHR-4 plug, the cable bend and a hand on the lens ring. Draw it now with the hole pitch as a parameter, and measure the real board before printing.

- **Why:** From the shoulder side the camera would see only about 57 % of the box top. The hole pitch comes from a data sheet and a shop listing.
- **Waits for:** The camera in hand, to check the hole pitch.
- **Supplies:** M2 insert 94459A120 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Board | 38 × 38 mm | checked |
| Corner holes | Ø2.6 on 34 × 34 mm | checked |
| Inner holes | Ø2.8 on 28 × 28 mm | checked |
| Screw and insert | 4 × M2 into M2 inserts 94459A120, or M2 standoffs | worked out |
| View | 70° wide; both fingertips inside | worked out |
| Place | beside the gripper axis, about 50 mm to the side | worked out |
| Lens height for the look at the deck | 150 mm above the box top, arm 316 mm out; the picture covers 210 × 131 mm | worked out |

### Pockets for the wrist servo and the gripper servo

Draw a pocket and a bracket for each ST3215 servo, one at J4 and one in the gripper. Use the 7.4 V case size as adjustable parameters now, because the 12 V case drawing was not read. Measure the servo you receive before printing. Use the servo's own holes, keep its vents clear and leave the horn free to sweep.

- **Waits for:** The servos in hand, before printing.
- **Supplies:** M3 insert 94459A140 as the case holes need
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Case, 7.4 V version | 45.2 × 24.7 × 35 mm | checked |
| Case, 12 V version | not read | measure it |
| Horn | 25-tooth spline, Ø5.9 mm, M3 × 6 horn screw | checked |
| Mass | 55 g each | checked |

### Cradle for the 6S battery

Draw one cradle, low and central, for one 6S LiPo, with 20 mm strap slots and a lead exit for the XT90 plug. It must also take the larger of the two pack types the fleet may use, so it is bigger than the 100C pack. Keep it away from driver heat. Measure the pack you buy and add 2 mm.

- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Inside size, at least | 163 × 55 × 54 mm | worked out |
| 100C pack | 158 ± 5 × 46 ± 2 × 52 ± 2 mm, 817 g | checked |
| 50C pack | 150 × 50 × 47 mm (± 5 each) | checked |
| Strap | 20 mm wide | worked out |

### Wall for the main breaker, reachable from outside

Draw a wall on the frame for the breaker, where a person can reach it from outside. It is the main switch, so leave finger room at the lever. Make the hole spacing a parameter and measure the real part before drilling, because the sheet gives no hole-to-hole size.

- **Waits for:** The breaker in hand, before drilling.
- **Supplies:** 1/4-20 insert 94459A737 × 2
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Footprint | 73.4 × 48.3 mm | checked |
| Holes | 2 × Ø6.60 on a diagonal; about 56.6 mm apart along, 27 to 28 mm across | worked out |
| Height | 36.6 mm plus lever travel | checked |
| Fastener | 1/4-20 into a 1/4-20 insert (94459A737 or 94459A390) or a nut | worked out |

### Mounts for the two fuse blocks

Put block 1 (always live) and block 2 (behind the contactor) on the power plate so that the cover comes off while the block stays in place. If you buy a cheaper six-way blade block than the Blue Sea 5025, measure it first.

- **Waits for:** The block in hand.
- **Supplies:** M4 insert 94459A170 (count after the block is in hand)
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Blue Sea 5025 size | 124.3 × 84.2 × 38.6 mm | worked out |
| Holes | #8 or M4; positions not read | measure it |
| Insert | M4, 94459A170, hole Ø5.6 × 9.2 mm | worked out |

### Mount for the contactor

Through-bolt the contactor to the electronics plate with two M4 bolts, washers and nyloc nuts. An insert is too weak at this torque. Leave 30 mm above the M5 terminals for lugs and a tool. Mark +A1 (battery side) and −A2 on the plate. The regen diode sits on the terminals with its leads at 50 mm or less and at least 5 mm from the plate.

- **Supplies:** Washer 93475A230 × 2; M4 lock nut 93625A150 × 2
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes | 2 × M4, 46.2 mm apart | checked |
| Body | Ø39.9 mm; flange 53.85 mm; 58.0 mm tall | checked |
| Terminals | M5 × 0.8, 17.8 mm apart, 3.4 to 4.5 N·m, at most 7 threads deep | checked |
| Washer and lock nut | 93475A230 and 93625A150 | worked out |
| Bolt torque | 2.3 N·m | worked out |

### Panel hole for the red stop button

Draw the hole for the IDEC button in a rear corner panel of the top deck. A person must reach it from any side, and it must sit outside the LiDAR cone and the arm's sweep. Leave room behind the panel and for the nameplate under the button.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Hole | Ø22.3 +0.4/0 | checked |
| Anti-rotation notch | 3.2 mm wide; 24.1 mm dimension on IDEC's drawing | checked |
| Panel | 0.8 to 6 mm thick | checked |
| Locking ring torque | 2.0 N·m | checked |
| Terminals | M3, 16 AWG at most | checked |
| Head | Ø40 mm, 32 mm proud | checked |
| Room behind the panel | 48.7 mm plus about 20 mm for the wire bend | checked |

### Mount for the stop board

Mount the stop board (perfboard about 50 × 70 mm) on the plate within 150 mm of the Pico 2, so the GP18, GP19, GP26 and GP27 wires stay short. Keep the 24 V wires apart from the Pico wires.

- **Supplies:** M3 insert 94459A140 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Size | about 50 × 70 mm | guess |
| Holes | 4 corner holes; measure the board | measure it |
| Insert | M3, 94459A140 | worked out |
| Distance to the Pico | within 150 mm | worked out |

### Mounts for the four Pololu regulators

Mount the four regulators on the power plate with 5 to 10 mm of air between modules. Each takes three screws. The board is its own heatsink, so leave air above.

- **Waits for:** Pololu's dimension diagram, for the hole positions.
- **Supplies:** M2 insert 94459A120 × 12
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Board | 25.4 × 25.4 mm, 9.5 mm tall | checked |
| Holes | 3 × Ø2.18 (0.086 in) | checked |
| Screw and insert | M2 × 6 into M2 inserts 94459A120, or M2 standoffs | worked out |
| Air between modules | 5 to 10 mm | guess |

### Clip for the current sensor on the main lead

The Matek board has no screw holes. Hold it with a printed clip or heat shrink on the main wire, between the breaker and fuse block 1. Keep the wire short.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Board | 27 × 20 × 6 mm | checked |

### Mounts for the light band and the buzzer

Run the WS2812B band round the top deck edge, held every 100 mm. Put the buzzer at the rear. Keep both outside the LiDAR cone. There is no 24 V beacon on this robot.

- **Supplies:** M3 insert 94459A140 (count after the band length is known)
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Light band holder | M3 insert every 100 mm | guess |
| Insert | M3, 94459A140 | worked out |

### Cable ways, grommets and the arm cable path

Draw the route of every cable, with tie slots and a grommet at every panel crossing. Lead the arm's USB and servo wires through J1 to J4 with a loose loop at each joint; J1 has no slip ring, so its travel must stop before the cable winds up. Leave paths for the antenna, its USB extension and the Ethernet cable to the LiDAR.

- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Tie slot | 4 × 2 mm | checked |
| Cable hole | at least 10 mm | checked |
| Bend radius | 10 × the cable diameter or more | worked out |
| Ties and mounts | McMaster 7338K37; mounts 7566K25 and 7566K27 | worked out |
| Encoder cables | 50 mm or more from motor leads | guess |

### Body shell and covers for the new base

Redraw the shell for the wider frame. Give it openings for the breaker lever, the stop button, the antenna, the cables and the Jetson's cooling air. Close the old LiDAR window in the front, because the LiDAR now sits on top of the deck. Every cover must come off with a hex key, so a person can reach the fuses.

- **Why:** The CAD also shows a status display. No job or part uses it, so leave it out unless the team decides otherwise.
- **Waits for:** The redrawn frame.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Shell today | 360 × 325 mm, 2.5 mm thick, bottom z 30 mm, deck z 166 mm | checked |
| Air at the Jetson fan | at least 10 mm | guess |
| LiDAR cone and arm sweep | nothing of the shell inside them | worked out |
| Largest printed part | 240 mm (225 mm preferred) | checked |

### Turret plate and the belt drive for J1

Draw the turret plate of joint J1 and its belt drive: a 20-tooth motor pulley on an HTD 3M belt. Read the turret pulley and the belt length from the CAD and write both into the drawing. Put the angle-sensor magnet on the J1 output shaft and the sensor board on the fixed side.

- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Turret plate | 110 mm, z 128 to 138 mm | checked |
| Belt | HTD 3M, 20-tooth motor pulley | checked |
| J1 from the left face | 162.5 mm | worked out |
| Stepper face | 4 × M3 on a 31 ± 0.2 mm square, Ø22 pilot (0/−0.05), thread at least 4.5 mm | checked |

### Housings for the J2 and J3 worm sets

Draw one housing for J2 and one for J3. The worm sits on its own 10 mm shaft between two bearings with shoulders that take the axial push, and a 5 to 10 mm coupling joins it to the stepper. The worm wheel sits on a 12 mm shaft, 42.5 mm away. Make the bores and the distance parameters.

- **Why:** Without power the arm stays up only if these gears lock by themselves. KHK does not guarantee it.
- **Waits for:** The worm and wheel in hand, before printing, to check the bores. Another make than KHK may have other sizes.
- **Supplies:** Lock nut 93625A100; Lock nut 93625A150
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Center distance | 42.5 mm | checked |
| Worm | bore 10 H7, hub Ø20, pitch Ø25, outside Ø28, face 30 mm, length 40 mm, M4 set screw | checked |
| Worm wheel | bore 12 H7, hub Ø35, pitch Ø60, outside Ø64.5, face 14 mm, hub width 10, total length 24 mm | checked |
| Stepper shaft | Ø5 (0/−0.012), 24 ± 1 mm long, flat 4.5 mm across over 15 mm | checked |
| Lock nuts | M3 93625A100; M4 93625A150 | worked out |
| Hubs | tap an M4 set-screw hole in each; flat on each shaft | worked out |
| Angle-sensor magnet | on the wheel shaft end (J2) or the crank shaft (J3), no steel near it | worked out |
| Joints | through-bolts with DIN 985 lock nuts, no inserts | worked out |

### Mounts for the three joint angle sensors and the six end switches

For J1, J2 and J3, fix a round magnet to the end of the output shaft and a sensor board on the fixed side, centerd on the shaft. Take the air gap from the sensor's data sheet and make it adjustable. Mount two normally closed micro switches per joint, just before the hard ends of travel; the sensors give the angle, the switches only guard the ends.

- **Waits for:** The sensor board in hand and its data sheet.
- **Supplies:** M2 or M3 inserts as the board needs
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Sensor | AS5048A, 14 bit, SPI, with a diametric magnet | guess |
| Air gap | per the sensor's data sheet (not read) | measure it |
| Switches | 6, normally closed | guess |
| Keep away | no steel screws and no other magnets near the sensor magnet | worked out |

### Rescale the gripper in the CAD

The CAD gripper was built for a 76.2 mm box (100.2 mm open, 14 mm per jaw). Rescale it for the 127 mm box. Lengthen the LM8UU guide rods, add TPU pads on the jaws, and put both fingertips inside the wrist camera's view. Check that the 12 V servo fits its pocket. Keep the mechanism: one ST3215 drives two parallel jaws.

- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Open | 147 mm | worked out |
| Closed, empty | 107 mm | worked out |
| Travel per jaw | 20 mm | worked out |
| Force | about 5 N per jaw (0.24 kg box, friction 0.5 guessed, safety factor 2) | worked out |
| Fingertips above the floor | 10 mm | checked |

### Mounts for the J2 and J3 steppers

Draw a bracket for each of the two NEMA 17 steppers that drive J2 and J3. The Ø5 motor shaft must line up with the worm shaft, with room for the coupling between them. Leave open air round the motor, because steppers get hot at standstill.

- **Why:** The CAD still has a NEMA 23 in its parameters. J1, J2 and J3 all use NEMA 17.
- **Waits for:** The arm drawing (J2 and J3 shoulder positions).
- **Supplies:** M3 screws (length = plate thickness + up to 4.5 mm)
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Face holes | 4 × M3 on a 31 ± 0.2 mm square | checked |
| Pilot | Ø22 (0/−0.05) | checked |
| Thread depth in the motor | at least 4.5 mm | checked |
| Body | 42.3 mm square, 48 mm long | checked |
| Clearance hole | Ø3.4 for M3 | worked out |
| Printed holes | Ø3.4 for the four M3 screws; Ø22 plus clearance for the pilot | worked out |

### Wrist joint J4

Draw the J4 joint: one ST3215 servo turns the gripper about the vertical axis, ±120°. Its horn screw is M3 × 6. The wrist flange to the grasp point is 120 mm. Route the camera cable and the gripper servo cable through it with a service loop and a stop on the travel, so they never wind up.

- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Range | ±120° | checked |
| Flange to grasp point | 120 mm | checked |
| Horn screw | M3 × 6 | checked |

## Parts to make

### Cut and join the frame

When the redrawn frame is signed, order the 1010 rail cut to length (8020.net cuts for about \$3 a cut). Join it with the gussets and corner brackets, tap the rail ends 1/4-20, and check that it is square. Do not cut anything before the drawing is signed.

- **Waits for:** The signed frame drawing.
- **Supplies:** Gusset 47065T216 / corner bracket 47065T236; Tap 2521A621
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Rail | 1 in × 1 in 1010 | worked out |
| Price | \$0.45 per inch and \$3 per cut (about \$70 in all) | guess |
| Tap | 1/4-20, McMaster 2521A621, #7 drill | checked |

### Four motor plates from 1/4 in aluminum

A university shop cuts four plates from 1/4 in 6061, one per motor. Each has four slotted screw holes, so the motor can be lined up with the bearings, and a center hole for the motor's round boss. Two to four drop-in nuts hold it to the rail.

- **Why:** Check one real motor first: the maker's drawing is the only source for the face.
- **Waits for:** One motor in hand, to check that no gearbox screw head stands proud of the face.
- **Supplies:** Screw 91290A144 × 16; Loctite 243
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Slots | 4 × Ø4.5, slotted ±0.5 mm, on a Ø35 circle, at 45° to the gearbox screws | worked out |
| Center hole | Ø26.1 pilot for the Ø26 × 2 mm boss | checked |
| Gearbox thread | 4 × M4, 5 mm deep | checked |
| Screw | M4 × 10 class 12.9 (91290A144) for a 6 to 6.35 mm plate: at most plate thickness + 4.5 mm | worked out |
| Load on the plate | 32 N·m of reaction | worked out |

### Four live wheel axles

Cut four lengths of 1/2 in hex shaft. Turn the coupling end of each down to Ø12 mm over the hub's bore length. The wheel sits between two collars. No wheel load may ever hang on the motor shaft. The length comes from the CAD once the frame is signed.

- **Waits for:** The signed frame drawing and the coupling hub's bore length.
- **Supplies:** Shaft collars 1/2 in hex × 8
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Shaft | 1/2 in hex | checked |
| Turned end | Ø12 mm, over the hub's bore length (to confirm) | worked out |
| Total hex shaft | about 24 in for four axles | guess |

### Print four bearing cartridges

Print the cartridges in PETG. First print a short test piece with the two bearing seats and press a bearing in; adjust the bore until it presses in firmly. Then print four cartridges. Check by hand that the axle turns freely in both bearings.

- **Waits for:** The seats drawn (job 'Seats for the wheel bearings').
- **Supplies:** M5 × 20 screw 91292A128 × 16; M5 washer 93475A240 × 32; M5 lock nut 93625A200 × 16
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Bearing outside diameter | 1.125 in | checked |
| Material | PETG | checked |
| Bolts | 4 × M5 on a 40 mm square | worked out |

### Assemble the four wheel drive modules

For each wheel, bolt the motor to its plate with thread glue, press two bearings into the cartridge, slide the axle through and fit the wheel between two collars. Fit the jaw coupling outside the cartridge. Turn the axle by hand: it must not bind, and no wheel load may rest on the motor shaft.

- **Waits for:** The plates, cartridges, axles, bearings, wheels and the first coupling.
- **Supplies:** Loctite 243; M4 × 10 screws 91290A144
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Motor screws | M4 × 10 class 12.9, Loctite 243 into the metal face | worked out |
| Coupling clamp screws | M4, 4.6 N·m, 3 mm hex key | checked |
| Free space round the coupling | Ø48 mm | worked out |

### Make the LiDAR bracket in the university shop

A university sheet-metal shop cuts and bends the 3 mm 5052 aluminum bracket to 45° from the signed drawing. Before the LiDAR goes on, check a 1:1 paper template of the four holes on the real unit.

- **Waits for:** The signed bracket drawing and the LiDAR label.
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts
- **Parts:** [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Material | 3 mm 5052 aluminum | checked |
| Angle | 45° | checked |
| Cost | \$10 to \$30 at a university shop (\$30 to \$60 at list price) | guess |

### Arm links, crank, rod and leveling linkage

Make the two arm links and the J3 drive: L2 is 175 mm, L3 is 250 mm. J3 turns through a crank and a 175 mm rod from the base. A leveling linkage keeps the wrist flange level. Joints take through-bolts with DIN 985 lock nuts, never inserts. The crank and rod must not toggle between 97° and 150° at the elbow.

- **Waits for:** The arm in the CAD (job 'Arm poses and joint angles').
- **Supplies:** Lock nut 93625A100 (M3) and 93625A150 (M4)
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Links | L2 175 mm; L3 250 mm | worked out |
| Wrist flange to grasp point | 120 mm | checked |
| J4 range | ±120° | checked |
| Elbow range checked | 97° to 150° | worked out |

### Assemble J2 and J3: shaft, bearings, worm, wheel

For each joint, mount the worm on its 10 mm shaft with two bearings and the wheel on its 12 mm shaft. Lock both hubs with an M4 set screw on a shaft flat, with thread glue, and join the worm shaft to the stepper. Set the center distance and turn the stepper by hand: the wheel must turn smoothly over its whole travel.

- **Why:** Do not print the worm wheel: plastic creeps under a steady load.
- **Waits for:** The first worm pair, bought for the test.
- **Supplies:** Thread glue for metal (Loctite 243); M4 set screws
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Center distance | 42.5 mm | checked |
| Backlash | 0.04 to 0.14 mm | checked |
| Worm mass / wheel mass | 0.12 kg / 0.37 kg | checked |
| Bearings | 4 with 10 mm bore (plus 2 shaft couplings) | guess |
| Set screws | M4, tapped into the hub, never into the teeth | worked out |

### Print and build the gripper

Print the two parallel jaws and the servo mount. The jaws slide on LM8UU linear bearings and rods. Print TPU pads for the fingertips. Fit one ST3215 servo to drive both jaws.

- **Waits for:** The rescaled gripper drawing and the servo in hand.
- **Supplies:** LM8UU × 4; TPU filament
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Open / closed empty / per jaw | 147 mm / 107 mm / 20 mm | worked out |
| Bearings | 4 × LM8UU | checked |
| Servo | ST3215, 12 V | checked |
| Inserts | M2.5 94459A768 or M3 94459A140 | worked out |

### Print the wrist camera bracket

Print the bracket in PETG and press four M2 inserts in. Fit the camera and check that both fingertips are in view with a quick picture.

- **Waits for:** The camera in hand.
- **Supplies:** M2 insert 94459A120 × 4
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Insert | M2 94459A120, hole Ø3.3 × 5.0 mm | checked |

### Arm test plate and a block of deck height

Build a fixed plate that carries the whole arm (turret, J1 to J4, gripper, wrist camera) with its own power. J1 stands 162.5 mm from the plate's near edge, as on the rover. Beside it stands a block with its top at 217.9 mm; mark its front edge 50, 70 and 95 mm from the plate's edge.

- **Why:** The arm is built and tested here before the rover's base exists. A university shop cuts the plate.
- **Waits for:** The arm drawing and the signed plate size.
- **Supplies:** 127 mm test cube (printed; see arena)
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Block top height | 217.9 mm | worked out |
| J1 to the near edge, then to the block edge | 162.5 mm; then 70 mm (50 to 95 mm) | worked out |
| Box on the block | center about 129 mm behind the block's front edge (cargo zone 50.8 mm + 15 mm + half the 127 mm box) | worked out |
| Plate size | from the CAD | measure it |
| Test box on the floor | center 363 mm from J1 | worked out |

### Print the trays, carriers and clips

Print the MDD20A trays, the Pico 2 carrier, the BNO085 pad, the Jetson tray, the Wi-Fi clip, the stop button pod (if it is not cut from a plate) and the current sensor clip. Use PETG (PAHT-CF where a plate touches a driver or the Jetson). Press the inserts in with the temperature-controlled iron and the insert tips.

- **Waits for:** The mount jobs.
- **Supplies:** Inserts as listed in each mount job
- **In the CAD:** partly there
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Iron temperature | about 245 °C for PETG; about 225 °C for PLA | checked |
| Insert depth | blind hole = insert length + 1 mm | worked out |

### Build the stop board

On a perfboard of about 50 × 70 mm, solder the stop-loop parts: the loop opto, the ladder resistors, the bus sense divider, the ENABLE switch and the coil suppressor connections. Check every joint with a meter before it gets power. Fit the XT30 stop plug with its jumper. There is no reset button: the rover re-arms only from the app.

- **Supplies:** Perfboard; Resistor set; PC817, 1N4148, AQV252G, P6KE18CA; XT30 plug pair
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Loop opto | 2.2 kΩ, PC817 LED with 1N4148 reversed across it; output to GP18 with 10 kΩ to 3.3 V | worked out |
| ENABLE | GP19, 270 Ω to the AQV252G LED, 4.7 kΩ to ground; pad drive 12 mA | worked out |
| Ladder | 5 V, 1.0 kΩ, NC2 contact with 470 Ω across it, 470 Ω, ground; node A to GP26 through 20 kΩ with 30 kΩ to ground | worked out |
| Bus sense | 100 kΩ to GP27, 10 kΩ to ground; 2.2 kΩ 1 W bleeder | worked out |
| Coil suppressor | P6KE18CA across the coil leads at the contactor, leads at most 30 mm | worked out |

### Build the interface board for the Pico 2

Solder a perfboard with sockets for the Pico 2, one 4.7 kΩ resistor to ground at each of the four PWM pins, headers for the four encoders, and terminals for the motor drivers, the motion sensor and the stop board. Follow the pin sheet. Before the Pico goes in, check with a meter that no pin is shorted and that each PWM pin reads 4.7 kΩ to ground.

- **Why:** The resistors keep the wheels braked when the Pico resets or dies.
- **Waits for:** The pin sheet and the first Pico 2.
- **Supplies:** Perfboard; Resistor set; XH headers and screw terminals
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Encoder pairs | GP2/3, GP6/7, GP10/11, GP20/21 | worked out |
| PWM / DIR pins | GP8/9, GP12/13, GP14/15, GP16/17 | worked out |
| Motion sensor | GP4 and GP5 (I2C) | worked out |
| PWM pull-down | 4 × 4.7 kΩ to ground | worked out |
| Wire to the motor drivers | under 150 mm | worked out |

### Build the Teensy 4.1 carrier

Solder socket headers for the Teensy on the perfboard carrier, with terminals for three stepper drivers, three SPI angle sensors, six end switches and the stop contact. Add the 2.2 kΩ resistor from the stop input to 3.3 V. Check each line with a meter before the Teensy goes in.

- **Waits for:** The arm firmware's pin file and the Teensy.
- **Supplies:** Perfboard; Pin headers and screw terminals; 2.2 kΩ resistor
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Stop input pull-up | 2.2 kΩ to 3.3 V (1.5 mA) | worked out |
| Pins | from the arm firmware's pin file | measure it |
| Bus sense input | divider not sized yet; the pin takes 3.3 V at most | measure it |

## Wiring

### Wire the main power path

Wire with 10 AWG silicone wire in this order: battery XT90, 50 A breaker, current sensor, fuse block 1 (always live), contactor +A1, contactor −A2, fuse block 2 (behind the contactor). Put the regen diode across the contactor, cathode on +A1. Join the negatives of the battery and both blocks. Plug or pull the XT90 only with the breaker open.

- **Supplies:** 10 AWG silicone wire; XT90 pair; Ring lugs 1/4 in and M5; Heat shrink
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Wires | R1 to R8 | checked |
| Lug torque on the contactor | 3.4 to 4.5 N·m | checked |
| Regen diode | 10 A, at least 100 V, standard silicon | worked out |
| Wire | 10 AWG silicone, 0.3 m or shorter at the pack | worked out |
| Lugs | 1/4 in ring with boots on the breaker; M5 on the contactor; #8 rings on the fuse blocks | worked out |
| Diode leads | 50 mm at the most | worked out |
| Soldering iron for the XT90 | 75 W or more | guess |

### Wire the fused branches behind the two blocks

Block 2 (behind the contactor): circuit 1 and 2, each a 25 A blade fuse and a 14 AWG pair to an MDD20A. Circuits 3, 4, 5: 5 A fuses and 18 AWG to the three stepper drivers. Circuit 6: 1 A and 22 AWG to the stop board's bus sense. Block 1 (always live): four 5 A fuses and 18 AWG to the two 12 V and the two 5 V regulators; one 1 A fuse and 22 AWG to the battery sense divider on GP28. Twist each motor pair.

- **Supplies:** 14 AWG, 18 AWG, 22 AWG wire; Blade fuses
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Wires | R9 to R19 | checked |
| MDD20A branch fuse | 25 A (at least 12.5 A, at most 30 A) | worked out |
| DM320T supply | 18 to 30 V per the maker's manual | checked |

### Wire the four regulator outputs

Regulator 12 V #1 feeds the Jetson DC jack (5.5 × 2.5 mm plug), the LiDAR (its DC 3.5 × 1.35 mm jack) and the stop-loop coil supply. Regulator 12 V #2 feeds the servo rail. Regulator 5 V #1 feeds the Pico 2, the Teensy, the encoders and the stop ladder. Regulator 5 V #2 feeds the light band and the buzzer. Feed the Pico's VSYS through a Schottky diode and cut the Teensy's VIN–VUSB pad so two 5 V sources do not feed each other.

- **Waits for:** The Jetson's label. If it is not an Orin Nano kit, read its input range first.
- **Supplies:** Barrel pigtails; 18 AWG and 20 AWG wire
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit), [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Wires | R15 to R22 | checked |
| Jetson jack | 5.5 × 2.5 mm; an Orin Nano kit takes 9 to 20 V, so 12 V is fine | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Load on 12 V #1 | about 3.6 A (Jetson about 25 W guessed, LiDAR 13 W, coil 5.5 W) | guess |
| Pico and Teensy back-feed fix | diode on VSYS; cut VIN–VUSB pad | guess |

### Wire the servo rail with its own fuse

Feed the two ST3215 servos from regulator 12 V #2 through a 7.5 A inline blade fuse and 18 AWG wire, each servo on its own cable. Take the 12 V straight from the fused rail. The servo adapter carries only data and ground: it is rated 5 A, and two locked servos draw 5.4 A.

- **Supplies:** Inline blade holder; 7.5 A blade fuse
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Servo draw when locked | 2 × 2.7 A = 5.4 A | checked |
| Fuse | 7.5 A blade (the next size above 5.4 A) | worked out |
| Rail floor under stall | 11.5 V or more | worked out |
| Adapter rating | 5 A | [checked](https://docs.waveshare.com/Bus_Servo_Adapter_A/FAQ) |

### Wire the stop loop and the red button

Wire the coil loop with 20 AWG and ferrules: regulator 12 V #1, 1 A inline fuse, button contact NC1, the XT30 stop plug (jumpered), the contactor coil, the ENABLE switch, ground. Put the P6KE18CA across the coil leads at the contactor. The coil is not polarised. A press opens the loop and the contactor opens within 10 ms.

- **Supplies:** 20 AWG wire; Ferrules; XT30 pair
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Wires | R23 to R30 | checked |
| Coil loop fuse | 1 A | worked out |
| Coil | 12 V, 461 mA, 5.5 W, pickup 9.6 V | checked |

### Wire the ladder and the other three stop contacts

Run contact NC2 with its two resistors on a cable of its own to node A on the stop board. Put contact NC3 in the servo data wire and contact NC4 between the Teensy's stop pin and ground. Then press the button and measure: node A must go from about 1.6 V to about 2.4 V, and the servo data wire must be open.

- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Wires | R31 to R34 | checked |
| Ladder levels | 1.60 V released; 2.42 V pressed (without the ADC divider) | worked out |
| Data line | at most 0.5 m; 10 kΩ pull-up | worked out |
| NC4 pull-up current | 2.2 kΩ to 3.3 V gives 1.5 mA, above IDEC's 1 mA reference | worked out |
| Long run | NC3 carries less current than its maker advises: run the servos for an hour and count lost packets | worked out |

### Wire the four wheel motors and encoders

Wire the left motors to MDD20A #1 and the right motors to #2, one channel each. Wire PWM and DIR from the interface board, and each encoder to its Pico pins with shielded cable, the shield grounded at the Pico end only. Solder 0.1 µF across each motor and cover the drivers' test buttons, which run a motor at full speed.

- **Waits for:** The bench check of the encoder: 15 or 17 pulses per turn, and its output type.
- **Supplies:** 24 AWG shielded 6-core; JST XH housings; JST VHR-2N and SVH crimps; 0.1 µF capacitors × 4
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver), [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Encoder pairs | GP2/3, GP6/7, GP10/11, GP20/21 | worked out |
| PWM / DIR pins | GP8/9, GP12/13, GP14/15, GP16/17 | worked out |
| Encoder supply | 3.3 V from the Pico | worked out |
| PWM frequency | 20 kHz | checked |
| Encoder plug | JST XH 2.54 mm, 4 pins: ground, A, B, supply | worked out |
| Signal wires | PWM and DIR under 150 mm | worked out |
| Encoder cable | 24 AWG, 6-core, shielded; 50 mm or more from motor leads and USB | guess |

### Wire the motion sensor and the current sensor to the Pico 2

Join the BNO085 to the Pico 2 over I2C on GP4 and GP5 with the STEMMA QT cable. Join the Matek current sensor over I2C with a JST-GH cable no longer than 30 cm. Measure the I2C pull-up voltage of the Matek board first: above 3.3 V it would damage the Pico. Wire the battery divider to GP28.

- **Supplies:** STEMMA QT cable; JST-GH cable
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| I2C pins | GP4 and GP5 | worked out |
| Cable lengths | under 30 cm for I2C on JST-GH | worked out |
| Battery sense | GP28 | worked out |

### Wire the Teensy, the three drivers, the sensors and the end switches

Wire the Teensy 4.1 to the three DM320T drivers (step, direction, enable) with the pins that the arm firmware uses. Wire the three joint angle sensors over SPI. Wire the six end switches normally closed. Run the stepper cables as twisted pairs away from the sensor cables. Join the Teensy's USB to the Jetson.

- **Waits for:** The forked arm firmware and its pin file.
- **Supplies:** 24 AWG wire; JST or screw terminals as the boards need
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Pins | from the arm firmware's pin file | measure it |
| End switches | 6, normally closed, 2 per joint | guess |
| Stepper current | rated 2.0 A per phase | checked |

### Wire the Jetson's USB ports and its Ethernet to the LiDAR

Plug the Pico 2, the Teensy, the wrist camera and the Wi-Fi adapter into the four USB-A ports. An Orin Nano kit has only four, so the servo adapter goes into the USB-C port. Keep the Wi-Fi adapter on its extension, away from other USB 3 cables, and plug the LiDAR into the Ethernet port. Then run all five devices together and measure the current: nothing may drop out.

- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit), [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| LiDAR | 192.168.1.62; Jetson eth0 192.168.1.2/24, no gateway | checked |
| Camera current | 200 mA at most | checked |
| USB current limit | 0.5 A per USB-A port; the switch of each pair of ports cuts at 3 A | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Wi-Fi adapter | up to 0.54 A, a little over one port's 0.5 A | worked out |

### Wire the light band and the buzzer

Run the WS2812B band and the 5 V buzzer from 5 V regulator #2, driven by the Pico 2. Pick a free Pico pin for the band data and write it on the pin sheet. There is no 24 V beacon or buzzer on this robot.

- **Supplies:** WS2812B band; 5 V buzzer
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Supply | 5 V regulator #2 | worked out |
| Data pin | not chosen | measure it |

## Firmware and software on the robot

### Wheel firmware on the Pico 2

Fork linorobot2_hardware (jazzy branch, Apache-2.0) and remove its kinematics. Run the 100 Hz wheel loop on core 1 and micro-ROS on core 0, with the topics below. Port safety rules M1 to M12 from Husarion's rosbot-firmware; stop rule F1 takes the place of M10. It is done when it builds, and a test covers each rule.

- **Why:** The simulation twin does not run this firmware, so the rules are tested on the bench.
- **Waits for:** Pico 2 boards and the BNO085.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver), [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Command timeout in the Pico | 0.2 s: set PWM to 0 (brake) and latch DISARMED | worked out |
| Hardware watchdog | 0.25 s, fed only while core 1 checked in within 50 ms and core 0 within 500 ms | worked out |
| Stall rule | duty 0.6 or more and speed under 0.3 rad/s for 0.5 s: disarm | guess |
| Wrong direction | duty 0.5 or more with speed opposite at 0.6 rad/s for 0.1 s: disarm | guess |
| Overspeed | above 1.3 × the clamp for 0.2 s: disarm | guess |
| IMU rate | 50 Hz (set the update period to 10 ms for 100 Hz) | worked out |
| Reset cause | report watchdog or power-on after every reset | worked out |
| Wheel speed clamp | 1.2 × speed limit ÷ wheel radius: 7.1 rad/s at 0.3 m/s on a 4 in wheel | worked out |
| Pinned commit of linorobot2_hardware | 3d18632 | checked |
| Topics | `_motors/cmd` in; `_motors/feedback` and `_imu/data` out | checked |
| USB and time | fixed USB names for both controllers (udev); repeat the micro-ROS time sync while running | worked out |
| Licenses to flag | arduino-pico LGPL-2.1; encoder library LGPL-3.0 | checked |

### Stop rules F1 to F7 in the Pico firmware

Add stop rules F1 to F6 to the Pico firmware; F7 goes into the arm firmware. When GP18 goes high, the same loop pass sets all PWM to 0, GP19 low and the state to DISARMED. Nothing but a re-arm command from the app may arm it again, and only when every re-arm condition below holds. STOP ALL in the app stops the wheels but leaves the motor power on; only the red button, a fault, or a rover that moves although it is stopped opens the contactor.

- **Waits for:** The stop board, for the bench test. The code and its tests can be written before.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Re-arm conditions | GP18 low for 0.5 s; GP26 in the released band; wheels below 0.05 rad/s; commands zero; if the contactor was opened, GP27 below battery − 3 V | worked out |
| Contactor must close | GP27 reaches battery − 1.5 V within 100 ms after GP19 goes high, else fault | worked out |
| Welded contactor | GP19 low but GP27 above battery − 1 V for 2 s | worked out |
| Stuck contact or open loop | GP18 and GP26 disagree for more than 50 ms | worked out |
| Lost bus | armed and GP27 below battery − 3 V | worked out |
| Stopped rover moves | over 0.02 m/s for 0.2 s: open the contactor | guess |
| Voltage bands on GP26 | set on the bench with the ADC divider fitted | measure it |

### Battery reading, warning and low-battery stop

Let the Pico read the battery voltage on GP28 and the current from the Matek board, and publish both as the battery state. Warn at 21.0 V. At 19.8 V brake the wheels and lock; the lock stays when the voltage rises again. Test it with a bench supply that you turn down slowly.

- **Why:** Start every mission with a full pack. Open the breaker before a pack swap, and never with a box in the jaws: the servos lose power and drop it.
- **Waits for:** The interface board, for the bench test.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Warning | 21.0 V (3.5 V per cell) | guess |
| Latched stop | 19.8 V (3.3 V per cell) | guess |
| Battery sense pin | GP28 | worked out |
| Run time on one pack | 1.1 to 1.3 h | guess |

### Arm firmware on the Teensy 4.1

Fork ar4_ros_driver (MIT, tested on Jazzy) and cut it to three joints. Read the three SPI angle sensors on the output shafts and remove the homing move, because the angle is known at power-up. Stop the steps and lock when NC4 opens, when the motor bus is dead or when no command comes for 0.2 s; at re-arm set the step counters from the sensors. If a sensor and its step count differ by more than 2°, cancel the move, hold and report ARM_STALL.

- **Waits for:** The Teensy and the driver.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Command timeout | 0.2 s | worked out |
| Stall check | more than 2° apart: cancel, hold, report | guess |
| Heating | up to 80 °C rise with both phases on at standstill | checked |
| Arm speed | at most half of what each motor can do | guess |
| Idle current of the drivers | low; the hold test sets it | measure it |

### Fork feetech_ros2_driver for the wrist and the gripper

Fork feetech_ros2_driver from its main branch (BSD-3-Clause), because the packaged 0.2.2 has no per-joint speed. Add two patches. Patch 1: add an effort state from Present_Current (register 69) or Present_Load (register 60). Patch 2: keep torque on at start and at shutdown, so a restart does not drop the box. Set `max_torque_limit` (register 16) to about 50 % and `protection_current` (register 28) above the squeeze current.

- **Why:** The servos have no bus watchdog. If the Jetson dies mid-move, the wrist finishes its goal and holds.
- **Waits for:** The servos and the adapter.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Servo cut-out | output off after 2 s above 80 % of locked torque or 2 A | checked |
| Torque limit | about 50 % | worked out |
| Registers | 16 max torque, 28 protection current, 60 load, 66 moving, 69 current | checked |
| ARM_OVERLOAD | the wrist servo at 90 % of its force limit for 0.3 s without reaching its goal: cancel, hold, report (not the jaws) | guess |
| ARM_HOT | a servo within 10 °C of its own heat limit | guess |
| ARM_SHUTDOWN | a servo that switched itself off is always reported | guess |

### Gripper controller and the 'held' check

Run parallel_gripper_action_controller (ros2_controllers, Apache-2.0) on the gripper joint with `allow_stalling: true`. The result's effort field is never set, so read the effort from the joint states. The box counts as held only when the jaws stalled, the gap is within −3 mm and +1 mm of 127 mm, and the effort is above a threshold set on the bench. All three must come from a fresh joint state. This proves only that something of the box's size is in the jaws.

- **Waits for:** The patched driver and the real box.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Controller | ParallelGripperCommand action | checked |
| Stall detection | speed below 0.001 for 1 s (defaults) | checked |
| Gap window | 127 mm, −3 mm to +1 mm | worked out |
| Effort threshold | set with the real box | measure it |

### LiDAR driver and settings

Build unilidar_sdk2 for Jazzy; its README names only Foxy. Patch two things: remove one of the two getImuData calls, which may stop the IMU messages, and remove the node's own TF. Then set work mode 1 once, save it, restart the LiDAR and check that its ring shows 3 segments.

- **Waits for:** The LiDAR label (L1 or L2).
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Work mode bits | 0 wide FOV 192°, 1 2D, 2 IMU disable, 3 serial, 4 wait for start | checked |
| Topics | unilidar/cloud and unilidar/imu | checked |
| Rates | about 12.3 clouds a second with 5,205 points each; IMU 500 a second | worked out |
| Driver version | v2.0.10, 2025-03-10 | checked |
| Network ports | UDP, from 6101 to 6201 | checked |
| Work mode 1 | wide 192° view, 3D, IMU on, Ethernet, self-start | checked |
| Lines to patch | header lines 168 and 170 | worked out |
| Time stamps | `use_system_timestamp: true` | worked out |
| License to flag | repo BSD-3, ROS package GPLv3, closed core library | checked |

### Wrist camera driver

List the camera's real formats with `v4l2-ctl --list-formats-ext`. Run usb_cam (BSD) with pixel format `yuyv2rgb` at 1280 × 800 and 10 pictures a second, halve the picture to 640 × 400 with image_proc, and publish it as JPEG at quality 80 with image_transport_plugins. Start the camera only after chrony has synced the clock (for example `chronyc waitsync`).

- **Waits for:** The camera in hand.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Formats on the datasheet | YUY2 1280 × 800 at 10 a second; MJPG at 100 or 120; no 640 × 400 and no plain gray | [checked](https://www.welectron.com/mediafiles/productimg/arducam/Amazon/B0332_OV9281_Global_Shutter_UVC_Camera_Datasheet.pdf) |
| Stream | JPEG, 640 × 400, 10 a second, quality 80 | guess |
| Start order | after chrony has synced | guess |

### Wheel controller and stop service on the Jetson

Launch controller_manager with diff_drive_controller (left: front-left and rear-left; right: front-right and rear-right), joint_state_broadcaster and imu_sensor_broadcaster. Put twist_mux with one input in front. Write the small stop node with Husarion's names `hardware/e_stop`, `hardware/e_stop_trigger` and `hardware/e_stop_reset`. Take the report of old wheel feedback from the jazzy branch of rosbot_ros, which has it since 23 December 2026, before writing one.

- **Waits for:** The Pico 2 firmware, for the real rover. The simulation plugin works before that.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit)

| Size | Value | How sure |
| --- | --- | --- |
| controller_manager rate | 100 Hz | checked |
| Command timeout | 0.5 s, in twist_mux and in diff_drive_controller | checked |
| Limits | 0.3 m/s and 0.75 rad/s; accel 0.5 m/s², max_deceleration −1.0 | guess |
| Feedback age limit | 0.2 s | worked out |
| max_deceleration | must be 0 or less in Jazzy | checked |
| Stop state | sent 50 times a second | worked out |

### Obstacle stop with the LiDAR

Set up Nav2 collision_monitor between twist_mux and the wheel controller. Draw one zone each for forward, reverse and turning, from the rover's real outline and not from a circle. Turn `base_shift_correction` on. In the simulation, a 127 mm box ahead must stop the rover at least 0.05 m before the touch, and the rover must still be able to back away.

- **Why:** Behind the rover the LiDAR sees nothing below 39° above horizontal. So it reverses only at creep speed.
- **Waits for:** The base outline after the redraw.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Zone at creep speed | outline + 0.10 m ahead; + 0.05 m on the other sides | guess |
| Slow-down | time to collision under 1.0 s | worked out |
| Height band | 0.05 m above the floor to the rover's height + 0.1 m | guess |
| Oldest LiDAR data | 0.5 s, then stop | guess |
| Reverse | 0.1 m/s at the most | guess |
| Obstacle to zero command | at most 0.2 s | guess |

### Motion estimate from wheels and gyro

Set up robot_localization with ROSbot's settings as the start. Take only the forward speed from the wheels and only the turn rate from the gyro, because skid steering makes the wheel heading wrong. Do not use the compass. In the simulation, check that a square drive gives one smooth path on `odometry/filtered`.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Wheel feedback | 100 a second | checked |
| Gyro | 50 a second | guess |
| Heading drift expected | about 0.5° per minute | worked out |

### Arm controllers on the Jetson

Run joint_trajectory_controller for J1 to J4 on the Jetson. MoveIt 2 runs on the Hive desktop, not on the rover. Send short joint segments of about 0.5 s that end in a hold. On STOP the stack cancels the arm and gripper goals and the controllers hold without deactivating the hardware, so the box is never dropped.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Segment length | about 0.5 s | worked out |
| Gripper on a stop | never opens | checked |
| Path tolerance | 0.1 rad; beyond it the move aborts and the arm holds | guess |
| Command timeout | 0.5 s for the arm; none for the gripper | worked out |

### One robot description for the rover

Write one URDF: base, arm, gripper, both LiDAR frames and the wrist camera, published on `/robot_description` and `/tf_static` by robot_state_publisher. Take the wheel radius from the wheel and the left-to-right wheel spacing and the wheelbase from the frame. Put the LiDAR pose from the measured height. The measured square drive later corrects the wheel radius and the skid-steer multiplier.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Wheelbase | 160 mm unless the tip check asks for more | checked |
| Skid-steer multiplier | 1.34 (ROSbot) or 1.5 (Panther); calibrate | worked out |

### Set up the Jetson

Install JetPack 7.2.1 from the ISO onto the NVMe drive, then ROS 2 Jazzy with rmw_fastrtps_cpp. Switch the onboard Wi-Fi off in software: blacklist rtl8822ce and rtl8852ce in `/etc/modprobe.d`. Set the network values below and sync the clock to the Hive desktop with chrony. Check at the end: the onboard Wi-Fi is gone from `ip link`, the LiDAR answers a ping, and the clock is less than 20 ms off.

- **Waits for:** The Jetson's label: JetPack 7 supports only Orin and Thor. Otherwise the rover uses the Pi 5.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit)

| Size | Value | How sure |
| --- | --- | --- |
| JetPack | 7.2.1 (L4T r39.2.1), Ubuntu 24.04 | checked |
| ROS and middleware | Jazzy, rmw_fastrtps_cpp, domain 11 | checked |
| Install path | no SD-card image from JetPack 7.2: write the ISO to a USB drive and install to NVMe or microSD | checked |
| Re-arm clock offset | under 20 ms | checked |
| Wi-Fi settings | power save off (wifi.powersave 2), BSSID locked, region US | checked |
| Address on the robot network | 10.42.0.11 | worked out |
| LiDAR port | eth0 192.168.1.2/24, no gateway | checked |

### Build the Wi-Fi driver for the Jetson

The kernel of JetPack 7.2.1 has mt7921e but not mt7921u, which the USB adapter needs. Build mt7921u with its helpers mt76-usb and mt792x-usb from NVIDIA's kernel source for this JetPack, and install it. It is done when the adapter joins the network by itself after a reboot. Write the steps down, because every kernel update needs a new build.

- **Why:** The driver is GPL-2.0 and needs a closed firmware file; both are free to use.
- **Waits for:** The Jetson running JetPack 7.2.1, and the first adapter (bought after the university's yes).
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit)

| Size | Value | How sure |
| --- | --- | --- |
| Adapter ID in lsusb | 0e8d:7961 | checked |
| Kernel source | the one of JetPack 7.2.1 (L4T r39.2.1) | checked |

## On the bench, after 19 January

### Read the labels and measure the unit parts

Read the model on the Jetson (module and carrier), on the Unitree LiDAR (L1 or L2), on the DM320T driver you will buy, and on the 80/20 hardware (series). Measure the Jetson carrier holes, one wheel motor (face, length, screw heads), one MDD20A, and the connector on a wheel motor. Write each result into the data. Take photos with a ruler in them.

- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit), [Unitree 4D LiDAR](parts.md#unitree-4d-lidar), [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder), [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Jetson rule | an Orin or a Thor, else the rover uses the Pi 5 | checked |
| LiDAR | L2 expected; if L1, buy an L2 | checked |
| Frame series | 1010 assumed | worked out |

### Bench one motor: encoder and no-load current

Count the encoder edges over 10 wheel turns and decide 15 or 17 pulses per turn. Look at the output with a scope: push-pull or open-collector? If open-collector, turn on the Pico's pull-ups and add 4.7 kΩ to 3.3 V. Log the no-load current at 24.0 V after 30 s.

- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Pulse count conflict | 17 PPR (maker's Hall panel) against 15 PPR (store page) | checked |
| Counts per wheel turn | 5,520 or 6,256 | worked out |
| No-load current expected | 0.7 A or less | guess |

### Bench one motor: stall current

Lock the output shaft of one wheel motor. Set a bench supply to about 2 V with a 3 A limit, and read volts and amps at four shaft positions, 2 s at most each. The smallest V/I is the winding resistance, and 25.2 V divided by it is the stall current. Above 30 A, work out the branch fuses again before the fuse set is ordered.

- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder), [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Stall current quoted | 24.5 A | checked |
| Fuse rule | at least 12.5 A and at most 30 A per branch; 25 A chosen | worked out |
| Shaft positions | 4, 90° apart; volts measured at the motor terminals | worked out |

### Test the first jaw coupling

Ask Ruland for the holding torque of the 8 mm and 12 mm hubs if you use theirs. Put one coupling set on a motor and an axle. Hold the wheel at 0.6 duty for 0.5 s and look for hub slip. It must carry 9 N·m steadily and 32 N·m in a jerk. Only then order the other three.

- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Needed | 9 N·m steady; 32 N·m in a jerk | worked out |
| Stall limit rule | 0.6 duty for 0.5 s | guess |

### Wheels on stands: speed, stop and unplug tests

Put the rover on blocks so all wheels hang free. Run the seven tests below and write each result down. It is done when every one passes three times (our proposal).

- **Waits for:** Wheel firmware and the interface board.
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver), [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Speed hold | 2 rad/s within 5 % | worked out |
| USB unplug or silence | all wheels stop within 0.3 s on the bench (0.2 s from the Pico) | worked out |
| Battery low stop | 19.8 V | guess |
| Unplug one encoder | all wheels stop | worked out |
| Block one wheel | latched within 0.6 s | guess |
| Hold BOOTSEL and unplug USB | no wheel moves; PWM under 0.3 V | worked out |
| Kill the controller manager | wheels stop within 0.2 s | worked out |

### Measured square and ten spins on the floor

Tape a 2 × 2 m square on the floor. Drive it once and compare the motion estimate with the tape. Then turn ten times on the spot and compare the angle. Set the wheel radius from the square and the skid-steer multiplier from the spins, and repeat until both are inside the limits.

- **Waits for:** The rover driving on the floor, and the motion estimate set up.
- **Supplies:** Floor-marking tape
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Square, error allowed | 0.20 m and 5° | guess |
| Ten spins, error allowed | 10° | guess |

### Test the red button and the latch

With a current-limited bench supply, press the red button 20 times: each time the motor bus goes dead and the app shows 'physical stop pressed'. Release it, wait 60 s and reset the Pico: the bus must stay dead and nothing may move. Then press STOP ALL in the app: the wheels hold still and the motor bus stays live.

- **Waits for:** The stop board and the stop chain wired.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Release dead time | 60 s | worked out |
| Presses | 20 of 20 | worked out |
| Contactor release | within 10 ms | checked |

### Measure what the stop chain really does

Set the voltage bands on GP26 with the real button, released and pressed. Then record three things with a scope or a tape measure: the current when the contactor closes, the highest bus voltage when the breaker opens at speed, and the stopping distance from top speed after a button press.

- **Waits for:** The stop tests passed.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Node A | about 1.59 V released; about 2.40 V pressed | worked out |
| Highest bus voltage allowed | 30 V, the limit of the motor drivers | checked |
| Closing current allowed | 1,250 A for half a cycle (contactor rating) | checked |
| Stopping distance | no limit set yet | measure it |

### Arm hold test with power off

With the box in the gripper at the deck-place pose, press the red button to cut the motor power. Read the joint angle sensors for 10 minutes: J2 and J3 must not move. If one slips back, its gears do not lock and the arm needs a brake. Then hold the pose with power on for 10 minutes at low idle current and log the stepper temperature.

- **Why:** The second worm pair is bought only after this test passes.
- **Waits for:** The first worm pair and a stepper on a plate.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Hold time | 10 minutes | worked out |
| Pose | deck place with the 127 mm box | worked out |
| Worm lead angle | 3°26′ (a single start worm usually locks at 4° or less) | checked |

### Servos stalled at the limit

Set max torque to about 50 %. Stall both servos together. The servo rail must stay at 11.5 V or more. Squeeze the real box for longer than 2 s: the servo must not cut out. Test a Jetson shutdown and a driver restart: the grip must not drop.

- **Waits for:** The patched driver and the 12 V rail.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Rail floor | 11.5 V | worked out |
| Servo cut-out | after 2 s above 80 % of locked torque or 2 A | checked |

### Set the 'held' threshold with the real box

Close the jaws on the real 127 mm box ten times and on nothing ten times. Record the gap and the effort each time. Set the effort threshold between the two groups. It is done when the check says yes in all ten trials with the box and no in all ten without it.

- **Waits for:** The gripper built.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Held means | stalled, gap within −3/+1 mm of 127 mm, effort above the threshold | worked out |
| Trials | 10 with the box, 10 without (our proposal) | guess |

### Weigh the parts

Weigh one wheel motor, the battery, the Jetson, the LiDAR, the finished arm with its gripper, and the finished base. Enter each mass in the CAD and run the tip check again. It is done when every row has a measured mass and all three tip ratios are written down.

- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Guessed base | 10.3 kg | guess |
| Battery | 817 g | checked |
| Lightest base that still passes | 4.7 kg for a ratio of 1.5 at the front floor pick | worked out |

### Tip test with the real rover

With the box in the jaws, set the arm to the front floor pick, the side floor pick and the deck place. At each pose put a scale under every wheel: none may read zero. Enter the readings in the CAD tip check; the ratio must still be 1.5 or more at all three poses.

- **Waits for:** The weighed rover.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Ratio needed | 1.5 or more | checked |

### Power-rail check with the first power-up

Do the first power-up from a current-limited bench supply. Check each rail's voltage with both servos locked. Run the Jetson, the LiDAR and the arm controller from the rover's rails for 30 minutes: nothing may restart. Measure the USB current with every device in.

- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit), [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Run time | 30 minutes | worked out |
| First power-up | from a current-limited bench supply | worked out |
| Servo rail with both servos locked | 11.5 V or more | worked out |

### LiDAR on the bench

Run the driver for ten minutes and log the rates of the cloud and the IMU. Put a 127 mm box on the floor and find it in the cloud. Measure the height of the cloud origin above the floor and its place on the rover, enter them in the robot description, and work out the lowest visible rays again. It is done when the rates hold and the floor in the cloud lies within a few centimeters of zero.

- **At home:** no, it needs the lab or the parts
- **Parts:** [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Cloud origin | bottom center; +X opposite the cable outlet | checked |
| Rates | about 12.3 clouds and 500 IMU messages a second | worked out |
| Warm-up | no cloud arrives before the LiDAR has warmed itself | worked out |

### Wrist camera on the bench

Turn the lens ring until a print at 0.2 m is sharp, lock it, and check a print at 0.15 m and at 0.3 m. Then calibrate the lens with a checkerboard and save the values. It is done when both fingertips are in the picture, small print is readable at all three distances, and ten pictures a second arrive on the desktop with correct time stamps.

- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Rate | 10 Hz | guess |
| Focus distance | about 0.2 m; check at 0.15 and 0.3 m | worked out |

### Arm on the plate: pick and place 10 times in 10

On the test plate, pick the 127 mm cube from the floor and place it on the block of deck height ten times out of ten at the 70 mm gap. Then place it once at 50 mm and once at 95 mm. One wrist picture must show the placed box and the block's front edge together.

- **Waits for:** The arm on the plate and the gripper.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Repeats | 10 of 10 | guess |
| Block height | 217.9 mm | worked out |
| Gaps | 70 mm for the ten runs; then 50 and 95 mm | worked out |
| Jaws to box angle | within about 10° of square, or the jaws do not fit over the box | worked out |
| Box center to the arm's base | at least 344 mm | worked out |

## To buy

These are first ideas, not the final picks. Everyone with a "Find the … parts" task picks the exact ones, and the people who draw a part pick its metal and gears.

Prices are in US dollars, for the whole count, without shipping. Check each one before you order.

| Part | Count | Product | What it is for | Order it | Price | Holes | Good to know |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [Raspberry Pi Pico 2](https://www.pishop.us/product/raspberry-pi-pico-2/) | 1 | SparkFun DEV-26124 or PiShop SKU 65-1 (Raspberry Pi SC1631) | Runs the four wheels in real time and reads the stop button. | first order | 5 to 6 | 4 × Ø2.1, on 11.4 × 47.0 mm | Check the marking on the chip package. It must read A3 or A4, not A2. |
| [BNO085 motion sensor](https://www.adafruit.com/product/4754) | 1 | Adafruit 4754 | Measures turning, so the rover knows its heading. | first order | 30 | 4 × Ø2.5, on 20.32 × 17.78 mm |  |
| STEMMA QT to female-socket cable | 1 | Adafruit, 4-pin JST SH, about 150 mm (pick a part number) | Joins the BNO085 to the Pico 2. | first order | 1 |  |  |
| Interface board parts | 1 set | Any | The small board between the Pico 2, the motor drivers and the encoders. | first order | 15 |  | Includes four 4.7 kΩ resistors for the motor driver inputs. Add eight more 4.7 kΩ if the encoder outputs turn out to be open-collector. Full name: Interface board parts (perfboard, resistors, terminals, XH headers). |
| [Jaw coupling, first set](https://www.ruland.com/mjcc41-20-a-jd26-41-98r-mjc41-20-a.html) | 1 | Ruland MJC41 class: 8 mm hub, 12 mm clamp hub, spider JD26/41-98R or a cheaper one of the same size | Joins one motor shaft to its wheel axle. Tested before the rest are bought. | first order | 10 to 15 | 2 × M4 clamp screws per hub | Must carry 9 N·m all the time and 32 N·m in a jerk. An 8 mm bore is not a catalog size in size 41: ask Ruland. |
| Jaw coupling, other three sets | 3 | Same as the first set | The other three wheels. | after the sample passes | 30 to 45 |  | Bought only after the first set passes the stall test. |
| USB cable, micro-B, Pico 2 to the Jetson | 1 | Any, short, with strain relief | Data link and power of the Pico 2. | first order | 5 |  |  |
| [Wheel, 4 in, 1/2 in hex bore](https://www.andymark.com/product-p/am-2647.htm) | 4 | AndyMark 4 in Stealth, 80A, am-2647 | The four wheels. | after the drawing is signed | 40 to 80 |  | Shop listings of 25 December show about \$8 each (guessed). Read the load rating on the maker's page first. The CAD's 100 mm wheel with a 12 mm bore is wrong. |
| 1/2 in hex shaft | 24 in | Steel or 7075 aluminum hex bar, from an FRC shop or McMaster | The four live wheel axles. | after the drawing is signed | 15 to 30 |  | Count: about 24 in. |
| Flanged 1/2 in hex-bore bearing | 8 | AndyMark am-2986 | Two bearings per axle. | after the drawing is signed | 32 | Press fit into a printed seat, 1.125 in outside diameter |  |
| 1/2 in hex shaft collar, clamp style | 8 | FRC shop (pick one) | Holds each wheel and axle in place along the axle. | after the drawing is signed | 24 to 40 |  |  |
| 6061 aluminum plate, 1/4 in | 1 piece | McMaster (pick a size) | Stock for the four motor plates. | after the drawing is signed | 20 |  | A university shop cuts the plates. |
| LiPo voltage alarm, 1S to 8S | 1 | Any | A beeper that warns when a cell gets low. The robot has no battery management board. | first order | 5 |  |  |
| XT90 connectors, keyed | 2 pairs | Any | Pack plug and main-path plugs. | first order | 8 |  |  |
| Motor connectors, JST VH 3.96 mm, 2-pin | 4 | JST VHR-2N housings with SVH crimps | One per wheel motor. | first order | 5 |  | Look at the motor's own connector first. |
| NVMe M.2 2280 SSD, 256 to 512 GB | 1 | Any | The Jetson boots and stores data from it. | first order | 40 |  |  |
| L2 bracket, 3 mm 5052 aluminum, bent to 45° | 1 | Bent in a university shop | Holds the LiDAR and carries its heat away. | after the drawing is signed | 10 to 30 | 4 × Ø3.4 on Ø51, no center hole, 2 to 4 slots Ø6.8 |  |
| Wrist camera | 1 | Arducam B0332 (1 MP OV9281 mono, global shutter, UVC) | The gray-only camera at the gripper. | first order | 50 | 4 × Ø2.6 on 34 × 34 mm, and 4 × Ø2.8 on 28 × 28 mm | The board connector is a ZHR-4, not a USB socket: a plain USB cable does not fit. The spare camera comes later. Full name: Arducam B0332 wrist camera, with the 2 m cable option. |
| Spare B0332 cable, ZHR-4 to USB-A, 2 m | 1 | Arducam, the cable option of this board | A spare, because the cable bends at every joint. | first order |  |  |  |
| 80/20 1010 rail, cut to length | see drawing | 8020.net, cut to length | The frame. | after the drawing is signed | 70 |  | Count the rails only after the redrawn frame is signed. Count: per the drawing. |
| [Raspberry Pi 5, 8 GB, a second one](https://www.pishop.us/product/raspberry-pi-5-8gb/) | maybe 1 | Raspberry Pi 5 (8 GB) | Only if the Jetson on hand is not an Orin or a Thor. Then the rover takes the Pi 5 on hand and this one goes to the drone. | after the label is read | 175 to 200 | 4 × Ø2.7, on 58 × 49 mm |  |
| [Unitree 4D LiDAR L2](https://shop.unitree.com/products/unitree-4d-lidar-l2) | maybe 1 | Unitree SKU 01.02.04.00004 | Only if the LiDAR on hand is an L1. | after the label is read | 419 | 4 × M3, 6 mm deep, on Ø51 |  |
| [Worm, J2 and J3: first one](https://khkgears.net/pdf/2025/worm-gears.pdf) | 1 | KHK SWG1.5-R1, or a cheaper metal pair of the same size | Turns the shoulder or the elbow. Tested before the second is bought. | first order | 15 to 30 | Bore 10 H7, plain; tap an M4 set screw in the hub | The pair must hold the arm for 10 minutes with the motor power off. |
| Worm wheel, J2 and J3: first one | 1 | KHK AG1.5-40R1, or the cheaper wheel that belongs to the worm | Comes as a pair with the worm. | first order | 25 to 50 | Bore 12 H7, plain; tap an M4 set screw in the hub |  |
| Worm and worm wheel: second pair | 1 + 1 | Same as the first pair | The other joint. | after the sample passes | 40 to 80 |  | Two pairs cost about \$80 to \$150 together; the first pair is \$40 to \$80 of that. |
| Stepper motor, NEMA 17, J1 to J3 | 3 | StepperOnline 17HS19-2004S1 | Drives J1, J2 and J3. | first order | 30 | 4 × M3 on a 31 mm square, Ø22 center pilot |  |
| Step/dir stepper driver | 3 | DM320T class: at least 2 A per phase, 24 V in, step, direction, enable, low idle current | One per stepper. | first order | 45 to 120 | Measure the driver | The maker's manual says 18 to 30 V. An empty pack is at 18 V and sags lower under load. Check which version you can buy. |
| [Teensy 4.1](https://www.sparkfun.com/teensy-4-1.html) | 1 | SparkFun DEV-16771 | Runs the three stepper joints. | first order | 32 | No holes; use a carrier board |  |
| Angle sensor with magnet | 3 | ams AS5048A breakout (part to confirm) | One on the output shaft of each of J1, J2 and J3. | first order | 45 to 75 |  | Full name: AS5048A magnetic angle sensor board, with a diametric magnet. |
| Over-travel switch | 6 | Any | Two per joint J1 to J3. They guard the end of travel. | first order | 6 to 18 |  | Full name: Over-travel switch, micro switch, wired normally closed. |
| [Waveshare ST3215 servo, 12 V option](https://www.waveshare.com/st3215-servo.htm) | 2 | Waveshare SKU 22414, 30 kg·cm at 12 V | One turns the wrist (J4), one closes the jaws. | first order | 34 to 44 | Horn: 25-tooth spline, Ø5.9, M3 × 6 horn screw |  |
| Servo bus adapter | 1 | Waveshare Bus Servo Adapter (A) | USB to the servo data line. | first order | 10 |  | Data and ground only: it is rated 5 A, and two locked servos draw 5.4 A. |
| Worm-shaft bearings and couplings | 4 + 2 | 10 mm bore bearings; 5 to 10 mm shaft couplings | Hold each worm on its own shaft and join it to the stepper. | first order | 20 to 40 |  | Count: 4 bearings + 2 couplings. |
| Arm joint bearings | see drawing | 6905, 6201, 6001, 6801, 6000, 608 and 6806, as the CAD uses them | The J1 turret, the worm wheel shafts, the crank and the leveling linkage. | after the drawing is signed |  |  | Not in the cost estimate yet. The counts come from the job that lists every bearing. Count: per the bearing list. |
| Linear bearings and rods | 4 + rods | LM8UU; hardened 8 mm rod | The gripper jaws slide on them. | after the drawing is signed |  |  | Not in the cost estimate yet. The rods are longer than in the old CAD, for 20 mm of travel per jaw. Full name: LM8UU linear bearings and 8 mm guide rods; count: 4 bearings; rods per the gripper drawing. |
| Steel shafts, 10 mm and 12 mm | 2 + 2 | Ground steel shaft, cut to length | J2 and J3: each carries a worm or a worm wheel. | after the drawing is signed |  |  | Not in the cost estimate yet. The hold test needs the first pair of shafts early. Count: 2 worm shafts (10 mm) and 2 wheel shafts (12 mm). |
| J1 timing belt and pulleys | 1 set | HTD 3M belt; 20-tooth motor pulley bored to the stepper shaft | Turns the arm's base joint J1. | first order | 20 to 40 |  | Take the turret pulley and the belt length from the CAD. Count: 1 belt + 2 pulleys. |
| [6S LiPo pack](https://ampow.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) | 1 | Ampow SKU O-100C-6000-6S1P-XT90 | The rover's battery. | first order | 60 | Strap slots for a 20 mm strap; room 163 × 55 × 54 mm | One pack for the rover. |
| Main breaker, 50 A | 1 | Eaton Bussmann 185050F-01-1 | Main fuse and main switch in one part. | first order | 53 | 2 × Ø6.60 on a diagonal, about 56.6 mm along and 27 to 28 mm across |  |
| [Contactor, 12 V coil](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7158/ALEV100_DataSheet_05-Feb-2025.pdf) | 1 | Altran ALEV100-B, DigiKey 2040-ALEV100-B-ND | A big relay that the stop button opens to cut the motor power. | first order | 33 | 2 × M4, 46.2 mm apart |  |
| Emergency stop button, 4 contacts | 1 | IDEC XW1E-BV404M-R, DigiKey 1885-1027-ND | The red mushroom button. No software is involved. | first order | 60 | One panel hole Ø22.3 with a 3.2 mm notch |  |
| Emergency stop nameplate | 1 | IDEC HWAV-27 | The yellow plate under the button. | first order | 5 to 10 |  |  |
| ENABLE switch, PhotoMOS | 1 | Panasonic AQV252G | Lets the Pico 2 allow or refuse motor power. It cannot override the button. | first order | 5 |  |  |
| Coil suppressor, bidirectional TVS | 2 | Vishay P6KE18CA-E3/54 | Protects the contactor coil and the ENABLE switch from voltage spikes. One spare. | first order | 2 |  |  |
| Regen diode, 10 A | 1 | 10A1G class (pick one with a live maker data sheet) | Gives braking current a path when the contactor is open. | first order | 1 |  | Not a Schottky diode: its leakage keeps the open bus slightly live. Full name: Regen diode, 10 A, 100 V or more, standard silicon. |
| Opto set | 1 | PC817, 1N4148, 2.2 kΩ, 10 kΩ | Lets the Pico 2 see whether the stop loop is open. | first order | 1 |  |  |
| Stop plug, XT30 with a jumper plug | 1 pair | Any | A plug in the stop loop that a remote stop can use later. | first order | 2 |  |  |
| [Pololu D36V50F12, 12 V regulator](https://www.pololu.com/product/4095) | 2 | Pololu item 4095 | One feeds the Jetson, LiDAR and contactor coil. One feeds the two servos. | first order | 90 | 3 × Ø2.18 on a 25.4 mm board |  |
| [Pololu D36V50F5, 5 V regulator](https://www.pololu.com/product/4091) | 2 | Pololu item 4091 | One feeds the Pico 2, Teensy, encoders and stop ladder. One feeds the lights and buzzer. | first order | 90 | 3 × Ø2.18 on a 25.4 mm board | Pololu rations these. The shop has had backorders, so order early. |
| Resistor set, 1 % | 1 set | 1.0 kΩ, 2 × 470 Ω, 20 kΩ, 30 kΩ, 100 kΩ, 10 kΩ, 270 Ω, 2 × 4.7 kΩ, 2.2 kΩ; one 2.2 kΩ 1 W | Parts of the stop ladder, the bus sense and the pull-ups. | first order | 3 |  |  |
| Blade fuse set | 1 set | ATO: 2 × 25 A, 7 × 5 A, 1 × 7.5 A, 2 × 1 A; inline holders: 1 × 1 A, 1 for the servo rail | Fuses for every branch. | after the sample passes | 12 |  | Order it after one wheel motor passed the stall-current test. If a motor draws more than 30 A when stalled, the 25 A fuses change. |
| Fuse block, 6-way blade, negative bus | 2 | Plain six-way block, or Blue Sea 5025 | Block 1 is always live. Block 2 is behind the contactor. | after the sample passes | 30 to 40 | Blue Sea 5025: #8 or M4; hole positions not read: measure the block you buy | A cheaper block than the Blue Sea 5025 is fine if one sample passes its test first. |
| Current and voltage sense board | 1 | Matek I2C-INA-BM | Lets the Pico 2 read battery current. | first order | 20 |  | No screw holes: it rides on a clip or heat shrink on the main lead. |
| Barrel plug leads | 3 | 18 and 20 AWG | Power plugs for the Jetson and the LiDAR. | first order | 10 |  | Full name: Barrel pigtails 5.5 × 2.5 mm and 3.5 × 1.35 mm; count: 1 each + 1. |
| Status light band and buzzer | 1 set | WS2812B band and a 5 V buzzer | Show the robot's state. One band and two buzzers serve both ground robots. | first order | 12 to 20 |  | Shared with the mule: one set serves both. |
| Wi-Fi adapter and USB 3 extension cable | 1 | ALFA AWUS036AXM (MT7921AUN chip) | The rover's one radio. | after the university's yes | 50 to 70 |  | Nothing for the robot Wi-Fi is bought before the university's written yes. The Jetson's own radio is switched off. Full name: USB Wi-Fi adapter with external antenna, and a USB 3 extension cable. |

Product or price is still a guess for: STEMMA QT to female-socket cable, USB cable, micro-B, Pico 2 to the Jetson, 1/2 in hex shaft, 1/2 in hex shaft collar, clamp style, 6061 aluminum plate, 1/4 in, LiPo voltage alarm, 1S to 8S, XT90 connectors, keyed, Motor connectors, JST VH 3.96 mm, 2-pin, NVMe M.2 2280 SSD, 256 to 512 GB, L2 bracket, 3 mm 5052 aluminum, bent to 45°, Spare B0332 cable, ZHR-4 to USB-A, 2 m, 80/20 1010 rail, cut to length, Worm, J2 and J3: first one, Worm wheel, J2 and J3: first one, Worm and worm wheel: second pair, Stepper motor, NEMA 17, J1 to J3, Step/dir stepper driver, Angle sensor with magnet, Over-travel switch, Servo bus adapter, Worm-shaft bearings and couplings, J1 timing belt and pulleys, ENABLE switch, PhotoMOS, Opto set, Stop plug, XT30 with a jumper plug, Blade fuse set, Current and voltage sense board, Barrel plug leads, Status light band and buzzer.
