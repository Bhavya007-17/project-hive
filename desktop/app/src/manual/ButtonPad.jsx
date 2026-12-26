// Draws one button per entry of the robot's remote-control list, by group, and drives with the keys W A S D and the arrows.
import { useEffect, useRef } from "react";
import { useName } from "../api/session.js";
import {
  ArrowDownIcon,
  ArrowUpIcon,
  GripperCloseIcon,
  GripperOpenIcon,
  RotateLeftIcon,
  RotateRightIcon,
} from "../ui/icons.jsx";
import { Eyebrow } from "../ui/Section.jsx";
import { KEYS, controlForKey, controlState, fixedValues, groupControls, plainKey, releaseText } from "./controls.js";
import { HoldButton } from "./HoldButton.jsx";

const HEADS = [
  ["drive", "Drive"],
  ["height", "Height"],
  ["arm", "Arm"],
  ["gripper", "Gripper"],
  ["other", "More"],
];

const turned = (turn) => (props) => <ArrowUpIcon className={turn} {...props} />;

const ICONS = {
  drive_forward: ArrowUpIcon,
  fly_forward: ArrowUpIcon,
  drive_back: ArrowDownIcon,
  fly_back: ArrowDownIcon,
  turn_left: RotateLeftIcon,
  turn_right: RotateRightIcon,
  fly_left: turned("-rotate-90"),
  fly_right: turned("rotate-90"),
  fly_up: ArrowUpIcon,
  fly_down: ArrowDownIcon,
  gripper_open: GripperOpenIcon,
  gripper_close: GripperCloseIcon,
};

const CROSS = { gridTemplateAreas: '". f ." "l . r" ". b ."', gridTemplateColumns: "repeat(3, auto)" };
const AREA = {
  drive_forward: "[grid-area:f]",
  fly_forward: "[grid-area:f]",
  drive_back: "[grid-area:b]",
  fly_back: "[grid-area:b]",
  turn_left: "[grid-area:l]",
  fly_left: "[grid-area:l]",
  turn_right: "[grid-area:r]",
  fly_right: "[grid-area:r]",
};

const keysOf = (controls, id) => Object.keys(KEYS).filter((key) => controlForKey(controls, key) === id);
const isTyping = (target) => target instanceof Element && target.closest("input, textarea, select, [contenteditable='true']") !== null;
const dialogOpen = () => document.querySelector('[aria-modal="true"]') !== null;
const withModifier = (event) => event.ctrlKey || event.metaKey || event.altKey;

/* Keys drive while the pad is on screen, never while somebody types and never behind a dialog. */
function useDriveKeys(controls, stateOf, press, release) {
  const latest = useRef(null);
  latest.current = { controls, stateOf, press, release };

  useEffect(() => {
    let heldKey = null;

    function letGo() {
      heldKey = null;
      latest.current.release();
    }

    function onKeyDown(event) {
      const now = latest.current;
      if (event.key === " ") {
        if (heldKey !== null) event.preventDefault();
        letGo();
        return;
      }
      if (withModifier(event)) {
        // The browser may not report the release of a key while Alt, Ctrl or the system key is down.
        if (heldKey !== null) letGo();
        return;
      }
      if (event.defaultPrevented || isTyping(event.target) || dialogOpen()) return;
      const id = controlForKey(now.controls, event.key);
      if (!id) return;
      event.preventDefault();
      if (event.repeat || !now.stateOf(id).enabled) return;
      heldKey = plainKey(event.key);
      now.press(id);
    }

    function onKeyUp(event) {
      if (heldKey !== null && plainKey(event.key) === heldKey) letGo();
    }

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      if (heldKey !== null) letGo();
    };
  }, []);
}

/* One line when all buttons are grey for the same reason, else one line per reason with its buttons. */
function Reasons({ controls, stateOf }) {
  const byReason = new Map();
  for (const control of controls) {
    const { enabled, reason } = stateOf(control.id);
    if (!enabled) byReason.set(reason, [...(byReason.get(reason) ?? []), control.label]);
  }
  return [...byReason].map(([reason, labels]) => (
    <p className="text-[14px] text-warn" key={reason} role="status">
      {labels.length < controls.length && <span className="text-muted">{labels.join(", ")}: </span>}
      <span>{reason}</span>
    </p>
  ));
}

export function ButtonPad({ pkg, status, hold, large = false }) {
  const name = useName();
  const controls = pkg?.remote_control?.controls ?? [];
  const states = new Map(controls.map((control) => [control.id, controlState({ control, pkg, status, name })]));
  const stateOf = (id) => states.get(id) ?? { enabled: false, reason: null };

  const robotId = pkg?.robot_id;
  const heldId = hold.held && hold.held.robotId === robotId ? hold.held.button : null;
  const press = (id) => hold.press(robotId, id);
  useDriveKeys(controls, stateOf, press, hold.release);

  // The pilot, a stop or a lost link ends a hold that a key started too.
  const blocked = heldId !== null && !stateOf(heldId).enabled;
  const release = hold.release;
  useEffect(() => {
    if (blocked) release();
  }, [blocked, release]);

  if (controls.length === 0) {
    return (
      <p className="text-[14px] text-muted" role="status">
        {pkg ? "This robot has no buttons for driving by hand." : "The robot's button list is not loaded."}
      </p>
    );
  }

  const groups = groupControls(controls);
  const button = (control, className) => {
    const IconOf = ICONS[control.id];
    const keys = keysOf(controls, control.id);
    return (
      <HoldButton
        active={heldId === control.id}
        aria-keyshortcuts={keys.length > 0 ? keys.map((key) => (key.length === 1 ? key.toUpperCase() : key)).join(" ") : undefined}
        className={className}
        enabled={stateOf(control.id).enabled}
        icon={IconOf ? <IconOf size={large ? 26 : 20} /> : null}
        key={control.id}
        label={control.label}
        onPress={() => press(control.id)}
        onRelease={hold.release}
        reason={stateOf(control.id).reason}
        title={[fixedValues(control), releaseText(control)].filter(Boolean).join(". ")}
      />
    );
  };
  const cell = large ? "size-28" : "size-24";

  return (
    <div className="space-y-5">
      <Reasons controls={controls} stateOf={stateOf} />
      <div className="flex flex-wrap items-start gap-x-10 gap-y-6">
        {HEADS.filter(([group]) => groups[group].length > 0).map(([group, head]) => (
          <div aria-label={head} key={group} role="group">
            <Eyebrow className="mb-2">{head}</Eyebrow>
            {group === "drive" ? (
              <div className="grid w-fit gap-2" style={CROSS}>
                {groups.drive.map((c) => button(c, `${cell} flex-col rounded-3xl px-2 text-center text-[14px] ${AREA[c.id] ?? ""}`))}
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-2">
                {groups[group].map((c) => button(c, `${large ? "min-h-14" : "min-h-11"} px-4 text-[14px]`))}
              </div>
            )}
          </div>
        ))}
      </div>
      {controlForKey(controls, "w") && (
        <p className="text-[14px] text-muted">
          Hold <kbd className="kbd">W</kbd> <kbd className="kbd">A</kbd> <kbd className="kbd">S</kbd> <kbd className="kbd">D</kbd> or
          the arrows to drive. Let go to stop. <kbd className="kbd">Space</kbd> lets go too.
        </p>
      )}
    </div>
  );
}
