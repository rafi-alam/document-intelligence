import type { ReactNode, SVGProps } from "react";

const SHAPES = {
  check: <path d="M3 8.5l3.2 3.2L13 5" />,
  attention: <path d="M8 3v6M8 12.6v.1" />,
  cross: <path d="M4 4l8 8M12 4l-8 8" />,
  clock: (
    <>
      <path d="M8 4v4l2.5 1.8" />
      <circle cx="8" cy="8" r="6.2" />
    </>
  ),
  chevron: <path d="M4 6l4 4 4-4" />,
  left: <path d="M10 3.5L5.5 8l4.5 4.5" />,
  right: <path d="M6 3.5L10.5 8 6 12.5" />,
  pencil: <path d="M3 13l.7-3L10.5 3.2a1 1 0 0 1 1.4 0l.9.9a1 1 0 0 1 0 1.4L6 12.3z" />,
  signOut: <path d="M6.5 2.7H3.3v10.6h3.2M10 5l3 3-3 3M13 8H6.5" />,
  overview: (
    <>
      <rect x="2" y="2" width="5" height="6.5" rx="1" />
      <rect x="9" y="2" width="5" height="3.5" rx="1" />
      <rect x="2" y="10.5" width="5" height="3.5" rx="1" />
      <rect x="9" y="7.5" width="5" height="6.5" rx="1" />
    </>
  ),
  documents: (
    <>
      <path d="M9.2 1.8H4.3a1 1 0 0 0-1 1v10.4a1 1 0 0 0 1 1h7.4a1 1 0 0 0 1-1V5.3z" />
      <path d="M9.2 1.8v3.5h3.5M5.8 8.5h4.4M5.8 11h4.4" />
    </>
  ),
  search: (
    <>
      <circle cx="7" cy="7" r="4.7" />
      <path d="M10.5 10.5L14 14" />
    </>
  ),
  upload: (
    <path d="M8 10.5V2.5M4.8 5.5L8 2.3l3.2 3.2M2.5 10v2.7a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1V10" />
  ),
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof SHAPES;

interface IconProps extends SVGProps<SVGSVGElement> {
  name: IconName;
  size?: number;
}

/** Decoration only. The words next to it, or a label on the button, say what it means. */
export function Icon({ name, size = 14, strokeWidth = 2, className = "", ...rest }: IconProps) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`flex-none ${className}`}
      {...rest}
    >
      {SHAPES[name]}
    </svg>
  );
}
