import type { SVGProps } from "react";

export type IconName =
  | "dashboard"
  | "folder"
  | "graph"
  | "flask"
  | "book"
  | "report"
  | "methods"
  | "plus"
  | "arrowRight"
  | "arrowLeft"
  | "refresh"
  | "trash"
  | "print"
  | "chevronDown"
  | "chevronRight"
  | "search"
  | "sun"
  | "moon"
  | "menu"
  | "close"
  | "alert"
  | "check"
  | "clock"
  | "external"
  | "pin"
  | "sparkle"
  | "layers"
  | "sliders"
  | "download"
  | "info"
  | "grid"
  | "trend";

const PATHS: Record<IconName, string> = {
  dashboard: "M4 13h7V4H4v9Zm0 7h7v-5H4v5Zm9 0h7V11h-7v9Zm0-16v5h7V4h-7Z",
  folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z",
  graph: "M5 6a2 2 0 1 0 0 .01M19 8a2 2 0 1 0 0 .01M8 18a2 2 0 1 0 0 .01M7 7l10 1M6.5 8.5l1 8M18 9.5l-8 7",
  flask: "M9 3h6M10 3v5L4.5 18a2 2 0 0 0 1.8 3h11.4a2 2 0 0 0 1.8-3L14 8V3M7.5 14h9",
  book: "M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15ZM4 20.5A2.5 2.5 0 0 1 6.5 18H20M8 7h8M8 11h6",
  report: "M6 3h8l4 4v14H6V3Zm8 0v5h5M9 12h6M9 16h6",
  methods: "M12 3l9 4.5-9 4.5-9-4.5L12 3Zm-6 8.5L12 15l6-3.5M6 16l6 3.5 6-3.5",
  plus: "M12 5v14M5 12h14",
  arrowRight: "M5 12h14M13 6l6 6-6 6",
  arrowLeft: "M19 12H5M11 6l-6 6 6 6",
  refresh: "M20 11a8 8 0 0 0-14.5-4M4 5v5h5M4 13a8 8 0 0 0 14.5 4M20 19v-5h-5",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
  print: "M7 8V3h10v5M7 17H5a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-2M7 14h10v7H7v-7Z",
  chevronDown: "M6 9l6 6 6-6",
  chevronRight: "M9 6l6 6-6 6",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm10 2-4.35-4.35",
  sun: "M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6 4.2 4.2M19.8 19.8l-1.4-1.4M18.4 5.6l1.4-1.4M4.2 19.8l1.4-1.4M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10Z",
  moon: "M21 13.5A9 9 0 1 1 10.5 3a7 7 0 0 0 10.5 10.5Z",
  menu: "M4 6h16M4 12h16M4 18h16",
  close: "M6 6l12 12M18 6 6 18",
  alert: "M12 3 2.5 20h19L12 3Zm0 6v5M12 17.5v.01",
  check: "M4 12.5 9 17.5 20 6.5",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-13v5l3 2",
  external: "M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5",
  pin: "M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11Zm0-8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z",
  sparkle: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3ZM19 16l.9 2.1L22 19l-2.1.9L19 22l-.9-2.1L16 19l2.1-.9L19 16Z",
  layers: "M12 3 2.5 8 12 13l9.5-5L12 3ZM2.5 12 12 17l9.5-5M2.5 16 12 21l9.5-5",
  sliders: "M4 6h9M17 6h3M4 12h3M11 12h9M4 18h9M17 18h3M13 4v4M7 10v4M13 16v4",
  download: "M12 3v12M7 10l5 5 5-5M4 20h16",
  info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-10v6M12 7.5v.01",
  grid: "M4 4h7v7H4V4Zm9 0h7v7h-7V4ZM4 13h7v7H4v-7Zm9 0h7v7h-7v-7Z",
  trend: "M3 17l6-6 4 4 7-8M15 7h5v5",
};

interface IconProps extends SVGProps<SVGSVGElement> {
  name: IconName;
  size?: number;
}

export function Icon({ name, size = 16, className = "", ...rest }: IconProps) {
  if (name === "dashboard") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="currentColor"
        aria-hidden="true"
        className={className}
        {...rest}
      >
        <path d={PATHS[name]} />
      </svg>
    );
  }
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
      {...rest}
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
