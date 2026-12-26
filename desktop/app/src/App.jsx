// The frame of the app: header, one tab, messages and the name dialog. STOP ALL and its key work on every tab.
import { useState } from "react";
import { useMission, useSim } from "./api/hooks.js";
import { useName } from "./api/session.js";
import { useSlice } from "./api/store.js";
import { useNow } from "./api/time.js";
import ComposerTab from "./composer/ComposerTab.jsx";
import FleetTab from "./fleet/FleetTab.jsx";
import MapTab from "./map/MapTab.jsx";
import MissionTab from "./mission/MissionTab.jsx";
import ModelsPage from "./models/ModelsPage.jsx";
import { Header } from "./shell/Header.jsx";
import { NameDialog } from "./shell/NameDialog.jsx";
import { useRoute } from "./shell/route.js";
import { liveStatus, missionClock, movingRobot } from "./shell/status.js";
import { useAlerts } from "./shell/useAlerts.js";
import { useLeaveWarning } from "./shell/useLeaveWarning.js";
import { useStopKey, useStopRun } from "./stop/useStop.js";
import { ToastRegion } from "./ui/Toasts.jsx";

const SCREENS = {
  mission: () => <MissionTab />,
  fleet: ([robotId]) => <FleetTab robotId={robotId} />,
  map: ([chosen]) => <MapTab chosen={chosen} />,
  composer: (parts) => <ComposerTab parts={parts} />,
  models: () => <ModelsPage />,
};

/* On its own, so that the clock and each fleet status do not redraw the whole open tab. */
function TopBar({ tab, onName }) {
  const { state: mission, log } = useMission();
  const conn = useSlice("conn");
  const sim = useSim();
  const clock = missionClock(mission, log, useNow());
  return (
    <Header
      live={liveStatus(conn, sim)}
      mission={mission}
      moving={conn.exec.up ? movingRobot(mission) : undefined}
      name={useName()}
      now={clock.now}
      onName={onName}
      sim={sim}
      startedAt={clock.startedAt}
      stopRun={useStopRun()}
      tab={tab}
      waiting={useAlerts()}
    />
  );
}

/* The address must stay as it is, because it says which tab is open. */
function skipToMain(event) {
  event.preventDefault();
  document.getElementById("main")?.focus();
}

export default function App() {
  const { tab, parts } = useRoute();
  const [naming, setNaming] = useState(false);
  useStopKey();
  useLeaveWarning();

  return (
    <div className="flex h-dvh flex-col bg-panel">
      <a className="skip-link" href="#main" onClick={skipToMain}>
        Skip to content
      </a>
      <TopBar onName={() => setNaming(true)} tab={tab} />
      <main className="min-w-0 flex-1 overflow-y-auto overscroll-contain outline-none" id="main" key={tab} tabIndex={-1}>
        {SCREENS[tab](parts)}
      </main>
      <ToastRegion />
      <NameDialog onClose={() => setNaming(false)} open={naming} />
    </div>
  );
}
