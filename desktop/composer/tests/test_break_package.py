"""Two rows with one id in a package. Whoever looks a limit or a skill up by its id finds one of them, nobody knows which."""

import copy
import json
from pathlib import Path

import pytest
from hive_composer.outputs import agent_package

EXAMPLE = Path(__file__).parents[3] / "contracts/package/examples/package--rover-01.json"
NOT_HANDED = ("schema", "package_hash", "calibrated", "motion_card", "worked_examples", "body_prompt")


@pytest.mark.parametrize(
    "part, other",
    [
        ("limits", {"max": 5.0}),
        ("facts", {"value": 9.9}),
        ("skills", {"state": "blocked"}),
        ("streams", {"topic": "/other"}),
        ("parts", {}),
    ],
)
def test_two_rows_with_one_id_are_refused(part, other):
    package = json.loads(EXAMPLE.read_text("utf-8"))
    given = {key: copy.deepcopy(value) for key, value in package.items() if key not in NOT_HANDED}
    given[part].append(copy.deepcopy(given[part][0]) | other)
    with pytest.raises(agent_package.BadPackage, match="twice"):
        agent_package.build(**given)
