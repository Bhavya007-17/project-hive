// The newest picture of one camera, read from the live map feed.
import { useEffect, useRef, useState } from "react";
import { useBytes } from "./world.js";

const VARINT = 0;
const FIXED64 = 1;
const BYTES = 2;
const FIXED32 = 5;

/** Reads the fields of one protobuf message: [number, value]. Throws RangeError when the bytes end too early. */
function* fields(bytes) {
  let at = 0;

  function varint() {
    let value = 0;
    let factor = 1;
    for (;;) {
      if (at >= bytes.length) throw new RangeError("The message is cut off.");
      const byte = bytes[at];
      at += 1;
      value += (byte & 0x7f) * factor;
      if (byte < 0x80) return value;
      factor *= 128;
    }
  }

  function take(length) {
    if (at + length > bytes.length) throw new RangeError("The message is cut off.");
    at += length;
    return bytes.subarray(at - length, at);
  }

  while (at < bytes.length) {
    const tag = varint();
    const type = tag % 8;
    const number = Math.floor(tag / 8);
    if (type === VARINT) yield [number, varint()];
    else if (type === BYTES) yield [number, take(varint())];
    else if (type === FIXED64) yield [number, take(8)];
    else if (type === FIXED32) yield [number, take(4)];
    else throw new RangeError(`Unknown wire type ${type}.`);
  }
}

/**
 * foxglove.CompressedImage: 1 timestamp { 1 seconds, 2 nanos }, 2 data, 3 format, 4 frame_id.
 * https://github.com/foxglove/foxglove-sdk/blob/main/schemas/proto/foxglove/CompressedImage.proto
 */
export function readCompressedImage(bytes) {
  let at = null;
  let format = "";
  let jpeg = null;
  try {
    for (const [number, value] of fields(bytes)) {
      if (number === 1) {
        const time = Object.fromEntries(fields(value));
        at = (time[1] ?? 0) + (time[2] ?? 0) / 1e9;
      }
      if (number === 2) jpeg = value;
      if (number === 3) format = new TextDecoder().decode(value);
    }
  } catch (error) {
    if (error instanceof RangeError || error instanceof TypeError) return null;
    throw error;
  }
  return jpeg?.length ? { at, format, jpeg } : null;
}

export function useCamera(topic) {
  const [picture, setPicture] = useState({ topic: null, url: null, at: null });
  const url = useRef(null);

  function show(next) {
    if (url.current) URL.revokeObjectURL(url.current);
    url.current = next;
  }

  const { offered } = useBytes(topic, (bytes) => {
    const image = readCompressedImage(bytes);
    if (!image) return;
    show(URL.createObjectURL(new Blob([image.jpeg], { type: "image/jpeg" })));
    setPicture({ topic, url: url.current, at: image.at });
  });

  useEffect(() => () => show(null), [topic]);

  const mine = picture.topic === topic;
  return { offered, url: mine ? picture.url : null, at: mine ? picture.at : null };
}
