"use client";

import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";

import { openHomeDonate } from "../model/open-donate";

interface GiftButtonProps {
  anonymous: boolean;
  className?: string;
  errorClassName?: string;
  children: ReactNode;
}

export function GiftButton({ anonymous, className, errorClassName, children }: GiftButtonProps) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const handleClick = async () => {
    setError(null);

    if (anonymous) {
      router.push("/enter?next=/");
      return;
    }

    setPending(true);

    try {
      await openHomeDonate();
    } catch (loadError) {
      if (!(loadError instanceof Error)) {
        throw loadError;
      }

      setError("Не удалось открыть форму доната. Проверьте подключение и попробуйте ещё раз");
    } finally {
      setPending(false);
    }
  };

  return (
    <>
      <button type="button" className={className} onClick={handleClick} disabled={pending}>
        {children}
      </button>
      {error ? (
        <p className={errorClassName} role="alert">
          {error}
        </p>
      ) : null}
    </>
  );
}
