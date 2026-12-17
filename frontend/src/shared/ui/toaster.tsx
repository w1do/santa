"use client";

import { useEffect, useState } from "react";

import { TOAST_EVENT, type ToastDetail, type ToastTone } from "@/shared/lib/notify";
import { CloseIcon } from "@/shared/ui/icons";
import { cn } from "@/shared/lib/utils";

interface ToastItem extends ToastDetail {
  id: number;
}

const toneStyles: Record<ToastTone, string> = {
  success: "border-online/35",
  error: "border-danger/45",
  info: "border-white/15",
};

let nextId = 1;

export function Toaster() {
  const [items, setItems] = useState<ToastItem[]>([]);

  useEffect(() => {
    const onToast = (event: Event) => {
      const detail = (event as CustomEvent<ToastDetail>).detail;
      const item: ToastItem = { id: nextId++, tone: "info", ...detail };

      setItems((current) => [...current.slice(-2), item]);
      window.setTimeout(() => {
        setItems((current) => current.filter((entry) => entry.id !== item.id));
      }, 5200);
    };

    window.addEventListener(TOAST_EVENT, onToast);

    return () => window.removeEventListener(TOAST_EVENT, onToast);
  }, []);

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-4 z-[70] flex flex-col items-center gap-2 px-4" aria-live="polite">
      {items.map((item) => (
        <div
          key={item.id}
          role={item.tone === "error" ? "alert" : "status"}
          className={cn(
            "toast-enter glass pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-2xl border px-4 py-3",
            toneStyles[item.tone ?? "info"],
          )}
        >
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-ink">{item.title}</p>
            {item.description ? <p className="mt-0.5 text-xs leading-relaxed text-muted">{item.description}</p> : null}
          </div>
          <button
            type="button"
            aria-label="Закрыть уведомление"
            className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-full text-faint transition hover:bg-white/8 hover:text-ink"
            onClick={() => setItems((current) => current.filter((entry) => entry.id !== item.id))}
          >
            <CloseIcon className="size-4" />
          </button>
        </div>
      ))}
    </div>
  );
}
