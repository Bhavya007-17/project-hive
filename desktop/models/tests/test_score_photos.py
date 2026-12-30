"""The photo folder is read strictly, and the counts are right. The pictures here are drawn, not photos."""

import json
import sys

import pytest

from hive_models import score_photos
from hive_models.pretend_campus import PRETEND_KEY, PretendCampus, Reply
from hive_models.scenes import mule_view
from hive_models.score_photos import BadLabels, read_folder, summary

SCENES = {"a.png": "held", "b.png": "beside", "c.png": "gone", "d.png": "on_deck"}
HEAD = "file,check,worked,goal,thing,place"
GOOD = f"""{HEAD}
a.png,grasp,yes,,a box,
b.png,grasp,no,,a box,
c.png,placing,no,,a wooden block,the shelf
d.png,done,yes,"The box is on the deck, and nobody moves.",,
"""


@pytest.fixture
def folder(tmp_path):
    for seed, (name, where) in enumerate(SCENES.items()):
        (tmp_path / name).write_bytes(mule_view(where, seed).png())
    (tmp_path / "text.png").write_text("not a picture")
    (tmp_path / "labels.csv").write_text(GOOD, "utf-8")
    return tmp_path


def test_a_good_folder(folder):
    photos = read_folder(folder)
    assert [(photo.file, photo.check, photo.worked) for photo in photos] == [
        ("a.png", "grasp", True), ("b.png", "grasp", False), ("c.png", "placing", False), ("d.png", "done", True)]
    assert photos[3].goal == "The box is on the deck, and nobody moves."
    assert (photos[2].thing, photos[2].place) == ("a wooden block", "the shelf")


@pytest.mark.parametrize(("line", "words"), [
    ("a.png,grip,yes,,a box,", "line 2: check is 'grip'"),
    ("a.png,grasp,true,,a box,", "line 2: worked is 'true'"),
    ("a.png,done,yes,,,", "needs a goal"),
    ("a.png,grasp,yes,Hold it.,a box,", "needs a goal"),
    ("a.png,grasp,yes,,,", "line 2: The check grasp needs a thing"),
    ("a.png,placing,yes,,a box,", "line 2: The check placing needs a place"),
    ("a.png,release,yes,,a box,", "line 2: The check release takes no thing"),
    ("../a.png,grasp,yes,,a box,", "not the name of a file in this folder"),
    ("text.png,grasp,yes,,a box,", "neither a PNG nor a JPEG"),
    ("z.png,grasp,yes,,a box,", "line 2"),
    ("a.png,grasp,yes,,a box", "6 values are needed"),
    ("a.png,done,yes,The box is on the deck, still.,,", "6 values are needed"),
    ("a.png,grasp,yes,,a box,\na.png,grasp,no,,a box,", "a.png twice"),
    ("", "names no photo"),
])
def test_a_bad_line_is_named(folder, line, words):
    (folder / "labels.csv").write_text(f"{HEAD}\n{line}\n", "utf-8")
    with pytest.raises(BadLabels, match=words):
        read_folder(folder)


def test_other_columns_or_no_labels_are_refused(folder):
    (folder / "labels.csv").write_text("photo,ok\na.png,yes\n", "utf-8")
    with pytest.raises(BadLabels, match="line 1"):
        read_folder(folder)
    (folder / "labels.csv").unlink()
    with pytest.raises(BadLabels, match="cannot be read"):
        read_folder(folder)


def test_the_counts():
    def row(worked, score, band):
        return {"check": "grasp", "worked": worked, "yes_score": score, "band": band}

    [line] = summary([row(True, 0.9, "no_objection"), row(True, 0.1, "no"), row(False, 0.8, "no_objection"),
                      row(False, 0.5, "unsure"), {"check": "grasp", "worked": True, "reason": "quiet"}])
    assert (line["photos"], line["without_answer"], line["wrong_no"], line["missed"], line["unsure"]) == (5, 1, 1, 1, 1)
    assert (line["lowest_when_worked"], line["highest_when_not"], line["separate"]) == (0.1, 0.8, False)
    assert line["enough_photos"] is False


def start(folder, tmp_path, monkeypatch, endpoint, key=True):
    if key:
        (tmp_path / "keys").mkdir()
        (tmp_path / "keys" / "arc").write_text(PRETEND_KEY)
        monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path / "keys"))
    else:
        monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.setattr(sys, "argv", ["score_photos", str(folder), "--out", str(tmp_path / "new/scores.json")])
    return score_photos.main(endpoint)


def test_the_script_scores_every_photo(folder, tmp_path, monkeypatch, capsys):
    scores = iter([0.95, 0.05, 0.4, 0.8])
    with PretendCampus(lambda body: Reply(score=next(scores))) as campus:
        assert start(folder, tmp_path, monkeypatch, campus.endpoint) == 0
    result = json.loads((tmp_path / "new/scores.json").read_text("utf-8"))
    assert [row["band"] for row in result["photos"]] == ["no_objection", "no", "unsure", "no_objection"]
    said = capsys.readouterr().out
    assert "a.png (grasp, worked): 0.95 no_objection" in said and "apart" in said and "Too few photos" in said


def test_without_a_key_nothing_runs(folder, tmp_path, monkeypatch, capsys):
    with PretendCampus() as campus:
        assert start(folder, tmp_path, monkeypatch, campus.endpoint, key=False) == 1
    assert campus.calls == [] and capsys.readouterr().out.startswith("not run: $CREDENTIALS_DIRECTORY is not set")
    assert not (tmp_path / "new/scores.json").exists()


def test_without_the_vpn_nothing_runs(folder, tmp_path, monkeypatch, capsys):
    with PretendCampus(refuse="vpn") as campus:
        assert start(folder, tmp_path, monkeypatch, campus.endpoint) == 1
    assert capsys.readouterr().out.startswith("not run: The VT Campus VPN is off")
    assert not (tmp_path / "new/scores.json").exists()
