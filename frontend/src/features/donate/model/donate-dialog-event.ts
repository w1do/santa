export const OPEN_DONATE_EVENT = "santa:open-donate";

export interface DonateDialogDetail {
  amountMinor?: number;
}

export function openDonateDialog(detail: DonateDialogDetail = {}) {
  window.dispatchEvent(new CustomEvent<DonateDialogDetail>(OPEN_DONATE_EVENT, { detail }));
}
