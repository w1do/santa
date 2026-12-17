"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";

import { parseRublesToMinor } from "@/shared/lib/amount";

import { openHomeDonate } from "../model/open-donate";

interface DonateFormProps {
  anonymous: boolean;
  minMinor: number;
  minLabel: string;
  errorClassName?: string;
  fields: ReactNode;
  submit: ReactNode;
}

export function DonateForm({ anonymous, minMinor, minLabel, errorClassName, fields, submit }: DonateFormProps) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const formData = new FormData(event.currentTarget);
    const amountMinor = parseRublesToMinor(String(formData.get("amount") ?? ""));

    if (amountMinor === null || amountMinor <= 0) {
      setError("Введите сумму числом, например 500");
      return;
    }

    if (amountMinor < minMinor) {
      setError(`Минимальный донат — ${minLabel}`);
      return;
    }

    setError(null);

    if (anonymous) {
      router.push("/enter?next=/");
      return;
    }

    try {
      await openHomeDonate({ amountMinor });
    } catch (loadError) {
      if (!(loadError instanceof Error)) {
        throw loadError;
      }

      setError("Не удалось открыть форму доната. Проверьте подключение и попробуйте ещё раз");
    }
  };

  return (
    <form onSubmit={handleSubmit} noValidate aria-label="Форма доната">
      {fields}
      {error ? (
        <p className={errorClassName} role="alert">
          {error}
        </p>
      ) : null}
      {submit}
    </form>
  );
}
