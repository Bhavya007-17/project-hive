// @vitest-environment jsdom
// The address and the tab it opens.
import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { go, href, parseRoute, useRoute } from "./route.js";

afterEach(() => window.history.replaceState(null, "", "/"));

test("an address opens its tab with its parts", () => {
  expect(parseRoute("#/fleet/rover-01")).toEqual({ tab: "fleet", parts: ["rover-01"] });
  expect(parseRoute("#/composer/run/c7/tests")).toEqual({ tab: "composer", parts: ["run", "c7", "tests"] });
  expect(parseRoute("#/models")).toEqual({ tab: "models", parts: [] });
});

test("an empty or unknown address opens the Mission tab", () => {
  for (const hash of ["", "#", "#/", "#main", "#/nothing/here", undefined]) {
    expect(parseRoute(hash)).toEqual({ tab: "mission", parts: [] });
  }
});

test("a name with spaces, slashes or a broken escape survives", () => {
  expect(href("map", "red box/2")).toBe("#/map/red%20box%2F2");
  expect(parseRoute(href("map", "red box/2"))).toEqual({ tab: "map", parts: ["red box/2"] });
  expect(parseRoute("#/map/100%")).toEqual({ tab: "map", parts: ["100%"] });
});

test("a screen follows the address", () => {
  const { result, unmount } = renderHook(() => useRoute());
  expect(result.current.tab).toBe("mission");
  act(() => {
    go("fleet", "mule-01");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(window.location.hash).toBe("#/fleet/mule-01");
  expect(result.current).toEqual({ tab: "fleet", parts: ["mule-01"] });
  unmount();
});
