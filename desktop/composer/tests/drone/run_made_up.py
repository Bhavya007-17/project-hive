"""One command for the made-up PX4 1.18.0 drone: its code and its parameter file are made up, no drone or simulator gave them.

    BETTERLEAKS=<program> python desktop/composer/tests/drone/run_made_up.py <empty folder>

It runs compose with draft bricks (nobody approved them yet), so the service would refuse the package. out/ holds the files.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hive_composer import compose
from hive_composer.service import reading, work
from robots import made_up

NETWORK = {
    "drone-01": {"host_name": "drone-01.hive.lan", "ip": "10.42.0.20", "ros_domain_id": 20, "ros_distro": "jazzy"}
}

folder = Path(sys.argv[1])
uploads = folder / "uploads"
uploads.mkdir(parents=True, exist_ok=True)
message = made_up.message("gray_camera_drone", uploads)
settings = compose.Settings(
    Path(os.environ["BETTERLEAKS"]), NETWORK, drafts=True, uploads=uploads, fetcher=made_up.fetcher
)
try:
    built, extra = compose.compose(work.Order("made-up-drone", "drone-01", 1, message), folder / "work", settings)
except work.NotRead as stopped:
    print(stopped, file=sys.stderr)
    sys.exit(reading.STOPPED)
compose.write(folder / "out", built, extra)
print(f"{built.package['body']} {built.package['package_hash']} -> {folder / 'out'}")
