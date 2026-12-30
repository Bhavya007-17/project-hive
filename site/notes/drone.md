# Drone: notes for every job

The website shows what to do and what is pending: https://bhavya007-17.github.io/project-hive/#drone. This page keeps the details: every size, where it comes from, and why the job exists.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Holes and mounts

### Arm joint: holes in the body

Four bolts hold each arm to a 45° corner face of the body. Today the holes are blind, and only the two corners on the -y side are complete. Redraw all four corners: M5 clearance holes right through the wall, each ending in a hex pocket on the inside that holds the nut, so that nobody needs a wrench inside the body. Use no heat-set inserts here.

- **Why:** The joint carries the whole thrust of a motor. An insert that pulls out would lose the drone.
- **Supplies:** M5 × 25 screw 91292A129; M5 washer 93475A240 × 2 per bolt; M5 hex nut 91828A241; Loctite 425
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes per arm | 4 (two at z 19.0 mm and two at z 44.5 mm, each pair 51.2 mm apart along the face) | checked |
| Clearance hole for M5 | Ø5.5 mm, through the wall (today Ø6.4 mm, 10 mm deep, blind) | worked out |
| Nut pocket for an M5 hex nut (DIN 934) | 8.2 mm across × 4.2 mm deep, on the inner corner face | guess |
| Arm wall under the bolt head | thicken it; the arm side is only 1.9 to 3.0 mm today | worked out |
| Washer on the nut side | a washer for M5 is about 10 mm wide and does not fit in an 8.2 mm hex pocket: draw a flat seat for it or choose a smaller washer, and measure the washer first | measure it |

### Arm joint: holes in the arm roots

Change the four holes in the root of each arm from Ø6.4 mm to M5 clearance holes with a counterbore for the bolt head and its washer. Make the plastic under the head thicker. Then set the bolt length: grip (arm wall plus body wall) + washers + nut + one full thread.

- **Why:** M5 fits the 10 mm counterbore and keeps the drone metric. Ø6.4 mm is loose for M5 and too tight for 1/4-20.
- **Supplies:** M5 × 25 screw 91292A129; M5 washer 93475A240 × 2 per bolt
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Hole | 4 per arm, Ø5.5 mm (today Ø6.4 mm, 7.6 mm deep) | worked out |
| Counterbore | Ø10.0 mm, 4.6 to 5.7 mm deep in the CAD today. An M5 washer is about 10 mm wide too, so make the counterbore wider once the washer is measured | checked |
| Bolt | start with M5 × 25: it covers a grip of up to about 18 mm (25 mm less two washers, a 4 mm nut and one thread) | worked out |
| Wall under the bolt head | 1.9 to 3.0 mm today: too thin, thicken it | worked out |

### Motor pads at the arm ends

The motor is screwed on from below, through the pad at the end of the arm. Keep the four holes, add a relief under the middle of the motor and a slot for its three wires, and use no inserts. Measure how deep the threads of the motor go before the screws are ordered: a screw that is too long touches the windings.

- **Why:** The can must stay open to the air; do not shroud it.
- **Waits for:** The maker's label on a motor (900KV or 1050KV; both share this pattern).
- **Supplies:** M3 × 10 screw 91292A113 × 16; Loctite 243
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough
- **Parts:** [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor)

| Size | Value | How sure |
| --- | --- | --- |
| Hole pattern | 4 × M3 on a Ø19 mm circle, at 45° to the arm (13.4 mm square) | checked |
| Hole in the pad | Ø3.4 mm, 6.0 mm deep (as in the CAD today) | checked |
| Screw | M3 × 10 (91292A113): about 4 mm of thread goes into the motor | worked out |
| Depth of the motor threads | the maker does not publish it | measure it |
| Slot for the motor wires | at least 6 mm wide (three 16 AWG wires, 300 mm long) | worked out |
| Relief under the motor | about Ø8 to 10 mm | guess |

### Battery pocket, tray and straps

Draw one pocket, low in the body between the arm joints, that takes both batteries: the 50C on hand and the 100C to buy. Add a tray on four M3 inserts and two slots for the straps. The planned ±20 mm slide does not fit in today's body: work out how much slide is left, then either lengthen the body or balance the drone by moving the Raspberry Pi 5.

- **Why:** Both packs must fit, because the 50C on hand is sold out and the 100C is what will be bought.
- **Waits for:** The 100C pack (to measure it).
- **Supplies:** M3 insert 94459A140 × 4; Hook-and-loop strap 20 mm × 2
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90)

| Size | Value | How sure |
| --- | --- | --- |
| Pocket inside | at least 163 × 55 × 54 mm (or the measured packs plus 2 mm) | worked out |
| 50C pack | 150 × 50 × 47 mm (±5), 757 g | checked |
| 100C pack | 158 (±5) × 46 (±2) × 52 (±2) mm, 817 g | checked |
| Strap slots | 2 × 22 × 3 mm for 20 mm hook-and-loop straps | guess |
| Tray holes | 4 × M3 insert, Ø4.0 mm × 6.7 mm deep (94459A140) | checked |
| Slide | ±20 mm wanted. That needs a space about 203 mm long, but the body is 172.7 mm outside, and the front and rear windows (about 50 × 43 mm) are smaller than a pack | worked out |
| CAD placeholder today | 53.4 × 155 × 45.7 mm at z 17.8 to 63.5 mm, material steel | checked |
| Wall left at each end | about 4.8 mm with a 163 mm pocket in the 172.7 mm body | worked out |

### Opening in the top plate above the battery

Both batteries stand higher than the top plate. Cut an opening in the 6.4 mm top plate, or lower the floor of the pocket, so that a pack can be lifted out by hand with the deck in place. The job is done when both packs go in and out in the CAD and the deck clears the taller one.

- **Why:** The battery is swapped by hand in the middle of a mission.
- **Waits for:** The 100C pack, to measure it.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90)

| Size | Value | How sure |
| --- | --- | --- |
| Battery bottom in the CAD today | z 17.8 mm; the body ends at z 57.2 mm | checked |
| Top of a 54 mm tall pack | about z 71.8 mm, so about 15 mm above the top plate | worked out |
| Opening | at least 163 × 55 mm if the pack comes out upwards | worked out |

### Holder for the battery plug at the rear

Draw a small holder at the rear of the body that keeps the XT90 plug of the battery in place and lets one hand pull it out. The plug must be reachable with the battery strapped in. Measure the plug before you draw.

- **Why:** A plug that is hard to reach is a stop that nobody can use.
- **Supplies:** M3 insert 94459A140 × 2
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90)

| Size | Value | How sure |
| --- | --- | --- |
| Fastening | 2 × M3 insert (94459A140), Ø4.0 mm × 6.7 mm deep | worked out |
| Plug | plain XT90 on the battery; size from the plug itself | measure it |

### Top deck over the battery

The battery fills the body, so the electronics ride on a printed deck on standoffs above it. Put the flight controller stack in the center, the Raspberry Pi 5 behind it, and the regulators at the edge in the propeller wind. Keep the USB-C and microSD edges of the flight controller open. Done when every board, plug and battery strap can be reached in the CAD.

- **Why:** The pack is the heaviest part and sits low, so the deck is the only place left for the boards.
- **Supplies:** M3 insert 94459A140; M3 nylon standoffs 95783A055 and 95783A053
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Height of the standoffs | real pack height above the top plate (about 15 mm for a 54 mm pack) plus strap and air; set in the CAD | worked out |
| Wall around an insert | at least 1.6 mm, and 1 mm of material below the hole; an M3 insert needs 6.7 mm of material | worked out |
| Fastening to the body | on standoffs; the screws are M3 into inserts (94459A140) | worked out |

