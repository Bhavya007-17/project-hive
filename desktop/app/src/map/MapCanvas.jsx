// The small 2D map as a canvas: fits itself to what is known, can be moved and zoomed when things on it can be chosen.
import { useEffect, useMemo, useRef, useState } from "react";
import { useTheme } from "../ui/theme.js";
import { drawWorld, markAt, worldMarks } from "./drawWorld.js";
import { fitView, toScreen, zoomAt } from "./mapMath.js";

const DRAG_PX = 4;
const ZOOM = 1.4;
const CONTROL = "rounded-md border border-line-strong bg-card px-2.5 py-1 text-[13px] font-medium text-ink hover:border-ink";

function useWidth(ref) {
  const [width, setWidth] = useState(320);
  useEffect(() => {
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.round(entry.contentRect.width);
      if (next > 0) setWidth(next);
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}

/* A canvas cannot read CSS variables, so the tokens are looked up here. */
function readColors() {
  const style = getComputedStyle(document.documentElement);
  const token = (name) => style.getPropertyValue(name).trim();
  return {
    ground: token("--map-bg"),
    grid: token("--map-grid"),
    ink: token("--color-ink"),
    muted: token("--color-muted"),
    faint: token("--color-faint"),
    live: token("--color-live"),
    warn: token("--color-warn"),
    chosen: token("--color-coral"),
    predicted: "#6aa5e8",
    font: `13px ${token("--font-mono") || "monospace"}`,
  };
}

const inside = (view, size, points) =>
  points.every(({ x, y }) => {
    const [sx, sy] = toScreen(view, size, x, y);
    return sx >= 0 && sx <= size.width && sy >= 0 && sy <= size.height;
  });

/* The fitted view stays until something leaves it, so the map does not breathe with every step of a robot. */
function useFit(marks, size, session) {
  const last = useRef(null);
  return useMemo(() => {
    const key = `${session} ${size.width} ${size.height}`;
    if (last.current?.key !== key || !inside(last.current.view, size, marks)) last.current = { key, view: fitView(marks, size) };
    return last.current.view;
  }, [marks, size, session]);
}

/** view: a fixed view, or left out for one that fits itself. With onChoose a click picks a thing. It never sends anything to a robot. */
export function MapCanvas({ world, view: fixed, height = 220, chosen, onChoose, label }) {
  const box = useRef(null);
  const canvas = useRef(null);
  const drag = useRef(null);
  const theme = useTheme();
  const width = useWidth(box);
  const size = useMemo(() => ({ width, height }), [width, height]);
  const marks = useMemo(() => worldMarks(world), [world]);
  const fitted = useFit(marks, size, world.session);
  const [moved, setMoved] = useState(null);
  const view = fixed ?? moved ?? fitted;

  useEffect(() => {
    const ctx = canvas.current.getContext("2d");
    if (!ctx) return;
    const ratio = window.devicePixelRatio || 1;
    canvas.current.width = Math.round(size.width * ratio);
    canvas.current.height = Math.round(size.height * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    drawWorld(ctx, { world, view, size, colors: readColors(), chosen });
  }, [world, view, size, chosen, theme]);

  const zoom = (factor) => setMoved(zoomAt(view, size, size.width / 2, size.height / 2, factor));

  function onPointerDown(event) {
    drag.current = { x: event.clientX, y: event.clientY, view, moved: false };
    event.currentTarget.setPointerCapture?.(event.pointerId);
  }

  function onPointerMove(event) {
    const from = drag.current;
    if (!from) return;
    const dx = event.clientX - from.x;
    const dy = event.clientY - from.y;
    if (!from.moved && Math.hypot(dx, dy) < DRAG_PX) return;
    from.moved = true;
    setMoved({ ...from.view, cx: from.view.cx - dx / from.view.scale, cy: from.view.cy + dy / from.view.scale });
  }

  function onPointerUp(event) {
    const from = drag.current;
    drag.current = null;
    if (!from || from.moved) return;
    const area = canvas.current.getBoundingClientRect();
    const name = markAt(marks, view, size, event.clientX - area.left, event.clientY - area.top);
    if (name) onChoose(name);
  }

  const hands = onChoose
    ? { onPointerDown, onPointerMove, onPointerUp, onPointerCancel: () => (drag.current = null), style: { height, touchAction: "none" } }
    : { style: { height } };

  return (
    <div className="relative overflow-hidden rounded-xl border border-line" ref={box}>
      <canvas aria-label={label} className="block w-full" ref={canvas} role="img" {...hands} />
      {onChoose && (
        <div className="absolute right-2 top-2 flex gap-1.5">
          <button aria-label="Zoom in" className={CONTROL} onClick={() => zoom(ZOOM)} type="button">
            +
          </button>
          <button aria-label="Zoom out" className={CONTROL} onClick={() => zoom(1 / ZOOM)} type="button">
            −
          </button>
          <button className={CONTROL} onClick={() => setMoved(null)} type="button">
            Show all
          </button>
        </div>
      )}
    </div>
  );
}
