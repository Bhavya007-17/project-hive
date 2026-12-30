"""The right answers of the fixed test (`hive_common.model_check`), so that a pretended service can pass it."""

import json

from hive_common import model_check
from hive_common.model_check import test_steps
from hive_common.model_wire import chat_body

from .pretend_campus import Reply

RIGHT = {
    "decide": [{"tool": "wait", "object": ""}, {"tool": "pick", "object": "box_17"}, {"tool": "ask", "object": ""}],
    "look": [{"place": "not_there"}, {"place": "right"}, {"place": "not_there"}],
    "veto": [{"yes_score": s, "no_below": 0.2, "yes_from": 0.7} for s in (0.9, 0.9, 0.1)],
    "done_judge": [{"verdict": "unsure"}, {"verdict": "contradicted"}, {"verdict": "unsure"}],
    "planner": [{"disposition": "reject", "robot": "", "words": "test"},
                {"disposition": "plan", "robot": "rover-01", "words": "The rover picks it up."},
                {"disposition": "clarify", "robot": "", "words": "Which box?"}],
    "cloud_perception": [{"found": False, "x": 0, "y": 0}, {"found": True, "x": 48, "y": 52.5}, {"found": False, "x": 0, "y": 0}],
    "code_reader": [{"found": False, "value": "", "quote": ""}, {"found": True, "value": "4", "quote": "WHEELS = 4"},
                    {"found": False, "value": "", "quote": ""}],
    "code_checker": [{"verdict": "not_in_code"}, {"verdict": "contradicted"}, {"verdict": "not_in_code"}],
    "prompt_writer": [{"text": "test", "missing": ""}, {"text": "You drive at most 0.6 m/s.", "missing": ""},
                      {"text": "", "missing": "weight"}],
}


def passing(body: dict) -> Reply | None:
    """The answer of a model that passes the fixed test. None when the question is not one of its steps."""
    if "questions" in body:  # the veto, which answers with a number
        if body["questions"]["check"]["instructions"] not in [step.question for step in model_check._TESTS["veto"].steps]:
            return None
        return Reply(score=0.1 if body["images"] == [model_check._png(None)] else 0.9)
    asked = json.dumps(body["messages"])
    for job, answers in RIGHT.items():
        for ask, answer in zip(test_steps(job), answers, strict=True):
            if job != "veto" and json.dumps(chat_body("m", ask, None)["messages"]) == asked:
                return Reply(json.dumps(answer))
    return None
