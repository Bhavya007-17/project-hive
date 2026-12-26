// @vitest-environment jsdom
// Tests the picture bytes and that every object URL is given back.
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readCompressedImage, useCamera } from "./camera.js";

let feeds;
vi.mock("./world.js", () => ({
  useBytes(topic, onBytes) {
    feeds.set(topic, onBytes);
    return { offered: topic !== "/none" };
  },
}));

function varint(value) {
  const out = [];
  let rest = value;
  while (rest >= 128) {
    out.push((rest % 128) + 128);
    rest = Math.floor(rest / 128);
  }
  return [...out, rest];
}

const block = (number, bytes) => [...varint(number * 8 + 2), ...varint(bytes.length), ...bytes];
const text = (words) => [...new TextEncoder().encode(words)];
const JPEG = [0xff, 0xd8, 0xff, 0xe0, ...Array(200).fill(7), 0xff, 0xd9];

const image = ({ at = 1798114150, nanos = 250000000, data = JPEG } = {}) =>
  new Uint8Array([
    ...block(1, [...varint(8), ...varint(at), ...varint(16), ...varint(nanos)]),
    ...block(4, text("drone-01/color_optical")),
    ...block(2, data),
    ...block(3, text("jpeg")),
  ]);

describe("readCompressedImage", () => {
  it("reads time, format and picture", () => {
    const picture = readCompressedImage(image());
    expect(picture.at).toBe(1798114150.25);
    expect(picture.format).toBe("jpeg");
    expect([...picture.jpeg]).toEqual(JPEG);
  });

  it("reads bytes that start in the middle of a buffer", () => {
    const whole = new Uint8Array([9, 9, 9, ...image()]);
    expect([...readCompressedImage(whole.subarray(3)).jpeg]).toEqual(JPEG);
  });

  it("skips fields it does not know, of every kind", () => {
    const extra = [...varint(9 * 8), 5, ...varint(10 * 8 + 1), ...Array(8).fill(1), ...varint(11 * 8 + 5), 1, 2, 3, 4];
    expect([...readCompressedImage(new Uint8Array([...extra, ...image()])).jpeg]).toEqual(JPEG);
  });

  it("gives null for a message without a picture, a cut one and other bytes", () => {
    expect(readCompressedImage(new Uint8Array())).toBeNull();
    expect(readCompressedImage(image({ data: [] }))).toBeNull();
    expect(readCompressedImage(image().slice(0, 100))).toBeNull();
    expect(readCompressedImage(new Uint8Array([0xff]))).toBeNull();
    expect(readCompressedImage(new Uint8Array([7, 7]))).toBeNull();
  });
});

describe("useCamera", () => {
  let open;

  beforeEach(() => {
    feeds = new Map();
    open = new Set();
    let count = 0;
    vi.stubGlobal("URL", {
      createObjectURL(blob) {
        count += 1;
        const url = `blob:${count}-${blob.type}-${blob.size}`;
        open.add(url);
        return url;
      },
      revokeObjectURL: (url) => open.delete(url),
    });
  });

  afterEach(() => {
    cleanup(); // the screens give their URLs back before the real URL returns
    vi.unstubAllGlobals();
  });

  function Show({ topic }) {
    const { offered, url, at } = useCamera(topic);
    return <p>{`${offered} ${url} ${at}`}</p>;
  }

  it("shows the newest picture and gives the one before back", () => {
    const view = render(<Show topic="/cam" />);
    expect(screen.getByText("true null null")).toBeTruthy();
    act(() => feeds.get("/cam")(image()));
    expect(screen.getByText(`true blob:1-image/jpeg-${JPEG.length} 1798114150.25`)).toBeTruthy();
    act(() => feeds.get("/cam")(image({ at: 1798114151 })));
    expect(screen.getByText(`true blob:2-image/jpeg-${JPEG.length} 1798114151.25`)).toBeTruthy();
    expect([...open]).toEqual([`blob:2-image/jpeg-${JPEG.length}`]);
    view.unmount();
    expect(open.size).toBe(0);
  });

  it("keeps the last picture when a broken one comes", () => {
    render(<Show topic="/cam" />);
    act(() => feeds.get("/cam")(image()));
    act(() => feeds.get("/cam")(new Uint8Array([1, 2, 3])));
    expect(screen.getByText(/blob:1/)).toBeTruthy();
    expect(open.size).toBe(1);
  });

  it("never shows the picture of one camera under another", () => {
    const view = render(<Show topic="/cam" />);
    act(() => feeds.get("/cam")(image()));
    view.rerender(<Show topic="/none" />);
    expect(screen.getByText("false null null")).toBeTruthy();
    expect(open.size).toBe(0);
  });
});
