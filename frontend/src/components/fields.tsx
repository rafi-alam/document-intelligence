import type { InputHTMLAttributes, SelectHTMLAttributes } from "react";

export const INPUT_CLASS =
  "min-h-11 w-full rounded-lg border border-[#8492ae] bg-white px-3 text-[15px] font-normal " +
  "text-ink placeholder:text-[#667391] aria-invalid:border-error";

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
}

export function TextField({ label, className = "", ...rest }: TextFieldProps) {
  return (
    <label className={`flex flex-col gap-1.5 font-semibold ${className}`}>
      {label}
      <input type="text" className={INPUT_CLASS} {...rest} />
    </label>
  );
}

interface SelectFieldProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  options: readonly (readonly [value: string, text: string])[];
}

export function SelectField({ label, options, className = "", ...rest }: SelectFieldProps) {
  return (
    <label className={`flex flex-col gap-1.5 font-semibold ${className}`}>
      {label}
      <select className={INPUT_CLASS} {...rest}>
        {options.map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}
