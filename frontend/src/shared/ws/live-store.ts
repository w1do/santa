"use client";

import { useSyncExternalStore } from "react";

let connected = false;
const listeners = new Set<() => void>();

export function setLiveConnected(value: boolean) {
  if (connected === value) {
    return;
  }

  connected = value;

  for (const listener of listeners) {
    listener();
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);

  return () => {
    listeners.delete(listener);
  };
}

export function useLiveConnected() {
  return useSyncExternalStore(subscribe, () => connected, () => false);
}
