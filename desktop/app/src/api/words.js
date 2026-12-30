// Words for the closed lists of the shared pages. The lists come from the lists.json files at build time.
import executive from "@contracts/executive/lists.json";
import gateway from "@contracts/gateway/lists.json";
import onboarding from "@contracts/onboarding/lists.json";
import pack from "@contracts/package/lists.json";
import perception from "@contracts/perception/lists.json";

const OWNERS = { executive, gateway, onboarding, package: pack, perception };

const tables = new Map();
for (const [owner, lists] of Object.entries(OWNERS)) {
  for (const [name, list] of Object.entries(lists)) {
    tables.set(`${owner}:${name}`, { entries: list.values, byValue: new Map(list.values.map((e) => [e.value, e])) });
  }
}

function table(list) {
  const found = tables.get(list);
  if (!found) throw new Error(`The list "${list}" does not exist in the shared pages.`);
  return found;
}

export function word(list, value) {
  const entry = table(list).byValue.get(value);
  if (entry) return { ...entry, means: entry.means, known: true };
  return { value, means: `"${value}" is not in this app's list. The app may be older than the service.`, known: false };
}

/* Short names that are not written like plain words. */
const SPELLED = { urdf: "URDF", imu: "IMU", gps: "GPS", ros: "ROS", mavlink: "MAVLink", lidar: "LiDAR", "2d": "2D", "3d": "3D" };

export const means = (list, value) => word(list, value).means;

export function label(list, value) {
  if (value === undefined || value === null) return "not reported";
  table(list);
  const text = String(value).replaceAll("_", " ");
  const plain = text === text.toUpperCase() && /[A-Z]/.test(text) ? text.toLowerCase() : text;
  const spelled = plain.split(" ").map((part) => SPELLED[part] ?? part).join(" ");
  return spelled.charAt(0).toUpperCase() + spelled.slice(1);
}

export const values = (list) => table(list).entries;

export function margin(id) {
  const entry = table("executive:margin").byValue.get(id);
  if (!entry) throw new Error(`The margin "${id}" does not exist in the shared pages.`);
  return { id, means: entry.means, unit: entry.unit, start: entry.start };
}
