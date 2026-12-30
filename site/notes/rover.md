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
| Arm | about 0.9 kg, reach 420 mm | checked |
| Base mass for a ratio of 1.5 at the front floor pick | 4.7 kg (6.2 kg for a ratio of 2) | worked out |
| Box in the gripper | 0.24 kg | worked out |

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

Compare the two outlines from above. The robots must differ clearly, by more than about 15 cm, so the drone can tell them apart. The LiDAR wedge at the front also makes the rover asymmetric. Check again after the base is widened.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Rover today | 362 × 325 mm | checked |
| Mule today | 686 × 559 mm | checked |
| Gap asked for | more than about 150 mm | guess |
| Gap after widening to about 0.55 m | about 200 mm on the short sides, about 135 mm on the long sides | worked out |

### Parking in front of the mule: reach and wheel clearance

In the assembly, put rover and mule front to front: the rover's arm looks over the open front edge of the mule's 217.9 mm deck, with a 70 mm gap between the rover and that edge. Repeat it at 50 mm and at 95 mm. At each gap check two things: the arm sets the box in the middle of the cargo zone (the box center must be 360 to 420 mm in front of the arm's base), and the rover clears the mule's front wheels.

- **Why:** The obstacle stop keeps 50 mm free, so 50 mm is the lower limit.
- **Waits for:** The mule's finished CAD (due 19 January 2027).
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Gap, rover front to deck front edge | 70 mm; 50 to 95 mm allowed | worked out |
| Mule front wheels | 25 mm in front of the deck edge; 25 mm left over at a 50 mm gap | worked out |
| Cargo zone | starts 2 in (50.8 mm) behind the front edge; its middle is 254 mm behind that edge | worked out |
| Middle of the cargo zone in front of the arm's base, at gaps of 50, 70 and 95 mm | 348, 368 and 393 mm, if the arm's first joint sits 44 mm behind the rover's front. At 50 mm the box goes at least 12 mm past the middle | worked out |
| Box center in front of the arm's base | 360 to 420 mm | worked out |

### Sheet: which wire and which fuse for every circuit

Make one table for the wall of the lab. For every circuit list the wire gauge, the fuse and the connector. The rule: the fuse may never be larger than the wire allows (FRC 2026 Table 8-4).

- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Main path and ground | 10 AWG silicone, 50 A breaker | worked out |
| Each MDD20A branch | 14 AWG pair, 25 A blade fuse | worked out |
| Regulator inputs | 18 AWG, 5 A blade fuse | worked out |
| Arm converter, behind the relay | 7.5 A fuse | worked out |
| Red button loop | 20 AWG with ferrules, 1 A inline fuse | worked out |
| Encoders | 24 AWG shielded, 6 cores | worked out |

### One wiring diagram of the rover

Draw the whole rover as one diagram: pack, breaker, fuse block 1, relay, fuse block 2, the two MDD20As, the two regulators, the arm's 12 V converter, the Jetson, the LiDAR, the arm's six motors, the red button loop and the wheel controller's GP18 input. Mark which wires the red button cuts (everything behind the relay) and which stay live (the computers, the sensors and the LiDAR).

- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Relay polarity | +A1 on the battery side, −A2 on the motor-bus side | checked |

### Sheet: every pin of the wheel controller

Make one table of the Pico 2 pins so nobody wires from memory. Use the pins in the table below. GP23 is 'do not use' on the Pico. Keep each PWM pin pulled down to ground with 4.7 kΩ. The wheel controller uses 19 pins in all.

- **At home:** yes, a laptop is enough
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Encoder pairs | GP2/3, GP6/7, GP10/11, GP20/21 | worked out |
| Motor PWM / DIR | GP8/9, GP12/13, GP14/15, GP16/17 | worked out |
| Motion sensor I2C | GP4 and GP5 | worked out |
| Red button, contact 2 | GP18 to ground, 2.2 kΩ up to 3.3 V; high means pressed or wire broken | worked out |
| PWM pull-down | 4.7 kΩ on each of the 4 inputs | worked out |

## Holes and mounts

### Redraw the frame in inch 80/20 1010

Draw the frame again from 1 in 1010 rail with 1/4-20 hardware, about 0.55 m wide, in place of the metric 2020 frame. Keep the 160 mm wheelbase and leave room for the arm in the middle of the front edge. Join it with gussets or corner brackets and tap the rail ends. Nobody orders rail before the drawing is signed.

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

Draw a 6 mm deck plate and a 3 mm layout plate for the electronics. The old limit leaves only 27 to 30 mm above the layout plate, but the relay, a fuse block and the breaker are taller: raise the limit or put those parts lower. Print in PETG, and in PAHT-CF only where a plate touches a motor driver or the Jetson.

- **Why:** PAHT-CF here is for heat from the driver and the Jetson, which the research names.
- **Waits for:** The redrawn frame.
- **Supplies:** Drop-in nut set 3136N405; Nut 6000N501; Screw 97654A261
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Deck plate | 6 mm, z 120 to 126 mm | checked |
| Layout plate | 3 mm, at z 129 mm; top limit z 159 mm | checked |
| Relay / fuse block / breaker height | 58.0 / 38.6 / 36.6 mm | checked |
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

### Carrier for the wheel controller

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

Put block 1 (always live) and block 2 (behind the relay) on the power plate so that the cover comes off while the block stays in place. If you buy a cheaper six-way blade block than the Blue Sea 5025, measure it first.

- **Waits for:** The block in hand.
- **Supplies:** M4 insert 94459A170 (count after the block is in hand)
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Blue Sea 5025 size | 124.3 × 84.2 × 38.6 mm | worked out |
| Holes | #8 or M4; positions not read | measure it |
| Insert | M4, 94459A170, hole Ø5.6 × 9.2 mm | worked out |

### Mount for the relay

Through-bolt the relay to the electronics plate with two M4 bolts, washers and nyloc nuts. An insert is too weak at this torque. Leave 30 mm above the M5 terminals for lugs and a tool. Mark +A1 (battery side) and −A2 on the plate. The rectifier sits on the terminals with its leads at 50 mm or less and at least 5 mm from the plate.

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

Draw the hole for the IDEC button in a rear corner panel of the top deck. A person must reach it from any side, and it must sit outside the LiDAR cone and the arm's sweep. Leave room behind the panel.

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

### Mounts for the regulators and the arm's converter

Mount the two regulators and the arm's 12 V converter on the power plate with 5 to 10 mm of air between modules. Each regulator takes three screws. The board is its own heatsink, so leave air above.

- **Waits for:** Pololu's dimension diagram, for the hole positions, and the size of the converter from Anna.
- **Supplies:** M2 insert 94459A120 (three per regulator)
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Board | 25.4 × 25.4 mm, 9.5 mm tall | checked |
| Holes | 3 × Ø2.18 (0.086 in) | checked |
| Screw and insert | M2 × 6 into M2 inserts 94459A120, or M2 standoffs | worked out |
| Air between modules | 5 to 10 mm | guess |

### Cable ways, grommets and the arm cable

Draw the route of every cable, with tie slots and a grommet at every panel crossing. Lead the arm's chain of six motors and its USB cable along the links with a loose loop at the arm's base, which turns, and at every joint. Leave paths for the antenna, its USB extension and the Ethernet cable to the LiDAR.

- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Tie slot | 4 × 2 mm | checked |
| Cable hole | at least 10 mm | checked |
| Bend radius | 10 × the cable diameter or more | worked out |
| Ties and mounts | McMaster 7338K37; mounts 7566K25 and 7566K27 | worked out |
| Encoder cables | 50 mm or more from motor leads | guess |

## Parts to make

### Cut and join the frame

When the redrawn frame is signed, order the 1010 rail cut to length. Join it with the gussets and corner brackets, tap the rail ends 1/4-20, and check that it is square. Do not cut anything before the drawing is signed.

- **Waits for:** The signed frame drawing.
- **Supplies:** Gusset 47065T216 / corner bracket 47065T236; Tap 2521A621
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Rail | 1 in × 1 in 1010 | worked out |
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

### Print the trays, carriers and clips

Print the MDD20A trays, the Pico 2 carrier, the BNO085 pad, the Jetson tray, the Wi-Fi clip and the stop button pod (if it is not cut from a plate). Use PETG (PAHT-CF where a plate touches a driver or the Jetson). Press the inserts in with the temperature-controlled iron and the insert tips.

- **Waits for:** The mount jobs.
- **Supplies:** Inserts as listed in each mount job
- **In the CAD:** partly there
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Iron temperature | about 245 °C for PETG; about 225 °C for PLA | checked |
| Insert depth | blind hole = insert length + 1 mm | worked out |

### Solder the board of the wheel controller

Solder a perfboard with sockets for the Pico 2, one 4.7 kΩ resistor to ground at each of the four PWM pins, headers for the four encoders, and terminals for the motor drivers, the motion sensor and the red button's second contact, with its 2.2 kΩ resistor up to 3.3 V on GP18. Follow the pin sheet. Before the Pico goes in, check with a meter that no pin is shorted and that each PWM pin reads 4.7 kΩ to ground.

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

## Wiring

### Wire the main power path

Wire with 10 AWG silicone wire in this order: battery XT90, 50 A breaker, fuse block 1 (always live), relay +A1, relay −A2, fuse block 2 (behind the relay). Put the rectifier across the relay contacts, cathode on +A1. Join the negatives of the battery and both blocks. Plug or pull the XT90 only with the breaker open.

- **Supplies:** 10 AWG silicone wire; XT90 pair; Ring lugs 1/4 in and M5; Heat shrink
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Lug torque on the relay | 3.4 to 4.5 N·m | checked |
| Rectifier | 10 A, at least 100 V, standard silicon, not a Schottky | worked out |
| Wire | 10 AWG silicone, 0.3 m or shorter at the pack | worked out |
| Lugs | 1/4 in ring with boots on the breaker; M5 on the relay; #8 rings on the fuse blocks | worked out |
| Rectifier leads | 50 mm at the most | worked out |
| Soldering iron for the XT90 | 75 W or more | guess |

### Wire the fused branches behind the two blocks

Block 2 (behind the relay): a 25 A blade fuse and a 14 AWG pair to each MDD20A, and a 7.5 A fuse to the arm's 12 V converter. Block 1 (always live): a 5 A fuse and 18 AWG to each regulator. Twist each motor pair.

- **Supplies:** 14 AWG and 18 AWG wire; Blade fuses
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| MDD20A branch fuse | 25 A (at least 12.5 A, at most 30 A) | worked out |

### Wire the regulator outputs

The 12 V regulator feeds the Jetson DC jack (5.5 × 2.5 mm plug), the LiDAR (its DC 3.5 × 1.35 mm jack) and the red button loop for the relay coil. The 5 V regulator feeds the Pico 2. Feed the Pico's VSYS through a Schottky diode so that its USB and the 5 V rail do not feed each other.

- **Waits for:** The Jetson's label. If it is not an Orin Nano kit, read its input range first.
- **Supplies:** Barrel pigtails; 18 AWG and 20 AWG wire
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit), [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Jetson jack | 5.5 × 2.5 mm; an Orin Nano kit takes 9 to 20 V, so 12 V is fine | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Load on the 12 V regulator | about 3.6 A (Jetson about 25 W guessed, LiDAR 13 W, coil 5.5 W) | guess |
| Pico back-feed fix | diode on VSYS | guess |

### Wire the red button and the relay

Wire the coil loop with 20 AWG and ferrules: the 12 V regulator, a 1 A inline fuse, button contact 1, the relay coil, ground. Put the P6KE18CA across the coil leads at the relay (leads 30 mm at most). Wire contact 2 to the wheel controller: GP18 to ground, with 2.2 kΩ up to 3.3 V, so that high means pressed or a broken wire. The coil is not polarised. A press opens the loop and the relay opens within 10 ms.

- **Supplies:** 20 AWG wire; Ferrules
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Coil loop fuse | 1 A | worked out |
| Coil | 12 V, 461 mA, 5.5 W, pickup 9.6 V | checked |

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

### Wire the motion sensor to the wheel controller

Join the BNO085 to the Pico 2 over I2C on GP4 and GP5 with the STEMMA QT cable. Keep it away from the motor wires.

- **Supplies:** STEMMA QT cable
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| I2C pins | GP4 and GP5 | worked out |
| Supply | 3.3 V | checked |

### Wire the Jetson's USB ports and its Ethernet to the LiDAR

Plug the Pico 2, the arm's USB adapter, the wrist camera and the Wi-Fi adapter into the four USB-A ports. Keep the Wi-Fi adapter on its extension, away from other USB 3 cables, and plug the LiDAR into the Ethernet port. Then run all four devices together and measure the current: nothing may drop out.

- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit), [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| LiDAR | 192.168.1.62; Jetson eth0 192.168.1.2/24, no gateway | checked |
| Camera current | 200 mA at most | checked |
| USB current limit | 0.5 A per USB-A port; the switch of each pair of ports cuts at 3 A | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Wi-Fi adapter | up to 0.54 A, a little over one port's 0.5 A | worked out |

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
| USB and time | a fixed USB name for the Pico 2 (udev); repeat the micro-ROS time sync while running | worked out |
| Licenses to flag | arduino-pico LGPL-2.1; encoder library LGPL-3.0 | checked |

### Stop rules of the wheel controller

Add the stop rules to the Pico firmware. Rule F1: when GP18 goes high, the same loop pass sets all PWM to 0 and the state to DISARMED. Nothing but a re-arm command from the app may arm it again, and only when every re-arm condition below holds. STOP ALL in the app stops the wheels but leaves the motor power on; only the red button opens the relay. A rover that moves although it is stopped is reported.

- **Waits for:** The red button and the relay wired, for the bench test. The code and its tests can be written before.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Re-arm conditions | GP18 low for 0.5 s; wheels below 0.05 rad/s; commands zero; then a person switches the wheels on again in the app | worked out |
| Stopped rover moves | over 0.02 m/s for 0.2 s: report it | guess |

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

### Arm driver and MoveIt 2 on the Jetson

Run the maker's ROS 2 driver of the SO-ARM-102 (`simulation/ros2/so_arm_102_hardware`) on the Jetson. It has only been tested with simulated motors so far. MoveIt 2 runs on the Hive desktop, not on the rover, and plans with the jaws level. Send short joint segments of about 0.5 s that end in a hold. On STOP the stack cancels the arm and gripper goals and the controllers hold without deactivating the hardware, so the box is never dropped.

- **Waits for:** The built arm.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Segment length | about 0.5 s | worked out |
| Gripper on a stop | never opens | checked |
| Path tolerance | 0.1 rad; beyond it the move aborts and the arm holds | guess |
| Command timeout | none: the arm and the gripper hold their last angle when commands stop | guess |

### One robot description for the rover

Write one URDF: base, arm, gripper, both LiDAR frames and the wrist camera, published on `/robot_description` and `/tf_static` by robot_state_publisher. Take the arm part from the maker's model. Take the wheel radius from the wheel and the left-to-right wheel spacing and the wheelbase from the frame. Put the LiDAR pose from the measured height. The measured square drive later corrects the wheel radius and the skid-steer multiplier.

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

Read the model on the Jetson (module and carrier), on the Unitree LiDAR (L1 or L2), and on the 80/20 hardware (series). Measure the Jetson carrier holes, one wheel motor (face, length, screw heads), one MDD20A, and the connector on a wheel motor. Write each result into the data. Take photos with a ruler in them.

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

Put the rover on blocks so all wheels hang free. Run the tests below and write each result down. It is done when every one passes three times (our proposal).

- **Waits for:** Wheel firmware and the interface board.
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver), [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Speed hold | 2 rad/s within 5 % | worked out |
| USB unplug or silence | all wheels stop within 0.3 s on the bench (0.2 s from the Pico) | worked out |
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

### Test the red button

With a current-limited bench supply, press the red button 20 times: each time the motor bus goes dead and the app shows 'physical stop pressed'. Release it, wait 60 s and reset the Pico: nothing may move. Then press STOP ALL in the app: the wheels hold still and the motor bus stays live.

- **Waits for:** The red button and the relay wired.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Wait after the release | 60 s | worked out |
| Presses | 20 of 20 | worked out |
| Relay release | within 10 ms | checked |

### Measure what the red button really does

Record three things with a scope or a tape measure: the current when the relay closes, the highest bus voltage when the breaker opens at speed, and the stopping distance from top speed after a button press.

- **Waits for:** The stop tests passed.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Highest bus voltage allowed | 30 V, the limit of the motor drivers | checked |
| Closing current allowed | 1,250 A for half a cycle (relay rating) | checked |
| Stopping distance | no limit set yet | measure it |

### Set the "held" threshold with the real box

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

Do the first power-up from a current-limited bench supply. Check each rail's voltage with the arm holding a box. Run the Jetson, the LiDAR and the arm from the rover's rails for 30 minutes: nothing may restart. Measure the USB current with every device in.

- **At home:** no, it needs the lab or the parts
- **Parts:** [NVIDIA Jetson developer kit](parts.md#nvidia-jetson-developer-kit), [Unitree 4D LiDAR](parts.md#unitree-4d-lidar)

| Size | Value | How sure |
| --- | --- | --- |
| Run time | 30 minutes | worked out |
| First power-up | from a current-limited bench supply | worked out |
| Arm rail while it holds the box | 11.5 V or more | worked out |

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

## The arm: SO-ARM-102

### List the small parts of the arm

The arm is the SO-ARM-102 of robonine, an open design: https://github.com/roboninecom/SO-ARM102. Its parts list (`docs/bom.md`) counts two arms, a "leader" that a person moves and a "follower" that copies it. We build only the follower.

The list has the small parts: bearings, steel rods, screws and filament. Anna finds the motors and the 12 V converter, so they stay off this list.

### Reach of the arm from the rover's deck

The arm grabs the box from the front with level jaws. Straight down does not reach the floor: the arm is too short for that from a deck 126 mm up.

With the base on the front edge of the deck, a box is in reach when its center is 360 to 420 mm in front of the base axis. That works from the floor (box center at 63.5 mm) up to above the mule's deck. Closer than 360 mm the gripper hits the rover, further than 420 mm the arm is stretched out.

The numbers come from the maker's model file and our own sums. A check with the real rover body in the CAD is still missing.

### Mount of the arm and its rest

The arm sits in the middle of the front edge of the deck. Its motors have no brakes. When the red button cuts the power, the arm sinks. So it needs a rest: a printed cradle on the deck behind the arm where the arm lies when it is parked, and where it lands when the power goes.

Before a stop on purpose the program parks the arm on the rest. After the red button a person puts it back by hand.

### Print plan of the arm

The maker gives print files and settings in `docs/printing.md`. Every part fits both of our printers. Carbon fiber filament needs the hardened nozzle of the X1 Carbon.

Print the links in PETG-CF or PET-CF, because they bend less. Plain PETG is fine for the rest.

### Wide fingers for the box

The maker's gripper opens to about 85 mm. Our box is 127 mm wide. So we draw our own fingers that sit about 28 mm further out on each side. They open to about 141 mm and close to about 56 mm.

The rover has to line up with the box: within about 6° and 7 mm. Tips that open a little make that easier. Rubber on the inside stops the box from slipping.

### Mount for the wrist camera on the gripper

The wrist camera is a plain gray camera on the gripper. It checks if the box is really between the jaws. The bracket sits on the last link so the camera turns with the gripper, and the fingertips stay in the picture.

Lead the cable along the links with a loop at every joint, so nothing pulls when the arm moves.

### Wire the arm

All six motors hang on one cable, one after the other. A small USB adapter connects the chain to the Jetson. The motors get 12 V from their own converter, because the battery gives 18 to 25 V.

The converter sits behind the relay. The red button therefore cuts the wheels and the arm. The arm then sinks onto its rest.

### Ids, zero points and limits of the arm's motors

Every motor comes with the same number. Connect one at a time and give each its own. Then move every joint to the zero pose from the maker's guide and save it: https://lab.robonine.com.

With stock settings the stretched arm sags about 50 mm. With the maker's tuned settings it is about 5 mm. A force limit in the motors keeps the gripper from crushing the box, and keeps a motor from burning when something is stuck.

### Print and build the arm

Build the arm on a table, not on the rover. The maker's assembly guide goes step by step. Give each motor its number before it goes into the arm: afterwards you can't reach some of them any more.

### Arm on a table: 50 lifts of the real box

The first real test of the arm happens on a table. The box weighs about 0.24 kg. The maker rates the arm for 300 g, and our fingers add weight to that. So the test tells us if it is enough.

Lift the box from the table, move it in, turn, and put it down, 50 times. Write down every slip, how much the arm sags with the box, and how warm the motors get. Then cut the power once and see where the arm lands.
