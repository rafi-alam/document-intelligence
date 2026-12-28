"use client";

import { useRouter, useSearchParams } from "next/navigation";
import type { FormEvent } from "react";

import { useSignIn } from "@/api/queries";
import { Button } from "@/components/button";
import { TextField } from "@/components/fields";
import { ErrorNotice } from "@/components/notice";

import { safeNextPage } from "./next-page";

export function SignInCard() {
  const router = useRouter();
  const next = safeNextPage(useSearchParams().get("next"));
  const signIn = useSignIn();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    signIn.mutate(
      { username: String(form.get("username")), password: String(form.get("password")) },
      { onSuccess: () => router.replace(next) },
    );
  }

  return (
    <form
      // If scripts fail to load, the password must not end up in the address.
      method="post"
      onSubmit={submit}
      className="flex w-full max-w-[420px] flex-col gap-5 rounded-2xl border border-line bg-white px-6 py-10 shadow-float sm:px-9"
    >
      <div className="pb-2 text-center">
        <p className="text-[26px] leading-[1.2] font-extrabold tracking-[-0.02em] text-brand">
          Document Intelligence
        </p>
        <h1 className="mt-2 text-base font-medium text-muted">Sign in to continue</h1>
      </div>
      {signIn.error && <ErrorNotice error={signIn.error} />}
      <TextField label="User name" name="username" autoComplete="username" required autoFocus />
      <TextField
        label="Password"
        name="password"
        type="password"
        autoComplete="current-password"
        required
      />
      <Button type="submit" disabled={signIn.isPending || signIn.isSuccess} className="mt-1">
        {signIn.isPending ? "Signing in…" : "Sign in"}
      </Button>
    </form>
  );
}
