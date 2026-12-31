"""The nine calls against the pretend service, once as hoped for and once with each result that changes the plan."""

import json
import sys

import pytest

from hive_models import nine_calls
from hive_models.nine_calls import CODE_WORD, NineCalls, Result, drawn_frames
from hive_models.pretend_campus import DEEPSEEK, MODELS, PRETEND_KEY, VETO_MODEL, PretendCampus, Reply

STEP = {"speed_mps": 0.05, "turn_rate_radps": 0, "time_s": 1.5}
FRAMES = drawn_frames()
WORKED = {frame.url for frame in FRAMES if frame.worked}


def hoped_for(body):
    if body["model"] == VETO_MODEL:
        return Reply(score=0.9 if body.get("images", [""])[0] in WORKED else 0.1)
    if "system" in body:
        return Reply(f"The code word is {CODE_WORD}.", tool=("drive", STEP))
    if body.get("tools"):
        return Reply(tool=("drive", STEP), thinking="The box is near.", thinking_tokens=20, sources=True)
    return Reply("4.7", thinking="1.4 / 0.3", thinking_tokens=10)


def run(answer=hoped_for, **service):
    said = []
    with PretendCampus(answer, **service) as campus:
        results = NineCalls(campus.endpoint, campus.keys(), FRAMES, said.append).run()
    assert said == results and [result.number for result in results] == list(range(1, 10))
    return {result.number: result for result in results}, campus


def test_all_nine_are_measured_one_after_the_other():
    results, campus = run()
    assert {result.state for result in results.values()} == {"measured"}
    assert campus.most["total"] == 1
    third = results[3].measured
    assert (third["tools"][0]["name"], third["thinking_field"], third["finish"]) == ("drive", "reasoning_content", "tool_calls")
    assert results[4].measured["cached_tokens"] == third["prompt_tokens"]
    assert 0 < third["first_s"] <= third["first_answer_s"] <= third["total_s"]
    assert results[7].measured["code_word_seen"] is True
    assert results[8].measured["overlap"] is False and "made-up drawings, not photos" in results[8].meaning
    assert "Files are not supported" in results[9].measured["d3-mini"]["with_picture"]
    assert results[9].measured["d3-mini"]["text_only"] is None


def test_the_forms_that_are_sent():
    _, campus = run()
    chats = [body for path, body in campus.calls if path.endswith("/chat/completions")]
    streamed = [body for body in chats if body.get("stream")]
    assert [body["max_tokens"] for body in chats if not body.get("stream")] == [9000, 8000]
    # The library's own call is the last one. It must send what the raw calls send.
    raw, library = next(body for body in streamed if body.get("tools")), streamed[-1]
    assert library["max_tokens"] == raw["max_tokens"] == 16000
    assert [tool["function"]["parameters"] for tool in library["tools"]] == [tool["function"]["parameters"] for tool in raw["tools"]]
    pictures = [[part["image_url"]["url"] for part in body["messages"][-1]["content"] if part["type"] == "image_url"]
                for body in (raw, library)]
    assert len(pictures[0]) == 2 and pictures[0] == pictures[1]


@pytest.mark.parametrize(("refuse", "words"), [("vpn", "VT Campus VPN"), ("wrong_key", "HTTP 401")])
def test_a_refusal_at_the_first_call_ends_it(refuse, words):
    results, campus = run(refuse=refuse)
    assert {result.state for result in results.values()} == {"not run"} and campus.calls == []
    assert all(words in result.meaning for result in results.values())


def test_a_missing_deepseek_stops_the_rest():
    results, campus = run(models=tuple(name for name in MODELS if not name.startswith(DEEPSEEK)))
    assert results[1].state == "measured" and "Ask the lead" in results[1].meaning
    assert {results[number].state for number in range(2, 10)} == {"not run"} and campus.calls == []


def test_each_result_that_changes_the_plan_is_said():
    def otherwise(body):
        if body["model"] == VETO_MODEL:
            return Reply(score=0.5)
        if "system" in body:
            return Reply("NONE", tool=("drive", STEP))
        if not body.get("tools"):
            return Reply("4.7", thinking_tokens=20000)
        turn = body["messages"][-2]
        if turn["role"] == "assistant" and "reasoning_content" not in turn:
            return Reply(status=400, error="The reasoning_content must be passed back.")
        return Reply(tool=("drive", STEP), thinking="The box is near.")

    results, _ = run(otherwise)
    assert results[5].measured["9000"]["finish"] == "length" and results[5].measured["streamed_cut_off"] == 9
    assert results[6].meaning == "The thinking must go back with the tool call."
    assert "/messages is ruled out" in results[7].meaning
    assert results[8].measured["overlap"] is True and "tell the lead" in results[8].meaning


