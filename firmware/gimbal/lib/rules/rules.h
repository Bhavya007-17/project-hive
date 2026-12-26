// The rules, in plain C++ without a board call, so a laptop can test them.
#pragma once
#include <cstdint>

namespace rules {

constexpr uint32_t kSensorTimeoutMs = 200;

/// True when the sensor is silent: both servos go to the middle. Also right when the millisecond counter starts again at zero.
bool sensor_silent(uint32_t now_ms, uint32_t last_reading_ms);

}  // namespace rules
