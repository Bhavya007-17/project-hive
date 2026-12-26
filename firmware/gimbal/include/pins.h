// Every pin of the Pico 2 on the drone's gimbal. First proposal: the owner of this folder may change it
// until the wiring drawing is done. After that, change both in one pull request.
#pragma once
#include <cstdint>

namespace pins {

constexpr uint8_t kSensorSda = 4;  // motion sensor BNO085, I2C
constexpr uint8_t kSensorScl = 5;
constexpr uint8_t kSensorReady = 6;
constexpr uint8_t kSensorReset = 7;
constexpr uint8_t kServoRoll = 14;  // both servos on one PWM block, so they share the pulse rate
constexpr uint8_t kServoPitch = 15;

}  // namespace pins
