import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { SignInCard } from "@/features/session/sign-in-card";

import { answerWith, renderApp } from "../support/render";

const replace = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  useSearchParams: () => new URLSearchParams({ next: "/documents" }),
}));

beforeEach(() => replace.mockClear());

async function signIn() {
  renderApp(<SignInCard />);
  await userEvent.type(screen.getByLabelText("User name"), "rafi");
  await userEvent.type(screen.getByLabelText("Password"), "a long password");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

it("signs in and goes to the page that was asked for", async () => {
  const fetch = answerWith(200, { user: { username: "rafi", role: "editor" } });
  await signIn();
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/documents"));
  const [url, init] = fetch.mock.calls[0];
  // The password goes into the body. An address would end up in logs.
  expect(url).not.toContain("password");
  expect(String(init?.body)).toBe("username=rafi&password=a+long+password");
});

it("says that the password is wrong, and stays", async () => {
  const message = "The user name or the password is wrong.";
  answerWith(401, { error: { code: "invalid_credentials", message } });
  await signIn();
  expect(await screen.findByText(message)).toBeVisible();
  expect(replace).not.toHaveBeenCalled();
});
