// @vitest-environment jsdom
// Tests the kept packages: one request per version, a new one when the package changes, and no kept failure.
import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { example } from "../testing/fixtures.js";
import { clearPackages, usePackage } from "./packages.js";
import { getStore, setSlices } from "./store.js";

const record = example("onboarding", "robot_record--rover-live");
const hash = (letter) => `sha256:${letter.repeat(64)}`;

let asked;
let answer;

const composer = (up) => setSlices({ conn: { ...getStore().conn, composer: { up, since: 1 } } });

function Show({ robotId = "rover-01", version }) {
  const { data, error, loading } = usePackage(robotId, version);
  return <p>{loading ? "loading" : error ? `failed: ${error.kind}` : data ? `version ${data.version} ${data.robot_id}` : "none"}</p>;
}

beforeEach(() => {
  clearPackages();
  asked = [];
  answer = (robot_id, version) => ({ status: 200, body: { robot_id, version: Number(version) } });
  vi.stubGlobal("fetch", async (path) => {
    asked.push(path);
    const [, robotId, version] = path.match(/robots\/([^/]+)\/versions\/([^/]+)\/package\.json$/);
    const { status, body } = answer(robotId, version);
    return { status, ok: status === 200, text: async () => (body ? JSON.stringify(body) : "") };
  });
});

afterEach(() => vi.unstubAllGlobals());

it("loads one version once for all that ask", async () => {
  render(
    <>
      <Show version={2} />
      <Show version={2} />
    </>,
  );
  expect(await screen.findAllByText("version 2 rover-01")).toHaveLength(2);
  expect(asked).toEqual(["/api/composer/robots/rover-01/versions/2/package.json"]);

  render(<Show version={2} />);
  expect(screen.getAllByText("version 2 rover-01")).toHaveLength(3);
  expect(asked).toHaveLength(1);
});

it("takes the version in use from the robot record", async () => {
  render(<Show />);
  expect(screen.getByText("loading")).toBeTruthy();
  expect(asked).toHaveLength(0);
  act(() => setSlices({ robots: [{ ...record, version: 3 }] }));
  await screen.findByText("version 3 rover-01");
  act(() => setSlices({ robots: [{ ...record, version: 4 }] }));
  await screen.findByText("version 4 rover-01");
  expect(asked).toHaveLength(2);
});

it("has none for a robot without an approved version", () => {
  setSlices({ robots: [] });
  render(<Show />);
  expect(screen.getByText("none")).toBeTruthy();
  expect(asked).toHaveLength(0);
});

it("does not keep a failure and loads again when the Composer is back", async () => {
  answer = () => ({ status: 503 });
  render(<Show version={2} />);
  await screen.findByText("failed: down");
  act(() => composer(false));
  await waitFor(() => expect(asked).toHaveLength(2));
  answer = (robot_id, version) => ({ status: 200, body: { robot_id, version: Number(version) } });
  act(() => composer(true));
  await screen.findByText("version 2 rover-01");
});

it("loads a version under review again when its run has another plan", async () => {
  const run = (plan_hash) => [{ run_id: "c7", robot_id: "rover-01", state: "reviewing", plan_hash }];
  // Version 2 is live meanwhile: its hash says nothing about the version under review.
  setSlices({ robots: [{ ...record, version: 2 }], runs: run(hash("a")) });
  render(<Show version={3} />);
  await screen.findByText("version 3 rover-01");
  act(() => setSlices({ runs: run(hash("b")) }));
  await waitFor(() => expect(asked).toHaveLength(2));
});

it("shows none when the Composer has no such version, and asks again the next time", async () => {
  const known = answer;
  answer = () => ({ status: 404 });
  const { unmount } = render(<Show version={9} />);
  await screen.findByText("none");
  unmount();
  answer = known;
  render(<Show version={9} />);
  await screen.findByText("version 9 rover-01");
});
