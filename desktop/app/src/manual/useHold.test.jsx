// @vitest-environment jsdom
// Tests that every way of letting go ends the motion, with a gateway that moves a robot while a hold is alive.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RequestError } from "../api/request.js";
import { setName } from "../api/session.js";
import { HoldButton } from "./HoldButton.jsx";
import { useHold } from "./useHold.js";

const world = vi.hoisted(() => ({
  bodies: [],
  beacons: [],
  moving: null,
  answer: null,
  refusals: [],
  stopFns: new Set(),
}));

vi.mock("../api/gateway.js", () => {
  const take = (robotId, body) => {
    world.bodies.push({ robotId, ...body });
    if (body.pressed) world.moving = { robotId, button: body.button, hold: body.hold_id };
    else if (world.moving?.hold === body.hold_id) world.moving = null;
  };
  return {
    postHold: async (robotId, body) => {
      take(robotId, body);
      return world.answer ? world.answer(body) : { accepted: true };
    },
    beaconHold: (robotId, body) => {
      world.beacons.push(body);
      take(robotId, body);
      return true;
    },
  };
});
vi.mock("../stop/useStop.js", () => ({
  onStop: (fn) => {
    world.stopFns.add(fn);
    return () => world.stopFns.delete(fn);
  },
}));
vi.mock("../fleet/fleetModel.js", () => ({ noteRefusal: (robotId, error) => world.refusals.push([robotId, error.code]) }));
vi.mock("../api/session.js", async (importOriginal) => {
  const real = await importOriginal();
  return {
    ...real,
    requireName: () => {
      world.asked += 1;
      return real.requireName();
    },
  };
});

let hold;
function Screen({ enabled = true }) {
  hold = useHold();
  return (
    <>
      <HoldButton
        active={hold.held?.button === "drive_forward"}
        enabled={enabled}
        label="Forward"
        onPress={() => hold.press("rover-01", "drive_forward")}
        onRelease={hold.release}
      />
      <HoldButton
        active={hold.held?.button === "turn_left"}
        enabled
        label="Turn left"
        onPress={() => hold.press("rover-01", "turn_left")}
        onRelease={hold.release}
      />
      <input aria-label="Notes" />
      <p>{hold.error?.words ?? "no error"}</p>
    </>
  );
}

const forward = () => screen.getByRole("button", { name: "Forward" });
const left = () => screen.getByRole("button", { name: "Turn left" });
const later = (ms) => act(() => vi.advanceTimersByTimeAsync(ms));
const setVisibility = (value) => Object.defineProperty(document, "visibilityState", { configurable: true, value });

async function holdForward() {
  fireEvent.pointerDown(forward(), { button: 0, buttons: 1, pointerId: 1, isPrimary: true });
  await later(300);
  expect(world.moving).toMatchObject({ robotId: "rover-01", button: "drive_forward" });
  expect(hold.held).toEqual({ robotId: "rover-01", button: "drive_forward" });
  expect(forward().getAttribute("aria-pressed")).toBe("true");
}

async function expectStill() {
  expect(world.moving).toBeNull();
  const sent = world.bodies.length;
  await later(1000);
  expect(world.bodies).toHaveLength(sent);
  expect(world.moving).toBeNull();
  expect(hold.held).toBeNull();
  const last = world.bodies.at(-1);
  expect(last.pressed).toBe(false);
  expect(last.hold_id).toBe(world.bodies[0].hold_id);
}

beforeEach(() => {
  vi.useFakeTimers();
  Object.assign(world, { bodies: [], beacons: [], moving: null, answer: null, refusals: [], asked: 0 });
  setName("Sam");
});
afterEach(() => {
  delete document.visibilityState;
});

