import { apiGet, apiPost, apiPut, withQuery } from "@/shared/api/client";

export interface AdminUser {
  id: number | string;
  public_id?: string;
  nickname?: string;
  avatar_seed?: string;
  email?: string | null;
  phone?: string | null;
  is_admin?: boolean;
  is_blocked?: boolean;
  block_reason?: string | null;
  personal_points?: number;
  personal_level?: number;
  points?: number;
  created_at?: string;
}

export interface AdminUsersPage {
  items: AdminUser[];
  next_cursor: string | null;
}

export interface AdminDonation {
  id: number | string;
  amount_minor: number;
  message?: string | null;
  points?: number;
  status?: string;
  created_at?: string;
  user?: { id?: number | string; nickname?: string; public_id?: string } | null;
  donor?: { nickname?: string; public_id?: string } | null;
  nickname?: string;
  gift?: { id?: number | string; status?: string } | null;
}

export interface AdminDonationsPage {
  items: AdminDonation[];
  next_cursor: string | null;
}

export interface AdminConfig {
  donations_start: string;
  deadline: string;
  reveal_at: string;
  draw_at: string;
  prize_fund_share: number;
  goal_minor: number;
  min_donation_minor: number;
}

export interface AdminPayout {
  id: number | string;
  place?: number;
  rank?: number;
  amount_minor?: number;
  status?: string;
  created_at?: string;
  user?: { id?: number | string; nickname?: string; public_id?: string } | null;
  nickname?: string;
}

export interface AdminPayoutsPage {
  items: AdminPayout[];
}

export interface AdminAuditEntry {
  id: number | string;
  created_at?: string;
  actor?: string;
  actor_id?: number | string;
  actor_type?: string;
  action?: string;
  event?: string;
  entity_type?: string;
  entity_id?: string | number;
  details?: unknown;
  payload?: unknown;
  [key: string]: unknown;
}

export interface AdminAuditPage {
  items: AdminAuditEntry[];
  next_cursor: string | null;
}

const ADMIN_PAGE_LIMIT = 20;

export function fetchAdminUsers(search: string, cursor: string | null) {
  return apiGet<AdminUsersPage>(
    withQuery("/admin/users", { search: search || undefined, cursor: cursor ?? undefined, limit: ADMIN_PAGE_LIMIT }),
  );
}

export function blockUser(userId: number | string, reason: string) {
  return apiPost<unknown>(`/admin/users/${encodeURIComponent(String(userId))}/block`, { reason });
}

export function unblockUser(userId: number | string) {
  return apiPost<unknown>(`/admin/users/${encodeURIComponent(String(userId))}/unblock`);
}

export function fetchAdminDonations(cursor: string | null) {
  return apiGet<AdminDonationsPage>(withQuery("/admin/donations", { cursor: cursor ?? undefined, limit: ADMIN_PAGE_LIMIT }));
}

export function fetchAdminConfig() {
  return apiGet<AdminConfig>("/admin/config");
}

export function updateAdminConfig(input: AdminConfig) {
  return apiPut<AdminConfig>("/admin/config", input);
}

export function freezeResults() {
  return apiPost<unknown>("/admin/results/freeze");
}

export function runDraw() {
  return apiPost<unknown>("/admin/draw");
}

export async function fetchAdminPayouts() {
  const data = await apiGet<AdminPayoutsPage | AdminPayout[]>("/admin/payouts");

  return Array.isArray(data) ? { items: data } : data;
}

export function fetchAdminAudit(cursor: string | null) {
  return apiGet<AdminAuditPage>(withQuery("/admin/audit", { cursor: cursor ?? undefined, limit: ADMIN_PAGE_LIMIT }));
}

export function describeAdminActor(entry: AdminAuditEntry) {
  if (entry.actor) {
    return entry.actor;
  }

  if (entry.actor_type) {
    return entry.actor_id === undefined ? entry.actor_type : `${entry.actor_type} #${entry.actor_id}`;
  }

  if (entry.actor_id !== undefined) {
    return `#${entry.actor_id}`;
  }

  return "—";
}

export function describeAuditDetails(details: unknown, payload?: unknown) {
  const raw = details ?? payload;

  if (raw === null || raw === undefined) {
    return "—";
  }

  if (typeof raw === "string") {
    return raw;
  }

  return JSON.stringify(raw);
}
