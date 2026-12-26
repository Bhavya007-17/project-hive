// Asks for a look at one thing: kept pictures, or a live feed with an end. No robot moves for it.
import { useState } from "react";
import { askView, pictureUrl } from "../api/exec.js";
import { useMission } from "../api/hooks.js";
import { serverNow } from "../api/time.js";
import { useAction } from "../api/useAction.js";
import { label, values } from "../api/words.js";
import { href } from "../shell/route.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Dialog } from "../ui/Dialog.jsx";
import { clock, duration } from "../ui/text.js";

const FEED_S = [30, 60, 120, 300, 600];
const KEPT_S = "60";

function Picture({ missionId, id, target, place }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <p className="text-[14px] text-muted">The picture is not in the mission folder.</p>;
  return (
    <img
      alt={`Kept picture ${place} of ${target}`}
      className="w-full rounded-lg border border-line"
      onError={() => setFailed(true)}
      src={pictureUrl(missionId, id)}
    />
  );
}

function Answer({ answer, target, onClose }) {
  if (answer.feedUntil) {
    return (
      <div role="status">
        <p>The feed runs until {clock(answer.feedUntil)}. Its pictures come over the live map feed.</p>
        <a className="mt-2 inline-block underline hover:text-ink" href={href("map")} onClick={onClose}>
          Show the 3D view
        </a>
      </div>
    );
  }
  if (answer.pictures.length === 0) return <p role="status">Nobody has such a picture.</p>;
  return (
    <ul aria-label="Kept pictures, newest first" className="space-y-3">
      {answer.pictures.map((id, i) => (
        <li key={id}>
          <Picture id={id} missionId={answer.missionId} place={i + 1} target={target} />
        </li>
      ))}
    </ul>
  );
}

function Pick({ name, value, onChange, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[14px] text-muted">{name}</span>
      <select className="field" onChange={(event) => onChange(event.target.value)} value={value}>
        {children}
      </select>
    </label>
  );
}

/** target: an object, a robot or a robot part. robots: the robot ids that can be asked. */
export function ViewRequest({ target, robots, onClose }) {
  const { state: mission } = useMission();
  const [robotId, setRobotId] = useState("");
  const [cameraKind, setCameraKind] = useState("");
  const [live, setLive] = useState(false);
  const [maxAge, setMaxAge] = useState(KEPT_S);
  const [seconds, setSeconds] = useState(FEED_S[0]);
  const [answer, setAnswer] = useState(null);
  const { run, busy, error, clear } = useAction();

  const missionId = mission?.mission_id;
  const open = Boolean(missionId) && mission.state !== "ended";
  const maxAgeS = Number(maxAge);
  let reason;
  if (!open) reason = "Views need an open mission.";
  else if (!live && !(maxAgeS > 0)) reason = "Give an age above 0 seconds.";

  async function ask() {
    setAnswer(null);
    const what = live ? { live: true, seconds } : { live: false, maxAgeS };
    const got = await run(() => askView({ target, robotId: robotId || undefined, cameraKind: cameraKind || undefined, ...what }));
    if (!got) return;
    setAnswer(got.feed ? { feedUntil: serverNow() + seconds } : { missionId, pictures: got.pictures ?? [] });
  }

  return (
    <Dialog
      actions={
        <Button busy={busy} disabled={Boolean(reason)} kind="primary" onClick={ask} reason={reason}>
          {live ? "Start live feed" : "Show kept pictures"}
        </Button>
      }
      onClose={onClose}
      title={`Ask for a view of ${target}`}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Pick name="Robot" onChange={setRobotId} value={robotId}>
          <option value="">Any robot</option>
          {robots.map((id) => (
            <option key={id} value={id}>
              {id}
            </option>
          ))}
        </Pick>
        <Pick name="Camera" onChange={setCameraKind} value={cameraKind}>
          <option value="">Any camera</option>
          {values("perception:camera_kind").map(({ value, means }) => (
            <option key={value} title={means} value={value}>
              {label("perception:camera_kind", value)}
            </option>
          ))}
        </Pick>
      </div>
      <fieldset className="mt-4 space-y-3">
        <legend className="mb-1 text-[14px] text-muted">What to show</legend>
        <label className="flex items-center gap-2">
          <input checked={!live} name="view-kind" onChange={() => setLive(false)} type="radio" />
          Kept pictures
        </label>
        <label className="flex items-center gap-2">
          <input checked={live} name="view-kind" onChange={() => setLive(true)} type="radio" />
          Live, one picture a second
        </label>
      </fieldset>
      <div className="mt-4">
        {live ? (
          <Pick name="End after" onChange={(value) => setSeconds(Number(value))} value={seconds}>
            {FEED_S.map((s) => (
              <option key={s} value={s}>
                {duration(s)}
              </option>
            ))}
          </Pick>
        ) : (
          <label className="block">
            <span className="mb-1 block text-[14px] text-muted">Not older than, in seconds</span>
            <input className="field" min="1" onChange={(event) => setMaxAge(event.target.value)} type="number" value={maxAge} />
          </label>
        )}
      </div>
      {error && (
        <div className="mt-4">
          <ActionError error={error} onClose={clear} />
        </div>
      )}
      {answer && (
        <div className="mt-4">
          <Answer answer={answer} onClose={onClose} target={target} />
        </div>
      )}
    </Dialog>
  );
}
