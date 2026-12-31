"""What the service hands to the program that reads a robot, what it takes back, and the check of what came back."""

from dataclasses import dataclass, field

from hive_common import pages

from .. import shapes
from .guard import without_value
from .store import BUNDLE, GRAPH, PACKAGE, PLAN

UNTESTED = ("granted_pending_test", "blocked")  # the only states that a skill can have before the first review


@dataclass(frozen=True)
class Order:
    """One reading. It starts from the files again and takes in what the person said so far."""

    run_id: str
    robot_id: str
    version: int  # every bundle of a run has the same one
    intake: dict  # hive.intake/v1
    parent_version: int | None = None
    setup_id: str = ""  # what a person picked
    answers: tuple[dict, ...] = ()  # question (as it stood in the bundle), answer, choice, by, at
    margins: tuple[dict, ...] = ()  # as in hive.review_decision/v1, with by and at


@dataclass(frozen=True)
class Setups:
    """The files hold several setups. A person picks one."""

    setups: tuple[dict, ...]  # setup_id and title, as in hive.onboarding_run/v1


@dataclass(frozen=True)
class Built:
    package: dict
    graph: dict
    plan: dict
    bundle: dict
    matches: dict = field(repr=False)  # the shape `matches`: it says whether drafts were used


class NotRead(Exception):
    """The reading stopped. The text is one sentence for the person, without a secret and without robot code."""


def check(built: Built, order: Order) -> Built:
    """Only a package that belongs to this order, made from approved bricks, goes on to a person. NotRead with the first error."""
    try:
        shapes.check("matches", built.matches)
        for page, message in ((PACKAGE, built.package), (GRAPH, built.graph), (PLAN, built.plan), (BUNDLE, built.bundle)):
            pages.check(message, page)
    except ValueError as error:
        raise NotRead(f"The Composer built something that does not fit its format: {without_value(str(error))}") from error
    if built.matches["drafts"]:
        raise NotRead("The package was made with bricks that no person has approved, so nobody may review it.")
    wrong = next(_differences(built, order), None)
    if wrong:
        raise NotRead(f"The files that the Composer built do not belong together: {wrong}.")
    return built


def _differences(built: Built, order: Order):
    package, graph, plan, bundle = built.package, built.graph, built.plan, built.bundle
    for name, message in (("package", package), ("graph", graph), ("plan", plan), ("bundle", bundle)):
        for field_name in ("run_id", "robot_id", "version"):
            if field_name in message and message[field_name] != getattr(order, field_name):
                yield f"the {name} has another {field_name}"
        own = f"{name}_hash"
        if own in message and message[own] != hash_of(message, own):
            yield f"the {own} is not the hash of the {name}"
        if name != "bundle" and bundle[own] != hash_of(message, own):
            yield f"the bundle names another {name}"
    if package.get("parent_version") != order.parent_version:
        yield "the package has another parent version"
    if len({one["item_id"] for one in bundle["questions"]}) != len(bundle["questions"]):
        yield "two questions have the same number"
    if package["calibrated"] or any(one["state"] not in UNTESTED for one in package["skills"]):
        yield "the package claims a test or a measurement, and none has run"
    found = {one[key] for one in package["inputs"] for key in ("content_hash", "commit") if key in one}
    if not {one.get("content_hash") or one["commit"] for one in order.intake["inputs"]} <= found:
        yield "the package does not name every file that was handed in"


def hash_of(message: dict, own: str) -> str:
    """The hash of a message without the field that holds it."""
    return shapes.content_hash({key: value for key, value in message.items() if key != own})
