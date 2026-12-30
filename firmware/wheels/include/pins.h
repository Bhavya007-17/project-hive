// Every pin of the Pico 2 in the rover and in the mule. The wiring drawings use this same table:
// change a pin here and in both drawings, in one pull request.
#pragma once
#include <cstdint>

namespace pins {

// Order of the wheels everywhere: front left, front right, rear left, rear right.
constexpr uint8_t kMotorPwm[4] = {8, 12, 14, 16};
constexpr uint8_t kMotorDir[4] = {9, 13, 15, 17};
constexpr uint8_t kEncoderA[4] = {2, 6, 10, 20};
constexpr uint8_t kEncoderB[4] = {3, 7, 11, 21};

constexpr uint8_t kSensorSda = 4;       // motion sensor, I2C
constexpr uint8_t kSensorScl = 5;
constexpr uint8_t kStopLoopOpen = 18;   // high: the red button is pressed or its wire is broken

}  // namespace pins
