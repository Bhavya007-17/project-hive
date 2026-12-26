#include "rules.h"

namespace rules {

bool command_too_old(uint32_t now_ms, uint32_t last_command_ms) { return now_ms - last_command_ms > kCommandTimeoutMs; }

}  // namespace rules
