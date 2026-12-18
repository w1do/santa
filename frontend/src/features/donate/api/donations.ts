import { apiPost } from "@/shared/api/client";

export interface DonationStart {
  payment_id: number | string;
  status: string;
  amount_minor: number;
}

export interface DonationInput {
  amountMinor: number;
  message: string;
}

export async function submitDonation(input: DonationInput) {
  return apiPost<DonationStart>("/donations", {
    amount_minor: input.amountMinor,
    message: input.message,
  });
}
