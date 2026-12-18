import { apiPost } from "@/shared/api/client";
import type { Me } from "@/entities/user/model/types";

export interface CodeSentResponse {
  status: "code_sent";
}

export interface AuthResponse {
  user: Me;
}

export interface RegisterPayload {
  nickname: string;
  email?: string;
  phone?: string;
}

export type LoginPayload = { email: string } | { phone: string };

export interface VerifyPayload {
  contact: string;
  code: string;
}

export function registerUser(payload: RegisterPayload) {
  return apiPost<CodeSentResponse>("/auth/register", payload);
}

export function loginUser(payload: LoginPayload) {
  return apiPost<CodeSentResponse>("/auth/login", payload);
}

export function verifyUser(payload: VerifyPayload) {
  return apiPost<AuthResponse>("/auth/verify", payload);
}

export function logoutUser() {
  return apiPost<void>("/auth/logout");
}
