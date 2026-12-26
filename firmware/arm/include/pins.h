// Every pin of the Teensy 4.1 on the rover's arm. The rover's wiring drawing uses this same table:
// change a pin here and in the drawing, in one pull request. No pin takes more than 3.3 V.
#pragma once
#include <cstdint>

namespace pins {

// Order of the joints everywhere: J1 turret, J2 shoulder, J3 elbow.
constexpr uint8_t kStep[3] = {0, 2, 4};
constexpr uint8_t kDirection[3] = {1, 3, 5};
constexpr uint8_t kAngleSelect[3] = {8, 9, 10};  // angle sensors AS5048A on SPI: 11 out, 12 in, 13 clock
constexpr uint8_t kEndSwitch[3][2] = {{26, 27}, {28, 29}, {30, 31}};
constexpr uint8_t kStopContact = 39;             // open: stop

}  // namespace pins
