// @vitest-environment jsdom
// Tests Value: the value with its source, the word for a list value, old values, unknown, and not reported.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { word } from "../api/words.js";
import { Value } from "./Value.jsx";

const field = (value, seen_at = 1000, from = "gateway") => ({ value, from, seen_at });

describe("Value", () => {
  it("shows the name, the value and the source with its age", () => {
    render(<Value field={field(0.02, 1000)} format={(v) => `${v} s`} name="Last message" now={1005} />);
    expect(screen.getByText("Last message")).toBeTruthy();
    expect(screen.getByText("0.02 s")).toBeTruthy();
    expect(screen.getByText("gateway, 5 s ago")).toBeTruthy();
  });

  it("shows the label of a list value and its meaning as the title", () => {
    render(<Value field={field("synced")} list="gateway:clock_state" name="Clock" now={1000} />);
    const text = screen.getByText("Synced");
    expect(text.getAttribute("title")).toBe(word("gateway:clock_state", "synced").means);
  });

  it("says not reported when the field is missing", () => {
    render(<Value field={undefined} name="Latch epoch" now={1000} />);
    expect(screen.getByText("not reported")).toBeTruthy();
    expect(screen.queryByText(/ago/)).toBeNull();
  });

  it("shows unknown as Unknown, in the warn tone, never as a value", () => {
    render(<Value field={field("unknown")} list="gateway:clock_state" name="Clock" now={1000} />);
    const text = screen.getByText("Unknown");
    expect(text.className).toContain("text-warn");
  });

  it("marks a value older than the limit as old and faded", () => {
    const { container } = render(<Value field={field("ok", 990)} name="Link" now={1000} />);
    expect(screen.getByText("old")).toBeTruthy();
    expect(container.firstChild.className).toContain("opacity-60");
  });

  it("does not mark a fresh value as old", () => {
    render(<Value field={field("ok", 999)} name="Link" now={1000} />);
    expect(screen.queryByText("old")).toBeNull();
  });

  it("never marks a value old when the limit is infinite", () => {
    render(<Value field={field("live", 1)} name="Onboarding" now={1_000_000} staleAfterS={Infinity} />);
    expect(screen.queryByText("old")).toBeNull();
  });

  it("uses the tone it is given", () => {
    render(<Value field={field("on")} name="E-stop" now={1000} tone="danger" />);
    expect(screen.getByText("on").className).toContain("text-danger");
  });

  it("draws markup in a value as text", () => {
    render(<Value field={field("<i>x</i>")} name="Note" now={1000} />);
    expect(screen.getByText("<i>x</i>")).toBeTruthy();
  });
});
