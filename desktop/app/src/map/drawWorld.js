// Draws the shared world on a 2D canvas: grid, home base, sightings, robot parts, objects and robots. Pure but for the context.
import { niceStep, placeLabels, scaleBar, toScreen, toWorld } from "./mapMath.js";
import { isPart, listWord, statusLook, thingPlace, thingState } from "./worldText.js";

const HOME = "home_base";
const MIN_HALF_PX = 5;
const TAP_PX = 24;
const RING_PX = 16;
const FILL_ALPHA = 0.25;

const finite = (pose) => Number.isFinite(pose?.x_m) && Number.isFinite(pose?.y_m);

/* The robot or thing that carries this one, when a relation is the newest word on its place. */
function carrierOf(world, place) {
  if (!place || place.kind === "pose" || place.kind === "gone") return null;
  if (place.other === HOME) return HOME;
  const robot = place.other.split("/")[0];
  const name = world.robots[robot] ? robot : place.other;
  return finite((world.robots[name] ?? world.objects[name])?.facts.pose?.value) ? name : null;
}

/**
 * What stands where: [{ name, group, x, y, yaw, length, state, riders }].
 * A thing that rides on a robot has no mark of its own: its last measured place is where it was before, so its name stands
 * beside its carrier. A thing whose newest news is a carrier without a place, or an empty last place, is not drawn.
 */
export function worldMarks(world) {
  // The origin of the frame "hive" is the home base (pose.schema.json).
  const marks = [{ name: HOME, group: "home", x: 0, y: 0, yaw: null, length: null, state: "declared", riders: [] }];
  const riders = [];
  const add = (group, thing) => {
    const place = thingPlace(thing);
    const pose = thing.facts.pose?.value;
    // A robot tells its own place, so it never loses its mark, and what it carries stays with it.
    const carrier = group === "robot" ? null : carrierOf(world, place);
    if (carrier && carrier !== thing.name) riders.push([carrier, thing.name]);
    else if (finite(pose) && (place.kind === "pose" || place.kind === "in")) {
      const length = thing.facts.size?.value.length_m ?? null;
      marks.push({ name: thing.name, group, x: pose.x_m, y: pose.y_m, yaw: pose.yaw_rad ?? null, length, state: thingState(thing), riders: [] });
    }
  };
  for (const thing of Object.values(world.sightings)) add("sighting", thing);
  for (const thing of Object.values(world.objects)) add(isPart(thing.name) ? "part" : "object", thing);
  for (const thing of Object.values(world.robots)) add("robot", thing);
  for (const [carrier, name] of riders) marks.find((mark) => mark.name === carrier)?.riders.push(name);
  return marks;
}

/** The thing under the pointer, or null. The home base cannot be chosen. */
export function markAt(marks, view, size, sx, sy) {
  let best = null;
  for (const mark of marks) {
    const [x, y] = toScreen(view, size, mark.x, mark.y);
    const far = Math.hypot(x - sx, y - sy);
    if (mark.group !== "home" && far <= TAP_PX && (!best || far < best.far)) best = { name: mark.name, far };
  }
  return best?.name ?? null;
}

function line(ctx, x0, y0, x1, y1) {
  ctx.beginPath();
  ctx.moveTo(x0, y0);
  ctx.lineTo(x1, y1);
  ctx.stroke();
}

function drawGrid(ctx, { view, size, colors }) {
  const step = niceStep(48 / view.scale);
  const [x0, y1] = toWorld(view, size, 0, 0);
  const [x1, y0] = toWorld(view, size, size.width, size.height);
  ctx.strokeStyle = colors.grid;
  ctx.lineWidth = 1;
  for (let i = Math.ceil(x0 / step); i * step <= x1; i += 1) {
    const [sx] = toScreen(view, size, i * step, 0);
    line(ctx, sx, 0, sx, size.height);
  }
  for (let i = Math.ceil(y0 / step); i * step <= y1; i += 1) {
    const [, sy] = toScreen(view, size, 0, i * step);
    line(ctx, 0, sy, size.width, sy);
  }
}

function text(ctx, words, x, y, color, colors) {
  ctx.lineWidth = 3;
  ctx.strokeStyle = colors.ground;
  ctx.strokeText(words, x, y);
  ctx.fillStyle = color;
  ctx.fillText(words, x, y);
}

function drawHome(ctx, mark, { view, size, colors }) {
  const [x, y] = toScreen(view, size, mark.x, mark.y);
  const long = 0.5 * view.scale;
  ctx.strokeStyle = colors.muted;
  ctx.lineWidth = 1.5;
  line(ctx, x, y, x + long, y);
  line(ctx, x, y, x, y - long);
  text(ctx, "x", x + long + 4, y + 4, colors.muted, colors);
  text(ctx, "y", x - 4, y - long - 6, colors.muted, colors);
}

