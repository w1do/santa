import { apiPost } from "@/shared/api/client";
import type { Me } from "@/entities/user/model/types";

export interface AuthResponse {
  user: Me;
  session_token: string;
}

export interface RegisterPayload {
  nickname: string;
  email?: string;
  phone?: string;
}

export type LoginPayload = { email: string } | { phone: string };

export function registerUser(payload: RegisterPayload) {
  return apiPost<AuthResponse>("/auth/register", payload);
}

export function loginUser(payload: LoginPayload) {
  return apiPost<AuthResponse>("/auth/login", payload);
}

export function logoutUser() {
  return apiPost<void>("/auth/logout");
}
