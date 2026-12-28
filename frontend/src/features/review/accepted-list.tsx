"use client";

import { useWithdraw } from "@/api/queries";
import type { Finding } from "@/api/types";
import { Button } from "@/components/button";
import { ErrorNotice } from "@/components/notice";
import { formatMoment } from "@/format/values";

import { Strip } from "./problem-panel";
import { groupFindings, groupTitle, type Match } from "./value-rows";

interface AcceptedListProps {
  invoiceId: string;
  /** Findings that no longer count, because a person said that they are right. */
  findings: Finding[];
  matches: Match[];
  canChange: boolean;
  /** Whether something else in this invoice still has to be checked. */
  hasOpen: boolean;
}

export function AcceptedList(props: AcceptedListProps) {
  const groups = groupFindings(props.findings);
  const isAll = groups.length === 1 && !props.hasOpen;
  return groups.map((group) => (
    <AcceptedStrip
      key={group[0].id}
      {...props}
      findings={group}
      title={
        isAll
          ? "Accepted as it is. Nothing left to check."
          : `Accepted: ${groupTitle(group, props.matches)}`
      }
    />
  ));
}

type AcceptedStripProps = Pick<AcceptedListProps, "invoiceId" | "findings" | "canChange"> & {
  title: string;
};

function AcceptedStrip({ invoiceId, findings, canChange, title }: AcceptedStripProps) {
  const withdraw = useWithdraw(invoiceId);
  const acceptances = findings.flatMap(({ acceptance }) => acceptance ?? []);
  const [first] = acceptances;
  return (
    <Strip
      tone="good"
      title={title}
      actions={
        canChange && (
          <Button
            look="text"
            disabled={withdraw.isPending}
            onClick={() => withdraw.mutate(acceptances.map(({ id }) => id))}
          >
            Undo
          </Button>
        )
      }
    >
      {first && (
        <p className="-mt-3 wrap-anywhere text-ink">
          “{first.reason}”{" "}
          <span className="text-sm text-muted">
            {first.accepted_by ?? "A former user"}, {formatMoment(first.accepted_at)}
          </span>
        </p>
      )}
      {withdraw.error && <ErrorNotice error={withdraw.error} />}
    </Strip>
  );
}
