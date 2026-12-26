# Mule: notes for every job

The website shows what to do and what is pending: https://bhavya007-17.github.io/project-hive/#mule. This page keeps the details: every size, where it comes from, and why the job exists.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Holes and mounts

### Frame: swap the brackets and count the parts

In the CAD, replace the 40 corner brackets marked "4119" with McMaster corner brackets 47065T236 or gussets 47065T216. Use 1/4-20 drop-in nuts 3136N405 for every plate that bolts to the rails. Count the brackets from the CAD. Rail ends that take a plate are tapped 1/4-20. Keep the frame height when the wheels change. Finished when no "4119" bracket is left and you have a list with each rail length, the total length, the tapped ends and the bracket count.

- **Why:** The order needs exact counts. The one McMaster order planned for both ground robots holds only 24 brackets and gussets (16 + 8), and this frame has 40.
- **Supplies:** 47065T236 corner brackets (count from the CAD); 47065T216 gussets; 3136N405 drop-in nuts; 97654A262 screws; 2521A621 tap
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Frame | 18 × 18 in, 1010, two layers on four 4.375 in posts; rail ends tapped 1/4-20 (tap 2521A621) | checked |
| Brackets in the CAD today | 40 marked "4119" | checked |
| Drop-in nuts for plates | 3136N405, with 1/4-20 × 1/2 in flanged button heads 97654A262 | checked |
| Rail in the CAD today | about 215 in of 1010 | checked |

### Bearing plates: four, 1/4 in aluminum

Change the four bearing plates in the CAD (1/4 in 6061, 76 × 162 mm, one per corner). Each plate bolts to the outer slots of the top and bottom side rails and carries the bearing cartridge. Move the Ø41.3 mm hole down with the axle (5.1 mm for the am-3936). Change the plate height if the deck-height check changes the posts. Finished when the hole is on the new axle line, all bolt holes line up with the rails and the cartridge, and the shop drawing shows every hole.

- **Why:** No heat-set inserts at the frame: they pull out under load.
- **Waits for:** The post length from the deck-height check.
- **Supplies:** 97654A262 × 16; 3136N405 × 16
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes to the rails | 4 × Ø6.6 (1/4-20) | checked |
| Holes for the cartridge | 4 × Ø5.5 on a 40 mm square | checked |
| Bearing boss hole | 1 × Ø41.3 | checked |
| Plate to rail screws | 1/4-20 × 1/2 in flanged button head 97654A262 into drop-in nut 3136N405 | checked |
| Plate size and thickness | 76 × 162 mm, 1/4 in 6061 | checked |
| Axle moves down with an am-3936 | 5.1 mm (from 101.6 to 96.5 mm) | worked out |

### Bearing cartridge: seats, bolts and height

Model the cartridge as one printed PETG block per wheel. It holds two flanged hex-bore bearings 51 mm apart and bolts to the bearing plate with four M5 through-bolts on a 40 mm square. Move the bearing seats down by the amount the wheel job sets (5.1 mm for the am-3936), so the frame and the deck stay where they are. Remove the motor holes: the motor gets its own plate. Finished when the seats are on the new axle line and the CAD shows no clash.

