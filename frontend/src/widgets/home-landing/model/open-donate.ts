import type { DonateDialogDetail } from "@/features/donate/model/donate-dialog-event";

export async function openHomeDonate(detail: DonateDialogDetail = {}) {
  const runtime = await import("./live-runtime");

  await runtime.openDonateDialogLazy(detail);
}
