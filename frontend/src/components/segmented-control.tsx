interface SegmentedControlProps<Value extends string> {
  label: string;
  value: Value;
  options: readonly (readonly [value: Value, text: string])[];
  /** "soft" is for switching a view, where the choice should not look like a main button. */
  look?: "strong" | "soft";
  onChange: (value: Value) => void;
}

export function SegmentedControl<Value extends string>({
  label,
  value,
  options,
  look = "strong",
  onChange,
}: SegmentedControlProps<Value>) {
  const chosen = look === "strong" ? "bg-brand text-white" : "bg-[#cfdcf5]";
  return (
    <div
      role="group"
      aria-label={label}
      className="flex overflow-hidden rounded-lg border border-line-strong bg-white"
    >
      {options.map(([option, text]) => (
        <button
          key={option}
          type="button"
          aria-pressed={option === value}
          onClick={() => onChange(option)}
          className={`min-h-11 px-4 font-semibold -outline-offset-3 ${option === value ? chosen : "hover:bg-page"}`}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
