"""Stands for the program that reads a robot, for a run of the app by hand: the made-up files of the service's tests.

Unlike the reader of those tests it asks a question only until a person has answered, so that the app can get to Approve.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hive_composer.service import reading
from hive_composer.service.work import Order
from service import made

folder = Path(sys.argv[1])
order = Order(**json.loads((folder / "order.json").read_text("utf-8")))
out = folder / "out"

if not order.setup_id:
    (out / reading.SETUPS).write_text(json.dumps(made.SETUPS.setups), "utf-8")
else:
    answered = {one["question"]["item_id"] for one in order.answers}
    built = made.built(order, questions=[one for one in made.QUESTIONS if one["item_id"] not in answered])
    for part, name in reading.FILES.items():
        (out / name).write_text(json.dumps(getattr(built, part)), "utf-8")
