"""The prepared parts of the vision models: the two cards, the lock on pictures to Google, and points to pixels."""

import json
from pathlib import Path

import httpx
import pytest
import yaml
from hive_common import pages
from hive_common.model_slots import Keys, SlotReader
from hive_common.model_types import ModelAsk
from hive_common.models import ModelClient

from hive_models.points import FORM, Pixel, to_pixels
from hive_models.slots import slot

CARDS = sorted((Path(__file__).parents[1] / "filters").glob("*.yaml"))
GOOGLE = "https://generativelanguage.googleapis.com/v1beta/openai"
CONSENT = {"by": "Sam", "at": 1798111000}
PICTURE = "data:image/png;base64,iVBORw0KGgo="


def card(path):
    return yaml.safe_load(path.read_text("utf-8"))


def test_there_are_two_cards():
    assert [path.stem for path in CARDS] == ["omdet_turbo", "sam2_outline"]


@pytest.mark.parametrize("path", CARDS, ids=lambda path: path.stem)
def test_a_card_claims_no_more_than_the_model_can(path):
    page = pages.check(card(path), "hive.filter_card/v1")
    assert page["filter_id"] == path.stem
    assert "color" not in page["properties"] and "luminance" not in page["properties"]
    assert "absence" not in page["writes"]
    assert page["calibrations"] == []  # nobody measured one, so nothing it says is a proof


@pytest.mark.parametrize("path", CARDS, ids=lambda path: path.stem)
def test_a_gray_camera_never_gets_a_color_onto_a_card(path):
    page = card(path) | {"properties": ["color"]}
    assert pages.errors(page, "hive.filter_card/v1") == []
    assert pages.errors(page | {"reads": ["mono_camera", "depth_camera"]}, "hive.filter_card/v1")


async def ask_google(folder, slots):
    """What the client answers, and what reached the network. The key is there each time, so only the consent is missing."""
    sent = []

    def google(request):
        sent.append(request)
        answer = json.dumps({"points": [{"point": [250, 500], "label": "box"}]})
        lines = [{"choices": [{"index": 0, "delta": {"content": answer}, "finish_reason": None}]},
                 {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}]
        return httpx.Response(200, text="".join(f"data: {json.dumps(line)}\n\n" for line in lines) + "data: [DONE]\n\n",
                              headers={"content-type": "text/event-stream"})

    (folder / "slots.json").write_text(json.dumps(slots), "utf-8")
    messages = ({"role": "user", "content": [{"type": "text", "text": "Point to the box."},
                                             {"type": "image_url", "image_url": {"url": PICTURE}}]},)
    async with httpx.AsyncClient(transport=httpx.MockTransport(google)) as http:
        client = ModelClient("executive", SlotReader(folder / "slots.json"), Keys({GOOGLE: "made-up-key"}), http=http)
        answer = await client.ask(ModelAsk("cloud_perception", messages, schema=FORM, max_output=16000))
    return answer, sent


async def test_without_consent_no_picture_leaves(tmp_path):
    locked = slot("cloud_perception", "gemini-robotics-er-2-preview", GOOGLE, "cloud")
    for slots in ([], [locked], [locked | {"consent": {"by": "Sam"}}]):
        answer, sent = await ask_google(tmp_path, slots)
        assert (answer.result, sent) == ("refused", [])


async def test_with_consent_the_same_call_goes_out(tmp_path):
    opened = slot("cloud_perception", "gemini-robotics-er-2-preview", GOOGLE, "cloud", consent=CONSENT)
    answer, [sent] = await ask_google(tmp_path, [opened])
    assert answer.result == "answered" and sent.url.host == "generativelanguage.googleapis.com" and PICTURE in sent.read().decode()
    assert to_pixels(answer.data, 1280, 720) == [Pixel(640, 180, "box")]


def test_y_comes_first():
    found = to_pixels({"points": [{"point": [100, 900], "label": "a"}, {"point": [0, 0], "label": "b"}]}, 1280, 720)
    assert found == [Pixel(1152, 72, "a"), Pixel(0, 0, "b")]


def test_the_far_edge_is_still_in_the_picture():
    assert to_pixels({"points": [{"point": [1000, 1000], "label": "corner"}]}, 1280, 720) == [Pixel(1279, 719, "corner")]


def test_no_point_is_an_answer_too():
    assert to_pixels({"points": []}, 1280, 720) == []


@pytest.mark.parametrize("answer", [
    {"points": [{"point": [100, 1001], "label": "a"}]}, {"points": [{"point": [-1, 5], "label": "a"}]},
    {"points": [{"point": [100, 200, 300], "label": "a"}]}, {"points": [{"point": [True, 5], "label": "a"}]},
    {"points": [{"point": [float("nan"), 5], "label": "a"}]}, {"points": [{"point": [100, 200]}]},
    [{"point": [100, 200], "label": "a"}],
])
def test_a_wrong_answer_is_refused_and_not_repaired(answer):
    with pytest.raises(ValueError):
        to_pixels(answer, 1280, 720)
