// The box at the bottom of the Mission tab: takes a goal, or a message while the mission runs.
import { useState } from "react";
import { useAction } from "../api/useAction.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { SendIcon } from "../ui/icons.jsx";
import { takesMessages } from "./threadModel.js";

export const GOAL_BOX_ID = "mission-input";
const MAX_WORDS = 500;
const SHOW_COUNT_FROM = 450;

/**
 * block: null, or { reason } while the box takes nothing.
 * text and onText are left out when nobody else fills the box. onStart(words) and onMessage(words, when) give a Promise.
 */
export function GoalBox({ mission, block, onStart, onMessage, text, onText }) {
  const [own, setOwn] = useState("");
  const words = text ?? own;
  const setWords = onText ?? setOwn;
  const { run, busy, error, clear } = useAction();
  const messaging = takesMessages(mission);
  const typed = words.trim();
  const off = Boolean(block) || !typed;

  const send = (when) => {
    if (off) return;
    run(async () => {
      await (messaging ? onMessage(typed, when) : onStart(typed));
      setWords("");
    });
  };

  function onKeyDown(event) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    send("now");
  }

  return (
    <div className="sticky bottom-0 mx-auto w-full max-w-[860px] flex-none bg-panel px-4 pb-5 pt-3 sm:px-6 lg:static">
      {block && (
        <p className="mb-2 px-1 text-[14px] text-warn" id="goal-box-reason" role="status">
          {block.reason}
        </p>
      )}
      <div className="mb-2 empty:hidden">
        <ActionError error={error} onClose={clear} />
      </div>
      <div className="rounded-2xl border border-line-strong bg-card p-3 shadow-float focus-within:ring-2 focus-within:ring-coral/50">
        <label className="sr-only" htmlFor={GOAL_BOX_ID}>
          {messaging ? "Message for the running mission" : "Goal for the fleet"}
        </label>
        <textarea
          aria-describedby={block ? "goal-box-reason" : undefined}
          className="block max-h-48 min-h-[52px] w-full resize-none bg-transparent px-1 text-[15px] leading-relaxed placeholder:text-faint focus:outline-none"
          disabled={Boolean(block)}
          id={GOAL_BOX_ID}
          maxLength={MAX_WORDS}
          onChange={(event) => setWords(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder={messaging ? "Tell Hive what to change" : "Type a goal"}
          readOnly={busy}
          rows={2}
          value={words}
        />
        <div className="mt-2 flex flex-wrap items-center justify-end gap-2">
          {words.length >= SHOW_COUNT_FROM && (
            <span className="mr-auto text-[13px] text-faint">
              {words.length} of {MAX_WORDS} characters
            </span>
          )}
          {messaging && (
            <Button disabled={off || busy} onClick={() => send("next_stage")} title="Hive reads it when the running stage is over">
              Send after this stage
            </Button>
          )}
          <Button
            busy={busy}
            disabled={off}
            kind="primary"
            onClick={() => send("now")}
            title={messaging ? "Holds the robots and plans again" : undefined}
          >
            {!busy && <SendIcon size={16} />}
            {messaging ? "Send now" : "Send goal"}
          </Button>
        </div>
      </div>
      <p className="mt-2 px-1 text-[13px] text-faint">Version 1 understands an object&apos;s kind, color and size only.</p>
    </div>
  );
}