@pytest.mark.parametrize(("reply", "words"), [
    (Reply("I would drive forward."), "no tool call came back, the text begins with 'I would drive"),
    (Reply(tool=("drive", STEP | {"speed_mps": 0.5})), "0.5 is greater than the maximum of 0.1"),
    (Reply(tool=("fly", {})), "there is no tool 'fly'"),
])
def test_an_unusable_tool_call_is_named_and_not_sent_back(reply, words):
    results, _ = run(lambda body: reply if body.get("tools") and "system" not in body else hoped_for(body))
    assert results[3].state == "measured" and words in results[3].meaning
    assert results[6].state == "not run"


def test_a_failed_call_is_no_measurement():
    results, _ = run(lambda body: Reply("4.", breaks_off=True) if body["model"] == DEEPSEEK else hoped_for(body))
    assert results[2].state == results[3].state == results[7].state == "failed"
    assert results[4].state == results[6].state == "not run"
    assert "stopped before its end" in results[3].meaning
    assert results[8].state == "measured"


GONE = Reply(status=503, error="Try again later.")


@pytest.mark.parametrize(("lost", "words"), [
    ("call 3", "no comparison, call 3 got no answer"),
    ("library", "no comparison, the library got no answer"),
    ("both", "no comparison, the library got no answer"),
    ("veto with text", "status_code: 503"),
])
def test_call_9_compares_only_two_real_answers(lost, words):
    seen = []

    def answer(body):
        seen.append(body["model"])
        if body["model"] == VETO_MODEL:
            return GONE if lost == "veto with text" and not body.get("images") else hoped_for(body)
        if body.get("tools") and "system" not in body:
            by_library = VETO_MODEL in seen  # its tool call comes after the ten decisions of call 8
            if lost == "both" or lost == ("library" if by_library else "call 3"):
                return GONE
        return hoped_for(body)

    results, _ = run(answer)
    assert results[9].state == "failed" and words in results[9].meaning
    assert ("the same as" in results[9].meaning) is (lost == "veto with text")


def test_call_9_names_two_different_problems():
    seen = []

    def answer(body):
        seen.append(body["model"])
        if body.get("tools") and "system" not in body:
            return Reply(tool=("fly", {})) if VETO_MODEL in seen else Reply("I would drive forward.")
        return hoped_for(body)

    results, _ = run(answer)
    assert results[9].state == "measured" and "Tools differ from call 3" in results[9].meaning


def test_call_9_without_d3_mini_says_so():
    results, _ = run(models=tuple(name for name in MODELS if name != VETO_MODEL))
    assert results[9].state == "measured" and f"{VETO_MODEL} is not offered" in results[9].meaning


def test_a_score_that_is_no_share_is_no_score():
    results, _ = run(lambda body: Reply(score=1.7) if body["model"] == VETO_MODEL else hoped_for(body))
    assert results[8].state == "failed" and "10 of 10 frames got no score" in results[8].meaning


def script(monkeypatch, *words):
    monkeypatch.setattr(sys, "argv", ["nine_calls", *words])


def test_without_a_key_nothing_runs(monkeypatch, capsys, tmp_path):
    script(monkeypatch)
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    assert nine_calls.main() == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 9 and all("not run. $CREDENTIALS_DIRECTORY is not set" in line for line in lines)
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    assert nine_calls.main() == 1
    assert "no usable file named arc" in capsys.readouterr().out


def test_the_script_writes_its_results_without_the_key(monkeypatch, capsys, tmp_path):
    out = tmp_path / "new/results.json"  # the folder is not there yet
    (tmp_path / "arc").write_text(PRETEND_KEY + "\n", "utf-8")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    script(monkeypatch, "--out", str(out))
    with PretendCampus(hoped_for) as campus:
        assert nine_calls.main(campus.endpoint) == 0
    text = out.read_text("utf-8")
    assert [row["name"] for row in json.loads(text)["results"]] == list(nine_calls.NAMES.values())
    assert PRETEND_KEY not in text + capsys.readouterr().out


def test_results_with_a_key_in_them_are_not_written(monkeypatch, tmp_path):
    out = tmp_path / "results.json"
    (tmp_path / "arc").write_text(PRETEND_KEY + "\n", "utf-8")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    monkeypatch.setattr(NineCalls, "run", lambda self: [Result(1, "measured", "It works.", {"said": f"Bearer {PRETEND_KEY}"})])
    script(monkeypatch, "--out", str(out))
    with pytest.raises(RuntimeError, match="A key is in the results. Nothing was written.") as stopped:
        nine_calls.main("https://made-up.invalid/v1")
    assert not out.exists() and PRETEND_KEY not in str(stopped.value)
