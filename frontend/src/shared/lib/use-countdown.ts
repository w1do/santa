"use client";

import { useSyncExternalStore } from "react";

export interface CountdownParts {
  days: number;
  hours: number;
  minutes: number;
  seconds: number;
  totalSeconds: number;
}

function splitRemaining(totalSeconds: number): CountdownParts {
  const safe = Math.max(0, Math.floor(totalSeconds));

  return {
    days: Math.floor(safe / 86_400),
    hours: Math.floor((safe % 86_400) / 3_600),
    minutes: Math.floor((safe % 3_600) / 60),
    seconds: safe % 60,
    totalSeconds: safe,
  };
}

let clockNow = 0;
let clockTimer: number | null = null;
const clockListeners = new Set<() => void>();

function tickClock() {
  clockNow = Date.now();

  for (const listener of clockListeners) {
    listener();
  }
}

function subscribeClock(listener: () => void) {
  clockListeners.add(listener);

  if (clockTimer === null) {
    clockNow = Date.now();
    clockTimer = window.setInterval(tickClock, 1000);
  }

  return () => {
    clockListeners.delete(listener);

    if (clockListeners.size === 0 && clockTimer !== null) {
      window.clearInterval(clockTimer);
      clockTimer = null;
    }
  };
}

function readClock() {
  return clockNow;
}

export function useCountdown(targetIso: string, nowIso: string) {
  const serverNow = Date.parse(nowIso);
  const now = useSyncExternalStore(subscribeClock, readClock, () => (Number.isNaN(serverNow) ? 0 : serverNow));
  const target = Date.parse(targetIso);
  const remaining = Number.isNaN(target) || now === 0 ? 0 : Math.max(0, Math.floor((target - now) / 1000));

  return splitRemaining(remaining);
}
