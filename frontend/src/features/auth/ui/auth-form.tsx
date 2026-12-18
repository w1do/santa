"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { loginUser, registerUser, type AuthResponse } from "@/features/auth/model/auth";
import { ApiError, getErrorMessage } from "@/shared/api/client";
import { queryKeys } from "@/shared/api/query-keys";
import { toast } from "@/shared/lib/notify";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";

type AuthMode = "register" | "login";

interface FormErrors {
  nickname?: string;
  email?: string;
  password?: string;
  general?: string;
}

const emailPattern = /^\S+@\S+\.\S+$/;
const PASSWORD_MIN_LENGTH = 8;

function validateEmail(raw: string) {
  const value = raw.trim();

  if (!value) {
    return "Укажите email";
  }

  return emailPattern.test(value) ? null : "Похоже, в email опечатка";
}

function validatePassword(raw: string, mode: AuthMode) {
  if (!raw) {
    return "Введите пароль";
  }

  if (mode === "register" && raw.length < PASSWORD_MIN_LENGTH) {
    return `Пароль — минимум ${PASSWORD_MIN_LENGTH} символов`;
  }

  return null;
}

function serverErrors(error: unknown): FormErrors {
  if (!(error instanceof ApiError)) {
    return error ? { general: getErrorMessage(error, "Не удалось выполнить действие") } : {};
  }

  if (error.code === "email_taken" || error.code === "contact_taken") {
    return { email: error.message };
  }

  if (error.code === "nickname_taken") {
    return { nickname: error.message };
  }

  if (error.code === "weak_password") {
    return { password: error.message };
  }

  if (error.status === 401) {
    return { general: "Неверный email или пароль" };
  }

  if (error.status === 403) {
    return { general: error.code === "user_blocked" ? error.message : "Аккаунт заблокирован — обратитесь к администратору" };
  }

  if (error.status === 429) {
    return { general: error.message || "Слишком много попыток — попробуйте позже" };
  }

  if (error.status === 503) {
    return { general: error.message || "Сервис временно недоступен — попробуйте позже" };
  }

  return { general: error.message };
}

function safeNextPath(raw: string | null) {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) {
    return "/me";
  }

  return raw;
}

export function AuthForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<AuthMode>("register");
  const [nickname, setNickname] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FormErrors>({});

  const auth = useMutation<AuthResponse, Error, void>({
    mutationFn: () => {
      const payload = { email: email.trim().toLowerCase(), password };

      return mode === "register"
        ? registerUser({ nickname: nickname.trim(), ...payload })
        : loginUser(payload);
    },
    onSuccess: ({ user }) => {
      queryClient.setQueryData(queryKeys.me, user);
      queryClient.invalidateQueries({ queryKey: queryKeys.stats });
      queryClient.invalidateQueries({ queryKey: queryKeys.leaderboardPrefix });
      queryClient.invalidateQueries({ queryKey: queryKeys.feedPrefix });
      toast({ title: `Добро пожаловать, ${user.nickname}!`, tone: "success" });
      router.replace(safeNextPath(searchParams.get("next")));
    },
  });

  const submitErrors = { ...errors, ...serverErrors(auth.error) };

  const switchMode = (nextMode: AuthMode) => {
    setMode(nextMode);
    setErrors({});
    auth.reset();
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const nextErrors: FormErrors = {};

    if (mode === "register" && (nickname.trim().length < 2 || nickname.trim().length > 32)) {
      nextErrors.nickname = "Ник — от 2 до 32 символов";
    }

    const emailError = validateEmail(email);

    if (emailError) {
      nextErrors.email = emailError;
    }

    const passwordError = validatePassword(password, mode);

    if (passwordError) {
      nextErrors.password = passwordError;
    }

    setErrors(nextErrors);

    if (Object.keys(nextErrors).length > 0) {
      return;
    }

    auth.mutate();
  };

  return (
    <form onSubmit={handleSubmit} noValidate className="mt-5 space-y-4" aria-label={mode === "register" ? "Регистрация" : "Вход"}>
      <div className="grid grid-cols-2 gap-1 rounded-full border border-line bg-black/25 p-1" role="group" aria-label="Режим входа">
        <button
          type="button"
          aria-pressed={mode === "register"}
          onClick={() => switchMode("register")}
          className={cn(
            "h-10 cursor-pointer rounded-full text-xs font-semibold transition",
            mode === "register" ? "bg-gold text-[#2b1b08]" : "text-muted hover:text-ink",
          )}
        >
          Новый участник
        </button>
        <button
          type="button"
          aria-pressed={mode === "login"}
          onClick={() => switchMode("login")}
          className={cn(
            "h-10 cursor-pointer rounded-full text-xs font-semibold transition",
            mode === "login" ? "bg-gold text-[#2b1b08]" : "text-muted hover:text-ink",
          )}
        >
          Уже участвую
        </button>
      </div>

      {mode === "register" ? (
        <div className="space-y-1.5">
          <Label htmlFor="auth-nickname">Ник</Label>
          <Input
            id="auth-nickname"
            name="nickname"
            autoComplete="nickname"
            placeholder="Например, SnowFox"
            maxLength={32}
            value={nickname}
            onChange={(event) => setNickname(event.target.value)}
            aria-invalid={Boolean(submitErrors.nickname)}
            aria-describedby={submitErrors.nickname ? "auth-nickname-error" : undefined}
            className="h-12 text-base"
          />
          {submitErrors.nickname ? (
            <p id="auth-nickname-error" role="alert" className="text-xs text-danger">
              {submitErrors.nickname}
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="space-y-1.5">
        <Label htmlFor="auth-email">Email</Label>
        <Input
          id="auth-email"
          name="email"
          type="email"
          autoComplete={mode === "register" ? "email" : "username"}
          placeholder="you@example.com"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          aria-invalid={Boolean(submitErrors.email)}
          aria-describedby={submitErrors.email ? "auth-email-error" : undefined}
          className="h-12 text-base"
        />
        {submitErrors.email ? (
          <p id="auth-email-error" role="alert" className="text-xs text-danger">
            {submitErrors.email}
          </p>
        ) : null}
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="auth-password">Пароль</Label>
        <Input
          id="auth-password"
          name="password"
          type="password"
          autoComplete={mode === "register" ? "new-password" : "current-password"}
          placeholder={mode === "register" ? "Минимум 8 символов" : "Ваш пароль"}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          aria-invalid={Boolean(submitErrors.password)}
          aria-describedby={submitErrors.password ? "auth-password-error" : undefined}
          className="h-12 text-base"
        />
        {submitErrors.password ? (
          <p id="auth-password-error" role="alert" className="text-xs text-danger">
            {submitErrors.password}
          </p>
        ) : null}
      </div>

      {submitErrors.general ? (
        <p role="alert" className="rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs leading-relaxed text-danger">
          {submitErrors.general}
        </p>
      ) : null}

      <Button type="submit" size="lg" className="w-full" disabled={auth.isPending}>
        {auth.isPending
          ? mode === "register"
            ? "Создаём аккаунт…"
            : "Входим…"
          : mode === "register"
            ? "Участвовать"
            : "Войти"}
      </Button>

      <p className="text-center text-[11px] leading-relaxed text-faint">
        {mode === "register"
          ? "Пароль от 8 символов защитит аккаунт. После регистрации вы сразу попадёте в личный кабинет."
          : "Введите email и пароль, которые указали при регистрации."}
      </p>
    </form>
  );
}
