// The rules, in plain C++ without a board call, so a laptop can test them.
#pragma once
#include <cstdint>

namespace rules {

constexpr uint32_t kCommandTimeoutMs = 200;

/// True when the last command is too old: stop the steps and lock. Also right when the millisecond counter starts again at zero.
bool command_too_old(uint32_t now_ms, uint32_t last_command_ms);

}  // namespace rules
