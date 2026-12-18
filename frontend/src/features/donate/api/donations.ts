import { ApiError, apiGet, apiPost } from "@/shared/api/client";

export type PaymentStatusValue = "pending" | "succeeded" | "paid" | "failed" | "expired";

export interface PaymentStatus {
  payment_id?: string;
  public_id?: string;
  status: PaymentStatusValue;
  amount_minor?: number;
}

interface DonationStartRaw {
  public_id?: string | number;
  payment_id?: string | number;
  redirect_url?: string | null;
  payment?:
    | string
    | number
    | {
        public_id?: string | number;
        payment_id?: string | number;
        id?: string | number;
        redirect_url?: string | null;
      }
    | null;
}

export interface DonationStart {
  publicId: string;
  redirectUrl: string;
}

export interface DonationInput {
  amountMinor: number;
  message: string;
}

export function createIdempotencyKey() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }

  return `${Date.now().toString(16)}-${Math.random().toString(16).slice(2, 10)}`;
}

function readPublicId(raw: DonationStartRaw) {
  if (raw.public_id !== undefined) {
    return String(raw.public_id);
  }

  if (raw.payment_id !== undefined) {
    return String(raw.payment_id);
  }

  if (typeof raw.payment === "string" || typeof raw.payment === "number") {
    return String(raw.payment);
  }

  if (raw.payment && typeof raw.payment === "object") {
    const value = raw.payment.public_id ?? raw.payment.payment_id ?? raw.payment.id;

    if (value !== undefined) {
      return String(value);
    }
  }

  return "";
}

function readRedirectUrl(raw: DonationStartRaw) {
  if (raw.redirect_url) {
    return raw.redirect_url;
  }

  if (raw.payment && typeof raw.payment === "object" && raw.payment.redirect_url) {
    return raw.payment.redirect_url;
  }

  return null;
}

export async function submitDonation(input: DonationInput, idempotencyKey: string): Promise<DonationStart> {
  const raw = await apiPost<DonationStartRaw>(
    "/donations",
    {
      amount_minor: input.amountMinor,
      message: input.message,
    },
    { headers: { "Idempotency-Key": idempotencyKey } },
  );
  const redirectUrl = readRedirectUrl(raw);

  if (!redirectUrl) {
    throw new ApiError(502, "invalid_response", "Платёжный сервис не вернул ссылку на оплату — попробуйте позже", null);
  }

  const target = new URL(
    redirectUrl,
    typeof window === "undefined" ? "http://localhost" : window.location.origin,
  );

  if (target.protocol !== "http:" && target.protocol !== "https:") {
    throw new ApiError(502, "invalid_response", "Сервер вернул некорректную ссылку на оплату", null);
  }

  return { publicId: readPublicId(raw), redirectUrl: target.toString() };
}

export function fetchPaymentStatus(publicId: string) {
  return apiGet<PaymentStatus>(`/payments/${encodeURIComponent(publicId)}/status`);
}
