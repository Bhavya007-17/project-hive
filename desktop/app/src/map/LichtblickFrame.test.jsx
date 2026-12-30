// @vitest-environment jsdom
// Tests the check for the 3D viewer and the address it opens with.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { example } from "../testing/fixtures.js";
import { LichtblickFrame, viewerUrl } from "./LichtblickFrame.jsx";

const answer = (body, status = 200) => vi.stubGlobal("fetch", vi.fn(async () => new Response(body, { status })));

afterEach(() => vi.unstubAllGlobals());

it("shows the viewer when the front door has it", async () => {
  answer("<!doctype html><html><head><title>Lichtblick</title></head></html>");
  render(<LichtblickFrame src="/lichtblick/?ds=x" />);
  expect(screen.getByRole("status").textContent).toBe("Looking for the 3D viewer");
  const frame = await screen.findByTitle("Live 3D map");
  expect(frame.getAttribute("src")).toBe("/lichtblick/?ds=x");
  expect(fetch.mock.calls[0][0]).toBe("/lichtblick/");
  const link = screen.getByRole("link", { name: "Open in a new window" });
  expect(link.getAttribute("href")).toBe("/lichtblick/?ds=x");
  expect(link.getAttribute("target")).toBe("_blank");
});

it.each([
  ["there is no such folder", "Not found", 404],
  ["the front door answers with another page", "<!doctype html><html><title>Hive</title></html>", 200],
  ["the answer only names it", "Lichtblick", 200],
])("says what to do when %s", async (_, body, status) => {
  answer(body, status);
  render(<LichtblickFrame src="/lichtblick/" />);
  expect(await screen.findByText("The 3D viewer is not installed on this computer")).toBeTruthy();
  expect(screen.getByText(/Put Lichtblick into the folder lichtblick/)).toBeTruthy();
  expect(screen.queryByTitle("Live 3D map")).toBeNull();
});

it("does not say that the viewer is missing when nobody answers", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
  render(<LichtblickFrame src="/lichtblick/" />);
  expect(await screen.findByText("The 3D viewer does not answer")).toBeTruthy();
  expect(screen.queryByText(/not installed/)).toBeNull();
});

it("connects the viewer to the live map feed with Hive's layout", () => {
  const url = new URL(viewerUrl({ protocol: "http:", host: "127.0.0.1:8780", origin: "http://127.0.0.1:8780" }), "http://x");
  expect(url.pathname).toBe("/lichtblick/");
  expect(Object.fromEntries(url.searchParams)).toEqual({
    ds: "foxglove-websocket",
    "ds.url": "ws://127.0.0.1:8780/ws/door2",
    layoutUrl: "http://127.0.0.1:8780/lichtblick-layout.json",
  });
  expect(viewerUrl({ protocol: "https:", host: "hive", origin: "https://hive" })).toContain("wss%3A%2F%2Fhive");
});

it("has a layout with one 3D panel in the frame hive and one picture of a real drone camera", () => {
  const file = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../public/lichtblick-layout.json");
  const { layout, configById } = JSON.parse(fs.readFileSync(file, "utf8"));
  expect([layout.first, layout.second]).toEqual(Object.keys(configById));
  expect(Object.keys(configById).map((id) => id.split("!")[0])).toEqual(["3D", "Image"]);
  expect(configById[layout.first].followTf).toBe("hive");
  const topics = example("package", "package--drone-01").streams.map((stream) => stream.topic);
  expect(topics).toContain(configById[layout.second].imageMode.imageTopic);
});