- **Why:** In the CAD the motor face sits on the cartridge. No heat-set inserts here: use through-bolts.
- **Waits for:** The chosen wheel.
- **Supplies:** 91292A128 or 91292A129 × 16; 93475A240 × 32; 93625A200 × 16
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Bearing seats | 2, for 1.125 in (Ø28.6 mm) outside diameter flanged bearings, about 51 mm apart | checked |
| Bolts | 4 × Ø5.5 on a 40 mm square: M5 × 20 or × 25 (91292A128, 91292A129), washers 93475A240 both faces, lock nuts 93625A200 | checked |
| Material | PETG (the mule's bearing cartridges stay PLA or PETG; indoors only) | checked |

### Motor plates: four, with the right motor holes

Make one plate per motor from 1/4 in 6061. The motor face is 4 × M4 on a Ø35 circle, 5 mm deep, with a Ø26 × 2 mm boss. Drill 4 × Ø4.5 slotted ±0.5 mm on the Ø35 circle, turned 45° from the gearbox screws, and a Ø26.1 pilot hole, so the motor shaft can be lined up with the bearings. Bolt each plate to the rails with 2 to 4 drop-in nuts and 1/4-20 × 1/2 in screws. The plate takes 32 N·m of stall torque. Check on a real motor whether the gearbox screw heads stand proud of the face before the shop cuts. Finished when the plate has the slots and the pilot hole, and the CAD shows no clash with the coupling or the other motor.

- **Why:** The CAD has 4 × M3 on a 22 mm square. That is the wrong pattern for this motor.
- **Waits for:** The length of the coupling (use the reference, 53 mm, until it is chosen).
- **Supplies:** 91290A144 × 16; Loctite 243; 3136N405 × 8 to 16; 97654A262 × 8 to 16
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Motor face | 4 × M4 on Ø35, 5 mm deep; Ø26 × 2 mm boss; Ø8 D-shaft with a 7 mm flat | checked |
| Plate holes | 4 × Ø4.5 slotted ±0.5 mm; Ø26.1 pilot | checked |
| Screws | M4 × 10 class 12.9 (91290A144) through a 6 to 6.35 mm plate, with Loctite 243 | checked |
| Plate size (older cut list; the CAD sets it) | about 3 × 3.25 in, 1/4 in 6061 | worked out |
| Stall reaction on the plate | 32 N·m | worked out |

### Axle ends and coupling room

Model a jaw coupling (Ø41.3 × 53 mm) between each motor shaft and its axle, with a Ø48 mm free space round it and a window for a 3 mm hex key to both clamp screws. Turn the motor end of each hex axle to Ø12 mm over the hub bore length. Check that the coupling sits outside the bearing cartridge. Finished when the CAD shows no clash; today there are four 98 mm³ ones where the shaft tip runs into the axle.

- **Waits for:** The data of the cheaper coupling.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Coupling body | Ø41.3 × 53 mm | checked |
| Free space | Ø48 mm | worked out |
| Clamp screws | M4, seat at 4.6 N·m, 3 mm hex key | checked |
| Axle in the CAD today | 176.6 mm long, 1/2 in hex, ends not turned | checked |
| Hex collars each side of the wheel, plus a 1 mm spacer | as in the CAD | checked |

### Wheels: replace the placeholders

Swap the four 8 × 3 in placeholder wheels for the wheel that is chosen (1/2 in hex bore). Set the axle height from its real radius. Check tyre clearance of at least 0.25 in to the frame, deck and lip nuts, and the new outer width against the 25 in envelope. Finished when the real wheel is in the CAD, every gap is measured, and the new outer width is noted.

- **Waits for:** The wheel pick.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Placeholder wheels in the CAD | 8 in diameter × 3 in wide, axle 101.6 mm above the floor | checked |
| Reference wheel am-3936 | about 7.6 × 2 in, axle at 96.5 mm | checked |
| Tyre clearance | at least 0.25 in | worked out |

### Deck plate: one aluminum plate, no front lip

Replace the four PLA deck tiles with one 1/8 in 6061 plate, about 20 × 20 in, under 2 mm mats. Delete the front lip. Drill 0.281 in (7.1 mm) clearance holes over the outer top-rail center lines, about 5 in apart, and none inside the 16 × 16 in cargo zone. Use button-head screws, because the plate is too thin for countersunk heads. Set the post length from the deck-height check. Mark the cargo zone 50.8 mm behind the front edge. Add the deck holes for the rear stop pods, the lips and the antenna lead (see those jobs). Finished when the CAD shows one plate, no front lip, the cargo zone, and no hole inside it.

- **Why:** The deck is also the top service hatch, so every screw stays on the rail lines outside the cargo zone.
- **Waits for:** The deck height check.
- **Supplies:** 97654A261 × 25; 6000N501 × 16 to 32
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Plate | 1/8 in 6061, about 20 × 20 in; top at 215.9 mm; mats 2 mm; surface 217.9 mm | worked out |
| Rail holes | 0.281 in clearance, about 5 in pitch, outer top rails only | worked out |
| Screws and nuts | 1/4-20 × 3/8 in flanged button heads 97654A261 into drop-in nuts 6000N501; 16 or 32 nuts, 25 screws | checked |
| Screw tip depth | ends 0.250 in under the rail face in a 0.323 in slot | checked |
| Cargo zone | 16 × 16 in, near edge 50.8 mm behind the front edge | worked out |

### Deck lips on the sides and rear

Model 3/4 × 3/4 × 1/8 in 6061 angle along the plate edge on the two sides and the rear, 19 mm high. Leave the front open. Drill through holes in the angle and the plate, clear of the rail screws, at a spacing you pick and note, and bolt with M4 socket heads, washers and lock nuts. Keep the nuts under the plate edge at least 0.25 in from the tyres. Finished when the three lips are in the CAD, the front is open, and a hole list exists for the shop.

- **Why:** A front lip adds 19 mm of lift and 10 mm of reach for the rover arm.
- **Supplies:** 91292A M4 socket heads (length from the CAD); 93475A230; 93625A150
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Lip height | 19 mm (0.75 in) | checked |
| Fasteners | M4 18-8 socket heads (91292A, length to the stack), washers 93475A230, lock nuts 93625A150 | worked out |
| Clearance to the tyres | at least 0.25 in | worked out |

### Floor tiles: add the holes for the electronics

The four printed floor tiles are in the CAD on the bottom rails (top at 79.4 mm), each with 4 × Ø6.6 mm rail holes and 4 × Ø30 mm cable holes. Place every electronics part on them first: two drivers, Pi 4, Pico, motion sensor, three regulators, two fuse blocks, contactor, stop board and battery cradle. Then add their holes (the sizes are in the job for each part). Keep parts taller than the beam out of the front half circle of the LiDAR. Finished when every part has a place, no two parts touch, and the PWM wires can stay under 150 mm.

- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Tile holes | 4 × Ø6.6 (1/4-20) and 4 × Ø30 each | checked |
| Tile thickness | at least 4.5 mm | checked |
| Screws | 1/4-20 × 1/2 in flanged button heads into 3136N405 | checked |
| Tile top above the floor | 79.4 mm | checked |
| PWM wires, Pico to driver | under 150 mm | worked out |

### LiDAR mount, low at the front center

Delete the two-leg shelf. Put a 3 mm aluminum plate at the front center, flush with the front frame. Set its top face level with the floor tiles, at 79.4 mm, so that the beam of a C1 is at about 109 mm. If it lies on top of the tile, the beam is at about 112 mm: note which one you drew. Bolt the plate to the front cross member with 2 × 1/4-20 into drop-in nuts. Use the hole pattern of the model on the label. An A1M8 is fixed with M2.5 screws and nuts through its Ø3 mm holes and needs a pocket for its motor. Cut a notch for the cable. Finished when the pattern fits the real LiDAR and the unit can be levelled within 1° with shims.

- **Why:** The CAD shelf has 4 × M3 on a 40 mm square, which fits no RPLIDAR, and its legs block the scan.
- **Waits for:** The label of the LiDAR.
- **Supplies:** 91292A010 M2.5 × 6 (C1); 91828A113 M2.5 nuts (A1M8); 3136N405 × 2; 97654A262 × 2
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [Slamtec RPLIDAR](parts.md#slamtec-rplidar)

| Size | Value | How sure |
| --- | --- | --- |
| C1 pattern | 4 × M2.5 on 43 × 43 mm (plate Ø2.9; at most 4 mm of screw in the C1; M2.5 × 6 91292A010) | checked |
| A2M12 or S2 pattern | 4 × M3 on a 41.7 mm square, 4 mm deep (plate Ø3.4) | checked |
| A1M8 pattern | 4 × Ø3 on a 56/40 mm trapezoid, rows 70 mm apart; it hangs 21 mm below its base, so sink it | checked |
| Beam height | about 109 mm with a C1 | worked out |

### Trays for the two motor drivers

Add one printed tray for each Cytron MDD20A on a floor tile. The board is 78.74 × 88.90 mm and has four Ø3.0 holes on 73.66 × 83.82 mm. Use M2.5 screws into 10 mm aluminum standoffs on M2.5 inserts. Keep at least 15 mm of air above the board and the PWM wires from the Pico under 150 mm. Leave room for the 14 AWG feed wires and the motor leads. Finished when both boards sit on their standoffs in the CAD and a screwdriver reaches every terminal.

- **Why:** M3 may bind in the Ø3.0 holes, so the screw is M2.5.
- **Supplies:** 91292A010 × 8; 98952A107 × 8; 94459A768 × 8
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Board | 78.74 × 88.90 mm | checked |
| Holes | 4 × Ø3.0 on 73.66 × 83.82 mm | checked |
| Screw, standoff and insert | M2.5 × 6 (91292A010), standoff 98952A107 (10 mm), insert 94459A768 (Ø4.0 × 5.0 mm deep) | checked |
| Air above the board | at least 15 mm | guess |

### Covers over the driver test buttons

Design a small printed cover for each MDD20A that hides the two onboard test buttons. They run a motor at full speed with no software in the way. The cover must not touch the screw terminals or block the air above the board. Finished when nobody can press a test button by accident and every terminal can still be reached.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Cover clearance above the board | about 15 mm of air must stay free | guess |

### Tray for the Raspberry Pi 4

Add a printed tray on a floor tile, with fan air and a USB cable exit. The Pi 4 board is 85 × 56 mm, with four holes on 58 × 49 mm, 3.5 mm in from the board edges. Use M2.5 screws into 10 mm standoffs on M2.5 inserts. Keep the heatsink and fan clear, and leave room above the board for the plugs. Finished when the board, the fan and all plugs fit in the CAD without touching anything.

- **Supplies:** 91292A010 × 4; 98952A107 × 4; 94459A768 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Holes | 4 × Ø2.7 on 58 × 49 mm | checked |
| Board | 85 × 56 mm | checked |
| Heights over the board | USB 16.0 mm, Ethernet 13.5 mm, GPIO 8.5 mm | checked |
| Insert and screw | M2.5 × 6 (91292A010) on 10 mm standoffs 98952A107 into inserts 94459A768 | checked |

### Carrier for the Pico 2

Add a printed carrier or a spot on the stop board for the Pico 2, near the motor drivers. The board is 51 × 21 mm, with four Ø2.1 holes on 11.4 × 47.0 mm. Use M2 screws into M2 inserts on 3 to 5 mm standoffs. Keep the USB end free for the cable bend, keep the BOOTSEL button reachable, and put no metal under the board. Finished when the board fits, the USB plug goes in, and a finger reaches BOOTSEL.

- **Supplies:** 94459A120 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes | 4 × Ø2.1 on 11.4 × 47.0 mm | checked |
| Board | 51 × 21 mm | checked |
| Insert | M2: 94459A120, hole Ø3.3 × 5.0 mm deep | checked |

### Pad for the BNO085 motion sensor

Add a rigid printed pad at the turning center of the mule, level, with x pointing forward (the sensor axes must match the robot base frame). Holes: 4 × Ø2.5 on 20.32 × 17.78 mm. Use M2 screws into M2 inserts on 3 mm standoffs. Keep it at least 100 mm from the motors and power wires, and do not put it on foam. Finished when the pad is at the turning center and the distances to the motors and power wires are measured in the CAD.

- **Why:** Motor currents bend the magnetic field. The sensor does not use the magnet, but power wires still shake a sensor next to them.
- **Supplies:** 94459A120 × 4
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes | 4 × Ø2.5 plated on 20.32 × 17.78 mm | checked |
| Distance to motors and power wires | at least 100 mm | guess |

### Battery cradle with strap slots

Add a cradle low on the floor between the axle lines. It must hold the 100C pack and also the drone's 50C pack. Cut two slots for a 20 mm strap. Let the XT90 lead leave toward the breaker, away from driver heat, and make the pack come out through the removable rear skirt panel for charging, because the deck above it is bolted on. Finished when both packs fit in the CAD and can be pulled out.

- **Why:** The CAD has a 150 × 65 × 50 mm placeholder on the rear floor.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Inside size | at least 163 × 55 × 54 mm | worked out |
| Pack, 100C | 158 × 46 × 52 mm (± 5, ± 2, ± 2), 817 g | checked |
| Pack, 50C on hand | 150 × 50 × 47 mm (± 5 each) | checked |
| Strap | 20 mm wide, 2 slots | worked out |

### Bracket for the main breaker

Design a printed bracket on a rear rail so that the breaker lever can be reached from outside the skirt. The breaker is the main switch. The bracket bolts to the rail with drop-in nuts, and the breaker bolts to the bracket with 1/4-20 screws into inserts. Measure the real part before you drill: the maker sheet gives no hole spacing. Finished when the lever moves fully and can be reached with the skirt on.

- **Waits for:** A real breaker to measure.
- **Supplies:** 94459A737 × 2; 3136N405 × 2
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Footprint and height | 73.4 × 48.3 × 36.6 mm, plus lever travel | checked |
| Holes | 2 × Ø6.60 on a diagonal, about 56.6 mm apart along and 27 to 28 mm across (measure) | worked out |
| Insert | 1/4-20: 94459A737, hole Ø8.0 × 7.4 mm deep, 2 of them | checked |

### Mounts for the two fuse blocks

Add two mounts on the electronics floor. Block 1 is always on. Block 2 is after the contactor. Leave room to lift each cover and pull a fuse in place. The hole positions of the Blue Sea 5025 are not published: measure the block you buy. Finished when both covers open and every fuse can be pulled in the CAD.

- **Waits for:** The fuse block in hand.
- **Supplies:** 94459A170 (count after measuring)
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Block outline (Blue Sea 5025) | 124.3 × 84.2 × 38.6 mm | worked out |
| Mounting screws | #8 or M4; inserts M4 94459A170 (Ø5.6 × 9.2 mm deep) | worked out |
| Hole positions | measure the block you buy; the maker does not publish them | measure it |

### Mount for the contactor

Put the ALEV100-B on the electronics floor with two M4 through-bolts (an insert is too weak at 2.3 N·m). Leave 30 mm free above the M5 terminals for lugs and the rectifier, which stays at least 5 mm from the plate. Standing up it needs 58 + 30 = 88 mm of height. If that does not fit under the deck, lay it on its side: the maker allows any direction. Keep it out of the front half circle of the LiDAR. Finished when the free space above the terminals is shown in the CAD.

- **Supplies:** M4 screws, washers 93475A230, lock nuts 93625A150
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Holes | 2 × M4, 46.2 mm apart | checked |
| Screws | M4 through-bolts, washers 93475A230, lock nuts 93625A150, 2.3 N·m | checked |
| Terminals | M5 × 0.8, 17.8 mm apart, 3.4 to 4.5 N·m, at most 7 threads deep | checked |
| Free height above the terminals | 30 mm | checked |
| Body, flange, height | Ø39.9 mm, 53.85 mm, 58.0 mm | checked |
| Mounting direction | any | checked |

### Stop-button pods at the rear corners

Model one printed PETG pod at each rear corner of the deck, inside the lips, to hold an IDEC XW1E button. Each pod has a Ø22.3 +0.4/0 hole with a 3.2 mm notch (24.1 mm dimension), a 4 mm wall, at least 55 mm of depth inside and a cable exit in the side (a straight exit at the back needs about 69 mm). Pick the number of bolts and bolt it to the deck plate with M4 through-bolts. Put a grommet where the cable passes the deck plate. Keep it clear of the lip nuts and of the rover arm at the handoff. Finished when the button model fits in both pods and a cable path leads to the stop board.

- **Why:** A person must reach a stop button from any side without reaching past a wheel.
- **Supplies:** 93475A230 × 2 per bolt; 93625A150 × 1 per bolt; M4 screws (length from the CAD)
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Panel hole | Ø22.3 +0.4/0 with a 3.2 mm anti-rotation notch | checked |
| Panel thickness the button takes | 0.8 to 6 mm (pod wall 4 mm) | checked |
| Head height above the panel | 32 mm | checked |
| Depth behind the panel | at least 55 mm with a side cable exit; about 69 mm with a straight exit (48.7 mm button + about 20 mm wire bend) | worked out |
| Space between button heads | at least 70 mm | checked |
| Locking ring torque | 2.0 N·m | checked |
| Pod to deck | M4 through-bolts with a washer on both faces (93475A230) and lock nuts (93625A150) | worked out |

### Place for the stop board and the stop plug

Add a spot on the electronics floor within 150 mm of both motor drivers and the Pico for the stop board (perfboard about 50 × 70 mm) with four M3 inserts. Keep the battery-voltage wires apart from the signal lines. Add a spot on the outside for the XT30 stop plug with its jumper. Finished when the board has four screw points and the stop plug can be pulled from outside.

- **Waits for:** The board you buy (measure the holes).
- **Supplies:** 94459A140 × 4
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Perfboard | about 50 × 70 mm, 4 corner holes | guess |
| Distance to the motor drivers | within 150 mm | worked out |
| Insert | M3: 94459A140, hole Ø4.0 × 6.7 mm deep | checked |

### Mounts for the three regulators

Add three small mounts on the electronics floor: one Pololu D36V50F12 (contactor coil only) and two D24V50F5 (number 1 for the Pi 4 and the Pico, number 2 for the lights and buzzer). All use M2 screws into M2 inserts on 3 mm standoffs. Leave 5 to 10 mm of air between modules, and short thick leads for the Pi 4 supply. Finished when all three boards fit with their air gaps and wires.

- **Waits for:** The D36V50F12 in hand (measure its hole spacing).
- **Supplies:** 94459A120 × 7
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| D36V50F12 holes | 3 × Ø2.18 (#2 or M2) on a 25.4 mm board, 9.5 mm tall | checked |
| D24V50F5 holes | 2 × Ø2.18 (#2 or M2), 13.46 mm across and 16.0 mm up (about 20.9 mm on the diagonal); board 17.8 × 20.3 × 8.8 mm | [checked](https://www.pololu.com/product/2851) |
| Insert and screw | M2 × 6 into M2 inserts 94459A120 | checked |
| Air between modules | 5 to 10 mm | guess |

### Clip for the current sensor board

Add a printed clip, or plan heat shrink, that holds the Matek INA228 board on the main 10 AWG lead between the breaker and fuse block 1. The board is 27 × 20 × 6 mm and has no screw holes. Leave room for the JST-GH plug. Finished when the board cannot touch metal and the plug can be pulled.

- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Board | 27 × 20 × 6 mm, no holes | checked |

### Channel for the light band and mount for the buzzer

Add a diffuser channel round the mule below the deck edge, with M3 inserts every 100 mm in the skirt (about 24) for the channel. Keep the band out of the LiDAR slot. Add a buzzer mount with two M3 inserts at the rear, inside. Leave a slot where the wire enters. Finished when the channel closes round the body and covers no screw.

- **Waits for:** The light strip in hand.
- **Supplies:** 94459A140 × about 26
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Insert spacing | M3 every 100 mm: 94459A140 | guess |
| LED current at full white | about 5.0 A for 84 LEDs (60 mA each, a guess) | guess |

### Antenna holder and Wi-Fi adapter clip

Add a printed antenna holder through-bolted to the rear lip, so the antenna stands vertical and its radiating part is above the aluminum deck plate. Pass its lead through a grommet in the deck plate. Add a clip and strap for the adapter under the deck on a short USB extension. Keep it outside the cargo zone, outside the rover arm path and away from the motor cables. The onboard radio of the Pi 4 is turned off in software. Finished when the antenna stands clear above the deck plate and its lead reaches the adapter.

- **Why:** The deck plate screens everything under it, so an antenna below it would hear nothing.
- **Supplies:** 93475A230; 93625A150
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Antenna holder bolt | M4 through the rear lip, washer 93475A230, lock nut 93625A150 | worked out |
| Adapter size | 87 × 29 × 12 mm without antennas | checked |

### Skirt panels

Model yellow PETG skirt panels round the frame between the layers, below the deck. Leave an open slot across the front 180° at the LiDAR beam height, sized for the beam of the model you have. Keep the breaker lever and the stop plug reachable from outside, and one rear panel easy to remove, so that the battery comes out without taking the bolted deck off. Pick the panel thickness on a small test print. Finished when the pack slides out in the CAD and the scan of the LiDAR is free. Panels fix with 1/4-20 button heads into drop-in nuts.

- **Waits for:** The label of the LiDAR.
- **Supplies:** 97654A262; 3136N405
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Screws | 1/4-20 × 1/2 in flanged button heads 97654A262 into 3136N405 | worked out |

### Cable routes, ties and grommets

Add tie mounts, grommets and cable holes so that every wire has a place: main leads, driver feeds, motor leads, encoder cables, the stop ladder and the antenna lead. Keep the shielded encoder cables away from the motor leads. Use the Ø30 holes in the floor tiles and a grommet at every plate crossing. Finished when every line of the wiring plan has a drawn route.

- **Supplies:** 7338K37; 7566K25; 7566K27
- **In the CAD:** partly there
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Cable ties and tie mounts | ties 7338K37; mounts 7566K25 and 7566K27 | checked |

## Parts to make

### Cut and build the frame

Order the 1010 rails cut to length from the final CAD list. Tap the rail ends that take plates with 1/4-20. Join the two layers and four posts with the McMaster corner brackets and gussets. Square the frame on a flat table and tighten each 1/4-20 button head. Fit the end caps. Finished when both diagonals of each layer measure the same and the frame does not rock.

- **Waits for:** The signed drawing (due 19 January 2027).
- **Supplies:** 47065T236, 47065T216 (count from CAD); 3136N405; 97654A262; 2521A621
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Frame | 18 × 18 in, two layers, four 4.375 in posts (the post length is reset by the deck-height check) | checked |
| Rail ends tapped | 6 ends, 1/4-20 (tap 2521A621) | checked |

### Plates cut in the university shop

Send the drawings of one deck plate, four bearing plates, four motor plates and one LiDAR plate to the university shop. All are 6061 aluminum. After the cut, deburr every edge and hole, and check each hole with the real screw before assembly. Deck: 1/8 in. Bearing plates 76 × 162 mm and motor plates: 1/4 in. LiDAR plate: 3 mm. Drill the lip angle with the deck plate as the template. Finished when every real screw passes its hole and no edge is sharp.

- **Waits for:** The signed drawing (due 19 January 2027).
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Deck plate | 1/8 in 6061, about 20 × 20 in | worked out |
| Bearing plates | 4, 1/4 in 6061, 76 × 162 mm | checked |
| Motor plates | 4, 1/4 in 6061, about 3 × 3.25 in (the CAD sets it) | worked out |
| Price | about 80 to 140 dollars for the sheets (the shop cuts) | guess |
| LiDAR plate | 1, 3 mm 6061, pattern of the LiDAR on hand | checked |

### Cut four axles and turn the motor ends to Ø12 mm

In a shop lathe, cut four axles from the hex bar and turn the motor end of each 1/2 in hex axle to Ø12 mm over the length of the coupling hub bore, so the 12 mm hub can clamp it. Measure the bore length on the coupling you bought. Turn one axle first. Finished when the hub slides on without play and the clamp holds.

- **Waits for:** The coupling in hand.
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Axle length in the CAD | 176.6 mm | checked |
| Turned end | Ø12 mm over the hub bore length (to confirm) | worked out |

### Print four bearing cartridges

Print the cartridge in PETG. First print a short test piece with the bearing seat to find the press fit: the flanged bearing must press in without play. Then print all four. Check the seat spacing of about 51 mm with the bearings in. Finished when four cartridges hold two bearings each and an axle turns freely in them.

- **Waits for:** The signed drawing (due 19 January 2027).
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Seat diameter | Ø28.6 mm (1.125 in) | checked |
| Material | PETG | checked |

### Print floor tiles, trays and mounts

Print the four floor tiles and every tray and mount for the electronics in PETG: driver trays, driver covers, Pi 4 tray, Pico carrier, motion-sensor pad, regulator mounts, battery cradle, breaker bracket, fuse block and contactor mounts, current-sensor clip, antenna holder, buzzer mount and light channel. Set heat-set inserts at 245 °C with the McMaster press 8751N111, in straight holes 1 mm deeper than the insert. Set one insert in a scrap print first. Finished when every part from the CAD list is printed and each real board fits its holes.

- **Why:** All prints are PLA or PETG. PETG gets soft at about 69 °C, so the tile under a driver is checked for heat in the bench test.
- **Waits for:** The signed drawing (due 19 January 2027).
- **Supplies:** 94459A120; 94459A768; 94459A140; 94459A170; 94459A737; 8751N111 press
- **In the CAD:** partly there
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Iron temperature for PETG | about 245 °C (225 °C for PLA) | checked |
| Insert hole depth | insert length + 1 mm | worked out |

### Print the two stop-button pods

Print the pods in PETG with a 4 mm wall. Test the Ø22.3 hole with a spare button ring before printing both. The button must lock with the ring at 2.0 N·m and not turn.

- **Waits for:** The buttons in hand.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Panel hole | Ø22.3 +0.4/0 with a 3.2 mm notch | checked |
| Wall | 4 mm | worked out |

### Print the yellow skirt and cut the LiDAR slot

Print the skirt panels in yellow PETG. Leave an open slot across the front 180° at the beam height of the LiDAR. Fix the panels with button heads into drop-in nuts. Put red and white or yellow hazard tape on the corners. Check that the breaker lever, the stop plug and the battery are reachable. Finished when the panels are on, the scan is free and the rear panel comes off for the battery.

- **Waits for:** The LiDAR label and the signed drawing.
- **Supplies:** yellow PETG 2 kg; 97654A262; 3136N405
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Filament for the skirt, trays and covers | yellow PETG, about 2 kg | guess |

### Assemble the four wheel modules

For each corner: press two bearings into the cartridge, bolt the cartridge to the bearing plate with four M5 bolts (washers on both faces, lock nuts), bolt the plate to the rails. Slide the hex axle through, fit the collars and the wheel. Bolt the motor plate to the rails and the motor to the plate with four M4 screws and Loctite 243. Fit the coupling hubs and line up the motor shaft with the axle using the slots. Turn the wheel by hand: it must run free.

- **Waits for:** The test of the first coupling set.
- **Supplies:** 91290A144; 91292A128 or 91292A129; 93475A240; 93625A200; Loctite 243
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Motor screws | M4 × 10 class 12.9 with Loctite 243 | checked |
| Cartridge bolts | M5 × 20 or × 25, lock nuts 93625A200 | checked |
| Coupling clamp screws | M4 at 4.6 N·m | checked |

### Assemble the deck

Bolt the deck plate to the top rails with button heads into drop-in nuts, outside the cargo zone. Bond the 2 mm mat to the plate. Fit the aluminum angle lips on the sides and rear only. Mark the 16 × 16 in cargo zone with tape, 50.8 mm behind the open front edge. Measure the mat surface above the floor and write it in the shared notes: the rover arm poses use it. Finished when the mat is at 217.9 mm and no screw head is inside the cargo zone.

- **Waits for:** The signed drawing (due 19 January 2027).
- **In the CAD:** there, but wrong
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Mat surface height | 217.9 mm | checked |
| Cargo zone | 16 × 16 in, 50.8 mm behind the front edge | worked out |

### Build the stop board

Solder these parts on a perfboard of about 50 × 70 mm: the PC817 loop sensor (output to GP18 of the Pico, 10 kΩ to 3.3 V); the AQV252G switch for ENABLE (GP19 through 270 Ω, 4.7 kΩ to ground); the ladder input (5 V through 1.0 kΩ to node A, then 20 kΩ to GP26 and 30 kΩ to ground); the bus divider (100 kΩ and 10 kΩ to GP27, with the 2.2 kΩ 1 W bleeder); and the battery divider (100 kΩ and 10 kΩ to GP28). The two 470 Ω resistors and the second 1.0 kΩ do not go here: they sit at the buttons. Finished when a meter shows no short between 5 V, 3.3 V, battery and ground, and each divider gives one eleventh of its input.

- **Why:** This board lets the Pico tell a pressed button from a broken wire or a stuck contact.
- **Waits for:** The interface board parts.
- **Supplies:** 94459A140 × 4; resistors 1 %
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Loop sense | 2.2 kΩ to the PC817 LED, 1N4148 reversed across it; output to GP18 with 10 kΩ to 3.3 V | worked out |
| ENABLE drive | GP19, 270 Ω to the AQV252G LED, 4.7 kΩ from GP19 to ground | worked out |
| Ladder | 5 V, 1.0 kΩ, node A, 20 kΩ to GP26, 30 kΩ to ground | worked out |
| Bus sense | 1 A fuse, 100 kΩ to GP27, 10 kΩ to ground; 2.2 kΩ 1 W bleeder | worked out |
| Battery sense | 100 kΩ and 10 kΩ to GP28: 2.3 V at 25.2 V | worked out |

### Mount the electronics, the stop parts and the LiDAR

Screw every part to its place on the floor tiles: two motor drivers, Pi 4 with fan, Pico, motion sensor, three regulators, two fuse blocks, contactor, stop board, breaker bracket and battery cradle with its strap. Fit the covers over the driver test buttons. Fit both red buttons in their pods and tighten the rings. Fit the LiDAR and level it with shims. Finished when nothing moves by hand, no metal touches the back of a board, the breaker lever can be reached from outside, and the pack slides in and out.

- **Why:** The wiring can start only when each part has its final place.
- **Waits for:** The printed tiles and mounts, and the parts of the first order.
- **Supplies:** 91292A010; 98952A107; M2 × 6 screws; M3 screws; M4 through-bolts; battery strap, 20 mm
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver), [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b), [Slamtec RPLIDAR](parts.md#slamtec-rplidar), [Ovonic 6S 6000 mAh LiPo battery, XT90](parts.md#ovonic-6s-6000-mah-lipo-battery-xt90)

| Size | Value | How sure |
| --- | --- | --- |
| Button ring | 2.0 N·m | checked |
| Contactor mounting bolts | 2.3 N·m | checked |
| LiDAR level | within 1° | checked |
| Air above each motor driver | at least 15 mm | guess |

## Wiring

### Main power path

Wire the battery to the breaker, then the current sensor, then fuse block 1, then the contactor, then fuse block 2, with 10 AWG silicone wire. Use 1/4 in ring lugs on the breaker, M5 ring lugs on the contactor, and solder the wires to the pads of the INA228 board. Pack plus goes XT90, breaker, INA228 IN+, block 1 bus, contactor +A1; contactor -A2 goes to block 2 bus. Pack minus goes to the negative bus of block 1 and from there to block 2: this is the single ground point. Put the 10 A rectifier across the contactor: cathode on +A1, anode on -A2, leads at most 50 mm, at least 5 mm from the plate. Plug or unplug the battery only with the breaker open. Finished when a meter shows the right polarity at both fuse blocks and no short to the frame.

- **Why:** The motor drivers have no reverse-polarity protection. Check the polarity with a meter before the first connection.
- **Supplies:** 10 AWG silicone; 1/4 in ring lugs × 2; M5 ring lugs × 2; ring lugs for the fuse block studs; XT90 plug
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Wire | 10 AWG silicone, lead from the pack at most 0.3 m | checked |
| Contactor terminals | M5 ring lugs at 3.4 to 4.5 N·m | checked |
| Regen rectifier | 10 A, at least 100 V, standard silicon (not a Schottky), leads at most 50 mm | worked out |
| Bus limit of the motor drivers | 30 V absolute maximum (a full 6S pack is 25.2 V) | checked |
| Breaker terminals | 1/4 in ring lugs | checked |

### Feeds and motor leads for the two motor drivers

From fuse block 2 run a 14 AWG pair with a 25 A fuse to each MDD20A. Wire the left driver to the two left motors and the right driver to the two right motors, one channel per motor. Fit motor connectors (JST VH 3.96 2-pin) or solder 16 AWG leads: the plug is not checked against a 24.5 A stall. Finished when each motor is on its own channel and a pull on each wire does not loosen it.

- **Supplies:** 14 AWG; ATO fuse 25 A × 2; JST VHR-2N with SVH crimps × 4
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver), [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Feed | 14 AWG pair, 25 A ATO fuse, screw terminals | worked out |
| Motor stall current | 24.5 A | checked |
| Motor power plug | JST VH 3.96, 2-pin | checked |

### Feeds for the three regulators

From fuse block 1 run 18 AWG wires, each with a 5 A fuse, to the D36V50F12 (contactor coil only), to D24V50F5 number 1 (Pi 4 and Pico) and to D24V50F5 number 2 (lights and buzzer). The Pi 4 gets 5 V from number 1 through the short USB-C pigtail. Feed the Pico VSYS pin with the 5 V of number 1 through a Schottky diode, so that the Pico lives when the Pi dies; the board has one from USB already, so neither feeds the other. Finished when each output reads its voltage (12 V or 5 V) with nothing connected.

- **Supplies:** 18 AWG; ATO fuse 5 A × 3; Schottky diode
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Feeds | 18 AWG, 5 A ATO fuse each, soldered | worked out |
| Pi 4 supply | 5.1 V at 3 A (the 5 V regulator gives 5 V ±4 %): keep leads short and thick | checked |
| Regulator limits | D24V50F5: 6 to 38 V in, 5 A; D36V50F12: 13.3 to 50 V in, 4.5 A | [checked](https://www.pololu.com/product/2851) |

### Stop coil loop

Wire the 12 V loop in this order: D36V50F12 output, 1 A inline fuse, button A contact NC1, a rear cross-cable, button B contact NC1, the XT30 stop plug (with its jumper), node X, the contactor coil (non-polar, supplied 22 AWG lead), the AQV252G output to ground. Solder the P6KE18CA across the coil leads at the contactor, leads at most 30 mm. Use 20 AWG. Pressing either button opens the loop and the contactor in about 10 ms. Finished when pressing either button, or pulling the stop plug, opens the loop on a meter.

- **Supplies:** 20 AWG; inline blade fuse holder 1 A; XT30 pair
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Loop wire | 20 AWG; 1 A inline blade fuse | worked out |
| Coil absorber | bidirectional P6KE18CA across the coil, leads at most 30 mm | worked out |
| Contactor opening time | within 10 ms | checked |

### Stop ladder to the two buttons

Run a separate 24 AWG twisted pair from the stop board to the NC2 contacts of the two buttons: 5 V, 1.0 kΩ, node A, button A NC2 with a 470 Ω resistor across it, the cross-cable, button B NC2 with a 1.0 kΩ across it, a 470 Ω resistor at button B, then back to ground. The resistors sit at the buttons, so a short between the two cores reads 0 V and not "released". Keep it apart from the 24 V wires. Finished when node A reads the four levels in the sizes.

- **Supplies:** 24 AWG twisted pair; resistors 470 Ω × 2, 1.0 kΩ × 2
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Cable | 24 AWG twisted pair, its own cable | worked out |
| Expected levels at node A, before the 20 kΩ and 30 kΩ divider (the Pico pin sees 0.6 times these) | released 1.60 V; button A 2.42 V; button B 2.98 V; both 3.30 V | worked out |
| Current in a closed contact | 2.0 to 3.4 mA (the button needs 1 mA at least) | worked out |

### Bus and battery sense lines

Wire a 22 AWG line from circuit 3 of block 2 (1 A fuse) to the bus divider on the stop board: 100 kΩ to GP27, 10 kΩ to ground, plus the 2.2 kΩ 1 W bleeder to ground. Wire a 22 AWG line from circuit 4 of block 1 (1 A fuse) to the battery divider for GP28. Finished when GP27 and GP28 read one eleventh of the voltage on their line.

- **Why:** Bus sense lets the Pico see a welded contactor: the bus stays at battery voltage after a stop.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Bus line | 22 AWG, 1 A ATO fuse | worked out |
| Battery line | 22 AWG, 1 A ATO fuse | worked out |
| Pico ADC pins | GP27 bus, GP28 battery, GP26 ladder | worked out |

### Encoder cables

Make four shielded cables from each motor encoder (JST XH 2.54, 4-pin: ground, A, B, supply) to the Pico, about 0.5 m long. Feed each encoder 3.3 V from the Pico 3V3 pin. Wire the pairs to GP2/3, GP6/7, GP10/11 and GP20/21 with no buffer and no level shifter. The 0.5 m is an estimate: measure the route in the CAD. Route them away from the motor leads. Do not put the encoders on a 5 V regulator. Finished when each wheel turned by hand changes its own two pins.

- **Supplies:** shielded 6-core 24 AWG cable; JST XH 4-pin housings
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Encoder connector | XH 2.54, 4-pin: GND, A (C1), B (C2), VCC | checked |
| Pico pin pairs | GP2/3, GP6/7, GP10/11, GP20/21 | worked out |
| Supply and level | 3.3 V from the Pico 3V3 | worked out |
| Counts per wheel turn | 5,520 (15 pulses) or 6,256 (17 pulses): count on the bench | worked out |

### PWM and direction lines with pull-downs

Wire the Pico to the two MDD20As: PWM and DIR on GP8/9, GP12/13, GP14/15 and GP16/17, each under 150 mm. Solder a 4.7 kΩ resistor from every PWM pin to ground at the driver. The left driver takes the front-left and rear-left wheels, the right driver the other two. A loose or unpowered PWM wire then means brake. Finished when each PWM input reads about 4.7 kΩ to ground with the Pico unplugged.

- **Why:** A floating PWM pin near 2.2 V reads high and runs the motor.
- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Pins | PWM/DIR: GP8/9, GP12/13, GP14/15, GP16/17 | worked out |
| Pull-down | 4.7 kΩ on each of the 4 PWM inputs | worked out |
| PWM frequency | 20 kHz | checked |

### USB and I2C connections

Connect the Pico to the Pi 4 with the short micro-B cable (strain relief). Plug the LiDAR into a Pi 4 USB port and the Wi-Fi adapter on its USB 3 extension. Wire the BNO085 to the Pico I2C pins GP4 and GP5 with the STEMMA QT socket cable, and the Matek INA228 on the same I2C bus with its JST-GH plug (power 4 to 9 V, so use the 5 V rail; check its pull-up voltage with a meter before you connect it to the 3.3 V Pico). Finished when the Pi lists the Pico, the LiDAR and the adapter, and the Pico finds both I2C boards.

- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b), [Slamtec RPLIDAR](parts.md#slamtec-rplidar)

| Size | Value | How sure |
| --- | --- | --- |
| I2C pins | GP4 (SDA) and GP5 (SCL) | worked out |
| INA228 supply | 4 to 9 V; I2C address 0x45 by default | checked |

### Light band and buzzer

Wire the WS2812B band and the buzzer to the 5 V output of regulator number 2 (its 5 A fuse is on the input side, in fuse block 1). The buzzer is switched by a small transistor. GP0, GP1 and GP22 are the Pico pins that no other wire uses: take one for the band data and one for the buzzer, and write them in the pin table. Do not use GP23. Finished when the band shows each color and the buzzer is silent at power-up.

- **In the CAD:** not there yet
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Light count | about 84 LEDs | guess |
| Current at full white | about 5 A, the whole rating of regulator number 2 | guess |
| Free Pico pins | GP0, GP1, GP22 (left over after the pin table) | worked out |

## Firmware and software on the robot

### Wheel firmware for the Pico 2: fork and build

Fork linorobot2_hardware (branch jazzy) and set up the pico2 build with PlatformIO. Remove its steering maths, because the Pi does that: the firmware takes four wheel speeds and nothing else. Serve three topics over micro-ROS with best-effort delivery on both ends: _motors/cmd (four wheel speeds, rad/s), _motors/feedback (wheel position, speed, duty) and _imu/data. Core 1 runs the 100 Hz wheel loop (encoders in PIO, PID, checks, PWM at 20 kHz). Core 0 runs micro-ROS and re-syncs its clock with the Pi on a timer. Take the safety rules from Husarion rosbot-firmware (Apache-2.0) as the pattern. Pin one commit of the fork and of the micro-ROS library. Record the licenses (arduino-pico LGPL-2.1, rp2040-encoder-library LGPL-3.0). Finished when the pico2 build runs without errors and the pin table and licenses are in the README.

- **Why:** The default pins of linorobot2 collide with the encoder and I2C pins, and GP23 must not be used.
- **Waits for:** A Pico 2 board (marking A3 or A4).
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Wheel loop | 100 Hz | worked out |
| PWM | 20 kHz (wrap 7499 at 150 MHz) | worked out |
| Encoder pins | GP2/3, GP6/7, GP10/11, GP20/21 | worked out |
| Motor pins | PWM/DIR GP8/9, GP12/13, GP14/15, GP16/17 | worked out |
| Other pins | I2C GP4/5; loop opto GP18; ENABLE GP19; ladder GP26; bus GP27; battery GP28 | worked out |
| Topics published | wheel feedback at 100 Hz; motion sensor, base state and stop state at 50 Hz | guess |

### Wheel firmware: safety rules

Write these rules into the firmware. At boot and after every reset all motor signals go low before anything else; the state is DISARMED. No command for 0.2 s: brake and latch. A 0.25 s hardware watchdog is fed only while the wheel loop is under 50 ms old and the USB loop under 500 ms. Wheel speed clamp 4.97 rad/s. Power rises from zero to full in at least 0.5 s and can drop at once. Stall (power 0.6 or more with under 0.3 rad/s for 0.5 s), wrong direction (power 0.5 or more while turning 0.6 rad/s the other way for 0.1 s) and overspeed (over 6.5 rad/s for 0.2 s) each brake and latch with a cause. When GP18 goes high (loop open) set all PWM to zero in the same loop pass. If the mule is stopped but still moves, switch ENABLE off so that the contactor opens. If the motor side falls more than 3 V below the battery while armed, disarm. If the motor side does not come up after re-arm, report that the contactor did not close. Braking power is capped at 0.3. Release, link return and reboot never re-arm. Battery under 21.0 V warns, under 19.8 V for 2 s brakes and latches. Re-arm follows the checks in the sizes. Finished when each rule has a test that runs on a laptop or on a bare Pico, and all pass.

- **Why:** A dead Pi or a lost USB cable must still stop the wheels within 0.2 s.
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Command timeout | 0.2 s | worked out |
| Hardware watchdog | 0.25 s, fed only if the wheel loop is under 50 ms old and the USB loop under 500 ms | worked out |
| Stall trip | power 0.6 or more with under 0.3 rad/s for 0.5 s | guess |
| Wrong-direction trip | power 0.5 or more with 0.6 rad/s the other way for 0.1 s | guess |
| Overspeed trip | over 1.3 × the clamp (6.5 rad/s) for 0.2 s | guess |
| Re-arm is accepted only when | GP18 low for 0.5 s; ladder in the released band; bus below battery - 3 V; wheels under 0.05 rad/s; commands zero; then the bus must reach battery - 1.5 V within 100 ms | worked out |
| Contactor weld | ENABLE low and bus above battery - 1 V for 2 s: report a weld fault | worked out |
| Sense faults | ladder node at 0 V: short; near 5 V: open; stuck contact or open loop if the loop and ladder disagree for over 50 ms | worked out |
| "Stopped but still moves" means | over 0.02 m/s for 0.2 s | guess |
| Braking power cap | 0.3 of full power | guess |

### Motion sensor driver

Read the BNO085 over I2C on the Pico and publish _imu/data at 50 Hz (set bno085UpdateRateMs to 20; 10 gives 100 Hz). Use the game rotation vector, which uses no magnet. The driver is the SparkFun BNO080 library (MIT). It has only build checks on the RP2350, so test it on the bench first. Finished when the heading changes the right way when the board is turned and the rate is 50 Hz.

- **Waits for:** A BNO085 and a Pico 2.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Rate | 50 Hz | checked |
| Drift of the heading | about 0.5° a minute (about 5° over 10 minutes) | checked |

### Light band and buzzer code

Drive the WS2812B band from the Pico with the pico-examples ws2812 PIO program, and the buzzer through its transistor. Show the state: green armed, amber waiting for re-arm, red stopped, blinking blue link lost, and a chirp before the first move. Cap the brightness so that the band never draws more than the 5 A of its regulator. Record the license of the code you copy. Finished when the code builds for the Pico 2 and each state has its color; the real band is tested later.

- **Why:** The light shows what the mule is doing to a person standing near it.
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Light count | about 84, about 5.0 A at full white | guess |
| Light source | pico-examples ws2812 (BSD-3-Clause) | checked |

### Set up the Raspberry Pi 4

Flash Ubuntu 24.04 Server on the card. Install ROS 2 Jazzy, and set rmw_fastrtps_cpp (Fast DDS), the fixed address 10.42.0.12, the host name mule-01 and ROS_DOMAIN_ID 12. Turn the onboard radio off with dtoverlay=disable-wifi, turn power saving off for the USB adapter, lock it to the one Hive access point and set the regulatory domain to US. Install chrony so the clock follows the Hive desktop, with maxdelay 0.04. Fit the heatsink and fan. Nothing from Hive goes on this computer. Finished when the Pi starts without a screen, a laptop on the same network sees its topics, and the clock offset is under 20 ms.

- **Waits for:** The Wi-Fi adapter (after the university's yes) for the radio part.
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Address, name and domain | 10.42.0.12, mule-01, ROS_DOMAIN_ID 12 | worked out |
| Adapter ID to check with lsusb | 0e8d:7961 (MT7921AUN, driver mt7921u in the Ubuntu 24.04 kernel) | checked |
| Pi 4 supply | 5.1 V at 3 A | checked |
| Pi 4 throttles at | 80 to 85 °C | checked |

### Device names and the micro-ROS agent

Write one udev rule for the Pico and one for the LiDAR, so the Pi finds each by name. Build the micro-ROS agent from source (branch jazzy) and pin the commit. Make a systemd service that starts it and restarts it if it dies. After a Pico reset the agent must reconnect without a restart. Finished when both device names are there after ten restarts.

- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Bench test | the agent reconnects after a Pico reset without a restart | guess |

### Robot description and drive controller settings

Write one xacro URDF for the mule with a launch argument sim that swaps the hardware plug-in RosbotSystem for gz_ros2_control/GazeboSimSystem. Left wheels are \[fl, rl\], right wheels \[fr, rr\]. Put in the measured wheel radius, track, wheelbase and the skid multiplier (calibrated, not copied), and the measured LiDAR frame height. Set diff_drive_controller at 100 Hz with cmd_vel_timeout 0.5 s, limits of 0.4 m/s and 1.0 rad/s, acceleration 0.5 m/s² and 1.5 rad/s², and a negative max_deceleration (-1.0 and -1.5), because Jazzy rejects a positive one. Everything runs under the name /mule_01 with frames starting mule_01/. Patch the plug-in so wheel feedback older than 0.2 s is an error. Finished when the twin drives with it, and every measured value is marked as still to measure.

- **Waits for:** The measured wheel radius and track (from the bench).
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Controller rate and timeout | 100 Hz and 0.5 s | checked |
| Limits | ±0.4 m/s and ±1.0 rad/s; acceleration 0.5 and 1.5; braking -1.0 and -1.5 | guess |
| Wheel feedback age limit | 0.2 s, then the read returns an error | worked out |
| Skid multiplier of similar robots | 1.34 (ROSbot) and 1.5 (Panther) | checked |

### Command chain, obstacle stop and stop node

Write the launch file for the chain: twist_mux with one input /mule_01/autonomous/cmd_vel (timeout 0.5 s), then Nav2 collision_monitor, then diff_drive_controller. No gamepad input. Set the collision_monitor stop zone to the footprint plus 0.05 m, the approach time to 1.0 s, a different zone for forward, reverse and turning, a docking zone of the footprint plus 2 cm for 0.05 m/s or less, and a scan timeout of 0.3 s. Use the real outline, not a circle. Add a small stop node with the API hardware/e_stop (Bool), hardware/e_stop_trigger and hardware/e_stop_reset (Trigger), tied to the Pico brake and re-arm. Add a systemd service that restarts the stack. The final topic names are read at onboarding. Finished when the twin stops for a box, and stops when the commands or the scan end.

- **Why:** A circle round the mule would stop it about 190 mm before its deck edge meets an obstacle and would also block backing away.
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Input timeout | 0.5 s | checked |
| Stop zone margin | footprint + 0.05 m | guess |
| Scan age limit | 0.3 s | worked out |
| Time before contact for the slow-down zone | 1.0 s | worked out |
| Docking zone | footprint + 0.02 m, only at 0.05 m/s or less | guess |

### LiDAR driver and filter

Read the model off the LiDAR label. Install rplidar_ros 2.1.0 from apt for an A1, A2, A3 or S1; for a C1 build the ros2 branch of rplidar_ros (2.1.4, commit 24cc9b6) from source. Start it at 10 scans a second. Chain laser_filters with a box filter that removes the points that land on the mule itself (wheels, frame). The cleaned scan is /mule_01/scan, the only scan Hive reads. The filter must not hide the side of the rover. Measure the beam height from the floor and write it in the URDF. Finished when the cleaned scan comes at 10 Hz and holds no point of the mule itself.

- **Why:** The Jazzy build of the C1 branch has never been tried.
- **Waits for:** The label of the LiDAR.
- **At home:** no, it needs the lab or the parts
- **Parts:** [Slamtec RPLIDAR](parts.md#slamtec-rplidar), [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Scan rate | 10 Hz | worked out |
| C1 supply | 5 V, 230 mA running, 800 mA at start | checked |
| C1 closest range | 0.05 m (an A1M8 starts at 0.15 m, an A2M12 at 0.2 m, so they lose the rover too early when it docks) | checked |
| Scan time stamp error with a C1 | up to one turn, 100 ms (4 cm at 0.4 m/s); accepted in version 1 | worked out |

### Odometry filter (EKF)

Start from the ROSbot robot_localization config: forward and sideways speed and turning rate from the wheels, yaw and turning rate from the BNO085. Drop the wheel turning rate from the filter if the bench shows that skid-steer slip spoils it. Publish /mule_01/odometry/filtered and the transform from odom to the mule body. Finished when the twin drives a square and the filtered path closes better than the wheel path alone. If the motion-sensor data stops, the mule reports STALE_SENSOR and no new drive starts.

- **Waits for:** The skid multiplier from the bench.
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| robot_localization version | 3.8.4 for Jazzy | checked |
| Sensor rate | 50 Hz | guess |

### Topics and sensor health that the mule publishes

Make the launch file publish everything Hive reads, all under /mule_01: scan, diff_drive_controller/odom, odometry/filtered, the transforms, the robot description, the wheel states, the motion sensor, hardware/e_stop (true while a stop is latched), base/state (with the cause and the button), collision_monitor_state and battery/battery_status. Report the health of every sensor on /diagnostics. Send sensor data best effort, stamped when it was measured. Finished when a second computer receives every topic at its rate for 10 minutes, under 2 Mbit/s in total.

- **Why:** Hive installs nothing on the robot. It sees only what the mule publishes.
- **Waits for:** The command chain; test it in the twin first.
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Scan rate | 10 Hz | worked out |
| Wheel odometry rate | 50 Hz | worked out |
| Total data, expected | about 1.1 Mbit/s | worked out |
| Data limit | 2 Mbit/s | guess |
| Sensor health | every sensor on /diagnostics | checked |

### Simulated twin that runs the same launch file

Make the Gazebo twin run the same launch file as the real mule, with only the hardware plug-in swapped (the sim argument). Run the EKF with and without the simulated gyro, and compare the heading error of both runs. Finished when one launch file starts both and the topic list is the same. The twin is never evidence for wheel slip, Wi-Fi or perception.

- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Twin rule | same controllers and same topic names as the real mule | checked |

## Checks on paper

### Real materials and mass in the CAD

Open the mule CAD and give every body its real material: 6063 aluminum for the rails, 6061 for the plates, PETG for the printed parts, PLA for covers, TPU for the mat. Then read the total mass and the center of mass from Fusion and write both in the shared notes. Compare them with the old spec of 26 lb empty and 41 lb loaded. Finished when no body reads "Steel" by mistake and both numbers are in the notes.

- **Why:** The program cannot tell mass or balance while every body is steel. The tip check and the motor torque check both start here.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Mass of the CAD today (hand estimate, because every body reads "Steel") | 14 to 18 kg | guess |
| Spec to compare with | 26 lb empty, 41 lb loaded, center of mass 7.1 in (180 mm) loaded | checked |

### Tip check with 15 lb at the front edge

Put 15 lb (6.8 kg) at the front edge of the deck, on paper or in the CAD. Work out the moments about the front axle line: the empty mule holds it down, the load tips it forward. Ratio = (mule weight × its distance behind the axle) ÷ (load × its distance ahead of the axle). Use the real mass and center of mass. Then add the braking moment (total mass × braking rate × height of the center of mass) to the tipping side. Repeat with the box in the cargo zone. Finished when you have the ratios on one page; every ratio must be above 1, and the shared notes show the lowest.

- **Why:** The front edge is open and the load is far forward, so the tip margin is the one balance number that matters.
- **Waits for:** The real mass from the materials job.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Distance from the center to each front axle line (half the wheelbase) | 177.8 mm | checked |
| Deck front edge from the center (the wheels stand 25 mm proud of it at 279.4 mm) | about 254 mm | worked out |
| Deflection test load at the front edge of the deck plate | 15 lb | worked out |
| Expected ratio standing still | about 4.0 = (26 lb × 177.8 mm) ÷ (15 lb × 76.2 mm), if the center of mass is in the middle | worked out |
| Braking rate of the drive controller | 1.0 m/s² (a red button can brake harder: measure it) | guess |

### How far the deck plate bends

Work out how far the 1/8 in deck plate bends with 15 lb at the middle of the open front edge. Use the real distance between the rails from the CAD, and the simulation in Fusion or a beam formula. Also check the parts of the plate that stand out past the rails. No limit is set yet: report the bend in millimeters and what it does to the 217.9 mm deck height. Finished with one number, the load case and a picture.

- **Why:** The rover arm sets the box at a fixed height, so a deck that bends changes the place height.
- **Waits for:** The deck plate in the CAD.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Load | 15 lb at the front edge | worked out |
| Plate | 1/8 in (3.175 mm) 6061 aluminum, about 20 × 20 in | worked out |

### Post length so the mat top is 217.9 mm

Read in Fusion whether the deck plate rests on the top rails or sits between them. Then set the post length (and the 162 mm bearing plates that span both layers) until the top of the 2 mm mat is 217.9 mm above the floor, with the wheel that is chosen. Finished when a measurement in the CAD from the floor to the mat reads 217.9 mm. Do this after the wheel job has set the axle height.

- **Why:** The rover arm is posed for 217.9 mm. A deck that is a few millimeters off makes the handoff miss.
- **Waits for:** The chosen wheel.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Plate top | 215.9 mm (8.5 in) | checked |
| Mat on top | 2 mm, so 217.9 mm in all | checked |
| If the plate rests on the top rails | posts about 14 mm longer | worked out |
| If the plate sits flush between the rails | posts about 3 mm shorter | worked out |

### Pick the cheaper wheel and set the axle height

Find a wheel with a 1/2 in hex bore, about 7.6 in across, cheaper than the AndyMark am-3936. Read its width and load rating on the seller page. The loaded mule weighs 41 lb, so each wheel carries 10.25 lb, or 20.5 lb with a safety factor of 2: the rating must be at least 20.5 lb. Work out the axle height from the real radius and the distance the bearing seats move. Check the clearances in the sizes. Finished when the shared notes hold one wheel with its link, price, width, rating and axle height.

- **Why:** The deck must stay at 217.9 mm and the LiDAR plane at about 109 mm whatever wheel is bought.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Load per wheel (41 lb on four wheels) | 10.25 lb; 20.5 lb with a factor of 2 | worked out |
| Space between a tyre and the frame, deck and lip nuts | at least 0.25 in | worked out |
| Hex engagement of the axle in the wheel bore | at least 0.4 in | guess |
| Outer width limit of the old spec (the CAD is 686 mm wide with the wheels) | 25 in (635 mm) | checked |
| Reference wheel (am-3936): diameter and axle height | about 7.6 in and 96.5 mm | checked |

### Room for the motors and couplings on each axle line

On each axle line there is a left and a right motor. Check in the CAD that the two motors (Ø42 mm × 135.5 mm each) and the two couplings fit between the bearing cartridges without touching each other, the battery or the electronics. Leave room for the coupling and its key window, about 45 mm between the inner bearing and the motor face (a guess; take the real number from the coupling you pick). Finished when the shared notes hold the free length on each axle line and a picture.

- **Why:** The CAD today has four shaft clashes because it has no coupling at all.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Needed on one axle line (two motors and two couplings) | about 18.2 in (462 mm) | worked out |
| Free on the mule | about 21 in (533 mm) | worked out |
| Free space round each coupling body (Ø41.3 × 53 mm) | Ø48 mm, with a window to both clamp screws | worked out |
| Coupling room between inner bearing and motor face | about 45 mm | guess |

### LiDAR view: beam height, front 180° and the motors

Check three things in the CAD with the LiDAR model on hand. First, the beam plane is about 109 mm above the floor (a C1), so 18 mm under the top of a 127 mm box. Second, the front 180° of the scan is free of the frame, and the front wheels block only the sides. Third, the LiDAR body fits between the inner ends of the two front motors. If the model is an A1M8, sink it into the tile. Finished with one side view and one top view that show the beam.

- **Why:** A beam above the box tops would make the boxes invisible to the mule.
- **Waits for:** The label of the LiDAR.
- **In the CAD:** there, but wrong
- **At home:** yes, a laptop is enough
- **Parts:** [Slamtec RPLIDAR](parts.md#slamtec-rplidar)

| Size | Value | How sure |
| --- | --- | --- |
| Beam plane with a C1 | about 109 mm (79.4 mm + 29.8 mm) with the mounting face at 79.4 mm; about 112 mm if a 3 mm plate lies on top | worked out |
| Beam plane with an A1M8 | about 121 mm | worked out |
| Width of a C1 | 55.6 mm | worked out |
| Space between the left and right motors on one axle | about 2.8 in (71 mm) | worked out |
| Level of the LiDAR | within 1° | checked |

### Handoff reach with the rover

Put the rover next to the front edge of the mule in the CAD, with its left side 70 mm from the deck edge. Repeat at 50 and 95 mm. At each gap check two things: the gripper can place the 127 mm box in the cargo zone over the open edge, and the rover keeps 50 mm from every part of the mule. The front wheels stand 25 mm past the deck edge, so at a gap of 70 mm a wheel is only 45 mm from the rover. Finished with a table of the three gaps, the arm reach and the smallest distance, and the gap you propose.

- **Why:** If the arm cannot reach, the mission stops at the handoff, so the check is done before the deck is cut.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Arm reach needed at gaps of 50, 70 and 95 mm, from the shoulder J2 to the wrist flange | 371, 389 and 411 mm (limit 411 mm, so 95 mm is the widest gap) | worked out |
| Rover footprint to the mule | at least 0.05 m | guess |
| Near edge of the cargo zone, and where the box sits in it | 50.8 mm behind the front edge; box 15 mm inside the zone | worked out |
| Front wheels past the deck edge | 25 mm | checked |
| Gap between the rover and the deck edge | 70 mm aimed; 50 to 95 mm allowed | worked out |

### Top view against the rover

Draw the mule and rover outlines from above, on one sheet. Use the new rover, about 0.55 m wide, not its old CAD. The drone looks down at the robots, so the outlines must differ clearly. Check that the open front and the two red buttons at the rear let a person (and the drone) tell front from back. Finished with one picture and the two differences in millimeters.

- **Why:** The mule is the same from front and back in the CAD today.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Outlines should differ by more than | about 15 cm on both axes | guess |
| Mule outline from above (CAD) against the rover (CAD) | 686 × 559 mm against about 550 × 360 mm: 136 mm and 199 mm apart, so one side misses the 15 cm wish | worked out |

### Wiring plan, wire sizes and fuse rule

Draw one wiring diagram of the whole mule from the 25 wires in the stop-chain list. Mark the wire size and the fuse on each line. Check the rule: a fuse must never be bigger than the wire can carry. Keep the PWM wires from the Pico to the drivers under 150 mm and the stop board within 150 mm of the motor drivers. Finished when every line has its two ends, wire size, fuse and plug.

- **Why:** The motor drivers have no reverse-polarity protection and break above 30 V, so a wiring mistake costs a part.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Main path (battery, breaker, shunt, block 1, contactor, block 2) | 10 AWG, 50 A breaker | checked |
| Each motor driver feed | 14 AWG pair with a 25 A ATO fuse | worked out |
| Each regulator feed | 18 AWG with a 5 A ATO fuse | worked out |
| Coil loop wire | 20 AWG with a 1 A inline blade fuse | worked out |
| Sense lines (bus and battery) | 22 AWG with a 1 A ATO fuse | worked out |
| PWM wires, Pico to driver | under 150 mm | worked out |

### USB current budget on the Pi 4

List what is plugged into the USB ports of the Pi 4 (Wi-Fi adapter, LiDAR, Pico) and add up the current. All ports share one limit of 1.2 A. The adapter at its most (0.54 A) and a C1 at start (0.80 A) already make 1.34 A, before the Pico. While the C1 runs, they make 0.77 A. Look up the Pico and the model on the LiDAR label. Finished with a table for "start" and "running", and a proposal if the start goes over, for example powering the LiDAR from the 5 V regulator or starting it before the radio.

- **Why:** Over the limit the supply can drop, and the mule can lose its radio or its LiDAR.
- **At home:** yes, a laptop is enough
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b), [Slamtec RPLIDAR](parts.md#slamtec-rplidar)

| Size | Value | How sure |
| --- | --- | --- |
| Shared USB current on the Pi 4 | 1.2 A | checked |
| Wi-Fi adapter | at most 2.7 W (0.54 A at 5 V) | checked |
| C1 LiDAR | 230 mA running, 800 mA at start | checked |
| Adapter plus C1 | 1.34 A at LiDAR start, 0.77 A running, without the Pico | worked out |

### Coupling data: ask for the holding torque

Ask the seller of the cheaper jaw coupling, and Ruland for the reference coupling, for the holding torque of the 8 mm hub and the 12 mm hub, and the torque rating of the spider. Write the answers in the shared notes. An 8 mm bore is not a catalog size in the Ruland 41 range, so ask for a D-bore or keyway. Finished when the answers, or "no data", are in the shared notes for both couplings.

- **Why:** A clamp hub on a small bore can slip below the spider rating.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| Steady torque the coupling must carry | 9 N·m | checked |
| Jerk torque (a stall) | 32 N·m | checked |
| Reference spider JD26/41-98R | 18.7 N·m nominal and 37.4 N·m peak | checked |

### Count the insert holes in the finished CAD

When the drawing is final, count the holes for heat-set inserts by size (M2, M2.5, M3, M4, 1/4-20) and the through-bolts, and send the counts to the supplies page. The parts list gives 15 M2, 12 M2.5 and about 30 M3; the CAD has none yet.

- **Why:** The inserts for all three robots come in one order, so a missing hole shows up too late.
- **Waits for:** The signed drawing.
- **In the CAD:** not there yet
- **At home:** yes, a laptop is enough

| Size | Value | How sure |
| --- | --- | --- |
| M2 (94459A120) | 15: Pico 4, motion sensor 4, 12 V regulator 3, two 5 V regulators 2 each | worked out |
| M2.5 (94459A768) | 12: two motor drivers and the Pi 4, 4 each | worked out |
| M3 (94459A140) | about 30: stop board 4, light channel about 24, buzzer 2 | guess |
| 1/4-20 (94459A737) | 2, for the breaker | checked |
| M4 for the fuse blocks (94459A170) | count on the block you buy | measure it |

## On the bench, after 19 January

### First power-up with a current-limited supply

Before the battery goes in, power the mule from the borrowed bench supply set below 25.2 V (the full-pack voltage) with a current limit, wheels off the ground, breaker open. Check polarity with a meter first. Close the breaker, then check each regulator output (12 V, 5 V, 5 V) with no load, then with the Pi and Pico. Only then connect the battery.

- **Waits for:** The wiring jobs.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Bench supply | 0 to 30 V, at least 10 A, with a current limit (borrowed) | guess |
| Drivers break above | 30 V, and with reversed polarity | checked |

### Read the labels on the Pi 4 and the LiDAR

Read and photograph two labels: the memory size of the Raspberry Pi 4 and the exact model of the Slamtec RPLIDAR. Write both in the shared notes. The LiDAR model sets the hole pattern, the beam height and the driver. Finished when both are written down and the matching hole pattern is ticked in the LiDAR mount job.

- **Why:** The LiDAR plate and the skirt slot cannot be cut before the model is known.
- **Waits for:** Access to the parts after the winter break.
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b), [Slamtec RPLIDAR](parts.md#slamtec-rplidar)

| Size | Value | How sure |
| --- | --- | --- |
| Memory wanted on the Pi 4 | 4 GB or more | guess |
| LiDAR model | read it on the label | measure it |

### Bench one motor: encoder, resistance, stall

On one motor before the fuses are bought: count the encoder edges over 10 turns of the output shaft (15 or 17 pulses), look at the output type with a scope (push-pull or open-collector: if open-collector turn on the Pico pull-ups), and read the no-load current at 24.0 V after 30 s (expected 0.7 A or less). Then lock the shaft, set the supply to about 2 V with a 3 A limit, and read the voltage at the motor terminals and the current at four shaft positions 90° apart, 2 s each. The resistance is the lowest V/I. Stall current is 25.2 V divided by that resistance. If it is above 30 A, redo the fuse sizes.

- **Waits for:** A motor and the bench supply.
- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Counts per wheel turn if 15 or 17 pulses | 5,520 or 6,256 | worked out |
| Rated and stall current | 5 A rated, 24.5 A stall | checked |
| No-load current at 24.0 V after 30 s | 0.7 A or less | guess |

### Bench the Pico firmware on stands

With the mule on stands, test each rule. Power-cycle the Pico with motor power on: no wheel moves. Hold BOOTSEL and unplug USB: no wheel moves and PWM reads under 0.3 V. Kill controller_manager mid-drive, unplug USB, or kill the micro-ROS agent: wheels stop within 0.3 s. Hang the loop on core 1: PWM goes to zero at once and the chip reboots DISARMED within 0.3 s. Swap A and B on one encoder: a fault, not a runaway. Block a wheel: a stall latch within 0.6 s. Command twice the cap: speed stays at the clamp. Each wheel holds 2 rad/s within 5 %. Tune the PID gains.

- **Waits for:** The firmware and the wiring.
- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Each wheel at 2 rad/s | within 5 % | guess |
| Stop after unplugging USB, one encoder or the agent | within 0.3 s | worked out |
| Stall latch | within 0.6 s of a blocked wheel | guess |

### Stall test of the coupling

On one wheel module, hold the wheel at 0.6 duty for 0.5 s and look for slip of the hub or the clamp. Mark the shaft and the hub with paint before. The test set must carry 9 N·m all the time and 32 N·m in a jerk. If a hub moves, pin it or change the coupling. Only after the set passes are the other three sets bought.

- **Waits for:** The first coupling set.
- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Steady and jerk torque | 9 N·m and 32 N·m | checked |
| Hold test | 0.6 duty for 0.5 s | worked out |

### Stop buttons and re-arm

With the Pi switched off, press each button: the contactor must open and the motor side must go dead. Release it: nothing moves. With the mule on stands and stopped by software, turn a wheel by hand: the Pico must open the contactor. On the floor at 0.4 m/s, press each button and measure the stopping distance (the limit is 0.3 m). Then run the other faults: a cut loop wire, a cut sense wire, a button forced shut. Check the ladder levels (1.60, 2.42, 2.98, 3.30 V at node A). Re-arm in the app only, after the loop has been closed for 0.5 s and both buttons are out. Check that the motor side reaches battery level within 0.1 s, and that a welded contactor is reported after 2 s.

- **Why:** No safety rating: the test shows what the parts do, not that they are certified.
- **Waits for:** The stop board, buttons and firmware.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Stopping distance limit from 0.4 m/s | 0.3 m | worked out |
| Contactor opening time | within 10 ms (maker sheet; conditions not stated) | checked |
| Clock limit to re-arm | 20 ms | checked |

### Lost link and crashed programs

Drive at 0.1 m/s and switch the Wi-Fi off: the mule must stop within 0.3 m and stay stopped when the link is back. Repeat at each speed level. Then, on stands, kill these one at a time while the wheels turn: the command gate, the obstacle check, the drive controller and the micro-ROS agent. Each time the wheels must stop. Finished with a table of the cause, the stop time and the distance.

- **Why:** A mule that nobody can reach must stand still.
- **Waits for:** The Wi-Fi link and the command chain.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Stop distance after a lost link | within 0.3 m | worked out |
| Command timeout | 0.5 s | checked |
| Hive marks the mule lost after | 1.0 s | worked out |

### Stop in front of a box

Put a 127 mm box in the path and drive at it. Start at 0.1 m/s and go up level by level to 0.4 m/s. A person stands at a red button. Finished when the mule stops at 0.4 m/s before it touches the box, 20 times out of 20. Write down the gap that is left each time. Then unplug the LiDAR while driving: the mule must stop.

- **Why:** The laser sees only one flat slice at about 109 mm, so this test uses the real box height.
- **Waits for:** The stop buttons and the lost-link test passed.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Pass | 20 of 20 at 0.4 m/s without a touch | checked |
| Obstacle to zero speed | at most 0.2 s | guess |
| No scan for | 0.3 s means zero speed | worked out |

### Brake voltage on the motor bus

With a full pack (25.2 V), brake hard from top speed on stands and read the peak voltage on the motor bus with a scope. It must stay under 30 V, the absolute limit of the drivers. If it does not, add capacity or change the rectifier.

- **At home:** no, it needs the lab or the parts
- **Parts:** [Cytron MDD20A motor driver](parts.md#cytron-mdd20a-motor-driver)

| Size | Value | How sure |
| --- | --- | --- |
| Limit | 30 V | checked |
| Full pack | 25.2 V | checked |

### LiDAR on the floor

Put a 127 mm box 0.5 m, 1 m and 2 m in front of the mule: it must show in /mule_01/scan. No point may land on the mule itself. Measure the beam height from the floor with a ruler and write it in the URDF and in the shared notes. Check the level within 1°.

- **Waits for:** The LiDAR driver.
- **At home:** no, it needs the lab or the parts
- **Parts:** [Slamtec RPLIDAR](parts.md#slamtec-rplidar)

| Size | Value | How sure |
| --- | --- | --- |
| Beam height to expect | about 109 mm with a C1 | worked out |

### Pi 4 load, heat and USB

Run the whole stack for 30 minutes with the real LiDAR and 20 Hz commands. Log processor load, delay and temperature. Pass: 99 % of obstacle checks within 20 ms, at most 25 % of one core, obstacle to zero command within 0.2 s, no low-voltage or heat warning. Measure the USB current of the Wi-Fi adapter against the 1.2 A shared limit. Pull the USB cable to the Pico: the wheels stop.

- **Waits for:** The stack and the Wi-Fi adapter.
- **At home:** no, it needs the lab or the parts
- **Parts:** [Raspberry Pi 4 Model B](parts.md#raspberry-pi-4-model-b)

| Size | Value | How sure |
| --- | --- | --- |
| Obstacle check pass | 99th percentile within 20 ms; at most 25 % of one core; obstacle to zero within 0.2 s | guess |
| Shared USB current | 1.2 A | checked |

### Weigh and measure the mule; calibrate the odometry

Weigh the finished mule empty and with the box. Measure the track, the wheelbase and the wheel radius (at the tyre pressure you will keep). Turn in place ten times with the loaded mule: no motor may stay above its rated 5 A and no coupling may slip. Drive a measured 2 × 2 m square taped on the floor and a 10-turn spin, then set the skid multiplier from the error. Write all values in the URDF. Mass is measured, never typed in from the spec.

- **Waits for:** The built mule.
- **At home:** no, it needs the lab or the parts
- **Parts:** [E-S Motor 42PG-775 planetary gear motor with encoder](parts.md#e-s-motor-42pg-775-planetary-gear-motor-with-encoder)

| Size | Value | How sure |
| --- | --- | --- |
| Rated current of a motor | 5 A | checked |
| Spec for comparison | 26 lb empty, 41 lb loaded | checked |

### Brake test with a box on the deck

Put a 127 mm box in the cargo zone on the mat and stop the mule fully from 0.4 m/s. The box must not slide off the open front. If it slides, lower the braking rate or add grip. Do not add a front lip.

- **Waits for:** The deck and the stack.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Box | 127 mm cube, about 0.24 kg | worked out |

### Handoff trial with the rover

With the rover parked 70 mm from the front edge (50 to 95 mm is allowed), the rover sets the box in the cargo zone. Repeat ten times: it must work ten out of ten, and the box must stay there through a full stop from 0.4 m/s. While the rover holds the deck lease the mule must not move.

- **Waits for:** The rover base (ready about 19 March 2027).
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Gap between the rover and the front edge | 70 mm aimed; 50 to 95 mm allowed | worked out |
| Reach limit of the rover arm | 411 mm | worked out |

### Battery handling and voltage stop

Charge the pack on the bench, watched, on a balance charger, in a LiPo bag. Open the breaker, then unplug the pack. Check that the Pico warns at 21.0 V and stops motion at 19.8 V, and that a short dip while the motors start does not trip it. The stop locks until a charged pack and a re-arm. The mule has no charge port. Finished when both voltages are logged and the locked stop is seen.

- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Warn and stop | 21.0 V and 19.8 V (2 s) | guess |

### Ten clean runs at each speed level

Drive short runs at each speed level, 0.1, 0.2, 0.3 and 0.4 m/s, ten clean runs each. A run that an obstacle stopped carries on but does not count as clean. Measure the stop distance at each level.

- **Waits for:** The first slow runs.
- **At home:** no, it needs the lab or the parts

| Size | Value | How sure |
| --- | --- | --- |
| Speed levels | 0.1, 0.2, 0.3 and 0.4 m/s; turning 0.3, 0.5, 0.75 and 1.0 rad/s | guess |
| Clean runs | 10 per level | checked |
| Reverse and turning on the spot | at most 0.1 m/s | checked |

## To buy

These are first ideas, not the final picks. Everyone with a "Find the … parts" task picks the exact ones, and the people who draw a part pick its metal and gears.

Prices are in US dollars, for the whole count, without shipping. Check each one before you order.

| Part | Count | Product | What it is for | Order it | Price | Holes | Good to know |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [1010 extrusion, cut to length](https://8020.net/1010.html) | about 215 in | 8020.net 1010 (1 in series, 1/4-20), \$0.45 per inch plus \$3.00 per cut | The rails and posts of the two-layer 18 × 18 in frame. | after the drawing is signed | 105 to 130 |  | The price is for 155 to 185 in. At 215 in and 16 cuts it is about 145 dollars. Order nothing before the drawing is signed. Count: 16 pieces in the old list; the CAD today counts about 215 in in all. The finished CAD sets the final list. |
| [End taps for the rails](https://8020.net/1010.html) | 6 ends | 8020.net end-tap option, \$3.00 each | Taps the rail ends where the outer plates bolt on. | after the drawing is signed | 18 |  | The 6 ends come from an older frame. Count the rail ends that take a plate in the finished CAD. Full name: 1/4-20 end taps (an option on the extrusion order). |
| [End caps for the extrusion](https://8020.net/1010.html) | 4 | 8020.net 2015, \$2.02 each | Close the open rail ends. | after the drawing is signed | 8 |  |  |
| Plates cut by the university shop | 1 lot | 6061 aluminum sheet: deck 1/8 in; bearing plates and motor plates 1/4 in; LiDAR plate 3 mm. A laser or waterjet cut in the university shop | The deck plate, four bearing plates, four motor plates and the LiDAR plate. | after the drawing is signed | 80 to 140 | See the jobs for each plate | Pay for the sheet only; the shop cuts the plates. The finished CAD sets the sizes. The older cut order named a 22 × 25 in deck and a bottom plate; the CAD has a 20 × 20 in deck and floor tiles instead. |
| Barrier angle for the deck lips | 6 ft | 6061 aluminum angle 3/4 × 3/4 × 1/8 in (McMaster, part to pick) | The 19 mm lips on the two sides and the rear of the deck. | after the drawing is signed | 25 | Through holes drilled in the shop | Two sides and the rear of a 20 × 20 in deck need 60 in, so 6 ft leaves about 12 in for the cuts. |
| Non-slip mat for the deck | 1 | A mat 2 mm thick, at least 16 × 16 in (or print it in TPU) | Grips the box on the deck. Its 2 mm is the last part of the 217.9 mm height. | after the drawing is signed | 15 |  |  |
| [Wheels](https://www.andymark.com/products/8-in-hd-pneumatic-wheels) | 4 | A cheaper wheel with a 1/2 in hex bore, about 7.6 in across (type to pick with the drawing). The reference is the AndyMark am-3936 at \$59 each on sale | The four drive wheels. | after the drawing is signed | 100 | 1/2 in hex bore | Read the wheel width and its load rating before you buy: the CAD sets the axle height again for the wheel that is chosen. |
| [Flanged bearings with a 1/2 in hex bore](https://andymark.com/am-2986) | 8 | AndyMark am-2986, 1.125 in outside diameter, 1/2 in hex bore, about \$4 each | Two bearings carry each wheel axle, so the gearbox carries no wheel load. | after the drawing is signed | 32 | Seat Ø28.6 mm (1.125 in), two per cartridge, about 51 mm apart |  |
| 1/2 in hex shaft | 28 in | Steel or 7075 aluminum hex bar, 1/2 in (FRC vendor or McMaster, to pick) | The four live axles, about 176.6 mm long each. The motor end of each axle is turned to Ø12 mm. | after the drawing is signed | 15 to 30 |  | Four axles of 176.6 mm are 706 mm (27.8 in). The older list says 24 in, which is too short. The price is a guess for the short bar: ask again. Count: at least 28 in, plus the saw cuts. |
| 1/2 in hex shaft collars | 8 | Clamp style, 1/2 in hex bore | Hold each axle in place on both sides of the wheel. | after the drawing is signed | 24 to 40 |  |  |
| [Jaw coupling, one set to test](https://www.ruland.com/mjcc41-20-a-jd26-41-98r-mjc41-20-a.html) | 1 set | A cheaper jaw coupling with an 8 mm hub (motor shaft) and a 12 mm hub (axle end). The reference is the Ruland MJC41 with a JD26/41-98R spider | Joins the motor shaft to the axle. | first order | 10 to 15 | Clamp screws M4, 3 mm hex key; body Ø41.3 × 53 mm | This one set is tested on a motor before the others are bought: it must carry 9 N·m all the time and 32 N·m in a jerk. |
| [Jaw couplings, the other three sets](https://www.ruland.com/mjcc41-20-a-jd26-41-98r-mjc41-20-a.html) | 3 sets | The same cheaper jaw coupling as the test set | The other three wheel couplings. | after the sample passes | 30 to 45 | Clamp screws M4, 3 mm hex key; body Ø41.3 × 53 mm | Bought only after the test set passes. |
| [Raspberry Pi Pico 2](https://www.pishop.us/product/raspberry-pi-pico-2/) | 1 | Raspberry Pi Pico 2, SC1631 (SparkFun DEV-26124 or PiShop SKU 65-1). The chip marking must read A3 or A4, not A2 | The wheel controller: counts the encoders, drives the motor boards and watches the stop loop. | first order | 5 to 6 | 4 × Ø2.1 on 11.4 × 47.0 mm (board 51 × 21 mm) |  |
| [BNO085 motion sensor board](https://www.adafruit.com/product/4754) | 1 | Adafruit BNO085, product 4754 (STEMMA QT) | Measures how the mule turns (gyro) so that its heading is better than wheel counts alone. | first order | 30 | 4 × Ø2.5 on 20.32 × 17.78 mm |  |
| STEMMA QT to female-socket cable | 1 | JST SH 4-pin to socket cable, about 150 mm (Adafruit, SKU to pick) | Joins the BNO085 to the Pico. | first order | 1 |  |  |
| Interface board parts | 1 set | Perfboard about 50 × 70 mm, 4.7 kΩ resistors (5: four for the PWM inputs, one for the ENABLE line; 8 more only if the encoders prove to be open-collector), pin headers, screw terminals | The stop board and the wiring between the Pico and the motor drivers. | first order | 15 | 4 corner holes, positions set by the board you buy |  |
| USB cable, micro-B, Pico to the Pi 4 | 1 | Short cable with strain relief | Carries power and data between the Pico and the Pi 4. | first order | 5 |  |  |
| LiPo voltage alarm | 1 | Buzzer alarm for 1S to 8S packs | Warns a person who handles the pack on the bench. The mule does not use it while it runs. | first order | 5 |  |  |
| Heatsink and 5 V fan for the Pi 4 | 1 | To pick | The Pi 4 slows itself down at 80 to 85 °C and sits in a closed body. | first order | 15 | Fits the Pi 4 holes: 4 × M2.5 on 58 × 49 mm |  |
| Storage for the Pi 4 | 1 | 64 GB A2 microSD card or a USB SSD | Holds Ubuntu and the robot software. | first order | 15 to 40 |  |  |
| USB-C power cable for the Pi 4 | 1 | Short, 18 AWG, with bare wires on the other end | Brings 5 V from the regulator to the Pi 4. | first order | 8 |  |  |
| [6S LiPo battery](https://ampow.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) | 2 | Ovonic 100C 6S 6000 mAh, XT90, Ampow SKU O-100C-6000-6S1P-XT90 | The main power. | first order | 120 | Two strap slots for a 20 mm strap in the cradle | Pack 158 × 46 × 52 mm and 817 g. The cradle is sized so that the drone's 50C pack on hand fits too. Count: 2 (one for the mule, one spare that all three robots share). |
| [Main breaker, 50 A](https://waytekwire.com/product/eaton-s-bussmann-series-185050f-01-1-surface-mount) | 1 | Eaton Bussmann 185050F-01-1 | The main switch and the main protection in one part. | first order | 53 | 2 × Ø6.60 on a diagonal, about 56.6 mm apart along the long side and 27 to 28 mm across (measure the part) | Footprint 73.4 × 48.3 mm, 36.6 mm tall plus lever travel. Also needed: two 1/4 in ring lugs for 10 AWG wire. |
| [Contactor, 100 A, 12 V coil](https://www.digikey.com/en/products/result?keywords=ALEV100-B) | 1 | Altran Magnetics ALEV100-B (DigiKey 2040-ALEV100-B-ND) | The relay that switches the motor power. A stop button opens it. | first order | 33 | 2 × M4, 46.2 mm apart | Body Ø39.9 mm, flange 53.85 mm, 58.0 mm tall. |
| [Red stop buttons](https://www.digikey.com/en/products/detail/idec/XW1E-BV402M-R/8344267) | 2 | IDEC XW1E-BV402M-R, 40 mm, 2 normally-closed contacts (DigiKey 1885-1002-ND), about \$50.65 each | The physical stop at each rear corner. It needs no software. | first order | 101 | Panel hole Ø22.3 +0.4/0 with a 3.2 mm notch | No safety rating: these are ordinary industrial buttons. |
| Name plates for the stop buttons | 2 | IDEC HWAV-27, Ø60 mm "Emergency Stop" plate for a 22 mm hole | Labels the red buttons. | first order | 10 to 20 |  |  |
| [Small stop-chain parts](https://www.vishay.com/docs/88369/p6ke.pdf) | 1 set | Panasonic AQV252G switch (ENABLE), 2 × Vishay P6KE18CA-E3/54 (one spare), one 10 A rectifier of at least 100 V (10A1G class), PC817 and 1N4148, one small Schottky diode for the Pico supply (part to pick), resistors, XT30 plug with jumper plug | Soft re-arm switch, the spike absorber on the contactor coil, the rectifier for braking power and the readback parts. | first order | 12 |  | Set 1 % resistors: 2 × 1.0 kΩ, 2 × 470 Ω, 20 kΩ, 30 kΩ, 2 × 100 kΩ, 3 × 10 kΩ, 270 Ω, 2.2 kΩ and one 2.2 kΩ 1 W. Choose a rectifier that has a live maker data sheet. |
| [12 V regulator for the contactor coil](https://www.pololu.com/product/4095) | 1 | Pololu D36V50F12, item 4095 | Gives the contactor coil a steady 12 V from the battery. | first order | 45 | 3 × Ø2.18 mm (#2 or M2); board 25.4 × 25.4 × 9.5 mm; hole spacing not on the page: measure | Input 13.3 to 50 V, 4.5 A. |
| [5 V regulators](https://www.pololu.com/product/2851) | 2 | Pololu D24V50F5, item 2851, \$32.95 each | Number 1 powers the Pi 4 and the Pico. Number 2 powers the lights and the buzzer. | first order | 66 | 2 × Ø2.18 mm (#2 or M2), 13.46 mm across and 16.0 mm up, so about 20.9 mm on the diagonal; board 17.8 × 20.3 × 8.8 mm | Input 6 to 38 V, 5 A. The shop has rationed this item at times: order early. |
| [Fuse blocks, 6 circuits with a negative bus](https://lakesidemarineandservice.com/products/blue-sea-5025-6-gang-fuse-block-st-ato-atc-negative-bus-and-cover) | 2 | A cheaper 6-way ATO block; the reference is the Blue Sea 5025 (\$40 each) | Block 1 is always on. Block 2 sits after the contactor and feeds the motor drivers. | first order | 30 to 40 | #8 or M4 mounting screws; block about 124.3 × 84.2 × 38.6 mm (Blue Sea 5025); hole positions not read: measure | Choose a block with the same circuit count and a cover. |
| [Current and voltage sensor board](http://www.mateksys.com/?portfolio=i2c-ina-bm) | 1 | Matek I2C-INA-BM (INA228 chip, 150 A) | Measures battery voltage and current on the main lead. | first order | 20 |  | Board 27 × 20 × 6 mm with a JST-GH 4-pin plug. Not screwed down: a printed clip or heat shrink holds it. |
| Light band | 1 set | WS2812B 5 V strip, 30 LED/m, 3 m (the rover shares the strip) | Shows the state of the mule: green armed, amber waiting, red stopped, blue blink link lost. | first order | 12 to 20 | M3 inserts every 100 mm in the skirt | Cap the brightness in the code: 84 LEDs at full white draw about 5 A, the whole rating of the 5 V regulator. |
| Buzzer and transistor | 1 | Active buzzer, 5 V, with a small switching transistor | Chirps before the first move. | first order | 5 | 2 × M3 inserts (positions set by the part) |  |
| [Wi-Fi adapter and USB 3 extension cable](https://store.rokland.com/collections/items/products/alfa-awus036axm-wifi-6e-3000-mbps-tri-band-2-4-5-6-ghz-wifi-usb-adapter) | 1 | ALFA AWUS036AXM (MT7921AUN chip), one model for all three robots, with a short USB 3 extension | The mule's only Wi-Fi link to the Hive desktop. | after the university's yes | 50 to 70 | Antenna holder: 1 × M4 through-bolt in the rear lip | Size 87 × 29 × 12 mm without antennas, at most 2.7 W. Buy one first and test it before the other two are bought. Nothing for robot Wi-Fi is bought before the university says yes in writing. Full name: Wi-Fi adapter with an outside antenna, and a USB 3 extension cable. |

Product or price is still a guess for: Plates cut by the university shop, Barrier angle for the deck lips, Non-slip mat for the deck, Wheels, 1/2 in hex shaft, 1/2 in hex shaft collars, Jaw coupling, one set to test, Jaw couplings, the other three sets, STEMMA QT to female-socket cable, USB cable, micro-B, Pico to the Pi 4, LiPo voltage alarm, Heatsink and 5 V fan for the Pi 4, Storage for the Pi 4, USB-C power cable for the Pi 4, Name plates for the stop buttons, Light band, Buzzer and transistor, Wi-Fi adapter and USB 3 extension cable.
