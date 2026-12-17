export const TOAST_EVENT = "santa:toast";

export type ToastTone = "success" | "error" | "info";

export interface ToastDetail {
  title: string;
  description?: string;
  tone?: ToastTone;
}

export function toast(detail: ToastDetail) {
  window.dispatchEvent(new CustomEvent<ToastDetail>(TOAST_EVENT, { detail }));
}
