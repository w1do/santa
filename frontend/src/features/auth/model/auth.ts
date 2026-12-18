import { apiPost } from "@/shared/api/client";
import type { Me } from "@/entities/user/model/types";

export interface AuthResponse {
  user: Me;
}

export interface RegisterPayload {
  nickname: string;
  email: string;
  password: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export function registerUser(payload: RegisterPayload) {
  return apiPost<AuthResponse>("/auth/register", payload);
}

export function loginUser(payload: LoginPayload) {
  return apiPost<AuthResponse>("/auth/login", payload);
}

export function logoutUser() {
  return apiPost<void>("/auth/logout");
}
