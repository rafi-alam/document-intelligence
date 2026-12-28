/** Amounts arrive as text and stay text, so that no digit is ever rounded away. */

const PLAIN_AMOUNT = /^-?\d+(\.\d+)?$/;
const TYPED_AMOUNT = /^-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$/;

/** 34500 becomes 34,500.00. More decimals than two are kept. */
export function formatAmount(value: string): string {
  if (!PLAIN_AMOUNT.test(value)) return value;
  const [whole, decimals = ""] = value.split(".");
  return `${groupThousands(whole)}.${decimals.padEnd(2, "0")}`;
}

/** 10.00 becomes 10, and 2.50 becomes 2.5. */
export function formatQuantity(value: string): string {
  if (!PLAIN_AMOUNT.test(value)) return value;
  const [whole, decimals = ""] = value.split(".");
  const rest = decimals.replace(/0+$/, "");
  return groupThousands(whole) + (rest && `.${rest}`);
}

export function formatCount(value: number): string {
  return groupThousands(String(value));
}

function groupThousands(whole: string): string {
  return whole.replace(/\B(?=(\d{3})+$)/g, ",");
}

/** What a person typed, as the backend wants it, or null if it is no amount. */
export function parseAmount(typed: string): string | null {
  const text = typed.trim();
  return TYPED_AMOUNT.test(text) ? text.replaceAll(",", "") : null;
}

const LONG_DAY: Intl.DateTimeFormatOptions = { day: "numeric", month: "long", year: "numeric" };
const SHORT_DAY: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" };

/** For a day without a time, such as 2026-12-16. It is the same day in every time zone. */
export function formatDay(day: string, style: "long" | "short" = "long"): string {
  const date = new Date(`${day}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return day;
  const options = style === "long" ? LONG_DAY : SHORT_DAY;
  return new Intl.DateTimeFormat("en-GB", { ...options, timeZone: "UTC" }).format(date);
}

/** The day of a moment, on the clock of the person who looks. */
export function formatMomentDay(moment: string): string {
  return new Intl.DateTimeFormat("en-GB", LONG_DAY).format(new Date(moment));
}

export function formatTime(moment: string): string {
  return new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" }).format(
    new Date(moment),
  );
}

export function formatMoment(moment: string): string {
  return `${new Intl.DateTimeFormat("en-GB", SHORT_DAY).format(new Date(moment))}, ${formatTime(moment)}`;
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} bytes`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  const megabytes = bytes / (1024 * 1024);
  return `${megabytes < 10 ? megabytes.toFixed(1) : Math.round(megabytes)} MB`;
}

export function formatSeconds(seconds: number | null): string {
  if (seconds === null) return "No data yet";
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  return `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`;
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${formatCount(count)} ${count === 1 ? one : many}`;
}
