// @vitest-environment jsdom
// Tests the request for a view: what is sent, checked against its page, and what each answer shows.
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { setSlices } from "../api/store.js";
import { noteServerTime } from "../api/time.js";
import { missionStateAt } from "../testing/fixtures.js";
import { clock } from "../ui/text.js";
import { ViewRequest } from "./ViewRequest.jsx";

const mission = missionStateAt(77);

/* The Executive: checks each request against its page and gives the answer of the test. */
function executive(body, status = 200) {
  const sent = [];
  vi.stubGlobal("fetch", async (path, init) => {
    sent.push({ path, method: init.method, body: checkPage(JSON.parse(init.body)) ?? JSON.parse(init.body) });
    return new Response(JSON.stringify(body), { status });
  });
  return sent;
}

const show = (onClose = () => {}) => render(<ViewRequest onClose={onClose} robots={["drone-01", "rover-01"]} target="box_17" />);
const pick = (name, value) => fireEvent.change(screen.getByLabelText(name), { target: { value } });
const press = (name) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  setName("Sam");
  setSlices({ mission });
});

afterEach(() => {
  vi.unstubAllGlobals();
  noteServerTime(Date.now() / 1000);
});

describe("kept pictures", () => {
  it("asks any robot for pictures up to an age and shows them newest first", async () => {
    const sent = executive({ pictures: ["o9", "o4"] });
    show();
    pick("Not older than, in seconds", "20");
    press("Show kept pictures");
    const images = await screen.findAllByRole("img");
    expect(sent[0]).toMatchObject({ path: "/api/exec/views", method: "POST" });
    expect(sent[0].body).toMatchObject({ target: "box_17", live: false, max_age_s: 20, operator_name: "Sam" });
    expect(sent[0].body).not.toHaveProperty("robot_id");
    expect(sent[0].body).not.toHaveProperty("camera_kind");
    expect(images.map((img) => img.getAttribute("src"))).toEqual(
      ["o9", "o4"].map((id) => `/api/exec/missions/${mission.mission_id}/frames/${id}`),
    );
    fireEvent.error(images[0]);
    expect(screen.getByText("The picture is not in the mission folder.")).toBeTruthy();
    expect(screen.getAllByRole("img")).toHaveLength(1);
  });

  it("asks one robot and one kind of camera", async () => {
    const sent = executive({ pictures: [] });
    show();
    pick("Robot", "rover-01");
    pick("Camera", "mono");
    press("Show kept pictures");
    expect(await screen.findByText("Nobody has such a picture.")).toBeTruthy();
    expect(sent[0].body).toMatchObject({ robot_id: "rover-01", camera_kind: "mono" });
  });

  it("sends nothing for an age that is not above zero", () => {
    const sent = executive({ pictures: [] });
    show();
    pick("Not older than, in seconds", "0");
    press("Show kept pictures");
    expect(screen.getByText("Give an age above 0 seconds.")).toBeTruthy();
    expect(sent).toHaveLength(0);
  });
});

describe("live feed", () => {
  it("always has an end and says when that is", async () => {
    const sent = executive({ feed: "w1" });
    const onClose = vi.fn();
    vi.useFakeTimers({ now: 1_800_000_000_000, toFake: ["Date"] });
    noteServerTime(1_700_000_000);
    show(onClose);
    fireEvent.click(screen.getByLabelText("Live, one picture a second"));
    expect([...screen.getByLabelText("End after").options].map((o) => o.value)).toEqual(["30", "60", "120", "300", "600"]);
    pick("End after", "300");
    press("Start live feed");
    const words = `The feed runs until ${clock(1_700_000_300)}. Its pictures come over the live map feed.`;
    expect(await screen.findByText(words)).toBeTruthy();
    expect(sent[0].body).toMatchObject({ live: true, seconds: 300 });
    expect(sent[0].body).not.toHaveProperty("max_age_s");
    const link = screen.getByRole("link", { name: "Show the 3D view" });
    expect(link.getAttribute("href")).toBe("#/map");
    fireEvent.click(link);
    expect(onClose).toHaveBeenCalled();
  });
});

it("shows the words of a refusal in the box", async () => {
  executive({ schema: "hive.exec_refusal/v1", refusal: "robot_not_ready", words: "No camera of rover-01 is up." }, 409);
  show();
  press("Show kept pictures");
  expect((await screen.findByRole("alert")).textContent).toContain("No camera of rover-01 is up.");
});

it.each([
  ["without a mission", null],
  ["after the mission", { ...mission, state: "ended" }],
])("is off %s", (_, state) => {
  setSlices({ mission: state });
  show();
  expect(screen.getByRole("button", { name: "Show kept pictures" }).disabled).toBe(true);
  expect(screen.getByText("Views need an open mission.")).toBeTruthy();
});
