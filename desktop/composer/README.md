# Composer

Takes a robot's code and turns it into a description of the robot: sensors, actuators, limits and skills. Every fact names the file and line it came from. What it cannot prove goes into a gap report. A person approves the result.

- **Address:** 127.0.0.1:8789.
- **Pages:** [`../../contracts/onboarding/`](../../contracts/onboarding/) and [`../../contracts/package/`](../../contracts/package/).
- **Starts from:** [tree-sitter](https://github.com/tree-sitter/tree-sitter) 0.27 (MIT) with its grammars for C++ and Python, [lxml](https://github.com/lxml/lxml) 6.2.1 (BSD-3-Clause), [PyYAML](https://github.com/yaml/pyyaml) 6.0.5 (MIT).

## Rules

- It never invents a skill. A robot that looks like a known one does not inherit what that one can do.
- The robot's code is untrusted. It is read, never run outside the sandbox, and secrets are removed before anything is stored.

## Test

`uv run pytest desktop/composer`.
