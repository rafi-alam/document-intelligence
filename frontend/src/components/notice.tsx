import type { ReactNode } from "react";

import { ApiError } from "@/api/client";
import { fieldLabel } from "@/format/words";

import { Button } from "./button";
import { Icon } from "./icons";

const TONES = {
  good: "bg-brand-soft text-brand",
  warn: "bg-warn-soft text-[#4f3100]",
  error: "bg-error-soft text-error",
};

interface NoticeProps {
  tone: keyof typeof TONES;
  children: ReactNode;
}

export function Notice({ tone, children }: NoticeProps) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-[10px] px-4 py-3 ${TONES[tone]}`}
    >
      {children}
    </div>
  );
}

/** body.fields.total and body.line_items.0.tax become Total and Tax. */
function fieldName(path: string): string {
  return fieldLabel(path.split(".").at(-1) ?? path);
}

/** A request that failed. The message comes from the backend and is written for people. */
export function ErrorNotice({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <Notice tone="error">
      <span className="flex items-center gap-2.5 font-semibold">
        <Icon name="cross" size={16} />
        {error instanceof ApiError && error.fields.length > 0
          ? error.fields.map(({ field, message }) => `${fieldName(field)}: ${message}`).join(". ")
          : error.message}
      </span>
      {onRetry && (
        <Button look="text" onClick={onRetry}>
          Try again
        </Button>
      )}
    </Notice>
  );
}

export function Loading({ children = "Loading" }: { children?: string }) {
  return (
    <p role="status" className="py-6 text-muted">
      {children}…
    </p>
  );
}

interface QueryStateProps {
  query: { isPending: boolean; error: Error | null; data: unknown; refetch: () => unknown };
}

/** What to show until there is data. When a later refresh fails, the old data stays. */
export function QueryState({ query }: QueryStateProps) {
  if (query.error && query.data === undefined) {
    return <ErrorNotice error={query.error} onRetry={() => void query.refetch()} />;
  }
  return query.isPending ? <Loading /> : null;
}