function outline(ctx, mark, view) {
  ctx.beginPath();
  if (mark.group === "robot" && mark.yaw !== null) {
    ctx.moveTo(12, 0);
    ctx.lineTo(-8, 8);
    ctx.lineTo(-4, 0);
    ctx.lineTo(-8, -8);
    ctx.closePath();
  } else if (mark.group === "object") {
    const half = Math.max(MIN_HALF_PX, ((mark.length ?? 0) * view.scale) / 2);
    ctx.rect(-half, -half, 2 * half, 2 * half);
  } else {
    // A robot without a known heading is a circle: an arrow would claim one.
    ctx.arc(0, 0, mark.group === "robot" ? 9 : 4, 0, 2 * Math.PI);
  }
}

function drawMark(ctx, mark, { view, size, colors }) {
  const look = statusLook(mark.state);
  const [x, y] = toScreen(view, size, mark.x, mark.y);
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(-(mark.yaw ?? 0));
  outline(ctx, mark, view);
  if (look.fill !== "transparent") {
    ctx.globalAlpha = FILL_ALPHA;
    ctx.fillStyle = colors[look.fill];
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  ctx.setLineDash(look.dash);
  ctx.lineWidth = look.width;
  ctx.strokeStyle = colors[look.stroke];
  ctx.stroke();
  ctx.restore();
}

/* A name alone would read as seen there. */
function riderWords(name, world) {
  const state = thingState(world.objects[name]);
  return state === null || state === "observed" ? name : `${name} (${listWord("perception:belief_state", state)})`;
}

function markWords(mark, world) {
  const name = mark.group === "home" ? "home base" : mark.name;
  const color = world.objects[mark.name]?.facts.color?.value;
  const own = color ? `${name}, ${listWord("perception:color_name", color)}` : name;
  return mark.riders.length ? `${own} with ${mark.riders.map((rider) => riderWords(rider, world)).join(", ")}` : own;
}

/* The names to write, in the order in which they choose their place: the chosen thing, then the robots, then the rest. */
function labelsOf(ctx, marks, isChosen, { world, view, size }) {
  return marks
    .filter((mark) => isChosen(mark) || mark.riders.length > 0 || (mark.group !== "part" && mark.group !== "sighting"))
    .map((mark) => {
      const [x, y] = toScreen(view, size, mark.x, mark.y);
      const words = markWords(mark, world);
      const turn = isChosen(mark) ? 0 : mark.group === "robot" ? 1 : 2;
      return { mark, words, turn, x, y, width: ctx.measureText(words).width, below: mark.group === "home" || mark.group === "robot" };
    })
    .sort((a, b) => a.turn - b.turn);
}

function drawLabels(ctx, marks, isChosen, scene) {
  const labels = labelsOf(ctx, marks, isChosen, scene);
  placeLabels(labels, scene.size).forEach(({ left, base }, i) => {
    const { mark, words } = labels[i];
    text(ctx, words, left, base, mark.group === "home" ? scene.colors.muted : scene.colors.ink, scene.colors);
  });
}

function drawRing(ctx, mark, { view, size, colors }) {
  const [x, y] = toScreen(view, size, mark.x, mark.y);
  ctx.beginPath();
  ctx.arc(x, y, RING_PX, 0, 2 * Math.PI);
  ctx.strokeStyle = colors.chosen;
  ctx.lineWidth = 2;
  ctx.stroke();
}

function drawScaleBar(ctx, { view, size, colors }) {
  const bar = scaleBar(view.scale, 80);
  const x = 12;
  const y = size.height - 12;
  ctx.strokeStyle = colors.muted;
  ctx.lineWidth = 2;
  line(ctx, x, y, x + bar.px, y);
  line(ctx, x, y - 5, x, y);
  line(ctx, x + bar.px, y - 5, x + bar.px, y);
  text(ctx, bar.label, x, y - 9, colors.muted, colors);
}

/** colors: { ground, grid, ink, muted, faint, live, warn, predicted, chosen, font } */
export function drawWorld(ctx, { world, view, size, colors, chosen }) {
  const scene = { world, view, size, colors };
  const marks = worldMarks(world);
  const isChosen = (mark) => Boolean(chosen) && (mark.name === chosen || mark.riders.includes(chosen));
  ctx.font = colors.font;
  ctx.fillStyle = colors.ground;
  ctx.fillRect(0, 0, size.width, size.height);
  drawGrid(ctx, scene);
  for (const mark of marks) {
    if (mark.group === "home") drawHome(ctx, mark, scene);
    else drawMark(ctx, mark, scene);
    if (isChosen(mark)) drawRing(ctx, mark, scene);
  }
  drawLabels(ctx, marks, isChosen, scene);
  drawScaleBar(ctx, scene);
}
