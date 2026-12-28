import { formatCount, plural } from "@/format/values";

import { Button } from "./button";

interface PaginationProps {
  page: number;
  pageSize: number;
  total: number;
  /** Singular name of what is listed. */
  noun: string;
  onChange: (page: number) => void;
}

export function Pagination({ page, pageSize, total, noun, onChange }: PaginationProps) {
  if (total <= pageSize && page === 1) {
    return <p className="text-muted">{plural(total, noun)}</p>;
  }
  const first = Math.min((page - 1) * pageSize + 1, total);
  const last = Math.min(page * pageSize, total);
  return (
    <nav aria-label="Pages" className="flex flex-wrap items-center justify-between gap-3">
      <span className="text-muted">
        {formatCount(first)} to {formatCount(last)} of {plural(total, noun)}
      </span>
      <div className="flex gap-2">
        <Button look="secondary" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          Previous
        </Button>
        <Button look="secondary" disabled={last >= total} onClick={() => onChange(page + 1)}>
          Next
        </Button>
      </div>
    </nav>
  );
}
