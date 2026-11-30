import { useEffect, type ReactNode } from "react";
import { XIcon } from "./Icons";

export function Modal({
  title,
  onClose,
  children,
  wide = false,
}: {
  title?: ReactNode;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center sm:items-center sm:p-6" role="dialog" aria-modal>
      <div className="absolute inset-0 bg-black/55 backdrop-blur-sm" onClick={onClose} />
      <div
        className={`pop relative flex max-h-[92dvh] w-full flex-col overflow-hidden rounded-t-3xl border border-line bg-surface shadow-2xl sm:rounded-3xl ${
          wide ? "sm:max-w-2xl" : "sm:max-w-lg"
        }`}
      >
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
          <div className="text-base font-semibold">{title}</div>
          <button onClick={onClose} className="rounded-full p-2 text-muted hover:bg-surface2 hover:text-fg" aria-label="閉じる">
            <XIcon />
          </button>
        </div>
        <div className="safe-bottom overflow-y-auto px-5 pt-4">{children}</div>
      </div>
    </div>
  );
}