describe("every way of letting go ends the motion", () => {
  const ways = {
    "pointer up on the button": () => fireEvent.pointerUp(forward(), { pointerId: 1 }),
    "pointer up beside the button": () => fireEvent.pointerUp(document.body, { pointerId: 1 }),
    "pointer cancel": () => fireEvent.pointerCancel(forward(), { pointerId: 1 }),
    "pointer cancel beside the button": () => fireEvent.pointerCancel(document.body, { pointerId: 1 }),
    "lost pointer capture": () => fireEvent.lostPointerCapture(forward(), { pointerId: 1 }),
    "the window loses the focus": () => fireEvent.blur(window),
    "the button loses the focus": () => fireEvent.blur(forward()),
    "the tab is hidden": () => {
      setVisibility("hidden");
      fireEvent(document, new Event("visibilitychange"));
    },
    "a second pointer on the same button": () => fireEvent.pointerDown(forward(), { button: 0, pointerId: 2, pointerType: "touch", isPrimary: false }),
    "a second pointer on another button": () => fireEvent.pointerDown(left(), { button: 0, pointerId: 2, pointerType: "touch", isPrimary: false }),
    "a second pointer beside the buttons": () => fireEvent.pointerDown(document.body, { button: 0, pointerId: 2, pointerType: "touch", isPrimary: false }),
    "STOP is pressed": () => act(() => world.stopFns.forEach((fn) => fn())),
  };

  for (const [name, letGo] of Object.entries(ways)) {
    it(name, async () => {
      render(<Screen />);
      await holdForward();
      letGo();
      await expectStill();
      expect(world.bodies.filter((b) => !b.pressed)).toHaveLength(1);
      expect(forward().getAttribute("aria-pressed")).toBe("false");
    });
  }

  it("the page closes: the end goes out as a beacon", async () => {
    render(<Screen />);
    await holdForward();
    fireEvent(window, new Event("pagehide"));
    await expectStill();
    expect(world.beacons).toHaveLength(1);
    expect(world.beacons[0]).toMatchObject({ button: "drive_forward", pressed: false });
  });

  it("the screen goes away", async () => {
    const { unmount } = render(<Screen />);
    await holdForward();
    unmount();
    expect(world.moving).toBeNull();
    const sent = world.bodies.length;
    await later(1000);
    expect(world.bodies).toHaveLength(sent);
    expect(vi.getTimerCount()).toBe(0);
    expect(world.stopFns.size).toBe(0);
  });

  it("the screen goes away: every listener of the hold is taken away again", () => {
    render(<Screen />).unmount(); // After this React has its own listeners in place.
    const spies = [window, document].map((target) => ({
      add: vi.spyOn(target, "addEventListener"),
      remove: vi.spyOn(target, "removeEventListener"),
    }));
    try {
      const { unmount } = render(<Screen />);
      const added = spies.map((spy) => [...spy.add.mock.calls]);
      expect(added.flat().map(([name]) => name).sort()).toEqual(
        ["blur", "pagehide", "pointercancel", "pointerdown", "pointerup", "visibilitychange"],
      );
      unmount();
      spies.forEach((spy, i) => {
        for (const call of added[i]) expect(spy.remove.mock.calls).toContainEqual(call);
      });
    } finally {
      vi.restoreAllMocks();
    }
  });

  it("the screen goes away while a hold runs that no pointer started", async () => {
    const { unmount } = render(<Screen />);
    act(() => hold.press("rover-01", "drive_forward"));
    await later(300);
    expect(world.moving).not.toBeNull();
    unmount();
    expect(world.moving).toBeNull();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("the button becomes grey", async () => {
    const { rerender } = render(<Screen />);
    await holdForward();
    rerender(<Screen enabled={false} />);
    await expectStill();
  });

  it("an answer is lost", async () => {
    render(<Screen />);
    await holdForward();
    world.answer = () => Promise.reject(new RequestError({ kind: "down", service: "rover-01", words: "no answer" }));
    await later(250);
    await expectStill();
    expect(screen.getByText("The gateway does not answer. The robot stops by itself within 0.5 s.")).toBeTruthy();
    expect(hold.robotId).toBe("rover-01");
    expect(world.refusals).toEqual([]);
  });

  it("the gateway refuses: the words are kept, noted for this robot, and shown until the next press", async () => {
    render(<Screen />);
    await holdForward();
    world.answer = (body) =>
      body.pressed
        ? Promise.reject(new RequestError({ kind: "refused", status: 409, service: "rover-01", code: "latched", words: "The robot is stopped." }))
        : Promise.resolve({});
    await later(250);
    await expectStill();
    fireEvent.pointerUp(forward(), { pointerId: 1 });
    expect(screen.getByText("The robot is stopped.")).toBeTruthy();
    expect(world.refusals).toEqual([["rover-01", "latched"]]);

    world.answer = null;
    fireEvent.pointerDown(forward(), { button: 0, buttons: 1, pointerId: 1 });
    await later(1);
    expect(screen.getByText("no error")).toBeTruthy();
    expect(world.moving).not.toBeNull();
  });
});

describe("a hold that goes on", () => {
  it("survives that another element loses the focus because of the press", async () => {
    render(<Screen />);
    const notes = screen.getByLabelText("Notes");
    notes.focus();
    await holdForward();
    act(() => forward().focus());
    await later(500);
    expect(world.moving).not.toBeNull();
    expect(hold.held).not.toBeNull();
  });

  it("can start again after each release: a release does not lock the robot", async () => {
    render(<Screen />);
    await holdForward();
    fireEvent.pointerUp(forward(), { pointerId: 1 });
    expect(world.moving).toBeNull();
    fireEvent.pointerDown(forward(), { button: 0, buttons: 1, pointerId: 1 });
    await later(1);
    expect(world.moving).not.toBeNull();
    expect(new Set(world.bodies.map((b) => b.hold_id)).size).toBe(2);
  });
});

describe("the name", () => {
  it("is asked before the first press, and that press moves nothing even when the name comes while the button is down", async () => {
    sessionStorage.clear();
    render(<Screen />);
    fireEvent.pointerDown(forward(), { button: 0, buttons: 1, pointerId: 1 });
    await later(500);
    expect(world.bodies).toEqual([]);
    expect(world.asked).toBe(1);
    act(() => setName("Kim"));
    await later(500);
    expect(world.bodies).toEqual([]);
    fireEvent.pointerUp(forward(), { pointerId: 1 });

    fireEvent.pointerDown(forward(), { button: 0, buttons: 1, pointerId: 1 });
    await later(1);
    expect(world.bodies[0]).toMatchObject({ by: "Kim", pressed: true });
    expect(world.asked).toBe(1);
  });
});

describe("a press that nothing could end", () => {
  it("is not taken while the tab is hidden", async () => {
    render(<Screen />);
    setVisibility("hidden");
    act(() => hold.press("rover-01", "drive_forward"));
    await later(300);
    expect(world.bodies).toEqual([]);
  });

  it("is not taken after the screen is gone", async () => {
    const { unmount } = render(<Screen />);
    const { press } = hold;
    unmount();
    press("rover-01", "drive_forward");
    await later(300);
    expect(world.bodies).toEqual([]);
  });
});
