// The two bubbles of the thread: the person on the right, Hive on the left.
import { clock } from "../ui/text.js";

const TEXT = "max-w-[85%] whitespace-pre-wrap break-words rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed text-ink";

export function UserBubble({ words, name, at }) {
  const line = [name, clock(at)].filter(Boolean).join(", ");
  return (
    <div className="flex flex-col items-end gap-1">
      <p className={`${TEXT} bg-card`}>{words}</p>
      {line && <p className="text-[13px] text-faint">{line}</p>}
    </div>
  );
}

export function HiveBubble({ words, at, children }) {
  return (
    <div className="flex flex-col items-start gap-1">
      <div className={`${TEXT} border border-line bg-raised`}>
        {words && <p>{words}</p>}
        {children}
      </div>
      {clock(at) && <p className="text-[13px] text-faint">{clock(at)}</p>}
    </div>
  );
}
