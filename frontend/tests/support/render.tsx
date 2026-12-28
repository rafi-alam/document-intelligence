import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";

import type { User } from "@/api/types";
import { UserContext } from "@/features/session/user";

function frame(role: User["role"]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const user = { username: "rafi", role } as User;
  return function Frame({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <UserContext value={user}>{children}</UserContext>
      </QueryClientProvider>
    );
  };
}

/** Shows a part of the app for a signed-in person. */
export function renderApp(content: ReactNode, role: User["role"] = "editor") {
  return render(content, { wrapper: frame(role) });
}

/** Runs a hook inside a provider of the app. */
export function renderAppHook<Result>(
  hook: () => Result,
  Provider: (props: { children: ReactNode }) => ReactNode,
) {
  const Frame = frame("editor");
  return renderHook(hook, {
    wrapper: ({ children }) => (
      <Frame>
        <Provider>{children}</Provider>
      </Frame>
    ),
  });
}

/** Takes the place of the backend. Returns the calls, so that a test can look at them. */
export function answerWith(status: number, body: unknown) {
  const fetch = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
    async () => new Response(body === null ? null : JSON.stringify(body), { status }),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

/** What the first call sent. */
export function sentBody(fetch: ReturnType<typeof answerWith>): unknown {
  return JSON.parse(String(fetch.mock.calls[0][1]?.body));
}
