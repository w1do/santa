import { expect, test } from "@playwright/test";

import { forwardedClientHeaders } from "../src/shared/api/forwarded";

test.describe("Заголовки клиента для backend", () => {
  test("дописывает реальный адрес в конец X-Forwarded-For", () => {
    const headers = new Headers({
      "x-forwarded-for": "203.0.113.7, 198.51.100.10",
      "x-real-ip": "10.0.0.5",
      "x-forwarded-proto": "https",
      host: "santa.example",
    });
    const result = forwardedClientHeaders(headers, new URL("http://localhost:3400/api/v1/me"));

    expect(result.get("x-forwarded-for")).toBe("203.0.113.7, 198.51.100.10, 10.0.0.5");
    expect(result.get("x-forwarded-proto")).toBe("https");
    expect(result.get("x-forwarded-host")).toBe("santa.example");
  });

  test("без реального адреса сохраняет входящую цепочку", () => {
    const headers = new Headers({ "x-forwarded-for": "203.0.113.7" });
    const result = forwardedClientHeaders(headers, new URL("http://localhost:3400/api/v1/me"));

    expect(result.get("x-forwarded-for")).toBe("203.0.113.7");
    expect(result.get("x-forwarded-proto")).toBe("http");
    expect(result.get("x-forwarded-host")).toBe("localhost:3400");
  });

  test("использует x-real-ip, когда входящей цепочки нет", () => {
    const headers = new Headers({ "x-real-ip": "10.0.0.5", "x-forwarded-host": "santa.example" });
    const result = forwardedClientHeaders(headers, new URL("http://localhost:3400/api/v1/me"));

    expect(result.get("x-forwarded-for")).toBe("10.0.0.5");
    expect(result.get("x-forwarded-host")).toBe("santa.example");
  });
});
