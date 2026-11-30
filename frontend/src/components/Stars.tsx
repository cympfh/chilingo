import { StarIcon } from "./Icons";

/** 星 0〜3. 今と同じ数の星を押すと 1 つ減らす */
export function Stars({
  value,
  onChange,
  size = "md",
}: {
  value: number;
  onChange?: (n: number) => void;
  size?: "sm" | "md" | "lg";
}) {
  const icon = { sm: "size-4", md: "size-5", lg: "size-7" }[size];
  const pad = { sm: "p-1", md: "p-1.5", lg: "p-2" }[size];
  return (
    <span className="inline-flex items-center" role="group" aria-label={`星 ${value}`}>
      {[1, 2, 3].map((n) => (
        <button
          key={n}
          type="button"
          disabled={!onChange}
          onClick={(e) => {
            e.stopPropagation();
            onChange?.(value === n ? n - 1 : n);
          }}
          aria-label={`星を ${n} にする`}
          className={`${pad} rounded-full transition active:scale-75 ${
            n <= value ? "text-star" : "text-muted/50 hover:text-star/70"
          }`}
        >
          <StarIcon className={icon} filled={n <= value} />
        </button>
      ))}
    </span>
  );
}
