// The Mission tab: the thread, the goal box under it, and the right rail. The only file here that reads the store.
import { useEffect, useMemo, useState } from "react";
import { sendMessage, startMission } from "../api/exec.js";
import { useFleet, useMission } from "../api/hooks.js";
import { useNow } from "../api/time.js";
import { RightRail } from "../live/RightRail.jsx";
import { GOAL_BOX_ID, GoalBox } from "./GoalBox.jsx";
import { NOW_ID, Thread } from "./Thread.jsx";
import { goalBlock, newestPlan, threadItems } from "./threadModel.js";

/* The tab goes away while another one is open. A person whose goal was refused re-arms a robot there and then sends the same words. */
let draft = "";

export default function MissionTab() {
  const { state: mission, log, plans, conn } = useMission();
  const { status: fleet } = useFleet();
  const now = useNow();
  const [text, setShown] = useState(draft);
  const items = useMemo(() => threadItems({ mission, log, plans }), [mission, log, plans]);

  /* Only a change of the state moves the page. A line that comes in must not pull the text away from the reader. */
  const version = newestPlan({ mission, log, plans })?.plan_version ?? 0;
  const place = `${mission?.mission_id} ${mission?.state} ${version} ${mission?.question?.question_id ?? ""}`;
  useEffect(() => {
    document.getElementById(NOW_ID)?.scrollIntoView?.({ block: "start" });
  }, [place]);

  function setText(words) {
    draft = words;
    setShown(words);
  }

  function fill(words) {
    setText(words);
    document.getElementById(GOAL_BOX_ID)?.focus();
  }

  return (
    <div className="lg:grid lg:h-full lg:grid-cols-[minmax(0,1fr)_minmax(300px,340px)]">
      <div className="flex min-h-full min-w-0 flex-col lg:h-full lg:min-h-0">
        <div className="flex-1 lg:min-h-0 lg:overflow-y-auto">
          <Thread conn={conn} fleet={fleet} items={items} log={log} mission={mission} now={now} onExample={fill} plans={plans} />
        </div>
        <GoalBox
          block={goalBlock({ mission, conn })}
          mission={mission}
          onMessage={sendMessage}
          onStart={startMission}
          onText={setText}
          text={text}
        />
      </div>
      <RightRail fleet={fleet} mission={mission} now={now} />
    </div>
  );
}
