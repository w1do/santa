"use client";

import { useEffect } from "react";

function pad(value: number) {
  return String(value).padStart(2, "0");
}

function daysLabel(days: number) {
  const mod10 = days % 10;
  const mod100 = days % 100;

  if (mod10 === 1 && mod100 !== 11) {
    return "день";
  }

  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) {
    return "дня";
  }

  return "дней";
}

function updateTimers() {
  const roots = document.querySelectorAll<HTMLElement>("[data-countdown-target]");

  roots.forEach((root) => {
    const target = Date.parse(root.dataset.countdownTarget ?? "");

    if (Number.isNaN(target)) {
      return;
    }

    const remaining = Math.max(0, Math.floor((target - Date.now()) / 1000));
    const parts: Record<string, number> = {
      days: Math.floor(remaining / 86_400),
      hours: Math.floor((remaining % 86_400) / 3_600),
      minutes: Math.floor((remaining % 3_600) / 60),
      seconds: remaining % 60,
    };

    for (const [name, value] of Object.entries(parts)) {
      const element = root.querySelector<HTMLElement>(`[data-countdown-part="${name}"]`);

      if (element) {
        element.textContent = pad(value);
      }
    }

    const days = parts.days ?? 0;
    const daysCell = root.querySelector<HTMLElement>("[data-countdown-days]");
    const daysColon = root.querySelector<HTMLElement>("[data-countdown-days-colon]");
    const daysText = root.querySelector<HTMLElement>("[data-countdown-days-label]");

    if (daysCell) {
      daysCell.hidden = days === 0;
    }

    if (daysColon) {
      daysColon.hidden = days === 0;
    }

    if (daysText) {
      daysText.textContent = daysLabel(days);
    }
  });
}

export function CountdownTicker() {
  useEffect(() => {
    updateTimers();
    const timer = window.setInterval(updateTimers, 1000);

    return () => window.clearInterval(timer);
  }, []);

  return null;
}