### Holes for the flight controller and the ESC

Draw four M3 insert holes on a 30.5 mm square in the center of the deck, with the arrow of the flight controller pointing forward. The ESC (the board that drives the motors) goes at the bottom and the flight controller above it, both on the soft grommets that Holybro supplies. Add a pocket for the capacitor of the ESC and a passage for the two battery leads, and leave 5 mm of air above the stack.

- **Why:** The ESC sits in the propeller wash, and the flight controller wants to be near the balance point.
- **Waits for:** A measurement of the stack on the bench.
- **Supplies:** M3 insert 94459A140 × 4; M3 nylon standoffs 95783A055 × 4; M3 nylon standoffs 95783A053 × 4; M3 × 10 screw 91292A113 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Hole square | 30.5 × 30.5 mm: holes at x and y = ±15.25 mm from the stack center | checked |
| Inserts | 4 × M3, Ø4.0 mm × 6.7 mm deep (94459A140) | checked |
| Standoffs | nylon, 8 mm (95783A055) and 6 mm (95783A053); M3 × 10 screws on top | checked |
| Flight controller | 35 × 35 mm, 8 g; Ø4 mm holes for the grommets | checked |
| ESC | 43 × 44 mm outline, 15.8 g; Ø4.0 mm holes | checked |
| Capacitor pocket | about 10 × 20 mm | guess |
| Stack height | about 20 mm; measure it | measure it |
| Battery leads | 10 AWG twisted; the ESC pads take 12 AWG or heavier | checked |

### Tray for the Raspberry Pi 5 with its cooler

Make a tray behind the stack, not over the flight controller. The four holes of the Raspberry Pi 5 are not centerd on the board: they are 3.5 mm from one short edge and 23.5 mm from the other. Keep the fan inlet of the Active Cooler open, and leave room to reach the two camera ports, a USB 3 port, the 40-pin header and the USB-C power port.

- **Why:** Hot air from the cooler must not blow into the flight controller.
- **Supplies:** M2.5 insert 94459A768 × 4; Aluminum standoff 98952A107 × 4; M2.5 × 6 screw 91292A010 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Holes | 4 × Ø2.7 mm on 58 × 49 mm, 3.5 mm in from the edges | checked |
| Board | 85 × 56 mm | checked |
| Inserts | 4 × M2.5, Ø4.0 mm × 5.0 mm deep (94459A768) | checked |
| Standoffs and screws | aluminum M2.5 × 10 mm (98952A107); M2.5 × 6 screws (91292A010) | checked |
| Active Cooler | 63.5 × 42.5 × 13.7 mm | checked |
| Air above the cooler fan | at least 10 mm | guess |

### Fixing points on the front of the body for the RealSense wedge

The RealSense rides on a stiff wedge in front of the body. The front wall has a window and is too thin for the insert, so add thicker pads around the window and put four M3 inserts in them. Draw the pads together with the wedge, so that the holes match.

- **Why:** The wedge is hard-mounted: any play would ruin the camera's tracking.
- **Supplies:** M3 insert 94459A140 × 4; M3 screw × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| Inserts | 4 × M3, Ø4.0 mm × 6.7 mm deep (94459A140) | worked out |
| Position of the four holes | set with the wedge drawing | measure it |
| Material needed | about 7.7 mm: the 6.7 mm hole plus 1 mm behind it. Only about 4.8 mm of wall is left with a 163 mm battery pocket | worked out |
| Short insert for a thin wall | 94459A769, Ø4.0 mm × 4.4 mm deep | checked |

### Holes in the body floor for the gimbal

The gimbal hangs from the center of the floor on four printed posts. Redraw the four holes for M3 inserts, and add a rounded slot for the camera ribbon and a hole for the gimbal wires. Delete the extra Ø6.0 mm hole if nobody on the team knows what it was for.

- **Why:** Ø4.45 mm is too wide for any 94459A insert.
- **Waits for:** The choice of gimbal wires.
- **Supplies:** M3 insert 94459A140 × 4
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes for the posts | 4 on a circle of Ø50.8 mm (radius 25.4 mm), 90° apart; today Ø4.45 mm, 10 mm deep | checked |
| New hole for the inserts | Ø4.0 mm × 6.7 mm deep (94459A140) | worked out |
| Slot for the ribbon | about 15 × 3 mm, rounded | guess |
| Hole for the gimbal wires | size set when the wires are chosen | measure it |
| Unknown hole in the floor | Ø6.0 mm at (0, 70.9) mm | checked |

### Bosses for the two 5 V regulators

Make two small bosses on the deck, one for each Pololu D36V50F5, in the airflow of the propellers and away from the receiver antenna. The regulator gets hot. Keep the leads short.

