"use client";

import { useState } from "react";

import { useAccept, useCorrect } from "@/api/queries";
import type { Finding, Invoice, LineItem } from "@/api/types";
import { Button } from "@/components/button";
import { fieldLabel, LINE_FIELDS, type HeaderField } from "@/format/words";

import { ReasonForm } from "./reason-form";
import { ValueInput } from "./value-input";
import { displayValue, inputName, toDraft, type Typed } from "./values";

const NOTHING_CHANGED = "Nothing was changed yet.";
const REASON_EXAMPLE = "For example: typing error";

/** The form shows what the backend answered, so there is nothing else to do. */
const showsError = () => undefined;

/** Keeps what was typed, checks it, and sends what differs from the invoice. */
function useCorrectionForm(invoice: Invoice, onDone: () => void) {
  const correct = useCorrect(invoice.id);
  const [typed, setTyped] = useState<Typed>({});
  const [problems, setProblems] = useState<Record<string, string>>({});

  function save(reason: string) {
    const draft = toDraft(invoice, typed);
    const found = draft.hasChanges || Object.keys(draft.problems).length > 0;
    setProblems(found ? draft.problems : { "": NOTHING_CHANGED });
    if (!draft.hasChanges || Object.keys(draft.problems).length > 0) return;
    // The checks start at once, which can take the form off the page before the answer is there.
    // A callback of mutate would then never run, and the form would come back.
    correct.mutateAsync({ ...draft.request, reason: reason || null }).then(onDone, showsError);
  }

  return {
    typed,
    type: (name: string, value: string) => setTyped((all) => ({ ...all, [name]: value })),
    problems,
    form: {
      label: "Reason (optional)",
      submitText: "Save",
      placeholder: REASON_EXAMPLE,
      isPending: correct.isPending,
      error: correct.error,
      problems: Object.values(problems),
      onSubmit: save,
      onCancel: onDone,
    },
  };
}

interface CorrectFieldFormProps {
  invoice: Invoice;
  field: HeaderField;
  /** What the other document or the sum says. */
  suggestion: string | null;
  onDone: () => void;
}

export function CorrectFieldForm(props: CorrectFieldFormProps) {
  const { invoice, field, suggestion, onDone } = props;
  const { typed, type, problems, form } = useCorrectionForm(invoice, onDone);
  const { value } = invoice[field];
  return (
    <ReasonForm
      {...form}
      actions={
        suggestion !== null && (
          <Button
            look="secondary"
            className="!border-dashed !whitespace-normal"
            onClick={() => type(field, suggestion)}
          >
            Use {displayValue(field, suggestion)}
          </Button>
        )
      }
    >
      <ValueInput
        field={field}
        label={`${value === null ? "Enter" : "Correct"} ${fieldLabel(field).toLowerCase()}`}
        value={typed[field] ?? value ?? ""}
        problem={problems[field]}
        autoFocus
        className="flex-[1_1_180px]"
        onChange={(next) => type(field, next)}
      />
    </ReasonForm>
  );
}

interface CorrectLineFormProps {
  invoice: Invoice;
  item: LineItem;
  onDone: () => void;
}

/** All values of one line item, since a wrong sum can come from any of them. */
export function CorrectLineForm({ invoice, item, onDone }: CorrectLineFormProps) {
  const { typed, type, problems, form } = useCorrectionForm(invoice, onDone);
  return (
    <ReasonForm {...form}>
      {LINE_FIELDS.map((field, index) => {
        const name = inputName(field, item.position);
        return (
          <ValueInput
            key={field}
            field={field}
            value={typed[name] ?? item[field].value ?? ""}
            problem={problems[name]}
            autoFocus={index === 0}
            className={field === "description" ? "flex-[1_1_100%]" : "flex-[1_1_90px]"}
            onChange={(value) => type(name, value)}
          />
        );
      })}
    </ReasonForm>
  );
}

interface AcceptFormProps {
  invoiceId: string;
  findings: Finding[];
  onDone: () => void;
}

export function AcceptForm({ invoiceId, findings, onDone }: AcceptFormProps) {
  const accept = useAccept(invoiceId);
  return (
    <ReasonForm
      label="Why is this right?"
      placeholder="For example: a delivery charge is included"
      isRequired
      submitText="Accept"
      isPending={accept.isPending}
      error={accept.error}
      onSubmit={(reason) =>
        accept
          .mutateAsync({ finding_ids: findings.map((finding) => finding.id), reason })
          .then(onDone, showsError)
      }
      onCancel={onDone}
    />
  );
}
