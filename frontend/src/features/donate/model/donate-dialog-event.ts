export const OPEN_DONATE_EVENT = "santa:open-donate";

export interface DonateDialogDetail {
  amountMinor?: number;
}

let pendingDetail: DonateDialogDetail | null = null;

export function setPendingDonate(detail: DonateDialogDetail) {
  pendingDetail = detail;
}

export function takePendingDonate() {
  const detail = pendingDetail;

  pendingDetail = null;

  return detail;
}
