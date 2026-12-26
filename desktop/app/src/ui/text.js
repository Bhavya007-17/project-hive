// Pure text helpers: times, ages, lengths, angles, robot parts and task names, written the same way on every screen.
const NONE = "not reported";
const two = (n) => String(n).padStart(2, "0");
const finite = (x) => typeof x === "number" && Number.isFinite(x);

export function clock(at) {
  if (!finite(at)) return "";
  const d = new Date(at * 1000);
  return `${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}`;
}

export function ago(at, now) {
  if (!finite(at) || !finite(now)) return "";
  const s = Math.max(0, now - at);
  if (s < 2) return "just now";
  if (s < 60) return `${Math.floor(s)} s ago`;
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  return `${Math.floor(s / 3600)} h ago`;
}

export function duration(seconds) {
  if (!finite(seconds) || seconds < 0) return NONE;
  const s = Math.round(seconds);
  if (s < 60) return `${s} s`;
  if (s < 3600) {
    const rest = s % 60;
    return rest ? `${Math.floor(s / 60)} min ${rest} s` : `${Math.floor(s / 60)} min`;
  }
  const min = Math.floor((s % 3600) / 60);
  return min ? `${Math.floor(s / 3600)} h ${min} min` : `${Math.floor(s / 3600)} h`;
}

export function number(value, unit = "", digits = 2) {
  if (!finite(value)) return NONE;
  const text = (Number(value.toFixed(digits)) + 0).toString();
  return unit ? `${text} ${unit}` : text;
}

export function degrees(rad) {
  if (!finite(rad)) return NONE;
  return `${((Number(((rad * 180) / Math.PI).toFixed(1)) + 0).toFixed(1))}°`;
}

const ROBOT_PART = /^([a-z]+-[0-9]{2})\/([a-z_]+)$/;

/** A part of a robot inside a sentence: "mule-01/deck" -> "the deck of mule-01". Every other id stays as it is. */
export function partWords(id) {
  const [, robot, part] = ROBOT_PART.exec(String(id ?? "")) ?? [];
  return robot ? `the ${part.replaceAll("_", " ")} of ${robot}` : String(id ?? "");
}

export const taskName = (id) => String(id ?? "").toUpperCase();

const num = (id) => Number.parseInt(String(id).replace(/\D+/g, ""), 10) || 0;

export function taskNames(ids = []) {
  const sorted = [...new Set(ids)].sort((a, b) => num(a) - num(b));
  const parts = [];
  for (let i = 0; i < sorted.length; ) {
    let j = i;
    while (j + 1 < sorted.length && num(sorted[j + 1]) === num(sorted[j]) + 1) j += 1;
    if (j - i >= 2) parts.push(`${taskName(sorted[i])} to ${taskName(sorted[j])}`);
    else for (let k = i; k <= j; k += 1) parts.push(taskName(sorted[k]));
    i = j + 1;
  }
  return parts.join(", ");
}
