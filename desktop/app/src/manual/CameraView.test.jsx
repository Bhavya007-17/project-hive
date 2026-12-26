// @vitest-environment jsdom
// Tests that the picture always carries its age, and that an old or missing picture is said in words.
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { setSlices, getStore } from "../api/store.js";
import { CAMERA_OLD_S, CameraView } from "./CameraView.jsx";

const TOPIC = "/rover_01/wrist/image_raw/compressed";
const world = vi.hoisted(() => ({ camera: null, topics: [] }));
vi.mock("../api/camera.js", () => ({
  useCamera: (topic) => {
    world.topics.push(topic);
    return world.camera;
  },
}));

const door2 = (up) => setSlices({ conn: { ...getStore().conn, door2: { up, since: up === false ? 100 : null } } });
const draw = (camera, now = 100) => {
  world.camera = camera;
  return render(<CameraView now={now} topic={TOPIC} />);
};
const NOT_OFFERED = "The live map feed does not offer this camera.";

beforeEach(() => {
  world.topics = [];
  door2(true);
});

describe("the picture", () => {
  it("is shown with its age", () => {
    draw({ offered: true, url: "blob:1", at: 99.6 });
    expect(world.topics).toContain(TOPIC);
    expect(screen.getByRole("img").getAttribute("src")).toBe("blob:1");
    expect(screen.getByText("0.4 s old").className).not.toMatch(/danger/);
  });

  it("is marked in the danger color once it is older than the limit, and stays on screen", () => {
    draw({ offered: true, url: "blob:1", at: 100 - CAMERA_OLD_S - 0.5 });
    expect(screen.getByText("old picture, 1.5 s").className).toMatch(/danger/);
    expect(screen.getByRole("img").className).toMatch(/opacity/);
  });

  it("at exactly the limit it is not old yet", () => {
    draw({ offered: true, url: "blob:1", at: 100 - CAMERA_OLD_S });
    expect(screen.queryByText(/old picture/)).toBeNull();
  });

  it("a robot clock that is a little ahead gives no negative age", () => {
    draw({ offered: true, url: "blob:1", at: 100.2 });
    expect(screen.getByText("0 s old")).toBeTruthy();
  });

  it("without a time it says so", () => {
    draw({ offered: true, url: "blob:1", at: undefined });
    expect(screen.getByText("age not reported")).toBeTruthy();
  });
});

describe("no picture", () => {
  it("the feed does not offer this camera", () => {
    draw({ offered: false, url: null, at: null });
    expect(screen.getByText(NOT_OFFERED)).toBeTruthy();
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("the first picture is on its way", () => {
    draw({ offered: true, url: null, at: null });
    expect(screen.getByText("Waiting for the first picture.")).toBeTruthy();
  });

  it("before the feed has answered it does not claim that the camera is missing", () => {
    door2(null);
    draw({ offered: false, url: null, at: null });
    expect(screen.queryByText(NOT_OFFERED)).toBeNull();
  });

  it("a camera that the feed stops offering keeps its last picture, and that is said", () => {
    draw({ offered: false, url: "blob:1", at: 99.6 });
    expect(screen.getByRole("img")).toBeTruthy();
    expect(screen.getByText("The live map feed does not offer this camera any more.")).toBeTruthy();
    expect(screen.queryByText(NOT_OFFERED)).toBeNull();
  });
});

describe("the feed is down", () => {
  it("says so, and keeps the last picture with its age", () => {
    door2(false);
    draw({ offered: false, url: "blob:1", at: 90 });
    expect(screen.getByText("The live map feed does not answer.")).toBeTruthy();
    expect(screen.getByRole("img").className).toMatch(/opacity/);
    expect(screen.getByText("old picture, 10 s")).toBeTruthy();
    expect(screen.queryByText(NOT_OFFERED)).toBeNull();
    expect(screen.queryByText(/any more/)).toBeNull();
  });
});
