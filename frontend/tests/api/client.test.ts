import { describe, expect, it, vi } from "vitest";

import { ApiError, request, toQueryString } from "@/api/client";

import { answerWith } from "../support/render";

it("leaves empty filters out of the address", () => {
  expect(toQueryString({ q: "a & b", supplier: "", page: 2, status: undefined })).toBe(
    "?q=a+%26+b&page=2",
  );
  expect(toQueryString({})).toBe("");
});

describe("request", () => {
  it("sends the sign-in cookie and JSON", async () => {
    const fetch = answerWith(200, { ok: true });
    await expect(request("/x", { method: "POST", body: { a: 1 } })).resolves.toEqual({ ok: true });
    const [url, init] = fetch.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/x$/);
    expect(init).toMatchObject({ method: "POST", credentials: "include", body: '{"a":1}' });
  });

  it("accepts an answer without content", async () => {
    answerWith(204, null);
    await expect(request("/x", { method: "DELETE" })).resolves.toBeNull();
  });

  it("passes on what the backend says about an error", async () => {
    answerWith(409, { error: { code: "corrections_would_be_lost", message: "Values would go." } });
    const error = await request("/x").catch((reason: unknown) => reason);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 409,
      code: "corrections_would_be_lost",
      message: "Values would go.",
    });
  });

  it("never shows an error page of another program", async () => {
    vi.stubGlobal("fetch", async () => new Response("<html>Bad gateway</html>", { status: 502 }));
    await expect(request("/x")).rejects.toMatchObject({
      status: 502,
      message: "Something went wrong on the server.",
    });
  });

  it("says when nobody answers", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
    await expect(request("/x")).rejects.toMatchObject({ status: 0, code: "unreachable" });
  });
});
