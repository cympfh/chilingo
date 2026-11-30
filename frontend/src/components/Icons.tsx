type P = { className?: string };
const base = "shrink-0";

export const SpeakerIcon = ({ className = "size-5" }: P) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className={`${base} ${className}`} aria-hidden>
    <path d="M11 5 6 9H3v6h3l5 4V5Z" fill="currentColor" fillOpacity={0.15} />
    <path d="M15.5 8.5a5 5 0 0 1 0 7" />
    <path d="M18.5 5.5a9 9 0 0 1 0 13" />
  </svg>
);

export const StarIcon = ({ className = "size-5", filled }: P & { filled?: boolean }) => (
  <svg viewBox="0 0 24 24" className={`${base} ${className}`} aria-hidden fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth={1.8} strokeLinejoin="round">
    <path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9L12 3Z" />
  </svg>
);

const stroke = (d: string[]) => ({ className = "size-5" }: P) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className={`${base} ${className}`} aria-hidden>
    {d.map((x) => (
      <path key={x} d={x} />
    ))}
  </svg>
);

export const SearchIcon = stroke(["M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Z", "m20 20-4-4"]);
export const PlusIcon = stroke(["M12 5v14", "M5 12h14"]);
export const GearIcon = stroke([
  "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  "M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z",
]);
export const XIcon = stroke(["M18 6 6 18", "M6 6l12 12"]);
export const ChevronLeft = stroke(["m15 18-6-6 6-6"]);
export const ChevronRight = stroke(["m9 18 6-6-6-6"]);
export const ShuffleIcon = stroke(["M16 3h5v5", "M4 20 21 3", "M21 16v5h-5", "M15 15l6 6", "M4 4l5 5"]);
export const PencilIcon = stroke(["M12 20h9", "M16.5 3.5a2.1 2.1 0 1 1 3 3L7 19l-4 1 1-4Z"]);
export const TrashIcon = stroke(["M3 6h18", "M8 6V4h8v2", "M19 6l-1 14H6L5 6"]);
export const LinkIcon = stroke(["M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7", "M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"]);
export const CheckIcon = stroke(["M20 6 9 17l-5-5"]);
export const EyeIcon = stroke(["M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z", "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z"]);
export const SparkleIcon = stroke([
  "M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6L12 3Z",
  "M19 14l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7.7-2Z",
]);
export const PlayIcon = stroke(["M7 5v14l12-7Z"]);
export const PauseIcon = stroke(["M7 5h3v14H7Z", "M14 5h3v14h-3Z"]);
export const StopIcon = stroke(["M6 6h12v12H6Z"]);
