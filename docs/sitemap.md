# Карта страниц

Фронтенд — Next.js App Router, исходники в `frontend/src/app/`. Шаблон title — `%s — Тайный Санта 2027` из `layout.tsx`; у главной свой title. `sitemap.ts` отдаёт `/sitemap.xml` с тремя URL, `robots.ts` — `/robots.txt` (закрывает `/me`, `/admin`, `/enter`, ссылается на sitemap). Базовый адрес берётся из `NEXT_PUBLIC_SITE_URL`.

| URL | Title | H1 | Тип страницы | Индексация | Статус |
|---|---|---|---|---|---|
| `/` | Тайный Санта 2027 — тайный обмен подарками онлайн | Тайный Санта | лендинг | `index, follow`; canonical `/`; в sitemap | активна |
| `/feed` | Лента подарков — Тайный Санта 2027 | Лента подарков | публичная лента | `index, follow`; canonical `/feed`; в sitemap | активна |
| `/leaders` | Лидеры — Тайный Санта 2027 | Лидеры | лидерборд | `index, follow`; canonical `/leaders`; в sitemap | активна |
| `/me` | Личный кабинет — Тайный Санта 2027 | Личный кабинет; после входа «Привет, <ник>» | личный кабинет | `noindex, nofollow`; Disallow `/me` | только для вошедших, иначе редирект на `/enter` |
| `/admin` | Админка — Тайный Санта 2027 | Админка | админка | `noindex, nofollow`; Disallow `/admin` | только для админа; не-админу экран «Нет доступа» |
| `/enter` | Вход в игру — Тайный Санта 2027 | Один шаг до подарка | вход и регистрация | `noindex, nofollow`; Disallow `/enter` | активна |
| `/donate/return` | Подтверждение оплаты — Тайный Санта 2027 | Подтверждение оплаты | возврат после оплаты CMS | `noindex, nofollow`; в robots.txt не закрыта | активна |
| 404 | — | Такой страницы нет | служебная | не индексируется | `not-found.tsx` |
| ошибка | — | Не удалось открыть страницу | служебная | не индексируется | `error.tsx` |

H1 внутренних разделов рисует `TopBar` в `frontend/src/widgets/app-shell/ui/top-bar.tsx` по `pathname`. Заголовки главной — `Logo` (`frontend/src/widgets/home-landing/ui/logo.tsx`). Метаданные страниц лежат в `page.tsx` рядом с роутом.
