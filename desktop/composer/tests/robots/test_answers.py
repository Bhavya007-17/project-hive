"""The right answers are right: every line they name says what they say. Without the clones only the form is checked."""

import re
import subprocess

import pytest
from hive_common import pages

from .answers import CLONES, KINDS, all_answers

ANSWERS = all_answers()


def ids(answers):
    return answers.robot


def _constant(path, value):
    """The name of the C++ constant that holds this value, in the header of the same name."""
    for header in path.parents[1].glob(f"include/*/{path.stem}.hpp"):
        if found := re.search(rf'const char (\w+)\[\] = "{re.escape(value)}";', header.read_text("utf-8")):
            return found[1]
    return None


@pytest.mark.parametrize("answers", ANSWERS, ids=ids)
def test_the_form(answers):
    assert re.fullmatch("[0-9a-f]{40}", answers.commit)
    rows = answers.facts + answers.unclear
    assert rows and all(row.kind in KINDS and 1 <= row.first <= row.last and row.last - row.first < 40 for row in rows)
    places = [(row.kind, row.name, row.file, row.first) for row in rows]
    assert len(set(places)) == len(places)
    for part in answers.complete:
        assert set(part["kinds"]) <= KINDS


@pytest.mark.parametrize("answers", ANSWERS, ids=ids)
def test_every_line_says_what_the_answer_says(answers):
    folder = CLONES / answers.repo
    if not folder.is_dir():
        pytest.skip(f"{folder} is not there: the lines of {answers.robot} were NOT checked")
    head = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    assert head.stdout.strip() == answers.commit
    for row in answers.facts + answers.unclear:
        text = (folder / row.file).read_text("utf-8").splitlines()
        cited = "\n".join(text[row.first - 1:row.last])
        assert row.last <= len(text), row
        words = [row.name.rsplit(".", 1)[-1] if row.kind == "param_value" else row.name]
        if row.kind == "launch_node":
            words = row.name.split("/") + [str(row.value)]
        if row.kind in {"publisher", "subscriber", "service_server", "service_client", "action_server", "action_client"}:
            words.append(str(row.value).rsplit("/", 1)[-1])
            package = str(row.value).split("/")[0]
            assert package in "\n".join(text), (row, "the package of the type is not in the file")
        elif row.kind in {"param_value", "joint", "controller", "package", "remap"}:
            words.append({True: "true", False: "false"}.get(row.value, str(row.value)) if isinstance(row.value, bool) else str(row.value))
        if row.name not in cited and row.kind == "publisher" and (constant := _constant(folder / row.file, row.name)):
            words[0] = constant
        for word in words:
            assert word in cited, (row, word, cited)
        if row.kind in {"parameter", "launch_value"} and row.value not in ("", None):
            assert str(row.value).lower() in cited.lower().replace(row.name.lower(), "", 1), (row, cited)
        if row.limits:
            line = text[row.limits["line"] - 1]
            for name in ("lower", "upper", "velocity", "effort"):
                found = float(re.search(rf'{name}="([^"]+)"', line)[1])
                assert found == row.limits[name], (row, name)


@pytest.mark.parametrize("answers", ANSWERS, ids=ids)
def test_a_wide_text_search_finds_nothing_the_answers_miss(answers):
    """The search knows no grammar and also hits comments, so a hit must be an answer or a line that is commented out."""
    folder = CLONES / answers.repo
    if not folder.is_dir():
        pytest.skip(f"{folder} is not there: {answers.robot} was NOT searched")
    calls = {"publisher": r"create_publisher|image_transport::\w*create|GenericPublisher|create_generic_pub",
             "subscriber": r"create_subscription|message_filters::Subscriber<|create_generic_sub",
             "service_server": r"create_service\b", "service_client": r"create_client\b",
             "action_server": r"rclcpp_action::create_server|\bActionServer\(",
             "parameter": r"declare_parameter\b"}
    known = [(row.file, row.first, row.last) for row in answers.facts + answers.unclear]
    missed = []
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if not path.is_file() or ".git/" in name:
            continue
        kinds = [kind for kind in calls if answers.covers(kind, name)]
        content = path.read_bytes()
        if not kinds or b"\0" in content:
            continue
        for number, line in enumerate(content.decode("utf-8", "replace").splitlines(), 1):
            said = line.strip()
            if said.startswith(("//", "#", "*")):
                continue
            for kind in kinds:
                if re.search(calls[kind], line) and not any(f == name and a <= number <= b for f, a, b in known):
                    missed.append((kind, name, number, said[:80]))
    assert missed == []


@pytest.mark.parametrize("robot, folder, counts", [
    ("bunker", "bunker_base", {"publisher": 2, "subscriber": 1, "parameter": 7}),
    ("jpl_rover", "ROS/osr_control", {"publisher": 9, "subscriber": 8, "service_client": 1, "parameter": 45}),
    ("so101", "", {"joint": 8}),
])
def test_the_counts_of_task_s3(robot, folder, counts):
    """The numbers of site/data/tasks.json s3, counted by somebody else. The two methods have to agree."""
    answers = next(one for one in ANSWERS if one.robot == robot)
    rows = [row.kind for row in answers.facts + answers.unclear if row.file.startswith(folder)]
    assert {kind: rows.count(kind) for kind in counts} == counts


@pytest.mark.parametrize("answers", all_answers(), ids=lambda one: one.robot)
def test_the_grants_name_skills_of_the_format_and_say_why_not(answers):
    skills = pages.values("package:skill")
    assert set(answers.should_grant) | set(answers.may_grant) | set(answers.not_granted) - {"*"} <= set(skills)
    assert not set(answers.should_grant) & set(answers.may_grant)
    assert all(answers.why_not(skill) for skill in skills)
