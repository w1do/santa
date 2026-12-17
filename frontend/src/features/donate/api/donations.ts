import { apiPost } from "@/shared/api/client";

export type DonationOutcome = "success" | "fail";

export interface DonationStart {
  payment_id: number | string;
  status: string;
  amount_minor: number;
}

export interface ConfirmedDonation {
  id: number | string;
  amount_minor: number;
  message: string | null;
  points: number;
  created_at: string;
  gift: { id: number | string; status: string } | null;
}

export interface ConfirmPaymentResult {
  donation: ConfirmedDonation;
  gift: { id: number | string; status: string };
  atmosphere: { points_added: number; level: number; level_up: boolean };
}

export interface DonationInput {
  amountMinor: number;
  message: string;
  outcome: DonationOutcome;
}

export async function submitDonation(input: DonationInput) {
  return apiPost<DonationStart>("/donations", {
    amount_minor: input.amountMinor,
    message: input.message,
    outcome: input.outcome,
  });
}

export function confirmPayment(paymentId: number | string) {
  return apiPost<ConfirmPaymentResult>(`/payments/${encodeURIComponent(String(paymentId))}/confirm`);
}
