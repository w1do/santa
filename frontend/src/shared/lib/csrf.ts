export function readCsrfToken() {
  if (typeof document === "undefined") {
    return null;
  }

  const match = document.cookie.match(/(?:^|;\s*)santa_csrf=([^;]+)/);

  return match?.[1] ? decodeURIComponent(match[1]) : null;
}
