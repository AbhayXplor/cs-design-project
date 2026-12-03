/** Hand-set 24px stroke icons. Deliberately drawn on a 1.25px grid for the
 *  instrument look rather than pulled from an icon font. */

type Props = { name: IconName; size?: number; className?: string };

export type IconName =
  | "today"
  | "wave"
  | "report"
  | "layers"
  | "clock"
  | "chip"
  | "mic"
  | "stop"
  | "arrow"
  | "check"
  | "x"
  | "plus"
  | "info"
  | "download"
  | "refresh";

const PATHS: Record<IconName, string> = {
  today: "M4 6h16M4 6v14h16V6M4 6l2-2h12l2 2M8 3v3M16 3v3M8 12h5",
  wave: "M2 12h3l2-6 3 12 3-9 2 5 2-2h5",
  report: "M6 3h9l3 3v15H6zM15 3v3h3M9 11h6M9 15h6M9 19h3",
  layers: "M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5M3 17.5l9 5 9-5",
  clock: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3.5 2",
  chip: "M7 7h10v10H7zM4 10h3M4 14h3M17 10h3M17 14h3M10 4v3M14 4v3M10 17v3M14 17v3",
  mic: "M12 3a3 3 0 00-3 3v6a3 3 0 006 0V6a3 3 0 00-3-3zM5 11a7 7 0 0014 0M12 18v3M9 21h6",
  stop: "M6 6h12v12H6z",
  arrow: "M5 12h14M13 6l6 6-6 6",
  check: "M4 12.5l5 5L20 6.5",
  x: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  info: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 11v6M12 7.6v.6",
  download: "M12 4v11M7 11l5 5 5-5M5 20h14",
  refresh: "M20 12a8 8 0 10-2.5 5.8M20 5v5h-5",
};

export default function Icon({ name, size = 17, className }: Props) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.35}
      strokeLinecap="square"
      strokeLinejoin="miter"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
