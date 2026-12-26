// The top bar on every tab: tabs, the mission, who may move, what waits, and STOP ALL, which is never disabled.
import { StopResults } from "../stop/StopResults.jsx";
import { closeStopRun, stopAll } from "../stop/useStop.js";
import { GearIcon, HiveMark, MoonIcon, SunIcon } from "../ui/icons.jsx";
import { SimTag } from "../ui/SimTag.jsx";
import { setTheme, useTheme } from "../ui/theme.js";
import { LiveDot } from "./LiveDot.jsx";
import { MissionPill } from "./MissionPill.jsx";
import { go, TABS } from "./route.js";
import { Waiting } from "./Waiting.jsx";

/* One row from 1024 px on. Below that the tabs and the mission get a row of their own, which scrolls sideways. */
const BAR =
  "relative flex flex-none flex-wrap items-center border-b border-line bg-sidebar px-3 sm:px-5 lg:h-16 lg:flex-nowrap lg:gap-4";
const MIDDLE =
  "order-last flex min-w-0 basis-full items-center gap-3 overflow-x-auto py-1.5 lg:order-none lg:flex-1 lg:basis-auto";
const TAB = "min-h-10 flex-none rounded-lg px-3 text-[15px] font-medium transition-colors";

function Tabs({ tab }) {
  return (
    <nav aria-label="Views" className="flex flex-none items-center gap-0.5">
      {TABS.map(([id, name]) => (
        <button
          aria-current={tab === id ? "page" : undefined}
          className={`${TAB} ${tab === id ? "bg-card text-ink" : "text-muted hover:bg-card hover:text-ink"}`}
          key={id}
          onClick={() => go(id)}
          type="button"
        >
          {name}
        </button>
      ))}
    </nav>
  );
}

/* moving: a robot id, null when nobody holds the right, undefined when the Executive cannot be asked. */
function Moving({ moving }) {
  if (moving === undefined) return null;
  return (
    <span
      className="w-max max-w-34 flex-none font-mono text-[13px] leading-tight text-muted lg:hidden xl:inline"
      title="Only one robot at a time has the right to move."
    >
      {moving ? `moving: ${moving}` : "nobody has the right to move"}
    </span>
  );
}

function ThemeButton() {
  const theme = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button aria-label={`Switch to ${next} theme`} className="ctl size-10 hover:bg-raised" onClick={() => setTheme(next)} type="button">
      {theme === "dark" ? <SunIcon size={19} /> : <MoonIcon size={19} />}
    </button>
  );
}

export function Header({ tab, mission, startedAt, now, sim, live, moving, name, onName, waiting, stopRun }) {
  return (
    // No z-index here: an open dialog starts below the first row, and its cover then hides the second row of a narrow window.
    <header className={BAR}>
      <button
        aria-label="HIVE: open the Mission tab"
        className="flex h-16 flex-none items-center gap-2.5 rounded-lg text-ink"
        onClick={() => go("mission")}
        type="button"
      >
        <HiveMark className="text-coral" size={26} />
        <span className="hidden font-display text-[22px] leading-none tracking-title min-[1360px]:inline">HIVE</span>
      </button>

      <div className={MIDDLE}>
        <Tabs tab={tab} />
        <span className="flex min-w-0 flex-none items-center gap-3 lg:ml-auto lg:flex-initial">
          <MissionPill mission={mission} now={now} startedAt={startedAt} />
          {sim && <SimTag />}
          <Moving moving={moving} />
          {name && (
            <button
              className="max-w-36 flex-none truncate rounded-lg px-2 py-1.5 text-[14px] text-muted hover:bg-card hover:text-ink"
              onClick={onName}
              title="Your name. Click to change it."
              type="button"
            >
              {name}
            </button>
          )}
        </span>
      </div>

      <div className="ml-auto flex h-16 flex-none items-center gap-0.5 sm:gap-1">
        <LiveDot live={live} />
        <Waiting blocked={waiting.blocked} items={waiting.items} />
        <ThemeButton />
        <button
          aria-current={tab === "models" ? "page" : undefined}
          aria-label="Models"
          className={`ctl size-10 hover:bg-raised ${tab === "models" ? "bg-card" : ""}`}
          onClick={() => go("models")}
          type="button"
        >
          <GearIcon size={19} />
        </button>
        <button
          className="btn btn-danger ml-1 min-h-10 whitespace-nowrap px-3 font-semibold tracking-wide sm:ml-1.5 sm:px-4"
          onClick={stopAll}
          title="software stop, not an emergency stop. Key: Esc"
          type="button"
        >
          STOP ALL
        </button>
      </div>
      {stopRun && <StopResults onClose={closeStopRun} run={stopRun} />}
    </header>
  );
}
