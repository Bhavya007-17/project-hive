"""Stands for the program that reads a robot: it builds the made-up files of made.py from the order in the folder of the run.

With a file `slow` beside the runs it waits and writes down that it was told to end."""

import json
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hive_composer.service import reading
from hive_composer.service.work import Order
from service import made

folder = Path(sys.argv[1])
order = Order(**json.loads((folder / "order.json").read_text("utf-8")))
out = folder / "out"


def told(number, frame):
    (folder / "told").write_text("to end", "utf-8")
    sys.exit(143)


signal.signal(signal.SIGTERM, told)
if (folder.parent / "slow").exists():
    (folder / "waits").touch()
    time.sleep(60)
if order.robot_id == "crash-01":
    raise ValueError("a mistake")
if order.robot_id == "stop-01":
    (out / reading.SAID).write_text("The repository cannot be reached.\n", "utf-8")
    sys.exit(reading.STOPPED)
if not order.setup_id:
    (out / reading.SETUPS).write_text(json.dumps(made.SETUPS.setups), "utf-8")
else:
    built = made.built(order)
    for part, name in reading.FILES.items():
        (out / name).write_text(json.dumps(getattr(built, part)), "utf-8")
