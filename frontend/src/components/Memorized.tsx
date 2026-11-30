import { CheckIcon } from "./Icons";

/** 覚えたフラグ. 押すたびに 覚えた / まだ を切り替える */
export function Memorized({
  value,
  onChange,
  size = "md",
}: {
  value: boolean;
  onChange?: (v: boolean) => void;
  size?: "sm" | "md";
}) {
  const sm = size === "sm";
  return (
    <button
      type="button"
      disabled={!onChange}
      aria-pressed={value}
      onClick={(e) => {
        e.stopPropagation();
        onChange?.(!value);
      }}
      title={value ? "覚えた (押すと「まだ」に戻す)" : "まだ (押すと「覚えた」にする)"}
      className={`inline-flex shrink-0 items-center gap-1 rounded-full border font-medium transition active:scale-90 ${
        sm ? "px-2 py-0.5 text-xs" : "px-3 py-1.5 text-sm"
      } ${
        value
          ? "border-ok/60 bg-ok/15 text-ok"
          : "border-line text-muted hover:border-ok/60 hover:text-ok"
      }`}
    >
      <CheckIcon className={sm ? "size-3.5" : "size-4"} />
      {value ? "覚えた" : "まだ"}
    </button>
  );
}
