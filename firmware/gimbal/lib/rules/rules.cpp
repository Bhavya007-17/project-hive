#include "rules.h"

namespace rules {

bool sensor_silent(uint32_t now_ms, uint32_t last_reading_ms) { return now_ms - last_reading_ms > kSensorTimeoutMs; }

}  // namespace rules
