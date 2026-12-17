import { apiGet, withQuery } from "@/shared/api/client";
import type { DonationsPage, GiftsPage } from "@/entities/donation/model/types";

export function fetchMyDonations(cursor: string | null, limit: number) {
  return apiGet<DonationsPage>(withQuery("/me/donations", { cursor: cursor ?? undefined, limit }));
}

export function fetchMyGifts(cursor: string | null, limit: number) {
  return apiGet<GiftsPage>(withQuery("/me/gifts/received", { cursor: cursor ?? undefined, limit }));
}
