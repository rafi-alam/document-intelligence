"use client";

import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/button";
import { TextField } from "@/components/fields";
import { ErrorNotice } from "@/components/notice";

interface ReasonFormProps {
  label: string;
  placeholder: string;
  isRequired?: boolean;
  submitText: string;
  isPending: boolean;
  /** From the backend. */
  error: Error | null;
  /** About what was typed. */
  problems?: string[];
  onSubmit: (reason: string) => void;
  onCancel: () => void;
  /** Other inputs, shown before the reason. */
  children?: ReactNode;
  /** Other buttons, shown after Cancel. */
  actions?: ReactNode;
}

/** The end of every change by hand: why, save, or cancel. */
export function ReasonForm(props: ReasonFormProps) {
  const { label, placeholder, isRequired = false, submitText, isPending, error } = props;
  const { problems = [], onSubmit, onCancel, children, actions } = props;
  const [reason, setReason] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(reason.trim());
  }

  return (
    <form
      onSubmit={submit}
      onKeyDown={(event) => event.key === "Escape" && onCancel()}
      className="flex flex-col gap-3"
    >
      <div className="flex flex-wrap items-end gap-2.5">
        {children}
        <TextField
          label={label}
          placeholder={placeholder}
          required={isRequired}
          maxLength={1000}
          value={reason}
          autoFocus={isRequired}
          onChange={(event) => setReason(event.target.value)}
          className="flex-[2_1_220px] text-sm"
        />
      </div>
      {problems.length > 0 && (
        <p role="alert" className="font-semibold text-error">
          {problems.join(" ")}
        </p>
      )}
      {error && <ErrorNotice error={error} />}
      <div className="flex flex-wrap gap-2.5">
        <Button type="submit" disabled={isPending || (isRequired && !reason.trim())}>
          {isPending ? "Saving…" : submitText}
        </Button>
        <Button look="secondary" onClick={onCancel}>
          Cancel
        </Button>
        {actions}
      </div>
    </form>
  );
}
