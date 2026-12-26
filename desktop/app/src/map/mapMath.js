// View math for the small map. A view is { cx, cy, scale }: the point of the frame "hive" in the middle of the canvas
// (metres) and pixels per metre. On screen x goes right and y goes up; canvas y goes down.

export const MIN_SCALE = 5;
export const MAX_SCALE = 400;

export const clampScale = (s) => Math.min(MAX_SCALE, Math.max(MIN_SCALE, s));

const nice = (k, m) => (k >= 0 ? m * 10 ** k : m / 10 ** -k);

/* The smallest 1-2-5 value >= raw (grid spacing). */
export function niceStep(raw) {
  const k = Math.floor(Math.log10(raw));
  for (const m of [1, 2, 5, 10]) {
    const v = nice(k, m);
    if (v >= raw - 1e-12) return v;
  }
  return nice(k + 1, 1);
}

/* The 1-2-5 value nearest raw (in ratio), for a scale bar that stays close to its target length. */
function niceNearest(raw) {
  const k = Math.floor(Math.log10(raw));
  let best = nice(k, 1);
  for (const v of [1, 2, 5, 10].map((m) => nice(k, m))) {
    if (Math.abs(Math.log(v / raw)) < Math.abs(Math.log(best / raw))) best = v;
  }
  return best;
}

const lengthLabel = (m) => (m >= 1 ? `${m} m` : m >= 0.01 ? `${Math.round(m * 100)} cm` : `${Math.round(m * 1000)} mm`);

export function scaleBar(scale, targetPx = 100) {
  const metres = niceNearest(targetPx / scale);
  return { metres, px: Math.round(metres * scale * 10) / 10, label: lengthLabel(metres) };
}

export const toScreen = (view, size, x, y) => [size.width / 2 + (x - view.cx) * view.scale, size.height / 2 - (y - view.cy) * view.scale];

export const toWorld = (view, size, sx, sy) => [view.cx + (sx - size.width / 2) / view.scale, view.cy - (sy - size.height / 2) / view.scale];

/* Zoom by factor, keeping the world point under (sx, sy) where it is. */
export function zoomAt(view, size, sx, sy, factor) {
  const scale = clampScale(view.scale * factor);
  const [wx, wy] = toWorld(view, size, sx, sy);
  return { scale, cx: wx - (sx - size.width / 2) / scale, cy: wy + (sy - size.height / 2) / scale };
}

const EMPTY_SPAN_M = 12;
const MIN_SPAN_M = 4;

/* Fits points { x, y } into the canvas with a 10 % margin at each side. Few or close points still show 4 m; no points, 12 m. */
export function fitView(points, size) {
  const known = points.filter(({ x, y }) => Number.isFinite(x) && Number.isFinite(y));
  if (known.length === 0) return { cx: 0, cy: 0, scale: clampScale(Math.min(size.width, size.height) / EMPTY_SPAN_M) };
  const xs = known.map((p) => p.x);
  const ys = known.map((p) => p.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const w = Math.max(x1 - x0, MIN_SPAN_M);
  const h = Math.max(y1 - y0, MIN_SPAN_M);
  return { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, scale: clampScale(Math.min((size.width * 0.8) / w, (size.height * 0.8) / h)) };
}

/* A name in the 13 px font of the map: how far it reaches above and below its baseline, and where it stands beside its mark. */
const LABEL_UP_PX = 11;
const LABEL_DOWN_PX = 4;
const LABEL_LINE_PX = 16;
const LABEL_BELOW_PX = 22;
const LABEL_ABOVE_PX = 10;
const LABEL_RIGHT_PX = 12;
const LABEL_EDGE_PX = 6;
const LABEL_LINES = 4;

/* The baselines to try for a mark at height y: below, above, further down, further up. A name that likes to stand above starts there. */
function labelBases(y, below) {
  const down = (k) => y + LABEL_BELOW_PX + k * LABEL_LINE_PX;
  const up = (k) => y - LABEL_ABOVE_PX - k * LABEL_LINE_PX;
  const [first, second] = below ? [down, up] : [up, down];
  return Array.from({ length: LABEL_LINES }, (_, k) => [first(k), second(k)]).flat();
}

const labelBox = (left, base, width) => ({ left, right: left + width, top: base - LABEL_UP_PX, bottom: base + LABEL_DOWN_PX });
const boxesMeet = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;

/**
 * Where each name is written so that none lies on another. labels: [{ x, y, width, below }]: the mark on the screen, the width of the
 * text, and whether the name likes to stand below its mark. The first label chooses first. Answer: [{ left, base }] in the same order.
 * The name of a mark inside the picture stays whole inside it: a cut label can read as another name, "box_17" as "box_1".
 * When no free place is left, the name is still written, at its first choice.
 */
export function placeLabels(labels, size) {
  const taken = [];
  return labels.map(({ x, y, width, below }) => {
    const beside = x + LABEL_RIGHT_PX;
    const left = x >= 0 && x <= size.width ? Math.max(LABEL_EDGE_PX, Math.min(beside, size.width - width - LABEL_EDGE_PX)) : beside;
    const all = labelBases(y, below);
    const whole = y >= 0 && y <= size.height ? all.filter((base) => base - LABEL_UP_PX >= 0 && base + LABEL_DOWN_PX <= size.height) : all;
    const free = whole.find((base) => !taken.some((box) => boxesMeet(box, labelBox(left, base, width))));
    const base = free ?? whole[0] ?? all[0];
    taken.push(labelBox(left, base, width));
    return { left, base };
  });
}
