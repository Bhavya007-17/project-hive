// The icons and the Hive mark. One stroke weight, drawn in currentColor, so every state recolours them.
import React from "react";

/* No emoji and no characters stand in for icons. */

export function Icon({ children, size = 20, filled = false, strokeWidth = 2, ...rest }) {
  return (
    <svg
      aria-hidden="true"
      fill={filled ? "currentColor" : "none"}
      focusable="false"
      height={size}
      stroke={filled ? "none" : "currentColor"}
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth={strokeWidth}
      viewBox="0 0 24 24"
      width={size}
      {...rest}
    >
      {children}
    </svg>
  );
}

export const PlusIcon = (p) => (
  <Icon {...p}>
    <path d="M12 5v14M5 12h14" />
  </Icon>
);
export const StopIcon = (p) => (
  <Icon filled {...p}>
    <rect height="12" rx="2" width="12" x="6" y="6" />
  </Icon>
);
export const ArrowUpIcon = (p) => (
  <Icon {...p}>
    <path d="M12 19V5M5.5 11.5 12 5l6.5 6.5" />
  </Icon>
);
export const ArrowDownIcon = (p) => (
  <Icon {...p}>
    <path d="M12 5v14M18.5 12.5 12 19l-6.5-6.5" />
  </Icon>
);
export const RotateLeftIcon = (p) => (
  <Icon {...p}>
    <path d="M4.5 12a7.5 7.5 0 1 0 2.4-5.5" />
    <path d="M4 3.5v4h4" />
  </Icon>
);
export const RotateRightIcon = (p) => (
  <Icon {...p}>
    <path d="M19.5 12a7.5 7.5 0 1 1-2.4-5.5" />
    <path d="M20 3.5v4h-4" />
  </Icon>
);
export const GripperOpenIcon = (p) => (
  <Icon {...p}>
    <path d="M6 4v5.5a6 6 0 0 0 12 0V4" />
    <path d="M12 15.5V20" />
  </Icon>
);
export const GripperCloseIcon = (p) => (
  <Icon {...p}>
    <path d="M9 4v5.5a3 3 0 0 0 6 0V4" />
    <path d="M12 12.5V20" />
  </Icon>
);
export const SendIcon = (p) => (
  <Icon {...p}>
    <path d="M12 19V5M6 11l6-6 6 6" />
  </Icon>
);
export const CloseIcon = (p) => (
  <Icon {...p}>
    <path d="m6 6 12 12M18 6 6 18" />
  </Icon>
);
export const ChevronLeftIcon = (p) => (
  <Icon {...p}>
    <path d="M14.5 6 8.5 12l6 6" />
  </Icon>
);
export const SunIcon = (p) => (
  <Icon {...p}>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4" />
  </Icon>
);
export const MoonIcon = (p) => (
  <Icon {...p}>
    <path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10Z" />
  </Icon>
);
export const GearIcon = (p) => (
  <Icon {...p}>
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z" />
  </Icon>
);
export const BellIcon = (p) => (
  <Icon {...p}>
    <path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15zM10 20.5a2 2 0 0 0 4 0" />
  </Icon>
);
export const Spinner = (p) => (
  <Icon className="animate-spin-slow" {...p}>
    <path d="M12 3.5a8.5 8.5 0 1 1-8.5 8.5" />
  </Icon>
);

/* The Hive mark: a hexagon cell with a cell inside it. */
export function HiveMark({ size = 28, className = "" }) {
  return (
    <svg aria-hidden="true" className={className} height={size} viewBox="0 0 32 32" width={size}>
      <path
        d="M16 1.8 28.3 8.9v14.2L16 30.2 3.7 23.1V8.9zM16 7.4 8.6 11.7v8.6l7.4 4.3 7.4-4.3v-8.6zM16 12.2l3.3 1.9v3.8L16 19.8l-3.3-1.9v-3.8z"
        fill="currentColor"
        fillRule="evenodd"
      />
    </svg>
  );
}

/* Three small bars that mean "connected". Static under reduced motion. */
export function SignalBars({ className = "" }) {
  return (
    <span aria-hidden="true" className={`flex h-3.5 items-end gap-[2px] ${className}`}>
      {[0, 0.35, 0.7].map((delay) => (
        <span
          className="h-full w-[3px] origin-bottom animate-signal rounded-full bg-live"
          key={delay}
          style={{ animationDelay: `-${delay}s` }}
        />
      ))}
    </span>
  );
}
