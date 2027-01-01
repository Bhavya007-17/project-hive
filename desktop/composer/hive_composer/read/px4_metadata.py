"""Writes the parameter table of one PX4 release from a clone of it. The names, units and ranges are PX4's (BSD-3-Clause).

    python -m hive_composer.read.px4_metadata ~/composer-work/repos/PX4__PX4-Autopilot 1.18.0
"""

import json
import subprocess
import sys
from pathlib import Path

import yaml

TABLES = Path(__file__).parent / "px4"
KEPT = ("type", "unit", "min", "max")


def table(clone: Path) -> dict:
    found = {}
    for path in sorted((clone / "src").rglob("*.yaml")):
        data = yaml.safe_load(path.read_text("utf-8", errors="replace"))
        if not isinstance(data, dict):
            continue
        for driver in data.get("serial_config") or []:  # PX4 makes the setting for the port itself, in Tools/serial
            label = driver.get("label", data.get("module_name", ""))
            for number in range(driver.get("num_instances", 1)):
                name = driver["port_config_param"]["name"].replace("${i}", str(number))
                found[name] = {"type": "enum", "short": f"Serial Configuration for {label}"[:120]}
        groups = data.get("parameters")
        for group in groups if isinstance(groups, list) else []:
            for name, about in (group.get("definitions") or {}).items():
                entry = {key: about[key] for key in KEPT if key in about}
                entry["short"] = str((about.get("description") or {}).get("short", ""))[:120]
                for number in range(about.get("instance_start", 0),
                                    about.get("instance_start", 0) + about.get("num_instances", 1)):
                    found[name.replace("${i}", str(number))] = entry
    return found


def main() -> None:
    clone, version = Path(sys.argv[1]), sys.argv[2]
    commit = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(clone), "rev-parse", "HEAD"], check=True,
                            capture_output=True, text=True).stdout.strip()
    about = {"from": "https://github.com/PX4/PX4-Autopilot", "commit": commit, "license": "BSD-3-Clause",
             "copyright": "PX4 Development Team", "version": version, "parameters": table(clone)}
    TABLES.mkdir(exist_ok=True)
    (TABLES / f"v{version}.json").write_text(json.dumps(about, sort_keys=True, separators=(",", ":")) + "\n", "utf-8")
    print(f"{len(about['parameters'])} parameters of {version} at {commit}")


if __name__ == "__main__":
    main()
