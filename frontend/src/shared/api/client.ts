import { readCsrfToken } from "@/shared/lib/csrf";

const API_PREFIX = "/api/v1";

interface ApiErrorPayload {
  code: string;
  message: string;
  details: Record<string, unknown> | null;
}

export type QueryValue = string | number | boolean | null | undefined;

export interface RequestOptions extends Omit<RequestInit, "body"> {
  json?: unknown;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown> | null;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const errorMessages: Record<string, string> = {
  unauthorized: "Нужно войти в аккаунт",
  forbidden: "Недостаточно прав для этого действия",
  user_blocked: "Аккаунт заблокирован — обратитесь к администратору",
  not_found: "Запись не найдена",
  contact_taken: "Этот контакт уже участвует в игре — войдите в аккаунт",
  nickname_taken: "Этот ник уже занят, выберите другой",
  already_drawn: "Розыгрыш уже проведён",
  donations_closed: "Приём донатов сейчас закрыт — попробуйте позже",
  validation_failed: "Проверьте заполненные поля",
  payment_failed: "Платёж отклонён",
  rate_limited: "Слишком много запросов — попробуйте через минуту",
  network_error: "Не удалось связаться с сервером. Проверьте подключение и попробуйте ещё раз",
};

function readErrorPayload(payload: unknown): ApiErrorPayload | null {
  if (!payload || typeof payload !== "object" || !("error" in payload)) {
    return null;
  }

  const error = payload.error;

  if (!error || typeof error !== "object") {
    return null;
  }

  const code = "code" in error && typeof error.code === "string" ? error.code : "http_error";
  const message = "message" in error && typeof error.message === "string" ? error.message : "Ошибка запроса";
  const details = "details" in error && error.details && typeof error.details === "object"
    ? error.details as Record<string, unknown>
    : null;

  return { code, message, details };
}

async function createApiError(response: Response) {
  let payload: unknown = null;

  try {
    payload = await response.json();
  } catch (error) {
    if (!(error instanceof SyntaxError)) {
      throw error;
    }
  }

  const parsed = readErrorPayload(payload);

  const knownMessage = parsed ? errorMessages[parsed.code] : undefined;

  return new ApiError(
    response.status,
    parsed?.code ?? "http_error",
    knownMessage ?? parsed?.message ?? `Ошибка запроса (${response.status})`,
    parsed?.details ?? null,
  );
}

async function request(path: string, options: RequestOptions = {}) {
  const { json, headers: initialHeaders, ...init } = options;
  const headers = new Headers(initialHeaders);
  const method = (init.method ?? "GET").toUpperCase();

  headers.set("Accept", "application/json");

  if (method !== "GET" && method !== "HEAD") {
    const token = readCsrfToken();

    if (token) {
      headers.set("X-CSRF-Token", token);
    }
  }

  const body = json !== undefined ? JSON.stringify(json) : undefined;

  if (json !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  try {
    return await fetch(`${API_PREFIX}${path}`, { ...init, headers, body, credentials: "same-origin" });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }

    throw new ApiError(0, "network_error", "Не удалось связаться с сервером. Проверьте подключение и попробуйте ещё раз", null);
  }
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}) {
  const response = await request(path, options);

  if (!response.ok) {
    throw await createApiError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return await response.json() as T;
}

export function apiGet<T>(path: string) {
  return apiRequest<T>(path);
}

export function apiPost<T>(path: string, json?: unknown) {
  return apiRequest<T>(path, { method: "POST", json });
}

export function apiPut<T>(path: string, json?: unknown) {
  return apiRequest<T>(path, { method: "PUT", json });
}

export function withQuery(path: string, params: Record<string, QueryValue>) {
  const search = new URLSearchParams();

  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }

    search.set(key, String(value));
  }

  const query = search.toString();

  return query ? `${path}?${query}` : path;
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

export function isUnauthorized(error: unknown) {
  return error instanceof ApiError && error.status === 401;
}

export function getErrorMessage(error: unknown, fallback = "Не удалось выполнить запрос") {
  if (error instanceof ApiError) {
    return error.message;
  }

  if (error instanceof Error && error.message) {
    return error.message;
  }

  return fallback;
}
