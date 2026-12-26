// Drives one robot by hand: the buttons of its list, what the robot reports, hand back, and its camera.
import { useState, useSyncExternalStore } from "react";
import { useFleet, useRobotStatus } from "../api/hooks.js";
import { usePackage } from "../api/packages.js";
import { useNow } from "../api/time.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Card, Eyebrow } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { Value } from "../ui/Value.jsx";
import { ButtonPad } from "./ButtonPad.jsx";
import { CameraView } from "./CameraView.jsx";
import { fixedValues } from "./controls.js";
import { HandBack } from "./HandBack.jsx";
import { useHold } from "./useHold.js";

const NARROW = "(max-width: 639.98px)";
const narrowQuery = () => (typeof window.matchMedia === "function" ? window.matchMedia(NARROW) : null);

function watchWidth(fn) {
  const query = narrowQuery();
  query?.addEventListener("change", fn);
  return () => query?.removeEventListener("change", fn);
}

const useNarrow = () => useSyncExternalStore(watchWidth, () => narrowQuery()?.matches ?? false);

const CAMERA_KINDS = new Set(["color_camera", "mono_camera"]);

function Cameras({ pkg }) {
  const now = useNow(250);
  const cameras = (pkg.streams ?? []).filter((s) => CAMERA_KINDS.has(s.kind) && s.topic);
  const [chosen, setChosen] = useState(null);
  const shown = cameras.find((s) => s.id === chosen) ?? cameras[0];
  if (!shown) return <p className="text-[14px] text-muted">This robot has no camera.</p>;
  return (
    <div className="space-y-2">
      {cameras.length > 1 && (
        <div aria-label="Camera" className="flex w-fit gap-1 rounded-full bg-raised p-1" role="group">
          {cameras.map((s) => (
            <button
              aria-pressed={s === shown}
              className={`min-h-8 rounded-full px-3 text-[13px] font-medium ${s === shown ? "bg-coral text-coral-ink" : "hover:text-ink"}`}
              key={s.id}
              onClick={() => setChosen(s.id)}
              type="button"
            >
              {s.id.replaceAll("_", " ")}
            </button>
          ))}
        </div>
      )}
      <CameraView key={shown.topic} now={now} topic={shown.topic} />
    </div>
  );
}

function HeldLine({ control }) {
  return (
    <p aria-live="polite" className="min-h-6 text-[14px] text-muted">
      {control ? (
        <>
          Held: <span className="font-semibold text-coral">{control.label}</span>
          {fixedValues(control) && <span className="font-mono text-ink"> {fixedValues(control)}</span>}
        </>
      ) : (
        "No button is held."
      )}
    </p>
  );
}

function PackageProblem({ error }) {
  if (error.kind === "down") return <ServiceDown service="composer" />;
  return <ActionError error={error} />;
}

function Panel({ robotId }) {
  const { conn } = useFleet();
  const status = useRobotStatus(robotId);
  const { data: pkg, error: pkgError, loading } = usePackage(robotId);
  const hold = useHold();
  const now = useNow();
  const narrow = useNarrow();

  const heldId = hold.held?.robotId === robotId ? hold.held.button : null;
  const control = pkg?.remote_control?.controls?.find((c) => c.id === heldId);

  return (
    <Card title={`Drive ${robotId} by hand`}>
      <p className="text-[14px] text-muted">Only at the desktop screen, with the robot in sight.</p>
      <div className="mt-4 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,320px)]">
        <div className="space-y-4">
          {conn.up === false && <ServiceDown service="fleet" since={conn.since} />}
          {pkgError && <PackageProblem error={pkgError} />}
          {narrow && <p className="text-[14px] text-warn">Driving works only at the desktop screen.</p>}
          {!narrow && loading && !pkg && (
            <p className="shimmer-text text-[14px]" role="status">
              Loading the buttons of this robot
            </p>
          )}
          {!narrow && (pkg || !loading) && (
            <>
              <ButtonPad hold={hold} large pkg={pkg} status={status} />
              <HeldLine control={control} />
              {hold.robotId === robotId && <ActionError error={hold.error} />}
            </>
          )}
        </div>
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <Value field={status?.mode} list="gateway:control_mode" name="Mode" now={now} />
            <Value field={status?.mode_by} name="Set by" now={now} />
            <Value field={status?.stop} list="gateway:stop_state" name="Stop" now={now} />
          </div>
          <HandBack robotId={robotId} status={status} />
          <div>
            <Eyebrow className="mb-2">Camera</Eyebrow>
            {pkg ? <Cameras pkg={pkg} /> : <p className="text-[14px] text-muted">The camera list is not loaded.</p>}
          </div>
        </div>
      </div>
    </Card>
  );
}

/* A new robot gets a new panel, so a hold, an error or a chosen camera never carries over to it. */
export const ManualPanel = ({ robotId }) => <Panel key={robotId} robotId={robotId} />;
