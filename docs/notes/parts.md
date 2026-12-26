# The parts we have

Every number we found for each part, with its source. The website shows the drawings and the main sizes: https://bhavya007-17.github.io/project-hive/

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

## Raspberry Pi 5 with Active Cooler

The drone's onboard computer: a whole computer on one small board, with a fan cooler (the Active Cooler) clipped on top. It runs ROS 2 (the robot software of the fleet), the camera drivers and the position software (VIO, which works out the drone's position from camera and motion-sensor data), and it talks to the flight controller over two serial links.

**Which one is it?** The model name and the RAM size, printed on the board or shown by the command cat /proc/cpuinfo. The drawing is the same for every RAM size, so the holes do not depend on it; the RAM decides whether the position software fits.

### Raspberry Pi 5

**Watch out**

- Never put 5 V on a signal pin of the 40-pin header: the maker says it can damage the processor for good. Only pins 2 and 4 take 5 V.
- The maker says its dimensions are approximate and 'should not be used for producing production data'. Print a test tray and try the board on it before you print the final one.
- Keep the blower inlet on top of the Active Cooler open, or the Pi throttles.
- Do not put the Pi 5 over the flight controller. Keep the camera cables short.
- The two cooler push pins stick out under the board at the Ø3 holes. The tray needs a clear spot there; the maker gives no number for how far, so measure it.
- A Pi 5 on any supply that is not 5 A gives only 600 mA to USB devices. The RealSense and a Wi-Fi adapter together can pass that, so test it on the bench.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Screw holes | 4 × Ø2.7, on a 58 × 49 mm rectangle, 3.5 mm in from the board edges | [checked](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf) |
| Screws | M2.5 (a Ø2.7 hole takes an M2.5 screw) | [worked out](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf) |
| Fastening | Tray on 10 mm aluminum standoffs (McMaster 98952A107, male-female, M2.5), with an M2.5 × 6 screw (McMaster 91292A010) through the board into each standoff | checked |
| Insert in the printed tray | M2.5 insert, McMaster 94459A768: hole Ø4.0 mm, 5.0 mm deep (the male thread of the standoff is 3.9 mm) | checked |
| Place on the drone | Beside the flight-controller stack, not over it | worked out |
| Space above the fan | Keep at least 10 mm free above the Active Cooler fan | guess |
| Cooler fixing | Two spring push pins at opposite corners push into the two Ø3 holes. The cooler needs no screws and does not use the four screw holes. | [checked](https://datasheets.raspberrypi.com/cooling/raspberry-pi-active-cooler-mechanical-drawing.pdf) |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| USB | 2 × USB 3.0 and 2 × USB 2.0 (the RealSense and the Wi-Fi adapter use these) | [checked](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf) |
| 5 V from the drone's regulator | To the 5 V pins 2 and 4 of the 40-pin header. Because the board cannot ask for 5 A over those pins, set PSU_MAX_CURRENT=5000 in the bootloader (the setting tells the board it has a 5 A supply). | [checked](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) |
| Camera sockets | 2 × 22-pin MIPI sockets (4 lanes each). The down camera, the Arducam B0445, also has a 22-pin socket: use a 22-to-22-pin cable. A camera with a 15-pin socket, like the Camera Module 3, needs a 22-to-15-pin cable. | worked out |
| Fan socket | 4-pin JST-SH, 1 mm pitch: pin 1 +5 V, pin 2 PWM, pin 3 GND, pin 4 tach. It sits between the 40-pin header and the USB 2.0 ports. | [checked](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) |
| Serial links to the flight controller | Two serial ports are needed (one for MAVLink, one for uXRCE-DDS). UART0 is on header pins 8 (TXD) and 10 (RXD); switch it on with dtoverlay=uart0-pi5. A free choice for the second is UART2 on GPIO 4 and 5, header pins 7 and 29, with dtoverlay=uart2-pi5. The choice is a proposal: test it on the bench. | [worked out](https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README) |
| Signal level of the 40-pin header | Pins carry 3.3 V signals and do not tolerate 5 V. Only pins 2 and 4 are 5 V. One signal pin gives at most 16 mA, all of them together at most 50 mA. | [checked](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Board size | 85 × 56 mm | [checked](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf) |
| Active Cooler size | 63.5 × 42.5 mm. 13.7 mm from the tip of the push pins to the top of their caps; part of that sits in and under the board. | [checked](https://datasheets.raspberrypi.com/cooling/raspberry-pi-active-cooler-mechanical-drawing.pdf) |
| Reach past the board edges | USB and Ethernet 3 mm past the right edge; power button 0.45 mm past the left edge | [checked](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf) |
| Reach past the board edges, read from the 3D model and the picture | USB-C 1.2 mm and micro-HDMI 1.6 mm past the bottom edge; microSD card about 1.7 mm past the left edge. Plugs need more room. | [worked out](https://pip-assets.raspberrypi.com/categories/892-raspberry-pi-5/documents/RP-010083-CA-1-rpi-5%203D%20STEP%20-%20No%20Graphics%20small%20file.zip) |
| Heights written on the drawing | Above the board: USB-C 3.2; micro-HDMI 3.4; debug serial socket 4.4; camera and PCIe sockets 4.1 mm | [checked](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf) |
| Other heights, from the 3D model | Above the board: USB stacks 16.2; Ethernet 13.3; 40-pin header 8.5 mm. Under the board: parts reach about 1.5 mm down. Measure the port pegs and the cooler pins on the real board, they reach further. | [worked out](https://pip-assets.raspberrypi.com/categories/892-raspberry-pi-5/documents/RP-010083-CA-1-rpi-5%203D%20STEP%20-%20No%20Graphics%20small%20file.zip) |
| Weight with cooler | Not published: weigh it | measure it |
| Supply | 5 V, 5 A over USB-C (with Power Delivery) | [checked](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf) |
| USB current for devices | 1.6 A in total with a 5 A supply, 600 mA with a 3 A supply. The fan socket draws from the same limit. | [checked](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) |
| Operating temperature | 0 °C to 70 °C | [checked](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf) |
| Power in flight | About 4 W typical, 8 to 10 W while the position software runs | guess |

**Drawing: Mounting holes, seen from above (the side where the parts are).** Origin is the center of the four screw holes. The USB and Ethernet ports are on the right, the 40-pin header on the top edge. The two Ø3 holes for the cooler sit on one diagonal only, so do not mirror the pattern. The drawing writes Ø3 only at the top right hole; the maker's 3D model has both at the same size (Ø3.1 there). The corner radius of 3 mm comes from the same 3D model. The ring around each hole is read off the picture.

**Drawing: Connectors that stick out, and the Active Cooler space (seen from above).** Places and outlines come from the maker's 3D model and agree with the drawing. Heights are above the top of the board: 3.2, 3.4, 4.1 and 4.4 mm are written on the drawing, the others are worked out from the 3D model. The microSD card sits under the board and reaches about 1.7 mm past the left edge. The cooler box is placed from its two push pins, to about 0.5 mm; the real cooler is not a full rectangle. The maker's files carry no socket names, so the names come from the documents. Read the camera numbers 0 and 1 on the board before you plug in a cable.

**Files:** [Pi 5 mechanical drawing](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf) (drawing, opened 2026-12-25), [Pi 5 product brief](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf) (data sheet, opened 2026-12-25), [Active Cooler mechanical drawing](https://datasheets.raspberrypi.com/cooling/raspberry-pi-active-cooler-mechanical-drawing.pdf) (drawing, opened 2026-12-25), [Raspberry Pi hardware documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) (manual, opened 2026-12-25), [Pi 5 3D model (STEP file in a 13 MB zip)](https://pip-assets.raspberrypi.com/categories/892-raspberry-pi-5/documents/RP-010083-CA-1-rpi-5%203D%20STEP%20-%20No%20Graphics%20small%20file.zip) (3D model, opened 2026-12-25), [List of boot settings for the serial ports (search for uart2-pi5)](https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README) (pinout, opened 2026-12-25)

## Raspberry Pi 4 Model B

The mule's computer: a whole computer on one small board. It runs only the mule's own software (ROS 2, the drive controller and the LiDAR driver). The second Pi 4 is a spare for the bench.

**Which one is it?** The model name and the RAM size, printed on the board or shown by the command cat /proc/cpuinfo. The holes are the same for every RAM size. The RAM decides whether the mule's software fits.

### Raspberry Pi 4 Model B: numbers

**Watch out**

- Never put 5 V on a signal pin of the 40-pin header: the maker says it can damage the processor for good. Only pins 2 and 4 take 5 V.
- A Pi 4 gives only 1.2 A in total to its USB devices. Some Slamtec RPLIDAR models need 1.5 to 2.5 A when they start, so feed the LiDAR's 5 V from a regulator, not from the Pi.
- The maker says its dimensions are approximate and 'should not be used for producing production data'. Print a test plate first.
- The USB stacks and the Ethernet jack reach 3 mm past the right edge of the board (to 88 mm from the left edge). A wall or cover on that side must start beyond that.
- The micro-SD slot is under the board at the left edge: leave room to pull the card out.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Screw holes | 4 × Ø2.7, on a 58 × 49 mm rectangle, 3.5 mm in from the board edges | [checked](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) |
| Screws | M2.5 (a Ø2.7 hole takes an M2.5 screw) | [worked out](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) |
| Fastening | Plate on 10 mm aluminum standoffs (McMaster 98952A107, male-female, M2.5), with an M2.5 × 6 screw (McMaster 91292A010) through the board into each standoff | checked |
| Insert in the printed plate | M2.5 insert, McMaster 94459A768: hole Ø4.0 mm, 5.0 mm deep | checked |
| Place on the mule | On the electronics floor, under about 70 mm of height with the fan | worked out |
| Reach | Keep the USB and Ethernet edge and the micro-SD slot (under the left edge) free | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| 5 V from the mule's regulator | Over USB-C, or to the 5 V pins 2 and 4 of the 40-pin header (minimum 3 A) | [checked](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-product-brief.pdf) |
| USB | 2 × USB 3.0 and 2 × USB 2.0: the Pico 2, the LiDAR and the Wi-Fi adapter plug in here | [checked](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-product-brief.pdf) |
| Wi-Fi | The onboard radio is switched off with dtoverlay=disable-wifi; a USB adapter is used instead | checked |
| Signal level of the 40-pin header | Pins carry 3.3 V signals and do not tolerate 5 V. Only pins 2 and 4 are 5 V. One signal pin gives at most 16 mA, all of them together at most 50 mA. | [checked](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Board size | 85 × 56 mm, corner radius 3.0 mm | [checked](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) |
| Height above the board (Z on the drawing) | USB stacks 16.0; Ethernet 13.5; GPIO header 8.5; audio jack 6.0; camera and display sockets 5.5; USB-C 3.2; micro-HDMI 3.0; processor 2.4 mm | [checked](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) |
| Reach past the board edges | USB and Ethernet 3 mm past the right edge; USB-C and micro-HDMI about 1.3 to 1.5 mm past the bottom edge; audio jack 2.5 mm. Measured on the drawing's lines, not written on it. | [worked out](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) |
| Weight | Not published: weigh it | [measure it](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) |
| Supply | 5 V over USB-C, at least 3 A (a good 2.5 A supply works if the USB devices draw under 500 mA in total) | [checked](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-product-brief.pdf) |
| USB current for devices | 1.2 A in total across all ports | [checked](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) |
| Operating temperature | 0 °C to 50 °C | [checked](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-product-brief.pdf) |
| Heat limit | The board slows itself down between 80 and 85 °C | [checked](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) |
| Heat | The mule's body is closed: fit a heatsink and a small fan and log the temperature on the bench | guess |

**Drawing: Mounting holes, seen from above (the side where the parts are).** Origin is the center of the four screw holes. The 40-pin header is on the top edge, USB and Ethernet on the right. The maker's drawing gives the corner radius (3.0 mm) and the ring around each hole (Ø6).

**Drawing: Connectors that stick out (seen from above).** Outlines are taken from the lines of the maker's drawing, to about 0.1 mm. The display socket is a simple box over its real, notched outline. The USB and Ethernet ports reach 3 mm past the right edge; the USB-C and micro-HDMI plugs about 1.3 to 1.5 mm past the bottom edge; the audio jack 2.5 mm. The micro-SD slot is under the board at the left edge and is not on the drawing. The front lips of the USB ports are 14.6 mm wide, wider than the 13.1 mm body: size a cut-out for the lips. The name of the 4-pin header (PoE, power over the network cable) is inferred.

**Files:** [Pi 4 mechanical drawing](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf) (drawing, opened 2026-12-25), [Pi 4 mechanical drawing as a DXF file (import it into the CAD)](https://pip-assets.raspberrypi.com/categories/545-raspberry-pi-4-model-b/documents/RP-008342-DS-1-raspberry-pi-4-mechanical-drawing.dxf) (drawing, opened 2026-12-25), [Pi 4 Model B product brief](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-product-brief.pdf) (data sheet, opened 2026-12-25), [Raspberry Pi hardware documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) (manual, opened 2026-12-25)

## NVIDIA Jetson developer kit

The main computer of the rover. It runs the robot's software, the LiDAR driver and the camera. The team owns one Jetson, and has not yet read which model it is.

**Which one is it?** Read the model on the box or on the sticker under the board. It decides the power supply and the screw holes. Orin Nano or Orin NX: the board is 100 × 79 mm, the jack takes 9 to 20 V and there are 6 holes of Ø2.75. AGX Orin: a large 110 mm kit, and the jack takes 7 to 20 V. Xavier NX: an older board, and the jack takes 9 to 20 V. Nano: an older board, 5 V only. Do not wire a 12 V supply to the jack before the model is known: 12 V can destroy a Nano.

### Jetson Orin Nano Developer Kit or Orin Nano Super Developer Kit

**How to tell:** The box or the board says Orin Nano. The Super kit has the same board as the first Orin Nano kit. The kit is 103 × 90.5 mm with a heatsink and fan on the module.

**Watch out**

- The CAD block is 100 × 79 × 35 mm. That is the bare board's outline. The kit with its base tray is 103 × 90.5 × 34.77 mm. The electronics plate is at 129 mm and the limit is 159 mm, so the kit is about 5 mm too tall even without standoffs. Raise the deck or move the Jetson.
- The mounting holes are Ø2.75 mm: use M2.5 screws, not M3. A mount cut for 92 × 58 mm misses the four holes of the kit.
- Keep the fan intake free. How much space it needs is a guess (about 10 mm); confirm with a temperature test.
- Keep the Cytron motor drivers out of the fan's exhaust stream.
- Do not plug a supply above 20 V into the DC jack.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Mounting holes on the carrier | 6 × Ø2.75 ±0.05 mm, not plated: 2 on the left, 2 at 86 mm and 2 at 92 mm from them. The rows are 58 mm apart | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_reference_design_files_a04_20230320.zip) |
| Which holes the kit really uses | The 4 holes on the 86 × 58 mm rectangle. They hold the kit's base tray, a part under the board. The 2 outer holes on the right are free | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_3d_step_model.zip) |
| How to fix it to the rover | Take off the base tray and use its 4 holes (86 × 58 mm) for our standoffs. Or keep the base tray on and hold it in a printed cradle | [worked out](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Screw size | M2.5. An M3 screw does not pass a Ø2.75 hole | [worked out](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_reference_design_files_a04_20230320.zip) |
| Standoffs and inserts in our part | M2.5 standoffs, and M2.5 heat-set inserts in the printed tray (insert 94459A768 is already in the plan for the Teensy). The CAD still says M3 | worked out |
| Room under the board | Parts reach 4.30 mm below the board, so standoffs must be taller than that. The 6 mm standoffs in the plan are enough. The board is 1.57 mm thick | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Height of the kit | 34.77 ±1.09 mm (base tray, carrier, module and heatsink together) | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Room around a screw head | Not published: look at the board for parts near each hole before you choose the screw head | measure it |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| DC power jack | Barrel plug, 5.5 mm outer × 2.5 mm inner, 9.5 mm long, center positive. 3.5 A at most | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Other connectors | USB-C, 4 × USB-A, Gigabit Ethernet, DisplayPort, 2 × 22-pin camera connectors, 40-pin header | checked |
| Power feed in the plan | 12 V from a Pololu D36V50F12 regulator, inside the 9 to 20 V range | worked out |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Carrier board outline | 100 × 79 mm, ±0.13 mm | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Whole kit with base tray and heatsink | 103 × 90.5 × 34.77 mm | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Input voltage at the DC jack | 9 to 20 V. The supply in the box gives 19 V | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Power use of the module | 7 W to 25 W, depending on the power mode | [checked](https://docs.rs-online.com/4051/A700000009607470.pdf) |
| 40-pin header | 2 × 20 pins, 2.54 mm pitch, on the right edge | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_reference_design_files_a04_20230320.zip) |
| Weight | 0.175 kg | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |

**Drawing: Top of the Orin Nano carrier board (P3768), with the six mounting holes.** Seen from above, the component side, with the 40-pin header on the right and the USB and power sockets along the bottom edge. Screws go in from this side. NVIDIA's drill file lists six holes of Ø2.75 mm. The kit's own four screws use the 86 × 58 mm rectangle: the two holes on the left and the inner two on the right. The outer two on the right (92 mm from the left pair) are free. The heatsink and fan sit above the board and are not drawn.

**Files:** [NVIDIA carrier board specification, SP-11324-001 v1.3 (sizes, holes used, power jack)](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) (manual, opened 2026-12-25), [NVIDIA carrier board design files, revision A04 (Gerber drill file, schematics, assembly drawing)](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_reference_design_files_a04_20230320.zip) (drawing, opened 2026-12-25), [NVIDIA 3D STEP model of the carrier with the module envelope](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_3d_step_model.zip) (3D model, opened 2026-12-25), [Jetson Orin Nano Super Developer Kit data sheet (copy on the RS site)](https://docs.rs-online.com/4051/A700000009607470.pdf) (data sheet, opened 2026-12-25), [NVIDIA hardware layout of the Orin Nano developer kit](https://docs.nvidia.com/jetson/orin-nano-devkit/user-guide/latest/hardware_layout.html) (manual, opened 2026-12-25)

### Jetson Orin NX module on the NVIDIA Orin carrier board

**How to tell:** The module under the heatsink says Orin NX. NVIDIA sells the NX as a module, so it is usually in the same carrier board as the Orin Nano. A different carrier (for example from a third-party maker) has its own holes: then use the measure rows below.

**Watch out**

- The CAD block is 100 × 79 × 35 mm. That is the bare board's outline. The kit with its base tray is 103 × 90.5 × 34.77 mm. The electronics plate is at 129 mm and the limit is 159 mm, so the kit is about 5 mm too tall even without standoffs. Raise the deck or move the Jetson.
- The mounting holes are Ø2.75 mm: use M2.5 screws, not M3. A mount cut for 92 × 58 mm misses the four holes of the kit.
- Keep the fan intake free. How much space it needs is a guess (about 10 mm); confirm with a temperature test.
- Keep the Cytron motor drivers out of the fan's exhaust stream.
- Do not plug a supply above 20 V into the DC jack.
- The NX module can draw more power than the Nano module. Stay at 25 W or below on this carrier, and size the 12 V regulator for it.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Mounting holes on the carrier | 6 × Ø2.75 ±0.05 mm, not plated: 2 on the left, 2 at 86 mm and 2 at 92 mm from them. The rows are 58 mm apart | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_reference_design_files_a04_20230320.zip) |
| Which holes the kit really uses | The 4 holes on the 86 × 58 mm rectangle. They hold the kit's base tray, a part under the board. The 2 outer holes on the right are free | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_3d_step_model.zip) |
| How to fix it to the rover | Take off the base tray and use its 4 holes (86 × 58 mm) for our standoffs. Or keep the base tray on and hold it in a printed cradle | [worked out](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Screw size | M2.5. An M3 screw does not pass a Ø2.75 hole | [worked out](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_reference_design_files_a04_20230320.zip) |
| Standoffs and inserts in our part | M2.5 standoffs, and M2.5 heat-set inserts in the printed tray (insert 94459A768 is already in the plan for the Teensy). The CAD still says M3 | worked out |
| Room under the board | Parts reach 4.30 mm below the board, so standoffs must be taller than that. The 6 mm standoffs in the plan are enough. The board is 1.57 mm thick | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Height of the kit | 34.77 ±1.09 mm (base tray, carrier, module and heatsink together). This is for the Orin Nano module; check it with an Orin NX | [worked out](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Room around a screw head | Not published: look at the board for parts near each hole before you choose the screw head | measure it |
| Carrier from another maker | The holes are not those of the NVIDIA board. Measure them | measure it |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| DC power jack | Barrel plug, 5.5 mm outer × 2.5 mm inner, 9.5 mm long, center positive. 3.5 A at most | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Other connectors | USB-C, 4 × USB-A, Gigabit Ethernet, DisplayPort, 2 × 22-pin camera connectors, 40-pin header | checked |
| Power feed in the plan | 12 V from a Pololu D36V50F12 regulator, inside the 9 to 20 V range | worked out |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Carrier board outline | 100 × 79 mm, ±0.13 mm | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Whole kit with base tray and heatsink | 103 × 90.5 × 34.77 mm for the Orin Nano kit | [worked out](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Input voltage at the DC jack | 9 to 20 V. The supply in the box gives 19 V | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| Power use of the module | 10 W, 15 W, 25 W or 40 W, depending on the power mode and the module version | [checked](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-orin/) |
| Power limit on this carrier | The 40 W mode of the Orin NX is not supported on this carrier board | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) |
| 40-pin header | 2 × 20 pins, 2.54 mm pitch, on the right edge | [checked](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_reference_design_files_a04_20230320.zip) |
| Weight | Put the unit on a scale. The Orin Nano kit weighs 0.175 kg | measure it |

**Drawing: Top of the Orin carrier board (P3768) with an Orin NX module, same holes as the Orin Nano kit.** Seen from above, the component side, with the 40-pin header on the right and the USB and power sockets along the bottom edge. Screws go in from this side. NVIDIA's drill file lists six holes of Ø2.75 mm. The kit's own four screws use the 86 × 58 mm rectangle: the two holes on the left and the inner two on the right. The outer two on the right (92 mm from the left pair) are free. The heatsink and fan sit above the board and are not drawn.

**Files:** [NVIDIA carrier board specification, SP-11324-001 v1.3 (sizes, holes used, power jack)](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_specification_sp.pdf) (manual, opened 2026-12-25), [NVIDIA carrier board design files, revision A04 (Gerber drill file, schematics, assembly drawing)](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_carrier_board_reference_design_files_a04_20230320.zip) (drawing, opened 2026-12-25), [NVIDIA 3D STEP model of the carrier with the module envelope](https://developer.nvidia.com/downloads/assets/embedded/secure/jetson/orin_nano/docs/jetson_orin_nano_devkit_3d_step_model.zip) (3D model, opened 2026-12-25), [Jetson Orin Nano Super Developer Kit data sheet (copy on the RS site)](https://docs.rs-online.com/4051/A700000009607470.pdf) (data sheet, opened 2026-12-25), [NVIDIA hardware layout of the Orin Nano developer kit](https://docs.nvidia.com/jetson/orin-nano-devkit/user-guide/latest/hardware_layout.html) (manual, opened 2026-12-25)

### Jetson AGX Orin Developer Kit

**How to tell:** The kit is about 110 × 110 mm and 71.65 mm tall, with a large heatsink. The box says AGX Orin.

**Watch out**

- It can use up to 60 W. The rover's 12 V regulator was chosen for the Orin Nano class (7 W to 25 W): check its limit before you power this kit.
- The kit is 71.65 mm tall. The rover deck has only about 27 to 30 mm of free height above the electronics plate (CAD). It does not fit without a redesign.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Mounting holes | Four round holes near the corners of the carrier board. NVIDIA prints no sizes. Measure with calipers: the spacing both ways, the distance to the edges, and the diameter | measure it |
| Screw size | Read it from the hole diameter after measuring | measure it |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| DC power jack | 5.5 mm outer × 2.5 mm inner, center positive | [checked](https://docs.nvidia.com/jetson/agx-orin-devkit/user-guide/latest/hardware_layout.html) |
| Input voltage range | 7 to 20 V at the DC jack. The kit can also be powered through USB-C | [checked](https://files.seeedstudio.com/wiki/JetsonOrin/Jetson_AGX_Orin_DevKit_Carrier_Board_Specification_SP-10900-001_v1.0.pdf) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Whole kit | 110 × 110 × 71.65 mm (feet, carrier, module and heatsink) | [checked](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-orin/) |
| Carrier board outline | 105 × 105 mm | [checked](https://files.seeedstudio.com/wiki/JetsonOrin/Jetson_AGX_Orin_DevKit_Carrier_Board_Specification_SP-10900-001_v1.0.pdf) |
| Power use | 15 W to 60 W | [checked](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-orin/) |
| Weight | Put the unit on a scale | measure it |

**Drawing: Footprint of the AGX Orin kit (outline only, hole positions not given).** NVIDIA gives 110 × 110 × 71.65 mm for the whole kit. The drawing shows only that outline. NVIDIA's carrier board specification shows four round holes near the corners of the 105 × 105 mm board, but gives no positions or sizes for them. Measure them.

**Files:** [NVIDIA carrier board specification for the AGX Orin kit, SP-10900-001 v1.0 (copy on the Seeed site)](https://files.seeedstudio.com/wiki/JetsonOrin/Jetson_AGX_Orin_DevKit_Carrier_Board_Specification_SP-10900-001_v1.0.pdf) (manual, opened 2026-12-25), [NVIDIA Jetson Orin family page (sizes of the AGX Orin developer kit)](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-orin/) (data sheet, opened 2026-12-25), [NVIDIA hardware layout of the AGX Orin developer kit](https://docs.nvidia.com/jetson/agx-orin-devkit/user-guide/latest/hardware_layout.html) (manual, opened 2026-12-25)

### Jetson Xavier NX Developer Kit

**How to tell:** The box says Xavier NX. The module is 69.6 × 45 mm under a small heatsink. An older board than the Orin kits.

**Watch out**

- The 12 V feed in the plan is inside the 9 to 20 V range. Check the polarity with a meter first: the center is positive.
- Do not plug a supply above 20 V into the DC jack.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Mounting holes on the carrier | Not found. Measure with calipers: the number of holes, the spacing between them, the diameter, and the distance from the board edges | measure it |
| Screw size | Read it from the hole diameter after measuring | measure it |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Input voltage at the DC jack | 9 to 20 V. The supply in the box gives 19 V. The jack takes 4.4 A at most | [checked](https://developer.nvidia.com/embedded/secure/tools/files/jetpack-sdks/jetpack-4.4-ga/Jetson_Xavier_NX_Developer_Kit_User_Guide.pdf) |
| DC power jack | Barrel plug, 5.5 mm outer × 2.5 mm inner, 9.5 mm long, center positive | [checked](https://developer.nvidia.com/embedded/secure/tools/files/jetpack-sdks/jetpack-4.4-ga/Jetson_Xavier_NX_Developer_Kit_User_Guide.pdf) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Module outline | 69.6 × 45 mm (260-pin SO-DIMM module) | [checked](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-xavier-nx/) |
| Power use of the module | 10 W or 15 W, depending on the power mode | [checked](https://developer.nvidia.com/embedded/secure/tools/files/jetpack-sdks/jetpack-4.4-ga/Jetson_Xavier_NX_Developer_Kit_User_Guide.pdf) |
| Carrier outline and kit height | Measure with calipers | measure it |
| Weight | Put the unit on a scale | measure it |

**Drawing: Module only (carrier holes not found).** This is the module, not the carrier board. NVIDIA publishes its outline: 69.6 × 45 mm. NVIDIA gives no hole drawing of the carrier on a public page we could open. Measure the carrier.

**Files:** [Jetson Xavier NX Developer Kit user guide](https://developer.nvidia.com/embedded/secure/tools/files/jetpack-sdks/jetpack-4.4-ga/Jetson_Xavier_NX_Developer_Kit_User_Guide.pdf) (manual, opened 2026-12-25), [NVIDIA Jetson Xavier NX module page (module size)](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-xavier-nx/) (data sheet, opened 2026-12-25)

### Jetson Nano Developer Kit (original or B01)

**How to tell:** The box says Jetson Nano. A small heatsink on the module and a Micro-USB port. The module is 69.6 × 45 mm. The jack is a 5 V barrel jack for a 2.1 mm plug.

**Watch out**

- The jack of this kit takes 5 V only. A 12 V feed (the plan for the Orin) can destroy it. This kit needs its own 5 V supply.
- The Nano is the oldest and slowest of the models. Check that the LiDAR and camera drivers support it.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Mounting holes on the carrier | Not found. Measure with calipers: the number of holes, the spacing between them, the diameter, and the distance from the board edges. The Orin Nano carrier has 86 × 58 mm holes; whether the Nano has the same is a guess | measure it |
| Screw size | Read it from the hole diameter after measuring | measure it |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Power jack | 5 V only. 5 V at 4 A, a plug with 2.1 mm inner and 5.5 mm outer diameter, 9.5 mm deep, positive center | [checked](https://developer.download.nvidia.com/embedded/L4T/r32-3-1_Release_v1.0/Jetson_Nano_Developer_Kit_User_Guide.pdf) |
| Jumper J48 | Put a jumper on J48 to use the barrel jack. Without it the board takes power from Micro-USB | [checked](https://developer.download.nvidia.com/embedded/L4T/r32-3-1_Release_v1.0/Jetson_Nano_Developer_Kit_User_Guide.pdf) |
| Other power inputs | Micro-USB (5 V 2 A), or two 5 V pins on the 40-pin header (2.5 A each) | [checked](https://developer.download.nvidia.com/embedded/L4T/r32-3-1_Release_v1.0/Jetson_Nano_Developer_Kit_User_Guide.pdf) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Module outline | 69.6 × 45 mm (260-pin SO-DIMM module) | [checked](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-nano/product-development/) |
| Carrier outline and kit height | Measure with calipers | measure it |
| Weight | Put the unit on a scale | measure it |

**Drawing: Module only (carrier holes not found).** Only the module outline is published on the page we opened: 69.6 × 45 mm. NVIDIA's carrier files for the Nano are not on a page we could open. Measure the carrier.

**Files:** [Jetson Nano Developer Kit user guide](https://developer.download.nvidia.com/embedded/L4T/r32-3-1_Release_v1.0/Jetson_Nano_Developer_Kit_User_Guide.pdf) (manual, opened 2026-12-25), [NVIDIA Jetson Nano page (module size)](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-nano/product-development/) (data sheet, opened 2026-12-25)

## Intel RealSense depth camera

A camera that sees color and also measures distance for each pixel (depth). On the drone it hangs at the front, tilted 30° down. The plan also uses its built-in motion sensor (an IMU) for the drone's position tracking, and the color image to find the red box.

**Which one is it?** Read the model name on the label on the camera. The team has one RealSense and has not read it yet. The model sets the width (90 mm or 124 mm), the screw size (M3 or M4) and the hole spacing (45 mm or 95 mm), and it decides whether the camera has a motion sensor. Do not cut a mount before the label is read. A second check that needs no eyes: plug it into a computer and run lsusb. The ID 8086:0b5c is a D455 or D456, 8086:0b3a is a D435i, 8086:0b07 is a D435, 8086:1156 is a D436.

### D455 (the D456 has the same body and holes)

**How to tell:** 124 mm wide, the label says D455 or D456. The USB-C socket is on the bottom, next to a 1/4-20 tripod hole. Two screw holes on the back are 95 mm apart. USB ID 8086:0b5c (the D456 has the same ID).

**Watch out**

- The M4 threads in the camera are only 4 mm deep. A longer screw hits the bottom of the hole and can damage the camera.
- Keep the color, depth and projector view cones clear of props, arms and landing gear. The cones are 90° × 65°, 87° × 58° and 90° × 63°.
- The USB-C socket is on the bottom face, so leave room under the camera for the plug and its bend.
- The maker allows the back of the case to reach 50 °C, and advises a 6000-series aluminum bracket because it carries the heat away. The plan uses a 5 mm aluminum plate. Do not put PLA against the camera.
- The Raspberry Pi 5 gives its USB ports 1.6 A in total only with a 5 V 5 A supply, and the camera takes about 0.7 A of that. Measure on the bench.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Screw holes on the back | 2 × M4 threaded, 95 mm apart, on the center line | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Deepest screw allowed | 4 mm of thread into the camera | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Tightening torque | 0.4 N·m on both M4 screws | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Screw length | Bracket wall + at most 4 mm. The plan: M4 × 8 through a 5 mm aluminum plate, which leaves 3 mm in the camera | worked out |
| Second mount on the bottom | One 1/4-20 tripod hole, 9 mm deep at most | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Cable lock | 2 × M2 holes next to the USB-C socket on the bottom | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Data and power | One USB-C socket on the bottom face, USB 3.1 Gen 1. The maker advises a certified USB-C cable with a locking plug | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Socket position | 37.01 mm from the 1/4-20 hole, along the bottom face | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Cable on the plan | One shielded right-angle cable, 0.3 m or shorter | worked out |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 124 × 29 × 26 mm | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Weight | 116 g, ±10 % | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Power at full load | 3.46 W | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Depth view | 87° across × 58° high | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Color view | 90° across × 65° high, global shutter (OV9782) | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Infrared projector view | 90° across × 63° high | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Distance between the two depth lenses | 95 mm | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Motion sensor | 6-axis IMU inside the camera | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Temperature when running | Back of the case 0 to 50 °C. The maker qualified the camera for 0 to 35 °C air | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |

**Drawing: Back of the D455 (the face that screws to the drone), seen from behind.** Seen from behind, the lens side faces away from you. The two holes sit on the center line of the body, 47.5 mm each side of the middle, as drawn in figure 10-12. The ends are drawn fully round, as in the datasheet. The hole diameter in the camera is not printed, so the circle is the M4 size.

**Files:** [RealSense D400 series data sheet (mechanical drawings: figures 10-9 to 10-15)](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) (data sheet, opened 2026-12-25), [RealSense CAD models (SolidWorks files for the D400 cameras)](https://dev.realsenseai.com/download/41950/) (3D model, opened 2026-12-25), [RealSense store page, D455](https://store.realsenseai.com/buy-realsense-depth-camera-d455.html) (shop page, opened 2026-12-25)

### D435i (the D435 has the same body and holes)

**How to tell:** 90 mm wide, the label says D435i or D435. Two screw holes on the back are 45 mm apart. USB ID 8086:0b3a (D435i) or 8086:0b07 (D435). Only the D435i has a motion sensor.

**Watch out**

- The M3 threads in the camera are only 3 mm deep. A longer screw hits the bottom of the hole and can damage the camera.
- The plan for the drone's position tracking (OpenVINS) needs the camera's own IMU. The D435i has one. The plain D435 has none, although it looks the same.
- The color image is rolling shutter and narrower (69° × 42°) than on the D455. Plan the red-box search for that.
- The hole spacing is 45 mm, not 95 mm. A mount cut for the D455 does not fit.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Screw holes on the back | 2 × M3 threaded, 45 mm apart, on the center line | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Deepest screw allowed | 3 mm of thread into the camera | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Tightening torque | 0.4 N·m on both M3 screws | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Screw length | Bracket wall + at most 3 mm; for a 4 mm wall use M3 × 6 | worked out |
| Second mount on the bottom | One 1/4-20 tripod hole | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Data and power | One USB-C socket on an end face, USB 3.1 Gen 1. The maker advises a certified USB-C cable with a locking plug | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Room for the plug | About 30 mm for the plug and its bend | guess |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 90 × 25 × 25.05 mm | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Weight | 75 g, ±10 % | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Power at full load | 3.40 W | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Depth view | 87° across × 58° high | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Color view | 69° across × 42° high, rolling shutter (OV2740) | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Infrared projector view | 90° across × 63° high | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Distance between the two depth lenses | 50 mm | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Motion sensor | D435i: 6-axis IMU. D435: none | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |

**Drawing: Back of the D435 and D435i, seen from behind.** Figure 10-9 shows both holes on the center line, 22.5 mm each side of the middle. The ends are drawn fully round, as in the datasheet. The hole diameter is not printed, so the circle is the M3 size.

**Files:** [RealSense D400 series data sheet (mechanical drawings: figures 10-9 to 10-15)](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) (data sheet, opened 2026-12-25), [RealSense CAD models (SolidWorks files for the D400 cameras)](https://dev.realsenseai.com/download/41950/) (3D model, opened 2026-12-25), [RealSense store page, D435i](https://store.realsenseai.com/buy-realsense-depth-camera-d435i.html) (shop page, opened 2026-12-25)

### D436

**How to tell:** 90 mm wide, the label says D436. Same body as the D435. USB ID 8086:1156. The maker's store lists it as backordered.

**Watch out**

- The two small holes at one end of the back are not dimensioned in the drawing. Do not use them.
- The camera needs a USB 3 port. The D436 has no USB 2 mode.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Screw holes on the back | 2 × M3 threaded, 45.0 mm apart, on the center line | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Deepest screw allowed | 3 mm of thread into the camera | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Tightening torque | Not printed for the D436. The maker gives 0.4 N·m for the M3 holes of the D435, which has the same screw size and depth | [worked out](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Second mount on the bottom | One 1/4-20 UNC-2B tripod hole, 9 mm deep at most | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Data and power | One USB-C socket, USB 3 only. The D436 does not work on USB 2 | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 90 × 25 × 25.12 mm | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Weight | 75 g, ±10 % (the maker's value for the D43x body) | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Power at full load | 3.46 W | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Depth view | 87° across × 58° high | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Color view | 90° across × 65° high, global shutter (OV9782) | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |
| Motion sensor | 6-axis IMU | [checked](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) |

**Drawing: Back of the D436, seen from behind.** Use the two M3 holes, 45 mm apart on the center line, as drawn in figure 10-11. The figure also shows two small holes near one end of the back. Their size and position are not given, so they are not drawn here. Do not use them. The hole diameter is not printed, so the circle is the M3 size.

**Files:** [RealSense D400 series data sheet (mechanical drawings: figures 10-9 to 10-15)](https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf) (data sheet, opened 2026-12-25), [RealSense store page, D436](https://store.realsenseai.com/buy-realsense-depth-camera-d436.html) (shop page, opened 2026-12-25)

## Unitree 4D LiDAR

A spinning laser scanner that measures the distance to everything around it in 3D. On the rover it sits on a 45° bracket at the front of the top deck and gives the rover its map and its obstacle picture.

**Which one is it?** Read the model on the label of the unit: L1 or L2. The L1 and the L2 have the same hole pattern, so the bracket is the same. The cable, the power and the data link are different: the L2 has a network plug and the L1 does not.

### Unitree 4D LiDAR L2

**How to tell:** The label says L2. Its cable ends in three plugs: a round DC power plug, an RJ45 network plug and a small 4-pin plug.

**Watch out**

- Deepest screw: 6 mm into the L2. Check plate thickness plus washer: with M3 × 8, the plate and washer together must be at least 2 mm so the screw does not go deeper than 6 mm.
- The L2 is not a structure. The maker says the body cannot carry extra loads. Never use it as a handle or a bumper, and let the bracket take every knock.
- Heat: the bottom cover must stay at or below 85 °C, or the L2 warns and then stops. PLA softens near 55 to 60 °C and PETG near 75 to 80 °C, so use the aluminum bracket.
- The cable outlet is the notch in the base, and +X of the point cloud points away from it. The hole pattern is not symmetric, so a mirrored bracket turns the L2 the wrong way by 45°. Hold the real L2 against a paper print of the bracket before you cut metal.
- The manual contradicts itself about the factory mode. PDF page 4 lists the defaults as 3D mode, negative-angle mode, IMU off, Ethernet and self start. PDF page 13 says the L2 does not open the negative-angle mode by default. Set the mode in software, save it, restart the L2 and read it back.
- No part of the rover may stand inside the 96° dome, and nothing may cover the window, not even clear glass.
- The L1 and the L2 both have a small GH1.25 4-pin plug, but the wiring is different: the L1 takes 12 V on pin 1 and the L2 does not use pin 1. Never plug the cable or adapter of one into the other.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the L2 | 4 × M3, threaded, 6 mm deep, on a Ø51 circle, 90° apart, turned 22.5° from the drawing's center line | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Hole centers (x, y, mm) | (9.76, −23.56), (23.56, 9.76), (−9.76, 23.56), (−23.56, −9.76); neighbors are 36.06 mm apart | worked out |
| Deepest screw | 6 mm into the L2. A longer screw hits the bottom of the hole | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Screws we plan | 4 × M3 × 8 with washers, through a 3 mm plate: about 4.5 to 5 mm go into the L2 | worked out |
| Holes in our bracket | 4 × Ø3.4 (clearance for M3), same Ø51 pattern | worked out |
| Locating slots | 4 slots, 3.50 mm wide, at the rim of the base, in line with the four M3 holes. The maker gives no depth. The manual says to use them to place the bracket exactly | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Bracket | 3 mm 5052 aluminum, bent to 45° forward, at the front of the top deck. Not plastic | worked out |
| Bracket to the frame | 2 to 4 slots Ø6.8 for 1/4-20 T-nuts (3136N405) | worked out |
| Free air | At least 10 mm on all four sides. The L2 manual asks for space but gives no number; the 10 mm comes from the L1 guide. No PLA touching it | worked out |
| Field of view to keep free | A dome above the mount face: out to 90° from the face's normal, or 96° in negative-angle mode. Nothing of the rover, including the folded arm, may sit inside it. No glass over the window | [worked out](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Cable outlet | At the notch in the base. One cable with three ends: DC power jack (the manual says DC3.5-1.35 in one place and DC3.4-1.35 in another), RJ45 network socket, GH1.25 4-pin plug | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Data | Network (UDP) or serial (TTL UART, 4,000,000 bps). Only one can be used at a time | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Power wires | Red is plus, black is minus, on the DC jack. The 4-pin serial plug carries data only, no power | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Serial plug | Pin 1 not used, pin 2 ground (pink), pin 3 RX (white), pin 4 TX (brown) | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Network defaults | L2 192.168.1.62, gateway 192.168.1.1, mask 255.255.255.0. It sends to 192.168.1.2 from port 6101 to port 6201 | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| 12 V supply | A separate 12 V regulator with at least 1.1 A, so the 13 W warm-up cannot pull down a computer | worked out |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 75 × 75 × 65 mm | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Weight | 230 g | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Height of the optical center above the mount face | about 44.5 mm (the drawing dimension 44.50; base is 24 mm) | [worked out](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Origin of the point cloud (O) | Bottom center of the mount face. +X points away from the cable outlet. +Y is 90° counter-clockwise from +X, seen from the top | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Power | 12 V DC, 10 W at 25 °C | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Peak power while warming up | 13 W. Below about 30 °C air temperature the L2 heats itself first and sends no points until it is warm | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Field of view | 360° × 90°, or 360° × 96° in negative-angle mode | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Range | 30 m at 90 % reflectivity, 15 m at 10 %; closest 0.05 m | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Points | 64,000 points a second used (128,000 sampled); 5.55 Hz around, 216 Hz up and down | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Built-in motion sensor (IMU) | 3-axis accelerometer and 3-axis gyroscope, 500 Hz reported | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Air temperature to work in | −10 to 50 °C. The bottom cover must stay at or below 85 °C | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Water and dust | IP54, and it changes with the mounting angle | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |
| Light ring | 6 lit segments in normal mode, 3 in negative-angle mode. So you can see which mode it runs in | [checked](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) |

**Drawing: Bottom of the L2, seen from the screw side, cable outlet at the bottom.** This is the view from the screw side, looking at the underside of the L2 through the bracket. The four holes sit on a Ø51 circle, 90° apart, turned 22.5° from the center line that runs through the cable outlet. The pattern is not symmetric about that line. If you sketch on the face that touches the L2, mirror it: change every x to −x. In this view +X of the point cloud points up and +Y points right (inferred). The hole coordinates are worked out from Ø51 and 22.5° (inferred). The maker gives no size for the outlet, so the one here is scaled from the drawing. The four locating slots at the rim and the cover screws on a Ø60 circle are not drawn.

**Files:** [Unitree 4D LiDAR L2 user manual v1.1 (2024.10)](https://oss-global-cdn.unitree.com/static/Unitree%204D%20LiDAR%20L2%20User%20Manual.pdf) (manual, opened 2026-12-25)

### Unitree 4D LiDAR L1

**How to tell:** The label says L1. Its cable ends in one 4-pin plug only: no network plug and no power jack.

**Watch out**

- The L1 has no network port. The rover plan uses a network cable, so if the unit is an L1, the plan needs an L2 (or a serial link) instead. Do not order mounts before the label is read.
- Deepest screw: 6 mm into the L1.
- The body cannot carry extra loads. Keep 10 mm of air on all sides.
- The L1 and the L2 both have a small GH1.25 4-pin plug, but the wiring is different: the L1 takes 12 V on pin 1 and the L2 does not use pin 1. Never plug the cable or adapter of one into the other.
- Heat: keep the housing at or below 60 °C. Use the aluminum bracket, not plastic.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the L1 | 4 × M3, threaded, 6 mm deep, on a Ø51 circle, 90° apart, turned 22.5° from the drawing's center line (the same drawing as the L2) | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Hole centers (x, y, mm) | (9.76, −23.56), (23.56, 9.76), (−9.76, 23.56), (−23.56, −9.76); neighbors are 36.06 mm apart | worked out |
| Deepest screw | 6 mm into the L1 | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Screws and bracket | The same bracket and the same M3 × 8 screws as for the L2 fit | worked out |
| Plate material | The maker's quick-start guide says to mount it on a metal plate that conducts heat, such as aluminum | [checked](https://oss-global-cdn.unitree.com/Lidar/L1%20Quike%20Start%20Guide_v1.0.pdf) |
| Free air | At least 10 mm on all sides | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Cable | One GH1.25 4-pin plug. Serial (TTL UART) only, 2,000,000 bps. No network | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Pins | 1 VCC 12 V (red), 2 GND (white), 3 RX (green, 3.3 V), 4 TX (black, 3.3 V) | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 75 × 75 × 65 mm | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Weight | 230 g | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Power | 12 V DC, 6 W at 25 °C | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Field of view | 360° × 90° | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Range | PM variant: 20 m at 90 % reflectivity, 10 m at 10 %. RM variant: 30 m and 15 m. Closest 0.05 m | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Points | 43,200 points a second sampled, 21,600 used; 11 Hz around, 180 Hz up and down | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Built-in motion sensor (IMU) | 3-axis accelerometer and 3-axis gyroscope, 250 Hz reported | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Air temperature to work in | −10 to 60 °C | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Heat limit | The housing must not get hotter than 60 °C. The L1 warns first, then stops | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Height of the optical center above the mount face | about 44.5 mm (the drawing dimension 44.50) | [worked out](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |
| Origin of the point cloud (O) | Bottom center of the mount face. +X points away from the cable outlet | [checked](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) |

**Drawing: Bottom of the L1, seen from the screw side, cable outlet at the bottom.** This is the view from the screw side, looking at the underside of the L1 through the bracket. The four holes sit on a Ø51 circle, 90° apart, turned 22.5° from the center line that runs through the cable outlet. The pattern is not symmetric about that line. If you sketch on the face that touches the L1, mirror it: change every x to −x. In this view +X of the point cloud points up and +Y points right (inferred). The hole coordinates are worked out from Ø51 and 22.5° (inferred). The maker gives no size for the outlet, so the one here is scaled from the drawing. The four locating slots at the rim and the cover screws on a Ø60 circle are not drawn.

**Files:** [Unitree 4D LiDAR L1 user manual v1.1 (2024.06)](https://oss-global-cdn.unitree.com/static/52b72f707b304d229d4321eea223738f.pdf) (manual, opened 2026-12-25), [Unitree L1 quick-start guide v1.0](https://oss-global-cdn.unitree.com/Lidar/L1%20Quike%20Start%20Guide_v1.0.pdf) (manual, opened 2026-12-25)

## Slamtec RPLIDAR

A small spinning laser that measures distance to the walls and boxes in one flat slice around it. On the mule it sits low at the front center and gives the mule its map and its obstacle stop.

**Which one is it?** Read the model on the sticker under the unit or on its box: C1 (C1M1), A1M8, A2M12, A2M8, S2 or S2L. The hole pattern, the deepest screw and the plug depend on it. The A2M8 and A2M12 share one drawing, and so do the S2 and S2L. The sheets for A3, S1, S3, T1 and other models were not opened, so if the label says one of those, send a photo before anything is cut.

### RPLIDAR C1 (C1M1)

**How to tell:** The smallest of the group: a square base 55.6 mm wide with rounded corners and a small round head on top. The cable leaves from the middle of one edge.

**Watch out**

- Deepest screw: 4 mm into the C1. The plate thickness plus washer must leave at least 2 mm of an M2.5 × 6 screw outside the C1.
- The C1 is only supported by the newer ros2 branch of Slamtec's driver, which is not released yet. The ready-made Jazzy package does not know the C1.
- The scan plane must clear the front posts and front motors over the front 180°. They lie close to the ±90° rays (inferred), so check them in the CAD.
- The plane height of about 0.11 m comes from the plan; the built mule's model gives the final number.
- Open the data sheet with the button on Slamtec's page. Slamtec's file server refuses a PDF address that is pasted or linked from another site.
- The C1 draws 800 mA while it starts. Feed it 5 V from a regulator, not from the USB port of the Raspberry Pi, so it cannot pull the Pi down.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the C1 | 4 × M2.5, threaded, 4 mm deep, in the corners of a 43 × 43 mm square | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Deepest screw | 4 mm into the C1, or the parts inside are damaged | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Screws we plan | M2.5 × 6 (McMaster 91292A010) through a 3 mm plate: 3 mm go into the C1 | worked out |
| Holes in our plate | 4 × Ø2.9 on a 43 × 43 mm square | worked out |
| Plate | 3 mm aluminum, at the front center of the mule at floor-tile level, flush with the front frame; two 1/4-20 screws into 3136N405 hold it to the front cross member | worked out |
| Level | Within 1°. The C1's own scan plane can lean 0° to 1.5° | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Plug | XH2.54 5-pin plug on a short cable. Order: VCC, TX, RX, GND, and the fifth place is empty | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Wires | VCC red, TX yellow, RX green, GND black | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Data | Serial (TTL UART), 460800 bps. The signal pins take 0 to 3.5 V, so keep 5 V away from RX | [checked](https://www.slamtec.com/en/support/rplidar-c1) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 55.6 × 55.6 × 41.3 mm (base 23.1, head 18.2) | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Scan plane above the bottom of the C1 | 29.8 mm (the drawing's laser height) | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Scan plane above the floor on the mule | about 0.11 m, which is 18 mm under the top of the 127 mm box | worked out |
| Weight | 110 g | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Power | 5 V (4.8 to 5.2 V); 230 mA typical, 260 mA at most while scanning at 10 Hz; 800 mA while starting | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Range | 0.05 to 12 m on white objects, 0.05 to 6 m on black ones | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Scan rate | 10 Hz typical (8 to 12 Hz), 5,000 samples a second, 0.72° apart | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Water and dust | IP54 | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Zero angle | The zero angle points away from the cable. The angle grows clockwise, seen from the top. So mount it with the cable to the rear | [checked](https://www.slamtec.com/en/support/rplidar-c1) |
| Air temperature to work in | −10 to 40 °C | [checked](https://www.slamtec.com/en/support/rplidar-c1) |

**Drawing: Bottom of the C1: the face that touches the plate, cable at the bottom.** The four holes sit in the corners of a 43 mm square, centerd on the base. The base has rounded corners that the maker does not dimension, so the outline here is a plain square. The cable leaves from a notch in the bottom edge. The two small dots at the middle of the left and right edges are in the maker's drawing, but it gives no size for them.

**Files:** [RPLIDAR C1 data sheet v1.2, in the downloads on Slamtec's page](https://www.slamtec.com/en/support/rplidar-c1) (data sheet, opened 2026-12-25)

### RPLIDAR A1M8

**How to tell:** A pear-shaped base plate with a round head, and a separate round motor that hangs about 21 mm below the plate. It has two small plugs (3-pin and 4-pin), not one.

**Watch out**

- The holes are Ø3, so M3 screws do not fit. Use M2.5.
- The scan plane is 21 mm above the underside of the base plate, or 42 mm above the lowest point of the motor. On standoffs, with the motor at floor-tile level, the plane lands about 121 mm above the floor (plan figure: 79.4 + 42). With the motor sunk in a pocket it lands about 100 mm above the floor (79.4 + 21, inferred). Pick the pocket, so the plane stays under the top of the 127 mm box.
- The motor is powered separately from the scanner. Check the cable and the adapter board before you wire it.
- Open the data sheet with the button on Slamtec's page. Slamtec's file server refuses a PDF address that is pasted or linked from another site.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the A1M8 | 4 × Ø3, through the base plate (the drawing reads 4-Ø3): top pair 56 mm apart, bottom pair 40 mm apart, rows 70 mm apart | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Deepest screw | The data sheet gives no depth limit, because the holes go through. Use a screw that stays clear of the motor and head | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Screws we plan | M2.5, not M3, because the holes are Ø3. Use M2.5 nuts, or M2.5 × 22 standoffs on M2.5 inserts in the plate | worked out |
| Room below the plate | Only the motor hangs 21 mm below the plate's underside. The circuit board and its parts hang about 13.5 mm below it. Use standoffs of at least 22 mm, or cut a pocket in the mule plate | worked out |
| Level | Within 1°. The scan plane can lean ±1.5° | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Plugs | Two 1.25 mm plugs. Motor, 3-pin: 5V_MOTO, CTRL_MOTO, GND_MOTO. Scanner, 4-pin: GND, VCC_5V, RX, TX. This is the order in the drawing. The development kit has an adapter board; the batch version has none | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Data | Serial (TTL UART), 115200 bps. Use 3.3 V signals: the data sheet gives 0 to 5 V in one place and 2.9 to 3.5 V in another | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 96.74 mm long, head Ø70.04; 51 mm from the lowest point to the top of the head | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Scan plane above the lowest point | 42 mm (±0.2) | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Weight | 170 g | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Power | Scanner core 5 V (4.9 to 5.5 V): 300 to 350 mA working, 500 mA typical and 600 mA at most at start. The motor has its own 5 to 9 V supply, about 100 mA at 5 V | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Range | 0.15 to 12 m on white objects | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Scan rate | 5.5 Hz typical, up to 10 Hz; 8,000 samples a second | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Scan plane above the plate's underside | 21 mm (42 minus the 21 mm that the motor hangs down) | [worked out](https://www.slamtec.com/en/support/rplidar-a-series) |
| Air temperature to work in | 0 to 40 °C | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |

**Drawing: RPLIDAR A1M8 seen from the top: the four through holes in the base plate.** The maker gives the holes as 56 mm apart in the top pair and 40 mm apart in the bottom pair. The top pair is 28 mm above the center of the head, the bottom pair 42 mm below it, so the rows are 70 mm apart (the drawing's own numbers, tolerance ±0.05). The motor center is 45.5 mm below the head center. The origin here is the center of the four holes, which lies 7 mm below the head center (inferred). The pear-shaped plate edge is scaled from the drawing (inferred); only its 96.74 mm length is printed. The four holes are symmetric left to right, so the view from below is the same pattern.

**Files:** [RPLIDAR A1M8 data sheet v3.0, in the downloads on Slamtec's page](https://www.slamtec.com/en/support/rplidar-a-series) (data sheet, opened 2026-12-25), [RPLIDAR A1M8 2D drawing (PDF), in the downloads on Slamtec's page](https://www.slamtec.com/en/support/rplidar-a-series) (drawing, opened 2026-12-25)

### RPLIDAR A2M12

**How to tell:** A round base of Ø76 under a round head of Ø72.5 that is nearly as wide. The cable leaves the side of the base. The label says A2M12. It looks the same as the A2M8; the hole pattern is the same too.

**Watch out**

- Deepest screw: 4 mm into the unit. With a 3 mm plate use M3 × 6 at most.
- Start current is high: 1,500 mA at start and a spike up to 2,500 mA. A Raspberry Pi 4 gives at most 1.2 A in total to all its USB ports, so it cannot start this LiDAR. Feed 5 V from a regulator.
- The scan band is 6 mm tall. Keep the front 180° of it free, including the front posts and front motors.
- Open the data sheet with the button on Slamtec's page. Slamtec's file server refuses a PDF address that is pasted or linked from another site.
- Never feed more than 5.2 V: the maker says it may damage the scanner.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the unit | 4 × M3, threaded, 4 mm deep, on a circle of radius 29.5 mm, 45° away from the line through the Ø3 locating dimple (the drawing: 4 x M3 ↧4 EQS) | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Positions | A square of about 41.7 mm: the holes are at 20.86 mm left or right and 20.86 mm up or down from the center | worked out |
| Deepest screw | 4 mm into the unit, or the parts inside are damaged. Slamtec: "the 4 M3 screws in the bottom should be no longer than 4 mm" | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Screws we plan | M3 × 6 through a 3 mm plate: 3 mm go into the unit | worked out |
| Holes in our plate | 4 × Ø3.4 on the same square, plus an optional pin of at most 1 mm in a Ø3 hole for the dimple | worked out |
| Plate | 3 mm aluminum at the front center of the mule at floor-tile level, flush with the front frame; two 1/4-20 screws into 3136N405 | worked out |
| Level | Within 1°. The scan plane can lean ±1.5° | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Plug | XH2.54 5-pin plug. Order: VCC, TX, RX, GND, PWM | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Wires | 5 wires: VCC red, TX yellow, RX green, GND black, PWM blue (motor speed) | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Data | Serial (TTL UART), 256000 bps; signals up to 3.5 V | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Motor wire (PWM) | 0 to 5 V, 3.3 V typical, active high. It is pulled low inside, so the motor stands still until you drive this wire | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | Base Ø76, head Ø72.5, 41 mm tall | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Scan plane above the bottom | 31 mm (the drawing's dimension to the center of the 6 mm laser window) | [worked out](https://www.slamtec.com/en/support/rplidar-a-series) |
| Weight | 190 g | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Power | 5 V (4.9 to 5.2 V); 450 mA typical and 600 mA at most while scanning; 1,500 mA at start; spike up to 2,500 mA | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Range | 12 m on white objects, 10 m on black ones; closest 0.2 m | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Scan rate | 10 Hz typical (5 to 15 Hz), 16,000 samples a second | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |
| Zero angle | The zero angle points away from the cable. The angle grows clockwise, seen from the top. So mount it with the cable to the rear | [checked](https://www.slamtec.com/en/support/rplidar-a-series) |

**Drawing: Bottom of the A2M12: the face that touches the plate, cable on the left.** The four M3 holes sit on a circle of radius 29.5 mm, 45° away from the line that runs from the center through the Ø3 locating dimple and out to the cable on the other side. That makes a square about 41.7 mm on a side (inferred from the radius and the angle). The dimple is only 1 mm deep: a pin in the plate may be at most 1 mm tall, or leave it out. The cable leaves on the side opposite the dimple. Cover screws on a larger circle are in the drawing and are not drawn here.

**Files:** [RPLIDAR A2M12 data sheet v1.1, in the downloads on Slamtec's page](https://www.slamtec.com/en/support/rplidar-a-series) (data sheet, opened 2026-12-25)

### RPLIDAR A2M8

**How to tell:** The same look and the same size as the A2M12: a round base of Ø76 under a round head of Ø72.5. Only the label tells them apart, and the hole pattern is the same.

**Watch out**

- Deepest screw: 4 mm into the unit. With a 3 mm plate use M3 × 6 at most.
- Start current is high: up to 1,500 mA at start and a spike up to 2,500 mA. A Raspberry Pi 4 gives at most 1.2 A in total to all its USB ports, so feed 5 V from a regulator.
- The scan band is 6 mm tall. Keep the front 180° of it free, including the front posts and front motors.
- Open the data sheet with the button on Slamtec's page. Slamtec's file server refuses a PDF address that is pasted or linked from another site.
- Slamtec no longer makes the A2M8. Never feed it more than 5.2 V.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the unit | 4 × M3, threaded, 4 mm deep, on a circle of radius 29.5 mm, 45° away from the line through the locating dimple | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Positions | A square of about 41.7 mm: the holes are at 20.86 mm left or right and 20.86 mm up or down from the center | worked out |
| Deepest screw | 4 mm into the unit, or the parts inside are damaged. Slamtec: "the 4 M3 screws in the bottom should be no longer than 4 mm" | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Screws we plan | M3 × 6 through a 3 mm plate: 3 mm go into the unit | worked out |
| Holes in our plate | 4 × Ø3.4 on the same square, plus an optional pin of at most 1 mm in a Ø3 hole for the dimple | worked out |
| Plate | 3 mm aluminum at the front center of the mule at floor-tile level, flush with the front frame; two 1/4-20 screws into 3136N405 | worked out |
| Level | Within 1°. The scan plane can lean ±1.5° | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Plug | XH2.54 5-pin plug. Order: VCC, TX, RX, GND, PWM | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Wires | 5 wires: VCC red, TX yellow, RX green, GND black, PWM blue (motor speed) | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Data | Serial (TTL UART), 115200 bps; signals up to 3.5 V | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Motor wire (PWM) | 0 to 5 V, 3.3 V typical, active high. It is pulled low inside, so the motor stands still until you drive this wire | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | Base Ø76, head Ø72.5, 41 mm tall (the older v2.5 sheet says Ø75.7 and 40.8 mm) | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Scan plane above the bottom | 31 mm (the drawing's dimension to the center of the 6 mm laser window; the older v2.5 sheet says 30.8 mm) | [worked out](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Weight | 190 g | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Power | 5 V (4.9 to 5.2 V); 450 mA typical and 600 mA at most while scanning; up to 1,500 mA at start; spike up to 2,500 mA | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Scan rate | 10 Hz typical (5 to 15 Hz), about 8,000 samples a second | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Range | 0.2 to 12 m on white objects. The old A2M8-R3 reaches only 8 m | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |
| Zero angle | The zero angle points away from the cable. The angle grows clockwise, seen from the top. So mount it with the cable to the rear | [checked](https://www.slamtec.com/en/support/rplidar-a-series-legacy) |

**Drawing: Bottom of the A2M8: the face that touches the plate, cable on the left.** The four M3 holes sit on a circle of radius 29.5 mm, 45° away from the line that runs from the center through the Ø3 locating dimple and out to the cable on the other side. That makes a square about 41.7 mm on a side (inferred from the radius and the angle). The dimple is only 1 mm deep: a pin in the plate may be at most 1 mm tall, or leave it out. The cable leaves on the side opposite the dimple. Cover screws on a larger circle are in the drawing and are not drawn here. These are the numbers of data sheet v2.6. The older v2.5 gave Ø75.7 for the base; the holes are the same.

**Files:** [RPLIDAR A2M8 data sheet v2.6 (2021-04-02), in the downloads on Slamtec's page](https://www.slamtec.com/en/support/rplidar-a-series-legacy) (data sheet, opened 2026-12-25)

### RPLIDAR S2 (S2M1)

**How to tell:** A flat base 77 mm wide with cut corners under a round head. The cable leaves the middle of one edge. It looks the same as the S2L, so read the label.

**Watch out**

- Deepest screw: 4 mm into the unit. With a 3 mm plate use M3 × 6 at most.
- 1,500 mA at start is more than a Raspberry Pi 4 can give through USB (1.2 A in total). Feed 5 V from a regulator.
- The data sheet gives no height for the scan plane, so the mule's plane height is an estimate until you measure it.
- Open the data sheet with the button on Slamtec's page. Slamtec's file server refuses a PDF address that is pasted or linked from another site.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the unit | 4 × M3, threaded, 4 mm deep, in the corners of a 41.7 × 41.7 mm square | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Deepest screw | 4 mm into the unit, or the parts inside are damaged | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Screws we plan | M3 × 6 through a 3 mm plate: 3 mm go into the unit | worked out |
| Holes in our plate | 4 × Ø3.4 on a 41.7 × 41.7 mm square | worked out |
| Plate | 3 mm aluminum at the front center of the mule at floor-tile level, flush with the front frame; two 1/4-20 screws into 3136N405 | worked out |
| Level | Within 1°. The scan plane can lean 0° to 1.5° | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Plug | XH2.54 5-pin socket | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Wires | VCC red, TX yellow, RX green, GND black, NC blue (the maker advises grounding it) | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Data | Serial (TTL UART), 1,000,000 bps; signals up to 3.5 V | [checked](https://www.slamtec.com/en/support/rplidar-s2) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 77 × 77 mm (81 mm with the cable boss), 39.8 mm tall (base 20.8, head 19) | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Scan plane above the bottom | The maker gives no number: measure the center of the window with calipers. Expect about 30 mm, because the 2D drawing of the S2 shows an 18 mm window at the top of the head | measure it |
| Weight | 185 g | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Power | 5 V (4.9 to 5.2 V); 500 mA typical, 600 mA at most while scanning; 1,500 mA at start | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Range | 0.05 to 30 m on white objects (90 % reflectivity), 0.05 to 10 m on black ones (10 %) | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Scan rate | 10 Hz, 32,000 samples a second, 0.1125° apart | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Zero angle | The zero angle points away from the cable. The angle grows clockwise, seen from the top. So mount it with the cable to the rear | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Air temperature to work in | −10 to 50 °C | [checked](https://www.slamtec.com/en/support/rplidar-s2) |

**Drawing: Bottom of the S2 and S2L: the face that touches the plate, cable at the bottom.** The four holes sit in the corners of a 41.7 mm square, centerd on the base. The base is 77 mm wide and 77 mm tall, and 81 mm tall with the cable boss on the bottom edge. The real outline has cut corners that the maker does not dimension, so the outline here is a plain square. A small hole at the top edge and cover screws are in the maker's drawing and are not drawn.

**Files:** [RPLIDAR S2 data sheet v2.4, in the downloads on Slamtec's page](https://www.slamtec.com/en/support/rplidar-s2) (data sheet, opened 2026-12-25), [RPLIDAR S2 2D drawing (PDF), in the downloads on Slamtec's page](https://www.slamtec.com/en/support/rplidar-s2) (drawing, opened 2026-12-25)

### RPLIDAR S2L

**How to tell:** It looks the same as the S2: a flat base 77 mm wide with cut corners under a round head. Only the label tells them apart. The hole pattern is the same.

**Watch out**

- Deepest screw: 4 mm into the unit.
- 1,500 mA at start is more than a Raspberry Pi 4 can give through USB. Feed 5 V from a regulator.
- The S2L has the same body and holes as the S2, but it is not the same scanner: it sees less far (18 m, not 30 m), is less exact (±50 mm, not ±30 mm) and must not run below 0 °C.
- Open the data sheet with the button on Slamtec's page. Slamtec's file server refuses a PDF address that is pasted or linked from another site.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes in the unit | 4 × M3, threaded, 4 mm deep, in the corners of a 41.7 × 41.7 mm square. The S2L data sheet shows the same drawing as the S2 | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Deepest screw | 4 mm into the unit, or the parts inside are damaged (the data sheet note reads: the 4\*M3 screws in the bottom must not be deeper than 4 mm) | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Screws we plan | M3 × 6 through a 3 mm plate: 3 mm go into the unit | worked out |
| Holes in our plate | 4 × Ø3.4 on a 41.7 × 41.7 mm square | worked out |
| Plate | 3 mm aluminum at the front center of the mule at floor-tile level, flush with the front frame; two 1/4-20 screws into 3136N405 | worked out |
| Level | Within 1°. The scan plane can lean 0° to 1.5° | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Data | Serial (TTL UART), 1,000,000 bps | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Plug and wires | XH2.54 5-pin plug: VCC red, TX yellow, RX green, GND black, NC blue (the maker advises grounding it) | [checked](https://www.slamtec.com/en/support/rplidar-s2) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Size | 77 × 77 mm (81 mm with the cable boss), 39.8 mm tall (base 20.8, head 19) | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Scan plane above the bottom | The maker gives no number: measure the center of the window with calipers. Expect about 30 mm, because the 2D drawing of the S2 shows an 18 mm window at the top of the head | measure it |
| Weight | 185 g | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Power | 5 V (4.9 to 5.2 V); 500 mA typical, 600 mA at most while scanning; 1,500 mA at start | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Range | 0.05 to 18 m on white objects, 0.05 to 8 m on black ones | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Scan rate | 10 Hz, 32,000 samples a second, 0.1125° apart (the older v2.0 sheet says 0.12°) | [checked](https://www.slamtec.com/en/support/rplidar-s2) |
| Zero angle | The zero angle points away from the cable. The angle grows clockwise, seen from the top. So mount it with the cable to the rear | [worked out](https://www.slamtec.com/en/support/rplidar-s2) |
| Air temperature to work in | 0 to 50 °C | [checked](https://www.slamtec.com/en/support/rplidar-s2) |

**Drawing: Bottom of the S2 and S2L: the face that touches the plate, cable at the bottom.** The four holes sit in the corners of a 41.7 mm square, centerd on the base. The base is 77 mm wide and 77 mm tall, and 81 mm tall with the cable boss on the bottom edge. The real outline has cut corners that the maker does not dimension, so the outline here is a plain square. A small hole at the top edge and cover screws are in the maker's drawing and are not drawn.

**Files:** [RPLIDAR S2L data sheet v2.3 (2026-03-12), in the downloads on Slamtec's page](https://www.slamtec.com/en/support/rplidar-s2) (data sheet, opened 2026-12-25)

## Holybro Kakute H7 v1.5 flight controller with Tekko32 F4 Metal 4-in-1 ESC (65 A)

Two boards that bolt together in one stack. The Kakute H7 is the flight controller: it holds the drone steady and runs the flight software (PX4). The Tekko32 is the ESC (electronic speed controller): it takes power from the battery and drives all four motors, one channel per motor.

### Kakute H7 v1.5 on Tekko32 F4 Metal 65 A (shop number 31097)

**Watch out**

- Never swap plus and minus on the battery pads. Read the + and − on the board, and test with a meter before the first battery.
- The first pin of the VTX port carries 9 V. Never connect it to the Raspberry Pi. The Pi needs only T1, R1 and GND from that port.
- Before the first power-up, follow each wire of the 8-pin cable with a meter: VBAT must meet B+, GND must meet GND. A reversed cable puts battery voltage on a signal pin.
- On 6S the ESC needs the 1000 µF capacitor from the box. The maker's spec sheet says an extra capacitor is needed for 6S.
- The ESC needs air flow when it runs at high current. Put it in the wash of the propellers. Never close it in a box.
- The battery leads must be at least 12 AWG and well soldered. A weak joint heats up and fails in flight.
- Keep every metal part away from the ESC pads. Nothing metal may lie across them.
- Keep the USB-C port and the microSD slot of the flight controller free, so you can plug a cable in and pull the card out without taking the stack apart.
- The arrow on the flight controller must point to the front of the drone. The motion sensor sits on the board and must sit close to the center of gravity.
- The flight controller's 5 V regulator gives only 2 A. A Raspberry Pi 5 needs more, so the Pi has its own regulator.
- The flight controller has no CAN port and no compass. Sensors for it must use a UART or the I2C pad.
- The PX4 page for this board still names the old sensors (MPU6000, BMP280). The v1.5 has an ICM-42688-P and an SPA06. The firmware already detects them, but a bench start must confirm it.
- Do not mount the stack hard on the frame. The rubber grommets take out the vibration: the screws go through the grommets and nothing metal touches the board.
- The screws on top go into the nylon standoffs. Check that an M3 × 10 does not reach the bottom of its thread before it clamps the board.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Flight controller holes | 4 × Ø4 on a 30.5 × 30.5 mm square, for the Ø3 rubber grommets | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/overview) |
| ESC holes | 4 × Ø4.0 (the maker calls them M4) on a 30.5 × 30.5 mm square; 4 silicone M3 grommets come in the box | [checked](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) |
| How the stack is fastened | One stack, ESC at the bottom, flight controller on top. 4 × M3 heat-set inserts (McMaster 94459A140) in the body floor. M3 nylon standoffs 95783A055 (8 mm) and 95783A053 (6 mm) pass through the grommets. M3 × 10 screws on top. | worked out |
| Direction | The arrow on the flight controller points to the front of the drone | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/pinout) |
| Position | In the middle of the body, on the thrust axis, ESC in the air flow of the propellers | worked out |
| Height of the ESC | 5.95 mm over everything in the maker's 3D model: board 1.6 mm, parts 1.7 mm on one side and 2.65 mm on the other | [checked](https://2367252986-files.gitbook.io/~/files/v0/b/gitbook-x-prod.appspot.com/o/spaces%2FLIgtGDAvVGkCKGOJb1bR%2Fuploads%2FLYOTWedGJdoIhHzwbWvF%2Ftekko32-f4metal-65a_asm.stp?alt=media) |
| Height of the flight controller | 7.6 mm over everything in the maker's 3D model of the v1.3 board: board 1.6 mm, parts 3 mm above and 3 mm below. The v1.5 may differ, so measure it. | [worked out](https://2367252986-files.gitbook.io/~/files/v0/b/gitbook-x-prod.appspot.com/o/spaces%2FLIgtGDAvVGkCKGOJb1bR%2Fuploads%2FZIwniNS3hRam14bc8twB%2FKakute%20h7%20v1.3%2050a_stack.stp?alt=media) |
| Room for USB-C and microSD | USB-C opens at the right edge (arrow at the top). The microSD card comes out of the same edge, on the underside. Read from the maker's v1.3 pin map and 3D model; check on the v1.5. | [worked out](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/pinout) |
| Height of the stack | Not published for these two boards together. Measure the stack with its standoffs and leave 5 mm free above it. | measure it |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| ESC to flight controller | One 8-pin JST-SH 1 mm cable. Pin order on the ESC: VBAT, TLM, GND, CURRENT, M1, M2, M3, M4. The flight controller's ESC port 1 has the same order (B+, R7, GND, CURRENT, M1 to M4). | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/pinout) |
| Flight controller ESC port 2 | B+, R7, GND, NC, M5 to M8. The drone has 4 motors and uses port 1 only. | [worked out](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/pinout) |
| Motor pads on the ESC | Seen from the side with the motor pads, battery tab at the bottom: M4 top left, M3 bottom left, M2 top right, M1 bottom right | [checked](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) |
| Flight controller VTX port (6 pins) | 9V, GND, T1, R1, GND, R6. T1 and R1 are TELEM1. The first pin carries 9 V. | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/pinout) |
| Battery pads on the ESC | Same view: BAT+ at the left, BAT− at the right of the bottom tab. From the other side they swap, so read the + and − printed on the board. Leads at least 12 AWG, well soldered. | [checked](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) |
| Capacitor | 1000 µF 35 V from the box, needed for 6S. Solder it across the battery pads, plus leg to BAT+ and minus leg (the marked stripe) to BAT−. | [worked out](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) |
| Flight controller serial ports in PX4 (the flight software) | USART1 = TELEM1 (/dev/ttyS0), USART2 = TELEM2 (no solder pads), USART3 = debug console, UART4 = GPS1 (/dev/ttyS3), USART6 = RC (/dev/ttyS4), UART7 = ESC telemetry (/dev/ttyS5) | [checked](https://docs.px4.io/main/en/flight_controller/kakuteh7) |
| Planned links to the Raspberry Pi 5 | TELEM1 carries MAVLink (the flight messages): pins T1 and R1 in the 6-pin VTX port. UART4 carries uXRCE-DDS (the ROS 2 link): pads T4 and R4. | worked out |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Flight controller size and weight | 35 × 35 mm (36.9 mm over the round ears at the holes, from the v1.3 model), 8 g | [worked out](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/overview) |
| Flight controller processor | STM32H743, 480 MHz | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/overview) |
| Motion sensor and air-pressure sensor on v1.5 | ICM-42688-P and SPA06 (older versions had an MPU6000 and a BMP280) | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-version-difference) |
| Flight controller power input | 7 to 42 V | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/overview) |
| Flight controller built-in regulators (BEC) | 5 V, 2 A continuous (the pinout page allows only 1.5 A from the 5 V pads); 9 V, 3 A continuous | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/overview) |
| Flight controller serial ports and outputs | 6 UARTs, 9 PWM outputs (8 motor, 1 LED), 2 × 8-pin ESC ports, 1 × 6-pin VTX port, USB-C, microSD slot, I2C pad, no CAN port | [checked](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/overview) |
| ESC size and weight | 43 × 44 mm, 15.8 g | [checked](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) |
| ESC battery range | 4S to 6S LiPo. No output regulator (no BEC). | [checked](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) |
| ESC current | 65 A continuous per channel, 75 A burst | checked |
| ESC processor and control signal | F4 (M4 core) 108 MHz; PWM output up to 96 kHz; the board has a current sensor and a telemetry (TLM) line | [checked](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) |
| ESC firmware | Shop number 31097 is sold with AM32 (open firmware). The spec sheet still says BLHeli32. Which one is on the team's unit is not known. | measure it |
| Flight controller and ESC together | 23.8 g (8 g + 15.8 g), without cables and capacitor | [worked out](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/overview) |
| In the ESC box | 4 silicone M3 grommets, 1 capacitor 1000 µF 35 V, one 8-pin 1 mm cable 65 mm long, one 8-pin 1 mm cable 25 mm long | [checked](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) |

**Drawing: Kakute H7 v1.5 flight controller: mounting holes, seen from the component side (arrow side) with forward at the top.** The holes and the 35 mm size are the maker's numbers. The round ears around the holes (radius 3.18 mm) come from the maker's 3D model of the older v1.3 board, which has the same 4 × Ø4 holes 30.5 mm apart. The connector boxes are scaled from the maker's pin map, also of v1.3: they are inferred, so check them on the v1.5 board. In the v1.3 model the microSD socket sits on the underside and opens at the right edge, below ESC port 2.

**Drawing: Tekko32 F4 Metal 65 A ESC: mounting holes, seen from the side with the motor pads, battery tab at the bottom.** Outline and hole positions come from the maker's 3D model (STEP file, 2024-02-22) and match the spec sheet (43 × 44 mm, holes 30.5 × 30.5 mm). The outline is simplified: the real board is cut back around the mounting holes. The two Ø3 battery lead holes are for solder, not for screws. The hole pattern is the same from both sides. The 8-pin plug is on the other face, at the edge opposite the battery tab.

**Files:** [Kakute H7 v1: overview](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/overview) (data sheet, opened 2026-12-25), [Kakute H7: what changed in version 1.5](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-version-difference) (manual, opened 2026-12-25), [Kakute H7 v1: pinout and board map](https://docs.holybro.com/autopilot/kakute-h7-v1-v2-mini/kakute-h7-v1/pinout) (pinout, opened 2026-12-25), [Kakute H7 v1.3 with a 50 A ESC: 3D model (STEP; there is none for v1.5)](https://2367252986-files.gitbook.io/~/files/v0/b/gitbook-x-prod.appspot.com/o/spaces%2FLIgtGDAvVGkCKGOJb1bR%2Fuploads%2FZIwniNS3hRam14bc8twB%2FKakute%20h7%20v1.3%2050a_stack.stp?alt=media) (3D model, opened 2026-12-25), [Tekko32 F4 Metal 4in1 65A: spec sheet](https://cdn.shopify.com/s/files/1/1126/9610/files/Holybro_Tekko32_F4_Metal_4in1_65A_ESC_Spec.pdf) (data sheet, opened 2026-12-25), [Tekko32 F4 Metal 4in1 65A: 3D model (STEP)](https://2367252986-files.gitbook.io/~/files/v0/b/gitbook-x-prod.appspot.com/o/spaces%2FLIgtGDAvVGkCKGOJb1bR%2Fuploads%2FLYOTWedGJdoIhHzwbWvF%2Ftekko32-f4metal-65a_asm.stp?alt=media) (3D model, opened 2026-12-25), [PX4 page for the Kakute H7 (serial ports)](https://docs.px4.io/main/en/flight_controller/kakuteh7) (manual, opened 2026-12-25)

## Hobbywing XRotor 3115 motor

The brushless motor that turns one propeller of the drone. Four are on hand, one at the end of each arm. A brushless motor has no brushes: the ESC switches the current in three leads to spin it.

**Which one is it?** Read the label on the motor. It gives the KV, the number of revolutions per minute that the motor makes for each volt with no load. The maker sells the 3115 only as 900KV and 1050KV. The team's notes also say 1100KV, but Hobbywing lists no 3115 with 1100KV. The KV decides how much current the ESC must carry (the 1050KV is near the 65 A limit at full throttle), so it must be known before the throttle limit is set. The mounting holes are the same in every version.

### Hobbywing XRotor 3115 900KV (item 30418007)

**How to tell:** The sticker or the motor says 900KV. It weighs 125 g and the can is 32 mm tall.

**Watch out**

- The screw must stop short of the windings. The maker gives no thread depth, so measure it on a motor before you order screws.
- Do not cover or shroud the motor can. It is open and needs air to cool.
- Arms stay stiff: mount the motors hard on the arm, never on soft mounts.
- Keep the propeller disc (Ø229 mm for the 9-inch propeller) clear of the body, the antennas and the cameras.
- The thread covers only the top 8.5 mm of the 16 mm shaft. Measure the propeller hub: the flanged nut (6 mm tall) must reach the thread when the hub sits on the shaft. See the propeller card.
- The 3 leads leave the base sideways. The slot for them in the arm must let them pass without a sharp bend.
- At full throttle with a 9x5 propeller this motor draws 64 A, right at the 65 A limit of the Tekko32. Stay with 9x4 or 9x4.5.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Hole pattern in the base | 4 × M3 on a Ø19 mm circle, turned 45° from the axes (13.435 mm between neighboring holes) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Height of the base below the can | 8.2 mm (a reference size, in brackets on the drawing). The leads leave in this gap, just above the base face. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Screws in the accessory drawing | M3 × 0.5, 8 mm of thread (11 mm with the head), 2.5 mm hex key. The page does not say whether they are in the box. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Deepest screw | Not published, so measure it. In the drawing the base flange is about 3 mm thick and the windings start about 7 mm above the base face (scaled from the picture, not printed sizes). A screw that goes in more than the flange thickness points at the windings. On the bench, measure the flange and the gap behind it on one motor and write down the safe depth. | measure it |
| Holes in our arm pads (in the CAD) | 4 × Ø3.4, 6.0 mm deep, on the same Ø19 mm circle at 45°. Screws go up through the pad into the motor base. | worked out |
| Screw we plan | M3 × 10 (McMaster 91292A113): through the 6 mm pad, about 4 mm goes into the base. That is about 1 mm more than the flange is thick in the drawing, so check the depth on the motor first. Never use a longer screw. Medium threadlocker (Loctite 243) on the tip only. | worked out |
| Prop shaft | Ø5 shaft, 16 mm long, with an M5 × 0.8 thread on the top 8.5 mm. Flanged M5 nut, 6 mm tall, 7.8 mm across the flats. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Wire slot in the arm | At least 6 mm in our plan. That is too narrow if the sleeve around the 3 leads must lie in it: the drawing shows the sleeve about 7.5 mm wide (scaled from the picture). Measure the sleeve and make the slot wider than it. | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Leads | 3 × 16 AWG black silicone wire, 300 mm long, marked A, B and C | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Direction of rotation | The drawing marks C.C.W (counter-clockwise) with an arrow on the view from the shaft side. The real direction follows the order of the leads and the flight software settings. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| KV (rpm per volt, no load) | 900 | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Battery | 4S to 6S LiPo | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Weight | 125 g | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Size | Ø37.2 × 32 mm | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Stator slots and magnet poles | 12N14P | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Resistance between phases | 41 mΩ | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| No-load current | 2.0 A at 24 V | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Rated power | 300 W | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Maximum current | 81 A for 10 s (the maker's web page says 9 s; the data sheet says 10 s) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Maximum power | 1940 W for 9 s | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Maximum thrust | 5177 g per motor (HQ10x5x3 propeller, 6S, full throttle) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Propellers the maker lists for 6S | HQ9x4x3, HQ9x5x3, HQ10x4.5x3, HQ10x5x3 (our HQProp 9x4.5 is between the first two and is not tested by the maker) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Thrust and current, HQ9x4x3, 24 V (6S) | 40 %: 560 g, 3.3 A. 60 %: 1274 g, 11.9 A. 100 %: 3432 g, 41.8 A | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Thrust and current, HQ9x5x3, 24 V (6S) | 40 %: 784 g, 5.4 A. 60 %: 1736 g, 18.1 A. 100 %: 4279 g, 64.0 A | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Recommended ESC | Hobbywing XRotor FPV G2 65 A 4-in-1 (our Tekko32 is also a 65 A ESC) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |

**Drawing: Mounting side (the base, where the arm screws go in), seen from the base with the leads at the bottom.** The 4 holes are M3 threads on a Ø19 mm circle, turned 45° from the axes (the maker's drawing says 4-M3 EQS, Ø19, 45° EQS). The 13.435 mm square between neighboring holes is calculated from that (19 × cos 45° = 6.7175 mm each way). The hole diameter shown (3 mm) is the nominal M3 size, because the maker gives no tap-drill size. The maker gives no depth for the threads. The three leads leave the base at the bottom, between the two lower holes. The place of the leads is scaled from the picture, not a printed size. The base shape (a cross) is left out. The 900KV and 1050KV drawings are the same.

**Files:** [XRotor 3115 900KV: technical parameters and drawing](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) (data sheet, opened 2026-12-25), [XRotor 3115: product page (900KV and 1050KV)](https://www.hobbywing.com/en/products/xrotor3115) (shop page, opened 2026-12-25)

### Hobbywing XRotor 3115 1050KV (item 30418008)

**How to tell:** The sticker or the motor says 1050KV. It weighs 126 g (1 g more than the 900KV, so a kitchen scale cannot tell them apart) and the can is 32 mm tall.

**Watch out**

- The screw must stop short of the windings. The maker gives no thread depth, so measure it on a motor before you order screws.
- Do not cover or shroud the motor can. It is open and needs air to cool.
- Arms stay stiff: mount the motors hard on the arm, never on soft mounts.
- Keep the propeller disc (Ø229 mm for the 9-inch propeller) clear of the body, the antennas and the cameras.
- The thread covers only the top 8.5 mm of the 16 mm shaft. Measure the propeller hub: the flanged nut (6 mm tall) must reach the thread when the hub sits on the shaft. See the propeller card.
- The 3 leads leave the base sideways. The slot for them in the arm must let them pass without a sharp bend.
- At full throttle with the 9x4 propeller this motor draws 64.1 A, just under the 65 A continuous limit of the Tekko32. With the 8x4.5 propeller it draws 69.9 A, above that limit. Cap the throttle.
- The maker's table lists no HQ9x4.5x3 propeller for this motor. The maker says to keep full-throttle running time short: 30 s for the 8x4.5 and 44 s for the 9x4.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Hole pattern in the base | 4 × M3 on a Ø19 mm circle, turned 45° from the axes (13.435 mm between neighboring holes) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Height of the base below the can | 8.2 mm (a reference size, in brackets on the drawing). The leads leave in this gap, just above the base face. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Screws in the accessory drawing | M3 × 0.5, 8 mm of thread (11 mm with the head), 2.5 mm hex key. The page does not say whether they are in the box. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Deepest screw | Not published, so measure it. In the drawing the base flange is about 3 mm thick and the windings start about 7 mm above the base face (scaled from the picture, not printed sizes). A screw that goes in more than the flange thickness points at the windings. On the bench, measure the flange and the gap behind it on one motor and write down the safe depth. | measure it |
| Holes in our arm pads (in the CAD) | 4 × Ø3.4, 6.0 mm deep, on the same Ø19 mm circle at 45°. Screws go up through the pad into the motor base. | worked out |
| Screw we plan | M3 × 10 (McMaster 91292A113): through the 6 mm pad, about 4 mm goes into the base. That is about 1 mm more than the flange is thick in the drawing, so check the depth on the motor first. Never use a longer screw. Medium threadlocker (Loctite 243) on the tip only. | worked out |
| Prop shaft | Ø5 shaft, 16 mm long, with an M5 × 0.8 thread on the top 8.5 mm. Flanged M5 nut, 6 mm tall, 7.8 mm across the flats. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Wire slot in the arm | At least 6 mm in our plan. That is too narrow if the sleeve around the 3 leads must lie in it: the drawing shows the sleeve about 7.5 mm wide (scaled from the picture). Measure the sleeve and make the slot wider than it. | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Leads | 3 × 16 AWG black silicone wire, 300 mm long, marked A, B and C | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Direction of rotation | The drawing marks C.C.W (counter-clockwise) with an arrow on the view from the shaft side. The real direction follows the order of the leads and the flight software settings. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| KV (rpm per volt, no load) | 1050 | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Battery | 4S to 6S LiPo | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Weight | 126 g | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Size | Ø37.2 × 32 mm | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Stator slots and magnet poles | 12N14P | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Resistance between phases | 31 mΩ | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| No-load current | 2.8 A at 24 V | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Rated power | 416 W | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Maximum current | 70 A for 30 s | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Maximum power | 1675 W for 30 s | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Maximum thrust | 4420 g per motor (HQ9x4x3 propeller, 6S, full throttle) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Propellers the maker lists for 6S | HQ8x4.5x3, HQ9x4x3 | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Thrust and current, HQ9x4x3, 24 V (6S) | 40 %: 520 g, 4.4 A. 60 %: 1773 g, 18.3 A. 100 %: 4420 g, 64.1 A | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Thrust and current, HQ8x4.5x3, 24 V (6S) | 40 %: 808 g, 6.1 A. 60 %: 1843 g, 19.3 A. 100 %: 4370 g, 69.9 A | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |
| Recommended ESC | Hobbywing XRotor FPV G2 65 A 4-in-1 | [checked](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) |

**Drawing: Mounting side (the base, where the arm screws go in), seen from the base with the leads at the bottom.** The 4 holes are M3 threads on a Ø19 mm circle, turned 45° from the axes (the maker's drawing says 4-M3 EQS, Ø19, 45° EQS). The 13.435 mm square between neighboring holes is calculated from that (19 × cos 45° = 6.7175 mm each way). The hole diameter shown (3 mm) is the nominal M3 size, because the maker gives no tap-drill size. The maker gives no depth for the threads. The three leads leave the base at the bottom, between the two lower holes. The place of the leads is scaled from the picture, not a printed size. The base shape (a cross) is left out. The 900KV and 1050KV drawings are the same.

**Files:** [XRotor 3115 1050KV: technical parameters and drawing](https://www.hobbywing.com/en/uploads/file/20251117/127ab936db412e7ed5c1a50d197e2927.pdf) (data sheet, opened 2026-12-25), [XRotor 3115: product page (900KV and 1050KV)](https://www.hobbywing.com/en/products/xrotor3115) (shop page, opened 2026-12-25)

### Hobbywing RTF 3110 1150KV (a different, smaller motor)

**How to tell:** Only if the label does not say 900 or 1050. It weighs 88 g and the can is 27 mm tall (5 mm shorter than the 3115). Its leads are thinner (18 AWG, 250 mm). Hobbywing lists no 3115 with 1100KV; the nearest KV is this 3110 at 1150.

**Watch out**

- The screw must stop short of the windings. The maker gives no thread depth, so measure it on a motor before you order screws.
- Do not cover or shroud the motor can. It is open and needs air to cool.
- Arms stay stiff: mount the motors hard on the arm, never on soft mounts.
- Keep the propeller disc (Ø229 mm for the 9-inch propeller) clear of the body, the antennas and the cameras.
- The thread covers only the top 8.5 mm of the 16 mm shaft. Measure the propeller hub: the flanged nut (6 mm tall) must reach the thread when the hub sits on the shaft. See the propeller card.
- The 3 leads leave the base sideways. The slot for them in the arm must let them pass without a sharp bend.
- The 3110 has the same Ø19 mm, 4 × M3 base as the 3115, so the arm pads fit. Its can is 5 mm shorter, and it weighs 37 g less per motor, which moves the balance point of the drone.
- At full throttle it draws 69.1 A with the 9x4 propeller, above the 65 A continuous limit of the Tekko32. Cap the throttle.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Hole pattern in the base | 4 × M3 on a Ø19 mm circle, turned 45° from the axes (13.435 mm between neighboring holes) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Height of the base below the can | 8.2 mm (a reference size, in brackets on the drawing). The leads leave in this gap, just above the base face. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Screws in the accessory drawing | M3 × 0.5, 8 mm of thread (11 mm with the head), 2.5 mm hex key. The page does not say whether they are in the box. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Deepest screw | Not published, so measure it. In the drawing the base flange is about 3 mm thick and the windings start about 7 mm above the base face (scaled from the picture, not printed sizes). A screw that goes in more than the flange thickness points at the windings. On the bench, measure the flange and the gap behind it on one motor and write down the safe depth. | measure it |
| Holes in our arm pads (in the CAD) | 4 × Ø3.4, 6.0 mm deep, on the same Ø19 mm circle at 45°. Screws go up through the pad into the motor base. | worked out |
| Screw we plan | M3 × 10 (McMaster 91292A113): through the 6 mm pad, about 4 mm goes into the base. That is about 1 mm more than the flange is thick in the drawing, so check the depth on the motor first. Never use a longer screw. Medium threadlocker (Loctite 243) on the tip only. | worked out |
| Prop shaft | Ø5 shaft, 16 mm long, with an M5 × 0.8 thread on the top 8.5 mm. Flanged M5 nut, 6 mm tall, 7.9 mm across the flats. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Wire slot in the arm | At least 6 mm in our plan. That is too narrow if the sleeve around the 3 leads must lie in it: the drawing shows the sleeve about 8 mm wide (scaled from the picture). Measure the sleeve and make the slot wider than it. | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Leads | 3 × 18 AWG black silicone wire, 250 mm long, marked A, B and C | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Direction of rotation | The drawing marks C.C.W (counter-clockwise) with an arrow on the view from the shaft side. The real direction follows the order of the leads and the flight software settings. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| KV (rpm per volt, no load) | 1150 | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Battery | 4S to 6S LiPo | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Weight | 88 g | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Size | Ø37.2 × 27 mm | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Stator slots and magnet poles | 12N14P | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Resistance between phases | 45 mΩ | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| No-load current | 2.8 A at 24 V | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Rated power | 270 W | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Maximum current | 69 A for 6 s | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Maximum power | 1656 W for 6 s | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Maximum thrust | 4126 g per motor (HQ9x4x3 propeller, 6S, full throttle) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Propellers the maker lists for 6S | HQ8x4x3, HQ9x4x3 | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Thrust and current, HQ9x4x3, 24 V (6S) | 40 %: 785 g, 6.4 A. 60 %: 1748 g, 19.1 A. 100 %: 4126 g, 69.1 A | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |
| Recommended ESC | XRotor 65 A 4-in-1 6S Lite (RTF version) | [checked](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) |

**Drawing: Mounting side (the base, where the arm screws go in), seen from the base with the leads at the bottom.** The 4 holes are M3 threads on a Ø19 mm circle, turned 45° from the axes (the maker's drawing says 4-M3 EQS, Ø19, 45° EQS). The 13.435 mm square between neighboring holes is calculated from that (19 × cos 45° = 6.7175 mm each way). The hole diameter shown (3 mm) is the nominal M3 size, because the maker gives no tap-drill size. The maker gives no depth for the threads. The three leads leave the base at the bottom, between the two lower holes. The place of the leads is scaled from the picture, not a printed size. The base shape (a cross) is left out. The 3110 drawing shows the same Ø19 mm, 4 × M3 pattern as the 3115.

**Files:** [RTF 3110 1150KV: technical parameters and drawing](https://www.hobbywing.com/en/uploads/file/20251117/018016f3da22c5618192e41310b96662.pdf) (data sheet, opened 2026-12-25), [RTF 3110: product page (900KV and 1150KV)](https://www.hobbywing.com/en/products/rtf3110) (shop page, opened 2026-12-25)

## HQProp 9x4.5 propeller

The 9 inch propeller that turns on each of the four drone motors. It makes the lift. The team has one set on hand. The drone needs two that turn clockwise and two that turn counter-clockwise.

**Which one is it?** Count the blades and weigh one propeller. Two blades and about 9 g: the MR 9X4.5. Three blades and about 18 g: the MacroQuad 9X4.5X3. The team's notes fit neither fully: the noted 9.11 g is the two-blade prop, but the noted "nylon composite" is the maker's material for the three-blade one. The hub thickness, the adapter ring, the weight and the thrust depend on it.

### HQProp MR 9X4.5 (CCW) and MR 9X4.5R (CW), two blades

**How to tell:** Two blades, a hub Ø16 mm and 8.5 mm thick, and a set of adapter rings. The maker gives 9.11 g for one prop. Read the print on the blade or hub: 9X4.5, with an R for the clockwise one.

**Watch out**

- The nut needs at least 4 mm of thread inside it. The hub is 8.5 mm thick, which leaves 7.5 mm of thread above it. A washer thicker than 3.5 mm would leave too little.
- Each prop must match the way its motor turns, which the ESC setting decides. A clockwise prop on a motor that turns counter-clockwise pushes the drone down. Mark the motors and props with the same color.
- Do not mix this prop with the three-blade MacroQuad 9X4.5X3 on one drone. The hub, the weight and the thrust are different. The motor maker's thrust and flight-time numbers are for three-blade props, not for this one.
- The motor maker's drawing shows a plain flanged nut with no locking ring, and the same M5 × 0.8 thread for the motor. Check that all four nuts are tight before every flight.
- Check each prop for cracks and balance it before the first flight. A bent or chipped prop shakes the flight controller's sensor.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| How it is fastened | Slides over the motor shaft, held by one flanged M5 nut. No screws, no holes in the plate. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Motor shaft | Ø5 mm, 16 mm long, with an M5 × 0.8 thread over its top 8.5 mm | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Nut | Flanged M5 × 0.8 nut, 6 mm tall with its flange, 7.8 mm across the flats | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Adapter ring for this shaft | The 5 mm ring. The maker supplies 6, 5, 4 and 3 mm rings. | [worked out](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) |
| Hub thickness against the thread | Thread starts 16 − 8.5 = 7.5 mm above the motor bell. The hub is 8.5 mm thick, so it covers the first 1 mm of thread. 7.5 mm of thread is left above the hub for a 6 mm nut. | [worked out](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Free space around the prop | Keep the whole disc Ø228.6 mm free, and at least 15 mm more from each blade tip to the body, the cameras and the other props. The drone has no propeller guards. | worked out |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Blades | 2 | [checked](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) |
| Diameter and pitch | 9 in × 4.5 in, which is 228.6 mm × 114.3 mm. Pitch is how far the prop would move forward in one turn. | [checked](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) |
| Hub diameter | 16 mm | [checked](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) |
| Hub thickness | 8.5 mm | [checked](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) |
| Adapter rings supplied | 6, 5, 4 and 3 mm | [checked](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) |
| Hole in the hub before a ring goes in | Measure it with calipers. The maker lists "Shaft: 9.5/8/6 mm" and does not explain the three numbers. A shop lists a 6 mm center hole, so the hole may have steps that end at 6 mm. | [measure it](https://www.readymaderc.com/products/details/86718-hqprop-9x4-5-cw-multirotor-pusher-propeller) |
| Mass of one prop | 9.11 g | [checked](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) |
| Material | Carbon fibre composite (the maker's words). The team's notes say nylon composite, so check which prop is on hand. | [checked](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) |
| Direction | Seen from above, the model without R turns counter-clockwise (CCW) and the model with R (9X4.5R) turns clockwise (CW). A quadcopter needs two of each. | [checked](https://www.hqprop.com/multi-rotor-pusher-prop-9x45rcw-p0153.html) |
| Thrust of this prop on the Hobbywing XRotor 3115 motor | Not published. The motor maker tested only three-blade props. Measure one motor with this prop on a 6S battery. | measure it |

**Drawing: Hub, seen from the top, with the 5 mm adapter ring in the bore.** The hub has no screw holes. One nut on the motor shaft holds it. The hub diameter is the maker's. The Ø5 hole is what is left with the 5 mm adapter ring in place; the bare hole is larger, so measure it.

**Drawing: Disc the blades sweep, seen from above (keep this free).** The blades are not drawn: the maker publishes no blade outline. The big circle is the space they sweep, worked out from the maker's 9 inch diameter. The drone has no propeller guards, so nothing may stand inside it.

**Files:** [HQProp MR 9X4.5 (CCW), maker's product page](https://www.hqprop.com/multi-rotor-prop-9x45ccw-p0297.html) (shop page, opened 2026-12-25), [HQProp MR 9X4.5R (CW), maker's product page](https://www.hqprop.com/multi-rotor-pusher-prop-9x45rcw-p0153.html) (shop page, opened 2026-12-25), [Hobbywing XRotor 3115 900KV data sheet (shaft and nut drawing on the last page)](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) (data sheet, opened 2026-12-25), [HQProp 9x4.5 CW at ReadyMadeRC (lists the 6 mm center hole)](https://www.readymaderc.com/products/details/86718-hqprop-9x4-5-cw-multirotor-pusher-propeller) (shop page, opened 2026-12-25)

### HQProp MacroQuad 9X4.5X3 (CCW) and 9X4.5X3R (CW), three blades

**How to tell:** Three blades, a hub Ø17.5 mm and 9.7 mm thick, a plain 5 mm hole and no adapter rings. The maker gives 18.4 g for one prop.

**Watch out**

- Do not put a washer under the nut. The hub leaves 6.3 mm of thread for the 6 mm nut, so there is almost no spare.
- Each prop must match the way its motor turns, which the ESC setting decides. A clockwise prop on a motor that turns counter-clockwise pushes the drone down. Mark the motors and props with the same color.
- The motor maker's drawing shows a plain flanged nut with no locking ring, and the same M5 × 0.8 thread for the motor. Check that all four nuts are tight before every flight.
- Do not mix this prop with the two-blade MR 9X4.5 on one drone.
- Check each prop for cracks and balance it before the first flight. A bent or chipped prop shakes the flight controller's sensor.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| How it is fastened | Slides over the motor shaft, held by one flanged M5 nut. No screws, no holes in the plate. | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Motor shaft | Ø5 mm, 16 mm long, with an M5 × 0.8 thread over its top 8.5 mm | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Nut | Flanged M5 × 0.8 nut, 6 mm tall with its flange, 7.8 mm across the flats | [checked](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Adapter ring for this shaft | None. The hole is already 5 mm. | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) |
| Hub thickness against the thread | The thread starts 16 − 8.5 = 7.5 mm above the motor bell. The hub is 9.7 mm thick, so 16 − 9.7 = 6.3 mm of thread is left above it for a 6 mm nut. | [worked out](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |
| Free space around the prop | Keep the whole disc Ø228.6 mm free, and at least 15 mm more from each blade tip to the body, the cameras and the other props. The drone has no propeller guards. | worked out |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Blades | 3 | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) |
| Diameter and pitch | 9 in × 4.5 in, which is 228.6 mm × 114.3 mm. Pitch is how far the prop would move forward in one turn. | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) |
| Hub diameter | 17.5 mm | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) |
| Hub thickness | 9.7 mm | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) |
| Hole in the hub | 5 mm | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) |
| Mass of one prop | 18.4 g. Four weigh 73.6 g, about 37 g more than four of the two-blade prop. | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) |
| Material | Glass fibre reinforced nylon | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) |
| Direction | Seen from above, 9X4.5X3 turns counter-clockwise (CCW) and 9X4.5X3R turns clockwise (CW). A quadcopter needs two of each. | [checked](https://www.hqprop.com/hq-macroquad-prop-9x45x3rcw-black-glass-fiber-reinforced-nylon-p0348.html) |
| Thrust of this prop on the Hobbywing XRotor 3115 motor | Not published for the 4.5 inch pitch. On 24 V at full throttle the motor maker measured 3432 g with a three-blade 9x4 and 4279 g with a three-blade 9x5. Measure one motor with this prop. | [measure it](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) |

**Drawing: Hub, seen from the top.** The hub has no screw holes. One nut on the motor shaft holds it. The hub is drawn as a plain circle.

**Drawing: Disc the blades sweep, seen from above (keep this free).** The blades are not drawn: the maker publishes no blade outline. The big circle is the space they sweep, worked out from the maker's 9 inch diameter. The drone has no propeller guards, so nothing may stand inside it.

**Files:** [HQProp MacroQuad 9X4.5X3, set of 2 CCW and 2 CW, maker's product page](https://www.hqprop.com/hq-macroquad-prop-9x45x3ccw-black-glass-fiber-reinforced-nylon-p0347.html) (shop page, opened 2026-12-25), [HQProp MacroQuad 9X4.5X3R (CW), maker's product page](https://www.hqprop.com/hq-macroquad-prop-9x45x3rcw-black-glass-fiber-reinforced-nylon-p0348.html) (shop page, opened 2026-12-25), [Hobbywing XRotor 3115 900KV data sheet (shaft and nut drawing on the last page)](https://www.hobbywing.com/en/uploads/file/20251117/d033a5d81f23ba27cb86ab0c6b29bc31.pdf) (data sheet, opened 2026-12-25)

## Ovonic 6S 6000 mAh LiPo battery, XT90

The lithium-polymer (LiPo) battery pack that powers the drone: six cells in a row, 22.2 V, 6000 mAh. The team has one 50C pack on hand and plans two 100C packs more, so the drone can swap packs by hand.

**Which one is it?** Read the C rating printed on the pack label: 50C is the pack on hand, 100C is the pack to buy. The size and the mass differ, so the tray must fit the real packs. Also read the plug: plain XT90 or XT90 with an anti-spark part.

### Ovonic 6S 6000 mAh 50C, XT90 (on hand, 1 pack)

**How to tell:** The label says 50C. It measures about 150 × 50 × 47 mm and weighs 757 g.

**Watch out**

- Every size has ±5 mm on the maker's page, so this pack can be 55 mm wide and then fills the 55 mm tray with no gap. Measure the real pack with calipers before the tray is printed.
- There are no screw holes. If the straps loosen, the pack slides and the drone's balance point moves. The straps and the non-slip pad are part of the design.
- The XT90 is plain, so a small spark jumps when it is plugged in. That is normal on multirotors. Plug in with the drone disarmed and keep hands clear of the propellers. For bench work, take the propellers off.
- Charge only with a balance charger and stop at 4.2 V per cell. Put the pack in a LiPo bag while it charges.
- The tray has to clear the arm-bolt nuts inside the body. In the present CAD a 54 mm tall pack stands about 15 mm above the top plate (an estimate from the CAD). Check that the cover still closes.
- The shop page says "600mAh" in its package line. That is a typing mistake: its specification line and the label in the maker's picture both say 6000 mAh.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| How it is held | No screws. The pack lies in a tray inside the body and two hook-and-loop straps, 20 mm wide, hold it down. A non-slip pad lies under it. | worked out |
| Tray, inside size | At least 163 × 55 × 54 mm, or the measured pack plus 2 mm. This takes the largest pack of both types: 158 + 5 mm long, 50 + 5 mm wide, 52 + 2 mm high. | worked out |
| Strap slots in the tray | 2 slots, 22 × 3 mm each, for the 20 mm straps | worked out |
| Tray fastening to the body | 4 × M3 heat-set inserts (McMaster 94459A140, hole Ø4.0 × 6.7 mm deep) | worked out |
| Slide for the balance point | The pack must be able to move ±20 mm along its length, so the center of mass can be set over the center of the four motors. A closed tray 163 mm long does not allow this. Leave the ends open, or make the tray itself slide. | worked out |
| Which end faces the electronics | The wire end faces the ESC, and the XT90 stays reachable by hand so the pack can be swapped without tools. | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Power plug | XT90, on the pack's red and black leads | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Balance plug | JST-XHR-7P: 7 pins for the 6 cells. The balance charger uses it to read and level each cell. | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Current the XT90 plug can carry | About 40 to 45 A without a break. This comes from shops and a forum; no maker's sheet was found. The plug sets the limit, not the C rating of the pack. | guess |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Cells and capacity | 6S1P (six cells in a row), 6000 mAh | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Voltage | 22.2 V nominal. A full cell reads 4.2 V, so a full pack reads 25.2 V. | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Empty voltage | 18 V for the pack, which is 3.0 V per cell. Land well before this. The plan uses only 80 % of the capacity. | worked out |
| Energy | 133.2 Wh (printed on the pack's label in the maker's picture) | [checked](https://us.ovonicshop.com/cdn/shop/files/6000-50c-6s_3.jpg?v=1744957777) |
| Discharge rate | 50C continuous, 100C burst. C means a multiple of the capacity: 50C of 6 Ah is 300 A. | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Size, length × width × height | 150 × 50 × 47 mm, each ±5 mm | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Mass | 757 g, ±20 g | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Case | Soft pouch | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Plug | XT90, plain (not anti-spark) | [checked](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) |
| Length and wire size of the leads | The maker does not publish them. Measure both leads with a ruler. | measure it |

**Drawing: Top view of the pack. Wires leave at the left short end..** The pack has no screw holes. The small block at the left only marks the side the leads leave; it is not to scale, because the maker gives no lead length. The maker allows ±5 mm on each size. The outer 163 × 55 rectangle is our own tray size (it is the same for both packs); it is not a maker figure.

**Drawing: End view, seen from the wire side.** The pack is a soft pouch. It swells with age, so the tray is bigger than the pack. The pack is drawn in the middle; the straps pass over its top and under its bottom. The 55 × 54 mm rectangle is our own tray size, not a maker's figure.

**Files:** [Ovonic 6S 6000 mAh 50C XT90, maker's shop page (sizes, mass, plugs)](https://us.ovonicshop.com/products/ovonic-6s-lipo-battery-6000mah-6s1p-50c-22-2v-rc-lipo-battery-with-xt90-plug-for-fpv-long-range-drone-cinelifter-rc-airplane-quadcopter-helicopter-car-truck-boat-hobby) (shop page, opened 2026-12-25), [Maker's product-details picture: 150 × 50 × 47 mm, 757 g, plugs](https://us.ovonicshop.com/cdn/shop/files/6000-50c-6s_3.jpg?v=1744957777) (drawing, opened 2026-12-25)

### Ovonic 6S 6000 mAh 100C, XT90 (to buy, 2 packs)

**How to tell:** The label says 100C. It measures about 158 × 46 × 52 mm and weighs 817 g.

**Watch out**

- This pack is 8 mm longer, 5 mm taller and 4 mm narrower than the 50C pack, and 60 g heavier. Check the weight budget and the balance point with it, not only with the 50C pack.
- Length is ±5 mm: the longest pack is 163 mm. The tray inside length of 163 mm leaves no spare room. Measure the pack you receive.
- The pack is 52 mm ±2 high, so up to 54 mm. The tray needs at least 54 mm inside.
- The maker's page does not say whether the plug is plain or anti-spark. Read it on the pack.
- Charge only with a balance charger and stop at 4.2 V per cell. Put the pack in a LiPo bag while it charges.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| How it is held | No screws. The pack lies in a tray inside the body and two hook-and-loop straps, 20 mm wide, hold it down. A non-slip pad lies under it. | worked out |
| Tray, inside size | At least 163 × 55 × 54 mm, or the measured pack plus 2 mm. This takes the largest pack of both types: 158 + 5 mm long, 50 + 5 mm wide, 52 + 2 mm high. | worked out |
| Strap slots in the tray | 2 slots, 22 × 3 mm each, for the 20 mm straps | worked out |
| Tray fastening to the body | 4 × M3 heat-set inserts (McMaster 94459A140, hole Ø4.0 × 6.7 mm deep) | worked out |
| Slide for the balance point | The pack must be able to move ±20 mm along its length, so the center of mass can be set over the center of the four motors. A closed tray 163 mm long does not allow this. Leave the ends open, or make the tray itself slide. | worked out |
| Which end faces the electronics | The wire end faces the ESC, and the XT90 stays reachable by hand so the pack can be swapped without tools. | worked out |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Power plug | XT90, on the pack's red and black leads | [checked](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) |
| Balance plug | JST-XHR-7P: 7 pins for the 6 cells. The balance charger uses it to read and level each cell. | [checked](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) |
| Current the XT90 plug can carry | About 40 to 45 A without a break. This comes from shops and a forum; no maker's sheet was found. The plug sets the limit, not the C rating of the pack. | guess |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Cells and capacity | 6S1P, 6000 mAh | [checked](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) |
| Voltage | 22.2 V nominal; 25.2 V full (6 × 4.2 V) | [worked out](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) |
| Empty voltage | 18 V for the pack, which is 3.0 V per cell. Land well before this. The plan uses only 80 % of the capacity. | worked out |
| Discharge rate | 100C continuous, 200C burst | [checked](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) |
| Size, length × width × height | 158 mm (±5) × 46 mm (±2) × 52 mm (±2) | [checked](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) |
| Mass | 817 g, ±20 g. That is 60 g more than the 50C pack. | [checked](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) |
| Plug | XT90 for power, JST-XHR-7P for balancing | [checked](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) |
| Length and wire size of the leads | The maker does not publish them. Measure both leads with a ruler. | measure it |

**Drawing: Top view of the pack. Wires leave at the left short end..** The pack has no screw holes. The small block at the left only marks the side the leads leave; it is not to scale, because the maker gives no lead length. The maker allows ±5 mm on the length and ±2 mm on the width and the height. The outer 163 × 55 rectangle is our own tray size (it is the same for both packs); it is not a maker figure. The marker reaches past the tray because the leads need an opening in that end.

**Drawing: End view, seen from the wire side.** The pack is a soft pouch. It swells with age, so the tray is bigger than the pack. The pack is drawn in the middle; the straps pass over its top and under its bottom. The 55 × 54 mm rectangle is our own tray size, not a maker's figure.

**Files:** [Ovonic 6S 6000 mAh 100C XT90, maker's shop page (sizes, mass, plugs)](https://us.ovonicshop.com/products/ovonic-100c-6s-6000mah-lipo-battery-xt90) (shop page, opened 2026-12-25)

## E-S Motor 42PG-775 planetary gear motor with encoder

A brushed 24 V DC motor with a planetary gearbox (a set of small gears inside a Ø42 mm housing that trades speed for torque, 92 turns of the motor for one turn of the output shaft) and a Hall encoder (a magnet and sensors that count the turns). One motor turns one wheel of the rover or the mule. Shop name: RobotShop RM-ESMO-0CK.

**Which one is it?** The maker's sheet covers eleven gear ratios, and the length of the gearbox changes with the ratio. The shop calls ours 42PG-775-92-EN, where 92 is the ratio. Look for that number on each motor. If there is no label, measure the gearbox: it must be 53.5 ± 0.5 mm long. That length also fits the ratios 49, 67 and 125, so check the speed too: 90 RPM at 24 V without load.

### 42PG-775-92-EN (1:92, 24 V)

**Watch out**

- Do not use a screw longer than plate thickness + 4.5 mm. The holes are only 5 mm deep.
- Do not carry the wheel on the Ø8 mm shaft itself. The side load of a wheel is too high for the shaft and the gearbox bearings, whose limits are not published. The design puts the wheel on a separate axle with two bearings and joins it to the motor with a coupling.
- A stalled motor draws 24.5 A. One MDD20A channel is rated for 20 A continuous, so a blocked wheel must be stopped quickly.
- The sheet is not to scale. Measure the real motor face with calipers on one motor before the plates are cut: the boss, the four holes, the shaft and the flat.
- The encoder count is unclear (15 or 17 pulses per turn). Do not put a number into the firmware before it is measured.
- The encoder board and its magnet are open at the back of the motor. Cover them against metal chips, keep the plugs and cable clear of the frame, and keep the encoder cable away from the motor power wires.
- Do not loosen the four socket-head screws at the top, bottom, left and right of the face. They hold the gearbox together. The motor mounts with the four plain M4 holes between them.
- Do not feed the encoder from 5 V while its signals go straight to the Pico 2. The signals may then rise to 5 V, and the design is made for 3.3 V.
- The Ø26.1 mm plate hole holds the boss with only about 0.1 mm of play, so the ±0.5 mm slots cannot shift the motor. Settle this before the plate is cut: a larger hole with slots, or the tight hole with shims at the bearings.

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Mounting holes | 4 × M4 thread in the motor face, 5 mm deep, on a Ø35 mm circle | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Boss (pilot) | Ø26 mm (tolerance 0 to −0.05), 2 mm high, in the middle of the face | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Gearbox diameter | Ø42 ± 0.2 mm | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Output shaft | Ø8 mm (0 to −0.03) with one flat: 7 mm across the flat (0 to −0.10), flat 12 mm long, shaft 22 ± 0.5 mm long counted from the face | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Plate hole for the boss | Ø26.1 mm, so the Ø26 boss slips in with 0.1 mm to spare | worked out |
| Slots for the four screws in the plate | Slots 4.5 mm wide that let each screw move ±0.5 mm (5.5 mm long in all), meant for lining the motor up with the axle bearings. See the warning about the Ø26.1 mm hole below. | worked out |
| Screw | M4 × 10 mm, class 12.9 (McMaster 91290A144) through a 6 to 6.35 mm plate, with Loctite 243 on the thread | worked out |
| Longest screw allowed | Plate thickness + 4.5 mm. A longer screw hits the bottom of the 5 mm hole and cannot clamp the plate. | worked out |
| Space behind the face | At least Ø42 × 135.5 mm (gearbox 53.5 + motor can 66.5 + encoder 15.5), plus room for the sleeve on the can and for the plugs and wires at the back. The left and right motor of one axle line share the space, so check that they do not touch. | worked out |
| Plate load | The plate must hold the stall torque of about 32 N·m at the output | worked out |
| Sleeve round the motor can | The maker draws it wider than the Ø42 can but gives no size. Measure its diameter before you design a clamp or a close cover. | measure it |
| Heads of the gearbox's own four screws | The drawing does not say whether they stand out from the mounting face. Check with a straight edge. If they do, the plate needs pockets for them. | measure it |
| Room behind the encoder for plugs and wires | Both plugs go in from the back. Plug them in and measure how far they and the bent wires reach past the encoder. | measure it |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Motor power plug | VH3.96, 2 pins | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Encoder plug | XH2.54, 4 pins. The board is marked GND, C1, C2, VCC in this order along the plug. C1 is signal A and C2 is signal B. | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Special note from the maker | The power supply must give more than 10 A. A lithium battery should be a power type, preferably 25C. | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Encoder supply in our design | 3.3 V from the Pico 2, because the Pico reads the two signals directly | worked out |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Supply voltage | 24 V (the sheet also lists a 12 V version; ours is the 24 V one) | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Gear ratio | 1:92, 3 stages | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| No-load speed at 24 V | 90 RPM | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| No-load current | 700 mA or less | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Rated load | 60 kg·cm. The sheet prints 6 N·m, and 60 kg·cm is 5.88 N·m. | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Speed at rated load | 80 RPM | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Current at rated load | 5 A or less | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Stall current | 24.5 A | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Maximum power | 150 W | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Output torque when the motor stalls | About 32 N·m, worked out from the current. The maker does not publish a stall torque or a gearbox limit. | worked out |
| Gearbox length (face to motor can) | 53.5 ± 0.5 mm at 1:92 | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Motor can | Ø42.0 ± 0.3 × 66.5 ± 0.3 mm | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Encoder length behind the motor can | 15.5 mm, a reference value. The photo shows an open board with a magnet disc, without a cover. | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Length from the shaft tip to the back of the encoder | About 157.5 mm (22 + 53.5 + 66.5 + 15.5), without plugs | worked out |
| Encoder: type | Hall sensors with a 34-pole magnet, two square-wave outputs in AB phase (quadrature) | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Encoder: supply | 3.3 V or 5 V DC | [checked](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) |
| Encoder: pulses per turn of the motor shaft | The sheet contradicts itself. Its encoder table says 17 PPR (pulses per turn), which fits the 34-pole magnet. Its 12 V table gives 1380 signals per output turn at 1:92, which is 15 × 92; 17 would give 1564. The 24 V table has no such line. The shop page says 15 PPR. Turn one output shaft by hand and count. | measure it |
| Weight | Not in the sheet. Weigh one motor. | measure it |
| Which wire polarity turns the output clockwise | The sheet marks a plus and a minus and the words CW/CCW, but does not say which is which. Test with the wheels off the ground. | measure it |

**Drawing: Mounting face, seen from the shaft side.** Use the four plain M4 holes, which sit on a Ø35 circle at 45°. The four larger rings are the gearbox's own socket-head screws; the maker gives no size or place for them, so they are scaled from the picture. The hole spacing 24.75 mm is worked out from Ø35. The shaft turns, so its flat can point anywhere.

**Drawing: Side view, shaft to the left (origin at the middle of the mounting face).** Lengths are from the maker's drawing and table (53.5 is the gearbox length at 1:92). The maker's drawing is not to scale. It shows a sleeve round the motor can that is a little wider than Ø42 and has no size, and an open encoder board at the back; both are left out here. The 22 mm shaft length starts at the mounting face, so the shaft sticks out about 20 mm past the boss. The total of 135.5 mm behind the face is 53.5 + 66.5 + 15.5, without the plugs and wires that go in from behind.

**Files:** [E-S Motor 42PG-775-EN drawing and specification table](https://cdn.robotshop.com/rbm/a00a7635-653b-4220-aac9-b0c23c5c5e2c/6/6e4c492f-b375-4b8d-85e5-3274ff7c9b32/6cee6b6f_42PG-775-EN.pdf) (drawing, opened 2026-12-25), [RobotShop RM-ESMO-0CK product page](https://www.robotshop.com/products/e-s-motor-42mm-high-torque-planetary-gear-motor-w-encoder-24v-90rpm) (shop page, opened 2026-12-25)

## Cytron MDD20A motor driver

A motor driver is a board that takes a weak control signal from a small computer and switches the large current that a motor needs. The MDD20A drives two brushed DC motors, one per channel, and each ground robot has two of them (one for the left wheels, one for the right wheels).

### MDD20A

**Watch out**

- Reversed battery polarity destroys the board at once. Use a keyed connector, such as the XT90 on the battery, and check VB+ and VB− with a meter before the first power-up.
- 30 V is an absolute maximum, and a motor that brakes can push energy back into the supply and raise the voltage. A full 6S battery is 25.2 V, which leaves 4.8 V of room.
- The data sheet does not say what the board does when a PWM or DIR pin floats, and 1.5 V already counts as high. Put a pull-down on each PWM input and keep the signal leads short.
- The test buttons run a motor at full speed and bypass every software stop. Cover or recess them, and bench-test with the wheels off the ground.
- A stalled 24 V gear motor draws 24.5 A, which is above the 20 A continuous rating of one channel. The driver's own limit is about 62 A when cool, so it will not protect the motor. Do not hold a stall.
- The board has no heat sink, and its current limit drops as it warms (about 62 A at 25 °C, about 20 A at 125 °C). Leave open air above it, and do not box it in.
- Leave room for a screwdriver at both long edges, because the power and motor terminals are on one edge and the signal terminal is on the other.
- A Raspberry Pi 5 or Pi 4 cannot drive the PWM safely, because Linux has no real-time loop. The design uses a Pico 2 with short leads (under 150 mm).

**Mounting**

| Size | Value | How sure |
| --- | --- | --- |
| Holes | 4 × Ø3.0 mm, through, on a rectangle of 73.66 × 83.82 mm | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Board outline | 78.74 × 88.90 mm | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Distance from hole center to the board edge | 2.54 mm on all sides | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Screws | 4 × M2.5 × 6 mm (McMaster 91292A010) into 10 mm aluminum standoffs 98952A107 | worked out |
| Insert in the printed tray under each standoff | M2.5 heat-set insert 94459A768 | worked out |
| Why M2.5 and not M3 | An M3 screw needs a Ø3.2 mm clearance hole. The board holes are Ø3.0 mm, so an M3 screw may bind. | worked out |
| Height of the board with its terminals | Nobody published it. Measure one board and write the number here. | measure it |
| Clearance above the board | The research asks for at least 15 mm of free air above the MOSFETs. This is a guess, not a maker's number. Check it with the temperature on the bench. | measure it |

**Plugs and power**

| Size | Value | How sure |
| --- | --- | --- |
| Power input terminal | VB+ (positive) and VB− (negative): the third and fourth of the six screw terminals on the long left edge of the drawing. The order from the top is M1A, M1B, VB+, VB−, M2A, M2B. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Motor 1 terminal | M1A and M1B. Swapping the two wires reverses the motor. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Motor 2 terminal | M2A and M2B. Swapping the two wires reverses the motor. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Signal terminal, six positions | From the top of the board: DIR1, PWM1, DIR2, PWM2, GND, GND (Figure 2). One GND wire to the controller is enough in the maker's wiring picture (Figure 3). | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| PWM low | Both outputs go low and the motor brakes (data sheet truth table). The direction input does not matter then. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| PWM high, DIR low | Output A high, output B low: the motor turns one way. The data sheet calls it forward, but the real direction depends on how the motor wires are connected. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| PWM high, DIR high | Output A low, output B high: the motor turns the other way. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Test buttons | Two per channel (M1A, M1B, M2A, M2B). A pressed button runs that motor at full speed and ignores the software. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| LEDs | Power LED, one motor status LED per output, one error LED and one overcurrent (OC) LED per channel | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Pull-down on each PWM input (our design) | 4.7 kΩ to GND, so a floating pin cannot start a motor | worked out |
| Screw terminal wire size and screw size | The data sheet does not give them. Check on one board before cutting wires. The design uses 14 AWG for the battery feed. | measure it |

**Other numbers**

| Size | Value | How sure |
| --- | --- | --- |
| Power input voltage | 6 to 30 V. The data sheet calls 30 V an absolute maximum. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Continuous motor current | 20 A per channel | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Peak motor current | 60 A per channel, set by the overcurrent circuit at room temperature (25 to 30 °C) | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Current limit when the board gets hot | About 62 A at 25 °C, falling to about 20 A at 125 °C (read from the graph, Figure 4) | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Logic input voltage, PWM and DIR | Low: 0 to 0.8 V. High: 1.5 to 15 V. A 3.3 V output from a Raspberry Pi Pico 2 is enough. (15 V is the absolute maximum.) | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| PWM frequency | DC to 20 kHz as standard. 20 to 40 kHz is allowed, but then the continuous current is lower. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Channels | 2, one motor each | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Protection | Overcurrent limit that depends on temperature, and shutdown when the supply voltage is too low. The error LED lights during that shutdown or after a hardware fault. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Missing protection | No protection against reversed battery polarity. The data sheet lists no overvoltage protection either. | [checked](https://www.farnell.com/datasheets/4726006.pdf) |
| Weight | Not in the data sheet. Weigh one board. | measure it |
| Fuse on each driver (our design) | 25 A ATO blade fuse per driver, 14 AWG feed | worked out |

**Drawing: Board seen from above (the side with the terminals), screws go in from this side.** Outline, four holes and their spacing are from the maker's Figure 2. The terminal blocks and the test buttons are drawn only roughly, scaled from the picture; the data sheet gives no sizes for them. Each hole is 2.54 mm from the nearest two edges, worked out from the sizes.

**Files:** [Cytron MDD20A datasheet, Rev 1.0, July 2020 (Farnell copy)](https://www.farnell.com/datasheets/4726006.pdf) (data sheet, opened 2026-12-25), [Cytron MDD20A datasheet, same Rev 1.0 (Kamami copy)](https://download.kamami.pl/p587223-MDD20A%20Datasheet.pdf) (data sheet, opened 2026-12-25)
