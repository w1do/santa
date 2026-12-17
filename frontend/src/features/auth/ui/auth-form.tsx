"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { loginUser, registerUser, type AuthResponse, type LoginPayload } from "@/features/auth/model/auth";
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
  contact?: string;
  general?: string;
}

const emailPattern = /^\S+@\S+\.\S+$/;

function contactPayload(contact: string): { email: string } | { phone: string } {
  const value = contact.trim();

  if (value.includes("@")) {
    return { email: value.toLowerCase() };
  }

  return { phone: `+${value.replace(/\D/g, "")}` };
}

function validateContact(contact: string) {
  const value = contact.trim();

  if (!value) {
    return "Укажите email или телефон";
  }

  if (value.includes("@")) {
    return emailPattern.test(value) ? null : "Похоже, в email опечатка";
  }

  const digits = value.replace(/\D/g, "");

  return digits.length >= 10 && digits.length <= 15 ? null : "Телефон укажите в формате +7 900 000-00-00";
}

function serverFieldErrors(error: unknown): FormErrors {
  if (!(error instanceof ApiError)) {
    return error ? { general: getErrorMessage(error, "Не удалось выполнить вход") } : {};
  }

  if (error.code === "contact_taken") {
    return { contact: error.message };
  }

  if (error.code === "nickname_taken") {
    return { nickname: error.message };
  }

  if (error.code === "not_found") {
    return { general: "Участник с таким контактом не найден. Проверьте контакт или зарегистрируйтесь." };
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
  const [contact, setContact] = useState("");
  const [errors, setErrors] = useState<FormErrors>({});

  const auth = useMutation<AuthResponse, Error, void>({
    mutationFn: () => {
      const target = contactPayload(contact);

      return mode === "register"
        ? registerUser({ nickname: nickname.trim(), ...target })
        : loginUser(target as LoginPayload);
    },
    onSuccess: (result) => {
      queryClient.setQueryData(queryKeys.me, result.user);
      queryClient.invalidateQueries({ queryKey: queryKeys.stats });
      queryClient.invalidateQueries({ queryKey: queryKeys.leaderboardPrefix });
      queryClient.invalidateQueries({ queryKey: queryKeys.feedPrefix });
      toast({ title: `Добро пожаловать, ${result.user.nickname}!`, tone: "success" });
      router.replace(safeNextPath(searchParams.get("next")));
    },
  });

  const submitErrors = { ...errors, ...serverFieldErrors(auth.error) };

  const switchMode = (nextMode: AuthMode) => {
    setMode(nextMode);
    setErrors({});
    auth.reset();
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const nextErrors: FormErrors = {};

    if (mode === "register" && nickname.trim().length < 2) {
      nextErrors.nickname = "Ник — от 2 до 32 символов";
    }

    const contactError = validateContact(contact);

    if (contactError) {
      nextErrors.contact = contactError;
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
        <Label htmlFor="auth-contact">Email или телефон</Label>
        <Input
          id="auth-contact"
          name="contact"
          autoComplete="username"
          placeholder="you@example.com или +7 900 000-00-00"
          value={contact}
          onChange={(event) => setContact(event.target.value)}
          aria-invalid={Boolean(submitErrors.contact)}
          aria-describedby={submitErrors.contact ? "auth-contact-error" : undefined}
          className="h-12 text-base"
        />
        {submitErrors.contact ? (
          <p id="auth-contact-error" role="alert" className="text-xs text-danger">
            {submitErrors.contact}
          </p>
        ) : null}
      </div>

      {submitErrors.general ? (
        <p role="alert" className="rounded-2xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs leading-relaxed text-danger">
          {submitErrors.general}
        </p>
      ) : null}

      <Button type="submit" size="lg" className="w-full" disabled={auth.isPending}>
        {auth.isPending ? "Отправляем…" : mode === "register" ? "Участвовать" : "Войти"}
      </Button>

      <p className="text-center text-[11px] leading-relaxed text-faint">
        {mode === "register"
          ? "Вход в один клик: без пароля и кодов подтверждения. Контакт нужен, чтобы вернуться в аккаунт."
          : "Введите email или телефон, которые указали при регистрации."}
      </p>
    </form>
  );
}
