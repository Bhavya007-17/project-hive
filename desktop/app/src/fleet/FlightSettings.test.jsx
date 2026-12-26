// @vitest-environment jsdom
// Tests the drone's safety settings: value beside wanted value, what blocks flying, reading again, and a gateway that is silent.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { example } from "../testing/fixtures.js";
import { FlightSettings } from "./FlightSettings.jsx";

let settings;
let asked;
const draw = () => act(async () => render(<FlightSettings />));
const cells = (name) => within(screen.getByRole("rowheader", { name }).closest("tr")).getAllByRole("cell").map((c) => c.textContent);

beforeEach(() => {
  asked = [];
  settings = example("gateway", "flight_settings--read");
  vi.stubGlobal("fetch", async (path, init) => {
    asked.push(`${init.method} ${path}`);
    if (!settings) throw new TypeError("Failed to fetch");
    return { ok: true, status: 200, text: async () => JSON.stringify(checkPage(settings)) };
  });
});
afterEach(() => vi.unstubAllGlobals());

describe("FlightSettings", () => {
  it("shows each setting beside the wanted value", async () => {
    settings.settings.push({ name: "SYS_AUTOSTART", value: 4001, fits: true });
    await draw();
    expect(asked).toEqual(["GET /api/gw/drone-01/params"]);
    expect(cells("COM_OF_LOSS_T")).toEqual(["1", "1", "Fits"]);
    expect(cells("NAV_RCL_ACT")).toEqual(["2", "3", "Does not fit"]);
    expect(cells("SYS_AUTOSTART")).toEqual(["4001", "none given", "Fits"]);
    expect(screen.getByText("1 setting does not fit. The drone does not fly.")).toBeTruthy();
    expect(screen.getByText("No fence is loaded.")).toBeTruthy();
  });

  it("a loaded fence blocks flying", async () => {
    settings.settings = [settings.settings[0]];
    settings.fence_loaded = true;
    await draw();
    expect(screen.getByText("A fence is loaded. The drone does not fly.").className).toContain("text-danger");
    expect(screen.queryByText(/not fit/)).toBeNull();
  });

  it("names the gateway when it is silent, and keeps what was read before", async () => {
    await draw();
    settings = null;
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Read again" })));
    expect(asked).toHaveLength(2);
    expect(screen.getByText("The gateway of drone-01 does not answer.")).toBeTruthy();
    expect(cells("COM_OF_LOSS_T")).toEqual(["1", "1", "Fits"]);
  });
});
