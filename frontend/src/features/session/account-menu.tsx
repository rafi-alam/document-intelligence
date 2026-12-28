"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { signOut } from "@/api/queries";
import { Icon } from "@/components/icons";

import { useUser } from "./user";

function Initial({ name, className }: { name: string; className: string }) {
  return (
    <span
      aria-hidden="true"
      className={`flex flex-none items-center justify-center rounded-full bg-brand-soft font-bold text-brand ${className}`}
    >
      {name.charAt(0).toUpperCase()}
    </span>
  );
}

export function AccountMenu() {
  const user = useUser();
  const client = useQueryClient();
  const router = useRouter();
  const [isOpen, setIsOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!isOpen) return;
    const closeOutside = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setIsOpen(false);
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [isOpen]);

  async function leave() {
    setError(null);
    try {
      await signOut();
    } catch (failure) {
      setError((failure as Error).message);
      return;
    }
    router.replace("/sign-in");
    // Nothing of this person may stay behind for the next one.
    client.clear();
  }

  return (
    <div
      ref={box}
      className="relative"
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !isOpen) return;
        setIsOpen(false);
        button.current?.focus();
      }}
    >
      <button
        ref={button}
        type="button"
        aria-label="Your account"
        aria-expanded={isOpen}
        onClick={() => setIsOpen(!isOpen)}
        className={`flex min-h-11 items-center gap-1.5 rounded-full py-[3px] pr-2 pl-1 hover:bg-page ${isOpen ? "bg-page" : ""}`}
      >
        <Initial name={user.username} className="size-[38px] text-base" />
        <Icon name="chevron" className="text-muted" />
      </button>
      {isOpen && (
        <div className="absolute top-13 right-0 z-20 w-62 rounded-xl border border-line bg-white p-2 shadow-float">
          <div className="flex items-center gap-3 px-2.5 pt-2.5 pb-3.5">
            <Initial name={user.username} className="size-11 text-lg" />
            <div className="min-w-0">
              <div className="truncate font-bold">{user.username}</div>
              <div className="text-sm text-muted">
                {user.role === "editor" ? "Editor, can make changes" : "Viewer, can only look"}
              </div>
            </div>
          </div>
          {error && (
            <p role="alert" className="px-2.5 pb-2 text-sm text-error">
              {error}
            </p>
          )}
          <button
            type="button"
            onClick={() => void leave()}
            className="flex min-h-11 w-full items-center gap-2.5 border-t border-line px-2.5 text-left font-semibold hover:bg-page"
          >
            <Icon name="signOut" size={16} />
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