- **Why:** Pololu says the board can get hot enough to burn you, and its output falls as the air gets warmer.
- **Supplies:** M2 insert 94459A120 × 6; M2 × 6 screw × 6
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the board | 3 × Ø2.18 mm; seen from the top, at (2.2, 2.2), (23.3, 2.2) and (23.3, 23.3) mm from the lower left corner | [checked](https://www.pololu.com/file/0J1732/d36v50fx-step-down-voltage-regulator-dimensions.pdf) |
| Board | 25.4 × 25.4 mm; 9.5 mm tall in all (parts 6.1 mm above the board, 1.57 mm below) | [checked](https://www.pololu.com/file/0J1732/d36v50fx-step-down-voltage-regulator-dimensions.pdf) |
| Inserts | 3 × M2, Ø3.3 mm × 5.0 mm deep (94459A120) per board | checked |
| Screws | M2 × 6 on a boss that lifts the board | guess |

### Receiver and its antenna holder

Draw a small pocket for the XR1 Nano radio receiver and an upright holder for its antenna at the edge of the body. Keep the antenna away from USB 3 cables, carbon-filled plastic and the ESC leads.

- **Why:** USB 3 gives off radio noise that can drown a receiver close to it.
- **Supplies:** M3 insert 94459A140
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Receiver | 20 × 13 × 3 mm, 1.0 g without the antenna; it is held by heat-shrink and tape | checked |
| Antenna holder | 1 × M3 insert (94459A140), Ø4.0 mm × 6.7 mm deep | worked out |
| Distance to USB 3 cables | at least 50 mm | guess |

### Clip for the Wi-Fi adapter and two antenna holders

The ALFA AWUS036AXM has two antenna sockets, so make a clip with a strap slot for the adapter and two vertical holders for its two antennas. Put the antennas above the free space between two propeller discs, never inside a disc, and away from carbon-filled parts. Use a short USB 3 extension cable.

- **Why:** The adapter is the only link to the Hive desktop, so its antennas need a clear view.
- **Waits for:** The university's written yes for the robot Wi-Fi, before the adapter is bought.
- **Supplies:** M3 insert 94459A140 × 2; Hook-and-loop strap 20 mm
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Adapter | 87.4 × 28.5 × 12 mm, USB-A plug, 2 × RP-SMA sockets | [checked](https://wifi-stock.com/file/awus036axm_ds0.pdf) |
| Antenna holders | 2 × (1 × M3 insert, Ø4.0 mm × 6.7 mm deep, 94459A140) | worked out |
| Distance to USB 3 cables | at least 50 mm | guess |
| Strap slot | about 22 × 3 mm | guess |

### Places for the two inline fuses

Give each 5 A inline fuse holder a place with zip-tie slots, where a hand can reach it to change a fuse. There is no fuse on the main battery lead: a fuse that blows in flight drops the drone.

- **Why:** Only the 5 V branches are fused.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Number | 2 (one per regulator) | worked out |
| Wire | 20 AWG from the ESC pads to each fuse | worked out |

### Holes for the landing gear

The gimbal is the lowest part today, so the drone would land on it. Draw bolt holes for four legs, one at the root of each arm. Use through-bolts with a washer on both faces and a lock nut, and no inserts, because a landing is an impact.

- **Why:** The bolts must carry the whole drone on a hard landing.
- **Waits for:** The leg drawing.
- **Supplies:** M3 × 16 screw 91292A115; M3 washer 93475A210; M3 lock nut 93625A100
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Fasteners | M3 × 16 (91292A115) or M3 × 25 (91292A020), washers 93475A210, lock nuts 93625A100 | worked out |
| Clearance hole | Ø3.4 mm | worked out |
| Number | 4 legs with 2 bolts each to start with. The root of the arm is our starting choice; the other place considered is near the motor | guess |

### Cable ways, tie mounts and grommets

Draw a path for every cable so that no edge cuts it and no cover pinches it: the camera ribbon, the USB cables, the serial wires, the power lead of the Raspberry Pi 5, the gimbal wires and the motor wires in the arms. Put a rubber grommet wherever a cable goes through a printed wall. Clamp each cable close to its plug.

- **Why:** A loose wire in a propeller or a cut ribbon ends a flight.
- **Supplies:** Tie mount 7566K25; Tie mount 7566K27; Cable tie 7338K37
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| CSI ribbon | 150 mm long (CB023); route 130 mm or less; clamped at both ends; at least 20 mm from ESC, motor and battery leads | guess |
| USB 3 cable to the RealSense | 0.3 m or less, shielded, right-angle | guess |
| Tie mounts | 7566K25 and 7566K27; ties 7338K37 | worked out |
| Motor wires | 3 × 16 AWG, 300 mm, leave the motor base sideways | checked |
| Power lead to the Raspberry Pi 5 | 18 AWG, under 15 cm | worked out |
| Clamp | within about 50 mm of each plug | guess |

### Mounts for the Pico 2 and the motion sensor

Put the BNO085 on the moving camera plate and the Pico 2 on the top plate of the gimbal, where the servo wires are short. Both are held by M2 inserts on 3 mm bosses. Keep the motion sensor away from the servos and any wire with high current. The USB port of the Pico must face the cable to the Raspberry Pi 5.

- **Why:** The motion sensor measures where the camera points. Shaking and wire noise would spoil that angle.
- **Supplies:** M2 insert 94459A120 × 8; M2 × 6 screw × 8
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Motion sensor | 4 × Ø2.5 mm plated holes, 20.32 × 17.78 mm apart, 2.54 mm in from the edges; board 25.6 × 22.7 × 4.6 mm | checked |
| Pico 2 | 4 × Ø2.1 mm, 11.4 mm apart across; about 47 mm apart along; board 51 × 21 × 1 mm | checked |
| Inserts and screws | M2 inserts Ø3.3 mm × 5.0 mm deep (94459A120); M2 × 6 screws | checked |

## Parts to make

### Print the body, arms and gimbal frame

Print the body, arms, deck, wedge, legs and gimbal frame in PETG-CF on the X1 Carbon. Print the insert test piece first. Print with infill, not solid, and weigh every part. Press the inserts in with a soldering iron and an insert tip.

- **Why:** A solid print of this frame is too heavy for the flight time.
- **Waits for:** The signed drawing and the insert test piece.
- **Supplies:** PETG-CF filament; M3 insert 94459A140; Set of insert tips 8915N111
- **In the CAD:** partly there
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Material | PETG-CF on the X1 Carbon for the frame, arms, gimbal and sensor mounts; PETG for general brackets; PLA only for jigs and cable guides | worked out |
| Iron temperature for inserts | 245 °C for PETG; 265 to 275 °C for PETG-CF | worked out |
| Mass of the CAD arms solid | 159.1 g each, 636 g in all | checked |
| Printed parts solid (arms, body, top plate, gimbal) | about 1.22 kg | checked |

### Draw the RealSense wedge

Draw a short, stiff wedge that holds the D455 tilted 30° down in front of the body. Two M4 screws hold the camera to the printed wedge. Use no dampers. Leave room for the USB-C plug and its bend, and keep the back of the camera open to the air.

- **Why:** One camera does both the tracking and the depth, so it must not move against the body.
- **Waits for:** The label of the RealSense on hand (a D455 has M4 holes 95 mm apart; a D435 has M3 holes 45 mm apart and cannot do the tracking).
- **Supplies:** M4 × 8 screw 91292A108 × 2; M3 screw × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| Tilt | 30° down | checked |
| Camera | 124 × 29 × 26 mm, 116 g (±10 %) | checked |
| Rear holes | 2 × M4, 95 mm apart, 4 mm deep at most, 0.4 N·m | checked |
| Screw | M4 × 8 (91292A108) through a 5 mm wall of the wedge leaves 3 mm of thread in the camera | worked out |
| Cones to keep free | color 90° × 65°; depth 87° × 58°; projector 90° × 63° (±3°) | checked |
| USB-C plug | on the bottom face, 37 mm from the 1/4-20 hole | checked |
| Wedge to body | 4 × M3 | worked out |
| Back case of the camera | 0 to 50 °C when it runs | checked |

### Gimbal: top plate

Draw the plate that is bolted to the body floor on four printed posts and carries the Pico 2 and the seat of the first servo. Match its four posts to the holes in the floor. The plate in the CAD was drawn for another camera, so redraw it.

- **Why:** The plate joins the gimbal to the body.
- **Waits for:** The size of the gimbal servos.
- **Supplies:** M2 insert 94459A120; M3 insert 94459A140
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Posts | 4 on the Ø50.8 mm circle, to match the floor | checked |
| CAD plate today | 4 × Ø4.0 mm and 1 × Ø4.8 mm; the gimbal top has 4 × Ø3.0 mm holes, 1.3 mm deep | checked |
| Pico 2 | 4 × Ø2.1 mm; 11.4 mm across and about 47 mm along | checked |
| CAD gimbal today | z -81.8 to 16.7 mm | checked |

### Gimbal: servo seats and arms

Draw the seats of the two small servos, one for pitch (nose up and down) and one for roll (side to side), and the arms from the servos to the camera plate. Turn both through their full travel in the CAD: nothing may touch the body, the legs, the ribbon or the wires.

- **Why:** The shop listings disagree on the servo weight, so measure before the seats are cut.
- **Waits for:** The servos (to measure).
- **Supplies:** M2 self-tapping screw × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Servo | 19.74 × 8.34 × 23.25 mm, 4.1 g; 2 tabs for M2 × 6 self-tapping screws | guess |
| Travel of each axis | at least ±20°, the largest tilt that PX4 will allow; add a margin | guess |
| Servo supply | 4.0 to 5.5 V | guess |

### Gimbal: camera plate

Draw the plate that carries the camera on 3 mm spacers and the BNO085 motion sensor, with a hole for the lens. It looks straight down when the servos are at rest. Leave a loop in the ribbon, keep the lens reachable for focus, and mark the +x direction of the camera on the plate.

- **Why:** The plate carries the camera and the sensor that measures how the camera really points.
- **Waits for:** The B0445 and its lens (to measure the holes).
- **Supplies:** M2 insert 94459A120
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Camera board | 38 × 38 mm; the four holes are not published (perhaps M2) | measure it |
| Lens holder and lens | U0756 holder 7 mm high; M27280M07S lens 14 × 15.6 mm | checked |
| Hole for the lens | Ø22 mm (clears the holder) | guess |
| Spacers under the camera board | 3 mm | guess |
| Camera inserts | 4 × M2, Ø3.3 mm × 5.0 mm deep (94459A120) | guess |
| Motion sensor | 4 × Ø2.5 mm, 20.32 × 17.78 mm apart | checked |
| View that must stay free | 83.8° × 67.7° (keep out 94° × 78°), plus the travel of the gimbal | worked out |

### Draw the landing legs

Draw four printed legs that keep the gimbal off the floor when the drone is fully loaded. They must stay outside the view of both cameras and clear of the propellers. Set the height again once the new gimbal is drawn.

- **Why:** A leg that is too short means the first landing breaks the camera.
- **Waits for:** The gimbal drawing.
- **Supplies:** PETG-CF filament
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Lowest point today | the gimbal at z -81.8 mm; the base bottom is z 0 and the arms bottom is z -0.4 mm | checked |
| Gap under the lowest camera, loaded | at least 20 mm | guess |
| Foot height with the gimbal as drawn today | the feet must reach at least 102 mm below the base bottom (81.8 + 20) | worked out |
| Gap to the RealSense and the gimbal | 20 to 30 mm | guess |
| Mass of the gear | about 200 g for all four legs | guess |
| Material | nylon or PETG-CF; PETG-CF is the frame material | guess |

### Finish the top deck for printing

Put the stack holes, the tray of the Raspberry Pi 5, the regulator bosses and the receiver pocket into one printed deck. Check it for the printer: size, supports, and at least 1.6 mm of wall around every insert.

- **Why:** One part is lighter and stiffer than four that are screwed together.
- **Waits for:** The jobs of the stack, the tray, the bosses and the receiver.
- **Supplies:** PETG-CF filament; M3 insert 94459A140; M2.5 insert 94459A768; M2 insert 94459A120
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Material for the boards, the camera and the regulator mounts | PETG-CF (heat deflection 74 °C), not PLA (57 °C) | checked |

## Wiring

### Battery to ESC and motors

Solder the 10 AWG lead with the plain XT90 to the battery pads of the Tekko32, with the two wires twisted. Fit no fuse and no switch. Solder the supplied capacitor next to the battery pads and the three wires of each motor to its pads. Keep the propellers off.

- **Why:** A fuse that blows in flight drops the drone, so the plug is the only switch.
- **Waits for:** The XT90 lead and a bench supply with a current limit for the first power-up.
- **Supplies:** Silicone wire 10 AWG; XT90 plug; Heat-shrink
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a), [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor), [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90)

| Size | Value | How sure |
| --- | --- | --- |
| Battery lead | 10 AWG silicone, twisted, no fuse | worked out |
| ESC battery pads | take 12 AWG or heavier | checked |
| Capacitor | 1000 µF 35 V, comes with the ESC | checked |
| Motor wires | 3 × 16 AWG, 300 mm, from the motor | checked |
| Current | 65 to 80 A peaks on the battery lead; about 167 A at full throttle for all four motors | worked out |
| Limit of the plug | full throttle is almost three times what an XT90 may carry for a minute: stay near hover, about 20 A | worked out |

### ESC to flight controller

Plug the 8-pin JST-SH cable from the ESC into the flight controller (65 mm and 25 mm cables come with the ESC). It carries the motor signals and the ESC's telemetry. Keep the IMU of the flight controller away from the 10 AWG battery leads.

- **Why:** The motors and the ESC's telemetry both reach the flight controller over this cable.
- **Supplies:** Heat-shrink
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Cable | 8-pin JST-SH 1 mm, 65 mm or 25 mm | checked |

### Power for the Raspberry Pi 5

Run 20 AWG from the battery pads of the ESC through a 5 A inline fuse to the first Pololu D36V50F5. Take 5 V from it with an 18 AWG USB-C lead under 15 cm into the Raspberry Pi 5. The regulator gives 5 V at 5.5 A, which lets the Raspberry Pi 5 give 1.6 A to its USB ports once PSU_MAX_CURRENT=5000 is set.

- **Why:** A weak 5 V feed makes the Raspberry Pi 5 cut the power of its USB ports and the RealSense stops.
- **Supplies:** Silicone wire 20 AWG; Silicone wire 18 AWG; Heat-shrink
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Wire to the fuse and regulator | 20 AWG | worked out |
| Fuse | 5 A ATM | worked out |
| Lead to the Raspberry Pi 5 | 18 AWG USB-C pigtail, under 15 cm | worked out |
| Regulator | input 5.5 to 50 V, output 5 V ±4 %, 5.5 A typical | checked |

### Power for the gimbal servos

Run 20 AWG from the battery pads through the second 5 A fuse to the second D36V50F5, and from there to the two servos. Join the ground of this regulator to the ground of the Pico 2, because the servo signals need a common ground. Do not take servo power from the flight controller.

- **Why:** Servos pull short pulses of current that would disturb the flight controller.
- **Supplies:** Silicone wire 20 AWG; Heat-shrink
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Wire to the fuse and regulator | 20 AWG | worked out |
| Fuse | 5 A ATM | worked out |
| Servo voltage | 4.0 to 5.5 V; the regulator gives 5 V ±4 % | guess |

### Two serial links from the flight controller to the Pi

Join the Kakute H7 to the pin header of the Raspberry Pi 5 with two serial links: TX to RX, RX to TX, and a common ground. TELEM1 carries MAVLink, the messages the Hive desktop reads. UART4 carries the position from the tracking. TELEM2 has no pads, so leave it.

- **Why:** Every usable UART of the flight controller is taken: Pi link, tracking link, receiver and ESC telemetry.
- **Supplies:** Silicone wire 26 AWG
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| TELEM1 | pads T1 and R1 (USART1, /dev/ttyS0) to header pins 8 and 10 of the Pi (overlay uart0-pi5, /dev/ttyAMA0), 921600 baud | checked |
| UART4 (GPS1) | pads T4 and R4 (/dev/ttyS3) to header pins 7 and 29 of the Pi (overlay uart2-pi5, expected /dev/ttyAMA2: check the name on the Pi) | worked out |
| Wire | 26 to 28 AWG silicone; the flight controller has JST-SH 1.0 plugs or solder pads | checked |

### Receiver to the flight controller

Connect the XR1 Nano receiver to USART6 of the Kakute (CRSF) and give it 5 V from the Kakute's own 5 V output. Fix the receiver with heat-shrink and tape. Point the antenna straight up.

- **Why:** This link carries the pilot and the kill switch.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Port | USART6, /dev/ttyS4 on the flight controller; set RC_SCAN_CRSF | checked |
| Voltage | 5 V | checked |

### ESC telemetry wire

Connect the telemetry wire of the ESC to UART7 of the Kakute. It is receive only.

- **Why:** PX4 then gets the telemetry of the ESC itself.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Port | UART7, /dev/ttyS5, receive only | checked |

### USB cables to the Raspberry Pi 5

Plug the RealSense into a USB 3 port with the short right-angle cable, the Wi-Fi adapter into another with its 90° adapter and a short extension, and the Pico 2 into a USB 2 port. Keep the USB 3 cables at least 50 mm from the receiver and its antenna.

- **Why:** USB 3 gives off noise at 2.4 GHz and the Raspberry Pi 5 shares one current limit between all its USB ports.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| RealSense cable | USB-C to USB-A, 0.3 m or less, shielded | guess |
| Total USB current | RealSense up to 0.69 A plus Wi-Fi 0.54 A (2.7 W at 5 V) = about 1.23 A, under the 1.6 A limit | worked out |
| Distance to the receiver | at least 50 mm | guess |

### Camera ribbon to CAM1

Fit the 150 mm 22-pin ribbon from the B0445 to the CAM1 port of the Raspberry Pi 5. Route it at most 130 mm, clamp it at both ends, and keep it at least 20 mm from the ESC, motor and battery leads. Make a loop for the gimbal so that the ribbon is not pulled when the camera moves, and do not bend it sharply.

- **Why:** A two-axis gimbal flexes the ribbon on every move, and 150 mm leaves little room for a loop.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Ribbon | 150 mm, 22-pin to 22-pin, 0.5 mm pitch (CB023) | checked |
| Route | 130 mm or less | guess |
| Distance to the ESC and the leads | at least 20 mm | guess |

### Gimbal wires: servos, motion sensor and USB

Join the two servo signal wires and the BNO085's four I2C wires (power, ground, SDA, SCL; under 30 cm) to the Pico 2. Give the Pico its power and data from the Raspberry Pi 5 over USB. Leave a loop in every wire that crosses a moving joint, and keep the I2C wires away from the servo wires. Check that the servos accept a 3.3 V signal.

- **Why:** The Pico 2 needs the angle and the servos in one place to hold the camera level.
- **Supplies:** Silicone wire 26 AWG
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Wires for the motion sensor | JST-GH 4-pin or equal, under 30 cm | guess |
| Pico 2 3V3 pin load | keep it under 300 mA | checked |
| Servo signal level | 3.3 V from the Pico: check on the servo | measure it |

### Noise rules for the wiring

Follow these rules in every wiring job: twist the battery leads, keep them away from the flight controller, and run antenna cables and USB 3 cables on opposite sides of the deck. Power every new harness for the first time from a bench supply with a current limit.

- **Why:** A wrong wire at the first power-up can burn a regulator.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Battery leads | twisted | worked out |
| First power-up | on a bench supply with a current limit | worked out |

## Firmware and software on the robot

### Flash PX4 on the flight controller

First check the firmware of the ESC (next job). Then flash the PX4 bootloader and PX4 v1.18.0 onto the Kakute H7 v1.5 and put in the microSD card. Done when QGroundControl shows the version and the horizon moves the right way.

- **Why:** Everything that commands the drone is written for PX4 v1.18.
- **Waits for:** The ESC firmware check, the microSD card and a USB cable.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Version | PX4 v1.18.0 (BSD-3-Clause) | checked |
| Target | holybro_kakuteh7_default | checked |
| Card | 32 GB, high endurance | guess |

### Check what firmware the ESC runs

Holybro sells SKU 31097 with AM32. Check the one on hand with the AM32 configurator. If it runs BLHeli_32, write the AM32 bootloader AM32_F421_PB4_BOOTLOADER_V4.hex with an AT-LINK on the pads SWC, SWD and GND while the ESC is powered, then write AM32_TEKKO32_4IN1_F421 through Betaflight passthrough. Do this before PX4 goes onto the flight controller.

- **Why:** The PX4 motor and telemetry settings depend on which firmware is on the ESC.
- **Waits for:** The label and the ESC firmware on hand; an AT-LINK only if it runs BLHeli_32.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Firmware | AM32 v2.22, target AM32_TEKKO32_4IN1_F421 (GPL-3.0) | checked |
| DShot | DShot600 or BDShot600; DSHOT_MOT_POLn = 14; ESC telemetry on UART7 (DSHOT_TEL_CFG) | worked out |

### PX4 settings for flying with no GPS and no compass

Write these settings in one PX4 parameter file. They make PX4 take position, height and heading from the camera tracking, with no GPS and no compass. Test the file in the simulator at home and load it onto the drone later.

- **Why:** If the tracking stops for 5 s, PX4 cannot land with Land and the pilot must take over.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Vision position, height and yaw | EKF2_EV_CTRL = 11 | worked out |
| Height reference | EKF2_HGT_REF = 3 (vision) | worked out |
| Optical flow | EKF2_OF_CTRL = 0 | worked out |
| No compass and no GPS | SYS_HAS_MAG = 0 and SYS_HAS_GPS = 0 | worked out |
| Home | COM_HOME_EN = 0 | worked out |
| Time with no aiding before PX4 gives up on its estimate | EKF2_NOAID_TOUT = 5 s (the default; do not change it) | checked |
| Serial ports | SER_TEL1_BAUD = 921600; GPS_1_CONFIG = 0; UXRCE_DDS_CFG = 201; SER_GPS1_BAUD = 921600 | worked out |

### PX4 settings for losses and the kill switch

Add these settings to the parameter file. They say what the drone does when it loses a link. Read every value back and compare it with this list. The kill switch is a 2-position switch on RC_MAP_KILL_SW, and the mode switch has Altitude, Position and Land.

- **Why:** Each of these losses ends in a landing. Only the kill switch cuts the motors.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Offboard loss | COM_OBL_RC_ACT = 4; COM_OF_LOSS_T = 1.0 | worked out |
| Data link loss | NAV_DLL_ACT = 3; COM_DL_LOSS_T = 5 | worked out |
| RC loss | NAV_RCL_ACT = 3; COM_RC_LOSS_T = 0.5; COM_RC_IN_MODE = 0 | worked out |
| Geofence action | GF_ACTION = 5, with no fence loaded | worked out |
| Low battery | COM_LOW_BAT_ACT = 2; BAT_CRIT_THR = 0.20; 6 cells (land at the critical level; this is the only battery rule) | worked out |
| Kept at their defaults and checked | COM_RCL_EXCEPT 0; COM_DLL_EXCEPT 0; COM_FAIL_ACT_T 5; CBRK_FLIGHTTERM 121212; CP_DIST -1; MAN_OVERRIDE_SPD above 0 | worked out |

### PX4 speed and tilt limits

Add these limits to the parameter file. In the simulator, ask for 3 m/s and check that the drone never passes the limit. Done when every value reads back right.

- **Why:** The arena is small, so the drone flies slowly.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Speed across | MPC_XY_VEL_MAX, MPC_VEL_MANUAL and MPC_XY_CRUISE = 1.0 m/s | guess |
| Speed up and down | MPC_Z_VEL_MAX_UP and MPC_Z_VEL_MAX_DN = 0.5 m/s | guess |
| Largest tilt | MPC_TILTMAX_AIR = 20° | guess |
| Acceleration across | MPC_ACC_HOR = 2 m/s² | guess |
| Landing speed | MPC_LAND_SPEED = 0.6 m/s | guess |
| Settings that would override these | SYS_VEHICLE_RESP and MPC_XY_VEL_ALL stay negative | checked |

### Fly the settings in the simulator

Run PX4 v1.18.0 on a laptop with the simulated drone gz_x500_vision and load the parameter file. Cut the position, the radio and the data link one after the other, and write down what the drone does each time. Done when each loss gives the reaction in the settings.

- **Why:** A wrong setting is cheap in the simulator and expensive in the air.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Simulated drone | gz_x500_vision, part of PX4 | checked |
| Loss of the control commands | the drone reacts after 1.0 s (COM_OF_LOSS_T) | worked out |

### Set up the Raspberry Pi 5

Install Ubuntu 24.04 (arm64) and ROS 2 Jazzy, and apply the settings below. Make the Pi take its clock from the Hive desktop with chrony. For the USB Wi-Fi adapter, turn power save off, lock it to the access point and set the region to US.

- **Why:** The Raspberry Pi 5 runs everything on the drone: cameras, tracking and the link.
- **Waits for:** The Raspberry Pi 5; for the radio part also the Wi-Fi adapter (after the university's yes).
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| System | Ubuntu 24.04, ROS 2 Jazzy, rmw_fastrtps_cpp, ROS_DOMAIN_ID 13 | checked |
| USB current | PSU_MAX_CURRENT=5000 | checked |
| Radio | onboard Wi-Fi off; the USB adapter only | checked |
| Names | name space /drone_01, frame prefix drone_01/, set at start-up | checked |
| Serial ports | overlays uart0-pi5 and uart2-pi5; login console off on the first one | worked out |

### RealSense driver settings

Write a launch file (a ROS 2 start file) for the RealSense driver with the settings below. Turn off automatic exposure and automatic white balance, and use the global time setting. Exposure and color are set by hand later, under the arena lights.

- **Why:** The same camera does the tracking and the depth.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| Color | 848 × 480 at 30 fps | worked out |
| Motion sensor | 200 Hz or more, unite_imu_method 2 | worked out |
| Driver versions | realsense-ros 4.59.2 and librealsense 2.59.2, the Jazzy packages (Apache-2.0) | checked |
| Streams | depth on with the projector on; infrared streams off | worked out |

### Position tracking with OpenVINS

Build OpenVINS from source on Ubuntu 24.04; it has no ready package for Jazzy. Start from its rs_d455 settings with one camera. Write a small bridge that turns its position into the PX4 message VehicleOdometry and changes the axes to PX4's (north-east-down, and forward-right-down on the body). Building it and testing the bridge with recorded data works at home.

- **Why:** This is the drone's only position source.
- **Waits for:** A calibration of the camera, for the drone itself.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Software | OpenVINS v2.7, config rs_d455, try_zupt: true (GPL-3.0; it runs as its own process) | checked |
| Rate into PX4 | 30 to 50 Hz | checked |
| px4_msgs | must match PX4 v1.18 | worked out |

### Link from PX4 to ROS 2 (uXRCE-DDS)

Build the Micro XRCE-DDS Agent and run it on the serial port that goes to UART4. It passes messages between PX4 and ROS 2. At home, test it with the PX4 simulator.

- **Why:** It carries the position into the flight controller and the flight state out.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Agent | Micro-XRCE-DDS-Agent v2.4.3 (Apache-2.0) | checked |
| Parameter | UXRCE_DDS_PTCFG = 1 (localhost only) | checked |

### MAVLink router

Write the settings file for mavlink-router. It reads TELEM1 at 921600 baud and passes MAVLink on to the Hive desktop over Wi-Fi. Done when QGroundControl on another computer sees the drone.

- **Why:** The Hive desktop reads the flight state and sends position targets through it.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Port | UDP 14550; TcpServerPort=0 | checked |

### Down camera settings

Write the boot settings and the launch file for the down camera, with the values below. Later, on the Raspberry Pi 5, check that the camera opens under Ubuntu: its maker describes only Raspberry Pi OS.

- **Why:** Fixed settings keep the red of the box the same from frame to frame.
- **Waits for:** The camera and the lens.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Config | camera_auto_detect=0; dtoverlay=imx296 | checked |
| Exposure | 8333 µs, one period of 120 Hz flicker | worked out |
| JPEG | jpeg_quality 80, 5 Hz | worked out |
| Software | camera_ros 0.8.1 (MIT), libcamera 0.8.0 | checked |
| Analogue gain and color gains | set on the bench | measure it |
| camera_ros settings | 1456 × 1088; use_node_time false; FrameDurationLimits \[200000, 200000\]; ExposureTimeMode 1; AnalogueGainMode 1; AwbEnable false; fixed ColorGains | worked out |

### Gimbal firmware on the Pico 2

Write the firmware of the Pico 2. It reads the BNO085 on the camera plate, moves the two servos so that the camera looks straight down, and sends the measured roll and pitch to the Raspberry Pi 5 over USB with the time of the reading. Send the measured angle, never the wanted one.

- **Why:** A wrong angle moves the box on the map: 5° at 2.25 m height is about 0.20 m on the floor.
- **Waits for:** A Pico 2, a BNO085 and a servo.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Reason for the design | PX4 reports only the angle that it commanded to a servo gimbal, not the real one | checked |
| Motion sensor | BNO085 game rotation vector (uses no compass) | checked |
| Pico 2 | Apache-2.0 firmware base: linorobot2_hardware has a pico2 build with BNO085 support | checked |

### Make a start-up service for every program on the Raspberry Pi 5

Write one start-up service (systemd) for each program below, so that all of them come up when the drone gets power. Each camera and sensor reports its health on the ROS 2 topic /diagnostics. Done when everything runs after a restart with nobody typing.

- **Why:** A battery swap cuts the power of the Raspberry Pi 5.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Programs | realsense-ros, camera_ros, OpenVINS and bridge, Micro-XRCE-DDS-Agent, mavlink-router, chrony, robot_state_publisher | checked |
| Health report | every sensor reports on /diagnostics | checked |

### File with the places of the cameras (URDF)

Write a URDF, the ROS 2 file that says where each part sits on the robot. Give it the body, the RealSense, the two gimbal joints and the down camera. Start with the CAD values and mark them as such; they are replaced by measured ones on the bench.

- **Why:** Hive turns a pixel into a place on the floor with these numbers.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| RealSense | at the front, 30° down | checked |
| Frame names | start with drone_01/ | checked |
| Program that publishes it | robot_state_publisher | checked |

### Set up the pilot's radio

Bind the receiver to the 915 MHz module: both need the same stable ExpressLRS release. The safety pilot sets the switch layout. Done when QGroundControl shows every stick and switch moving the right way.

- **Why:** The pilot must be able to take over at any time.
- **Waits for:** The radio, the module and the receiver.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Kill switch | 2-position switch | worked out |
| Radio | TX12 MKII with a 915 MHz ExpressLRS module | checked |

## Checks on paper

### Set real materials and masses in the CAD

Every body in the CAD is "Steel" today. Give each part its real material, infill and mass, so that the CAD shows the real weight and balance point. Tell the team if the total passes 2.8 kg.

- **Why:** The hover time falls by about 2 minutes for every 0.4 kg.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor), [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90), [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a), [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| Pack | 757 g (50C) or 817 g (100C) | checked |
| Motor | 125 g each (900KV) | checked |
| D455 | 116 g | checked |
| Pololu regulator | 7.0 g | checked |
| Flight controller and ESC | 8 g and 15.8 g | checked |
| CAD today | steel placeholders: battery 2962 g, each propeller disc 409 g, each motor 192.5 g | checked |
| Aim | about 2.8 kg or less | worked out |

### Check the motor distance

The top view puts the motors at ±219 mm in x and y. So 438 mm is the distance between neighboring motors, and opposite motors are about 620 mm apart. Measure both in the CAD and write them on the drawing.

- **Why:** Every clearance in this tab depends on this one number.
- **In the CAD:** there
- **At home:** yes, a laptop is enough
- **Parts:** [HQProp 9x4.5 propeller](parts.md#hqprop-9x45-propeller)

| Size | Value | How sure |
| --- | --- | --- |
| Box over the propellers | 666.7 mm | checked |
| Propeller disc | Ø228.6 mm | checked |
| Tip gap to the body | about 109 mm if the radius is 310 mm | worked out |
| Between neighboring motors | about 438 mm (666.7 − 228.6) | worked out |
| Between opposite motors | about 620 mm | worked out |

### Interference check of the cones and the propellers

Model the three cones of the RealSense and the view pyramid of the down camera as bodies, and run an interference check against props, arms, legs, antennas and the gimbal over its full travel. Keep the tips of the propellers at least 15 mm from the body, the cameras and each other.

- **Why:** A leg or an antenna in the view of a camera spoils every measurement from above.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera), [HQProp 9x4.5 propeller](parts.md#hqprop-9x45-propeller)

| Size | Value | How sure |
| --- | --- | --- |
| RealSense color cone | 90° × 65° | checked |
| RealSense depth cone | 87° × 58° | checked |
| RealSense projector cone | 90° × 63° (±3°) | checked |
| Down camera view | 83.8° × 67.7° (keep out 94° × 78°), plus the swing of the gimbal | worked out |
| Propeller tips to anything | at least 15 mm | checked |

### Balance point

With the real masses in the CAD, read the center of mass. It must lie on the center of the four motors with either battery in place. Trim it with the battery position; if the battery cannot move far enough, move the Raspberry Pi 5.

- **Why:** A drone that is out of balance spends its thrust holding itself level.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90)

| Size | Value | How sure |
| --- | --- | --- |
| Allowed offset from the motor center | ±5 mm | guess |
| Battery slide | ±20 mm wanted, but today's body leaves only a few millimeters (see the battery pocket) | guess |

### Redo the arm strength study

Run the strength study of the arm again with the load of one motor at full throttle and the real material and infill. The old study cannot be right: twice the load must bend the arm twice as far. Done when it does.

- **Why:** An arm that bends under full thrust loses the drone.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor)

| Size | Value | How sure |
| --- | --- | --- |
| Load | one motor at full throttle: 3432 g, about 34 N | worked out |
| Old result | 0.832 mm at 30 N against 0.838 mm at 60 N | checked |
| Hand estimate to compare with | the tip bends about 1.1 mm at 34 N, with at most 2.9 MPa in the plastic | guess |

### Count the inserts and screws of the drone

Count the M2, M2.5 and M3 insert holes of the finished drone and compare them with the list of supplies. The order for all robots holds 200 M3 inserts, and the rover's CAD alone has 156 M3 holes, so the total may pass 200.

- **Why:** The inserts come from one order from one seller.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Insert sizes | M2 94459A120 Ø3.3 × 5.0; M2.5 94459A768 Ø4.0 × 5.0; M3 94459A140 Ø4.0 × 6.7 | checked |
| Order for all robots | 200 × 94459A140 | checked |
| M3 holes in the rover CAD | 156 | checked |

### USB current on paper

Add up the current of everything on the Raspberry Pi 5 USB ports and compare it with the 1.6 A limit: RealSense, Wi-Fi adapter, Pico 2, and the fan of the Active Cooler (it shares the limit).

- **Why:** A bench meter must confirm it later.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Limit | 1.6 A for all USB ports | checked |
| RealSense | up to 0.69 A at 5 V | checked |
| Wi-Fi adapter | 2.7 W at most, about 0.54 A at 5 V | [checked](https://wifi-stock.com/file/awus036axm_ds0.pdf) |
| Pico 2 | not published here: measure | measure it |
| Active Cooler fan | draws from the same limit; not published here | measure it |

### Bolt lengths in the CAD

For every bolt of the drone, set the length with the rule: grip + washers + nut + one full thread. Do this for the arm joints, the legs, the motors and the RealSense screws. The RealSense screw must leave at most 4 mm of thread in the camera.

- **Why:** A screw that is too long can touch the motor windings or crack the camera.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| RealSense M4 screw | M4 × 8 through a 5 mm wedge wall leaves 3 mm of thread in the camera | worked out |
| Motor screw | M3 × 10 into a 6 mm pad leaves about 4 mm | worked out |
| Arm bolt | M5 × 25 is the starting length | worked out |

### Draw the wiring plan

Draw one page that shows every wire of the drone: from where to where, wire size, plug and length. Take the values from the jobs under Wiring, and measure the lengths in the CAD. Done when somebody else can build the harness from the page alone.

- **Why:** A mistake on paper costs nothing; on the bench it burns a board.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Power branches | battery to ESC with 10 AWG and no fuse; two 20 AWG branches with a 5 A fuse each, to the two regulators | worked out |
| Serial ports in use | TELEM1, UART4, USART6 and UART7: no port of the flight controller is left | checked |

## On the bench, after 19 January

### Read the labels of the parts on hand

Write down the model of the RealSense, the KV of the motors (their speed per volt), and the firmware and board version of the ESC. Note whether the Raspberry Pi 5 has a cooler and a boot card, and how much memory it has. Count the blades of the propellers and measure the thickness of the hub.

- **Why:** Several buys and settings wait for these labels.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera), [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor), [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler), [HQProp 9x4.5 propeller](parts.md#hqprop-9x45-propeller)

| Size | Value | How sure |
| --- | --- | --- |
| RealSense on hand | D455: 124 × 29 × 26 mm, M4 holes; D435: 90 × 25 × 25 mm, M3 holes 45 mm apart | checked |
| Motor KV | 900KV 30418007 (125 g); 1050KV 30418008 (126 g) | checked |
| Propeller hub | at least 7.5 mm thick; nut engagement = 16 mm shaft - hub, at least 4 mm | worked out |

### Weigh every part and the whole drone

Weigh each part, put the weights into the CAD and compare the total with the budget. A motor of about 125 g is a 3115; one of about 88 g is a 3110.

- **Why:** Every 0.4 kg costs about 2 minutes of hover.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor), [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90), [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler), [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| Budget (fixed camera, 50C, no adapter) | 2624 g in all | worked out |
| With gimbal and adapter | about 2.8 kg with the 50C pack; about 2.85 kg with the 100C pack | worked out |
| Flag level | 2.8 kg | worked out |

### Measure what nobody publishes

Measure: the four holes of the B0445 board; how deep the motor threads go; the real height of the stack, and the lens focus with the U0756 holder (focus at about 0.8 m).

- **Why:** The drawings for the gimbal and the motor screws wait for these numbers.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor), [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Down camera holes | unknown; perhaps M2 | measure it |
| Motor thread depth | unknown | measure it |
| Stack height | about 20 mm | measure it |
| Lens focus | about 0.8 m (hyperfocal distance 0.81 m) | worked out |

### Insert test piece

Print a small PETG-CF block with the holes for M2, M2.5 and M3 inserts. Press in one insert of each with a soldering iron and an insert tip, then try to pull it out with a screw. If it comes out or the plastic cracks, change the hole size before the big parts are printed.

- **Why:** Sources disagree on the hole sizes by 0.1 mm, so the real filament has the last word.
- **Supplies:** M2 insert 94459A120; M2.5 insert 94459A768; M3 insert 94459A140; Set of insert tips 8915N111
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| M2 | Ø3.3 × 5.0 mm (94459A120) | checked |
| M2.5 | Ø4.0 × 5.0 mm (94459A768) | checked |
| M3 | Ø4.0 × 6.7 mm (94459A140) | checked |
| Iron temperature | 265 to 275 °C for PETG-CF | worked out |

### Calibrate and check the down camera

Mount the camera, set the focus, fix exposure and color under the arena lights, find the intrinsics with a checkerboard, and make a lens-shading calibration with the Raspberry Pi CTT. Check the color of the red box at the corners of the image, and check the color frames of the RealSense for dots of the projector.

- **Why:** The drone is the only robot that can tell red from gray.
- **Waits for:** The arena lights.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| Exposure | 8333 µs | worked out |
| Lens shading | darker at the corners: about 0.3 at the long edges and 0.2 at the corners | guess |
| Tuning tool | Raspberry Pi CTT (BSD-2-Clause) v1.6.0 | checked |
| Light | LED or fluorescent lamps in the arena: not known yet | measure it |

### Measure where the cameras sit

Measure the position and angle of both cameras on the finished drone and put them into the URDF. Do it with the gimbal at rest and again with it tilted. The job is done when the CAD values in the file are gone.

- **Why:** Printed parts are never exactly as drawn.
- **Waits for:** The finished gimbal and wedge.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| Method and accuracy | not chosen yet | measure it |

### USB current meter test

Put a USB-C meter in front of the Raspberry Pi 5 and run everything the drone runs in flight. The total on the USB ports must stay under 1.6 A. Look also at the 5 V rail with the regulator under load.

- **Why:** If the limit is passed, the Raspberry Pi 5 switches its USB off.
- **Waits for:** The Wi-Fi adapter (after the university's yes).
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Limit | 1.6 A | checked |
| Expected | about 1.23 A for the RealSense and the adapter | worked out |

### Test the first Wi-Fi adapter

Check that Ubuntu 24.04 loads the adapter with its own driver, mt7921u. Then send pings from the desktop to the drone, first on the bench and later in flight, and log every gap. More adapters are bought only after this passes.

- **Why:** The motors and the USB 3 camera both make radio noise next to the antennas.
- **Waits for:** The adapter (after the university's yes).
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Longest gap | 300 ms in 30 minutes of flight | guess |
| Driver | loads with nothing extra to build | checked |

### Does the Raspberry Pi 5 keep up? (the bench gate)

Run everything the drone runs in flight, with pictures sent at 5 to 10 Hz, for 20 minutes, and check the limits below. Then carry the drone around a loop by hand and see how far the tracked end is from the start. If a limit is missed, bring the numbers to the team.

- **Why:** Nobody has published how fast this tracking runs with one camera on a Raspberry Pi 5.
- **Waits for:** The software on the Raspberry Pi 5. No flight before this test passes.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler), [Intel RealSense depth camera](parts.md#intel-realsense-depth-camera)

| Size | Value | How sure |
| --- | --- | --- |
| OpenVINS updates | 20 Hz or more | worked out |
| Odometry into PX4 | 30 to 50 Hz | checked |
| CPU | under 80 % | worked out |
| Run time | 20 min, no throttling | worked out |
| Loop error | within 1 % of the path length | guess |
| RealSense back case | 0 to 50 °C when it runs | checked |

### Kill switch and readout test, propellers off

With the propellers off, flip the kill switch and check three things: the motors stop at once, the Hive desktop shows MAV_STATE_FLIGHT_TERMINATION in the heartbeat, and the kill can be undone within 5 s, after which the drone must be disarmed. Pull the battery plug and check that the desktop shows the drone as unknown.

- **Why:** In flight no stop works without software, and the pilot must be sure that this one does.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Switch | 2-position switch on RC_MAP_KILL_SW | worked out |
| Readout | MAV_STATE_FLIGHT_TERMINATION in HEARTBEAT; switch positions in RC_CHANNELS; radio health in SYS_STATUS | checked |
| Undo time | within 5 s | checked |

### Motor order and direction, propellers off

Take the propellers off. In QGroundControl, spin one motor at a time and check that the right one turns in the direction shown. Reverse a wrong one in the actuator page of PX4; no wires need to change.

- **Why:** One motor turning the wrong way flips the drone at take-off.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor), [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Where to reverse a motor | the actuator page of PX4, for DShot ESCs | checked |

### One-motor thrust test

Put one motor on a stand with the HQProp 9x4.5. At 40 to 50 % throttle, measure thrust and current. At 100 %, run only a few seconds. Compare with the maker's table for the 3-blade HQ9x4x3 and set the mass budget from it.

- **Why:** The maker tested only three-blade props.
- **Waits for:** A thrust stand (borrow one or use a scale).
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor), [HQProp 9x4.5 propeller](parts.md#hqprop-9x45-propeller)

| Size | Value | How sure |
| --- | --- | --- |
| Maker's rows at 24 V (HQ9x4x3) | 40 %: 560 g, 3.3 A; 50 %: 937 g, 7.4 A; 100 %: 3432 g, 41.8 A | checked |
| Maximum thrust of the team's prop (its own table) | 22.55 N (2300 g) per motor | checked |

### Gimbal test

Sweep both servos through their full travel and check that nothing touches the body, the legs or the ribbon. Compare the angle that the Pico reports with a reference (a protractor jig or a phone). Run the motors on a tether with the camera on and measure the blur.

- **Why:** The camera angle must be measured, not guessed.
- **Waits for:** The gimbal built.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Blur | a drift of 0.2 m/s moves the view 1.7 mm on the floor, under half a pixel (at 8.3 ms exposure) | worked out |
| Accuracy needed | not set yet; agree on it with the software group | measure it |

### Fit the propellers

Fit each propeller on its shaft with a flanged M5 nut. Do this last, with the battery unplugged.

- **Why:** A propeller that comes off in flight is the most dangerous failure of this drone.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [HQProp 9x4.5 propeller](parts.md#hqprop-9x45-propeller), [Hobbywing XRotor 3115 motor](parts.md#hobbywing-xrotor-3115-motor)

| Size | Value | How sure |
| --- | --- | --- |
| Shaft | Ø5 mm, 16 mm long, M5 × 0.8 over the top 8.5 mm | checked |
| Nut | flanged M5, 6 mm tall | checked |
| Nut engagement | 16 mm - hub thickness, at least 4 mm | worked out |

### First flights

Fly in this order: a loop carried by hand, a hover on a tether, a free hover, and a timed hover. Always start on the tape square, facing its arrow. After the tethered hover, feel the battery plug: it must not be hot. Look at the vibration in the flight log before the free hover.

- **Why:** Each step risks a little more than the one before.
- **Waits for:** The 20-minute bench test, the kill switch test and the motor check have passed.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)](parts.md#holybro-kakute-h7-v15-flight-controller-with-tekko32-f4-metal-4-in-1-esc-65-a)

| Size | Value | How sure |
| --- | --- | --- |
| Planned hover time | about 14 min until measured | worked out |
| STOP ALL | the drone holds position for at most 120 s, then lands | checked |
| People in the arena | operator, watcher and safety pilot | checked |

### Battery swap rehearsal

Change the battery by hand as in the mission. Take the time from pulling the plug until the position tracking runs again. Done when it works three times in a row with nobody typing.

- **Why:** The swap is a planned step of the mission.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90), [Raspberry Pi 5 with Active Cooler](parts.md#raspberry-pi-5-with-active-cooler)

| Size | Value | How sure |
| --- | --- | --- |
| Time to start again | nobody has timed it yet | measure it |
| Plug | plain XT90; no anti-spark; the small spark into the ESC capacitors is accepted | worked out |
| Three times in a row | our starting number | guess |

## Test rig

### Test rig: the whole drone on one axle

The rig holds the whole drone on one rod between two posts. The drone can only tilt one way at a time. The rod goes through the balance point, so the drone does not fall to one side by itself.

It is for the first tests with propellers: motor order, direction, and the settings that keep the drone level. If a setting is wrong, the drone wobbles on the rod and does not crash.

- Test roll first. Then turn the drone by 90° on the rod and test pitch.
- Two stops end the tilt at 30°, before a propeller can touch a post.
- Clamp the rig to a heavy table or weigh it down. The motors together can lift more than the drone.
- Nobody stands beside the propellers. The person with the kill switch stays at least 3 m away.

| Size | Value | How sure |
| --- | --- | --- |
| Drone | about 620 mm across, 2.8 kg | worked out |
| Motors | 438 mm apart, side by side | checked |
| Tilt | 30° each way, then a stop | guess |
| Rig stands on | a table or the floor, clamped | worked out |

### First tests on the rig

The first test with propellers happens on the rig, not in the air. Clamp the rig down, bolt the drone in and test the kill switch before anything else.

Start with little throttle. Tilt the drone by hand with a long stick or let the pilot tilt it: PX4 has to bring it back to level without swinging. If it swings, lower the gains and try again. Then turn the drone by 90° and test the other direction.

Only after both directions are calm does the drone fly.
