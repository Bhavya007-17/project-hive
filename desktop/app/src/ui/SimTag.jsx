// The SIM tag: marks every screen whose data comes from a simulated robot.
const LOOK = "inline-flex flex-none items-center rounded border border-warn/60 px-1.5 font-mono text-[13px] font-semibold leading-5 tracking-wide text-warn";

export function SimTag({ className = "" }) {
  return (
    <span className={`${LOOK} ${className}`} title="This robot is simulated">
      SIM
    </span>
  );
}
