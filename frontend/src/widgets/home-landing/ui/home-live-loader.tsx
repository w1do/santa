"use client";

import { useEffect } from "react";

function loadRuntime(remainingAttempts: number) {
  import("../model/live-runtime")
    .then((runtime) => runtime.ensureRuntime())
    .catch((error: unknown) => {
      if (!(error instanceof Error)) {
        throw error;
      }

      if (remainingAttempts > 0) {
        window.setTimeout(() => loadRuntime(remainingAttempts - 1), 15_000);
      }
    });
}

const RUNTIME_IDLE_DELAY_MS = 5000;

export function HomeLiveLoader() {
  useEffect(() => {
    let cancelled = false;
    let started = false;
    let delayHandle: number | null = null;
    let idleHandle: number | null = null;
    let timeoutHandle: number | null = null;

    const run = () => {
      if (cancelled || started) {
        return;
      }

      started = true;
      loadRuntime(2);
    };

    const schedule = () => {
      if (cancelled) {
        return;
      }

      window.addEventListener("pointerdown", run, { once: true, passive: true });
      window.addEventListener("keydown", run, { once: true });

      delayHandle = window.setTimeout(() => {
        if (typeof window.requestIdleCallback === "function") {
          idleHandle = window.requestIdleCallback(run, { timeout: 2000 });
        } else {
          timeoutHandle = window.setTimeout(run, 1500);
        }
      }, RUNTIME_IDLE_DELAY_MS);
    };

    if (document.readyState === "complete") {
      schedule();
    } else {
      window.addEventListener("load", schedule, { once: true });
    }

    return () => {
      cancelled = true;
      window.removeEventListener("load", schedule);
      window.removeEventListener("pointerdown", run);
      window.removeEventListener("keydown", run);

      if (idleHandle !== null && typeof window.cancelIdleCallback === "function") {
        window.cancelIdleCallback(idleHandle);
      }

      if (timeoutHandle !== null) {
        window.clearTimeout(timeoutHandle);
      }

      if (delayHandle !== null) {
        window.clearTimeout(delayHandle);
      }
    };
  }, []);

  return null;
}
