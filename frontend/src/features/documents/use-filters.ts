"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import { toQueryString } from "@/api/client";

type Values<Name extends string> = Partial<Record<Name | "page", string>>;

/**
 * Filters live in the address. So the back button works, and a filtered list can be bookmarked.
 * A change of a filter goes back to the first page.
 */
export function useFilters<Name extends string>(names: readonly Name[]) {
  const router = useRouter();
  const path = usePathname();
  const parameters = useSearchParams();

  const values = useMemo(() => {
    const entries = [...names, "page" as const].map((name) => [
      name,
      parameters.get(name) ?? undefined,
    ]);
    return Object.fromEntries(entries) as Values<Name>;
  }, [names, parameters]);

  const change = useCallback(
    (changes: Values<Name>) => {
      const next = { ...Object.fromEntries(parameters), page: undefined, ...changes };
      router.replace(path + toQueryString(next), { scroll: false });
    },
    [parameters, path, router],
  );

  const page = Math.max(1, Math.trunc(Number(values.page)) || 1);
  return { values, page, change };
}
