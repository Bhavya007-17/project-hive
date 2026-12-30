// @vitest-environment jsdom
// Tests the topic list: every stream of the package, which viewer it gets, the last message as rows, and no package.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getStore, setSlices } from "../api/store.js";
import { example } from "../testing/fixtures.js";
import { TopicList } from "./TopicList.jsx";

const world = vi.hoisted(() => ({ message: null, asked: [], channels: [] }));
vi.mock("../api/world.js", () => ({
  useChannels: () => world.channels,
  useChannel: (topic) => {
    world.asked.push(topic);
    return world.message;
  },
}));
vi.mock("../api/camera.js", () => ({ useCamera: () => ({ offered: true, url: "blob:1", at: null }) }));

const pkg = (id) => example("package", `package--${id}`);
const row = (text) => screen.getByText(text).closest("li");

const E_STOP = "/rover_01/hardware/e_stop";
/* The list as the page of a robot draws it: with the channels that the live map feed offers now. */
const drawLive = () => {
  const list = () => <TopicList channels={world.channels} pkg={pkg("rover-01")} />;
  const { rerender } = render(list());
  return () => rerender(list());
};

beforeEach(() => Object.assign(world, { message: null, asked: [], channels: [{ topic: E_STOP, encoding: "json" }] }));

describe("TopicList", () => {
  it("shows every stream with its kind, rate and what it can prove", () => {
    const drone = pkg("drone-01");
    render(<TopicList channels={[]} pkg={drone} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(drone.streams.length);
    const color = row("/drone_01/front/color/image_raw/compressed").textContent;
    expect(color).toContain("Color camera");
    expect(color).toContain("5 Hz");
    expect(color).toContain("Proves color, class, size, pose, presence");
    const heartbeat = row("HEARTBEAT").textContent;
    expect(heartbeat).toContain("Rate not reported");
    expect(heartbeat).toContain("Proves nothing");
  });

  it("a camera opens its picture, and lidar and depth lead to the Map tab", () => {
    render(<TopicList channels={[]} pkg={pkg("drone-01")} />);
    const camera = within(row("/drone_01/down/image_raw/compressed"));
    fireEvent.click(camera.getByRole("button", { name: "Show picture" }));
    expect(camera.getByRole("img").getAttribute("src")).toBe("blob:1");
    fireEvent.click(camera.getByRole("button", { name: "Hide picture" }));
    expect(camera.queryByRole("img")).toBeNull();
    const depth = within(row("/drone_01/front/depth/image_rect_raw/compressedDepth"));
    expect(depth.queryByRole("button")).toBeNull();
    expect(depth.getByRole("link", { name: "Open in the Map tab" }).getAttribute("href")).toBe("#/map");
  });

  it("only a topic that the live map feed offers as JSON has a value viewer", () => {
    const topic = "/rover_01/hardware/e_stop";
    const channels = [{ topic, encoding: "json" }, { topic: "/rover_01/joint_states", encoding: "cdr" }];
    const { rerender } = render(<TopicList channels={channels} pkg={pkg("rover-01")} />);
    expect(screen.getAllByRole("button", { name: "Show value" })).toHaveLength(1);
    expect(world.asked).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Show value" }));
    expect(world.asked[0]).toBe(topic);
    expect(screen.getByText("Waiting for the first message.")).toBeTruthy();
    world.message = { data: false };
    act(() => rerender(<TopicList channels={[...channels]} pkg={pkg("rover-01")} />));
    expect(within(row(topic)).getByText("data").nextElementSibling.textContent).toBe("false");
  });

  it("a long message is cut after 40 rows, and says so", () => {
    const topic = "/rover_01/hardware/e_stop";
    world.message = Object.fromEntries(Array.from({ length: 45 }, (_, i) => [`k${i}`, i]));
    render(<TopicList channels={[{ topic, encoding: "json" }]} pkg={pkg("rover-01")} />);
    fireEvent.click(screen.getByRole("button", { name: "Show value" }));
    expect(screen.getByText("k39")).toBeTruthy();
    expect(screen.queryByText("k40")).toBeNull();
    expect(screen.getByText("5 more values are not shown.")).toBeTruthy();
  });

  it("a value has its source and its age", () => {
    vi.useFakeTimers();
    world.message = { data: false };
    drawLive();
    fireEvent.click(screen.getByRole("button", { name: "Show value" }));
    expect(screen.getByText("From the live map feed, just now.")).toBeTruthy();
    act(() => vi.advanceTimersByTime(12_000));
    expect(screen.getByText("From the live map feed, 12 s ago.")).toBeTruthy();
  });

  it("an open value stays when the live map feed falls silent, and the feed is named", () => {
    world.message = { data: false };
    const again = drawLive();
    fireEvent.click(screen.getByRole("button", { name: "Show value" }));
    world.channels = [];
    act(() => setSlices({ conn: { ...getStore().conn, door2: { up: false, since: 100 } } }));
    again();
    expect(screen.getByText("The live map feed does not answer.")).toBeTruthy();
    expect(within(row(E_STOP)).getByText("data").nextElementSibling.textContent).toBe("false");
    act(() => setSlices({ conn: { ...getStore().conn, door2: { up: true, since: 101 } } }));
    expect(screen.getByText("The live map feed does not offer this topic any more.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Hide value" }));
    expect(screen.queryByRole("button", { name: "Show value" })).toBeNull();
  });

  it("without a package it names the Composer", () => {
    render(<TopicList channels={[]} pkg={null} />);
    expect(screen.getByText("The Composer does not answer.")).toBeTruthy();
  });
});
