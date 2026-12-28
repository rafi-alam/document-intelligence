import Link from "next/link";
import type { ButtonHTMLAttributes, ComponentProps } from "react";

import { Icon } from "./icons";

type Look = "primary" | "secondary" | "text";

const LOOKS: Record<Look, string> = {
  primary: "border border-brand bg-brand px-4.5 text-white hover:bg-brand-dark",
  secondary: "border border-line-strong bg-white px-4.5 text-ink hover:bg-page",
  text: "text-brand underline underline-offset-2 hover:text-brand-dark",
};

export function buttonClass(look: Look = "primary"): string {
  return (
    "inline-flex min-h-11 items-center justify-center gap-2 rounded-lg font-semibold " +
    `whitespace-nowrap disabled:cursor-default disabled:opacity-55 ${LOOKS[look]}`
  );
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  look?: Look;
}

export function Button({ look, type = "button", className = "", ...rest }: ButtonProps) {
  return <button type={type} className={`${buttonClass(look)} ${className}`} {...rest} />;
}

interface ArrowButtonProps extends Omit<ButtonProps, "look" | "children"> {
  direction: "left" | "right";
  "aria-label": string;
}

/** One step back or forward. */
export function ArrowButton({ direction, ...rest }: ArrowButtonProps) {
  return (
    <Button look="secondary" className="w-11 flex-none !px-0" {...rest}>
      <Icon name={direction} size={16} />
    </Button>
  );
}

export function ButtonLink({ look, ...rest }: ComponentProps<typeof Link> & { look?: Look }) {
  return <Link className={buttonClass(look)} {...rest} />;
}
