/** Finds where a value is printed on a page of a PDF. Knows nothing about pdf.js itself. */

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** A piece of text on the page, with y counted from the top. */
export interface TextBox extends Box {
  text: string;
}

interface Row {
  text: string;
  /** For every character of the text, the box it came from and its place in that box. */
  origins: { box: TextBox; start: number; end: number }[];
}

/**
 * quote is the whole line that the backend read, and value the printed text of the field in it.
 * Returns the box around the value, or around the line if only that is found.
 */
export function findInPage(boxes: TextBox[], quote: string, value: string | null): Box | null {
  const wanted = withoutSpaces(quote);
  if (!wanted) return null;
  const rows = toRows(boxes);
  const row =
    rows.find(({ text }) => withoutSpaces(text) === wanted) ??
    rows.find(({ text }) => withoutSpaces(text).includes(wanted)) ??
    // The backend may join what this page keeps in two rows.
    rows.find(({ text }) => value && wanted.includes(withoutSpaces(text)) && placeOf(text, value));
  if (!row) return null;
  const [start, end] = placeOf(row.text, value ?? "") ?? [0, row.text.length];
  return surround(row.origins.slice(start, end));
}

function toRows(boxes: TextBox[]): Row[] {
  const groups: TextBox[][] = [];
  for (const box of boxes.filter(({ text }) => text.trim()).sort((a, b) => middle(a) - middle(b))) {
    const group = groups.at(-1);
    const isSameRow = group && Math.abs(middle(group[0]) - middle(box)) < group[0].height / 2;
    if (isSameRow) group.push(box);
    else groups.push([box]);
  }
  return groups.map((group) => {
    const row: Row = { text: "", origins: [] };
    for (const box of group.sort((a, b) => a.x - b.x)) {
      if (row.text) append(row, " ", box, 0, 0);
      const length = box.text.length;
      Array.from(box.text).reduce((index, character) => {
        const next = index + character.length;
        append(row, simplify(character) || " ", box, index / length, next / length);
        return next;
      }, 0);
    }
    return row;
  });
}

function append(row: Row, text: string, box: TextBox, start: number, end: number) {
  row.text += text;
  // Simplifying can turn one character, such as a ligature, into several.
  for (let index = 0; index < text.length; index += 1) row.origins.push({ box, start, end });
}

/** Start and end of the value. 250.00 is not found inside 1,250.00. */
function placeOf(text: string, value: string): [number, number] | null {
  const words = simplify(value).split(/\s+/).filter(Boolean);
  if (words.length === 0) return null;
  const pattern = words.map((word) => word.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&")).join("\\s*");
  const match = new RegExp(
    `(?<![\\p{L}\\p{N}])(?<!\\d[.,])${pattern}(?![\\p{L}\\p{N}])(?![.,]\\d)`,
    "u",
  ).exec(text);
  return match && [match.index, match.index + match[0].length];
}

function surround(origins: Row["origins"]): Box | null {
  const parts = origins.filter(({ start, end }) => end > start);
  if (parts.length === 0) return null;
  const left = Math.min(...parts.map(({ box, start }) => box.x + box.width * start));
  const right = Math.max(...parts.map(({ box, end }) => box.x + box.width * end));
  const top = Math.min(...parts.map(({ box }) => box.y));
  const bottom = Math.max(...parts.map(({ box }) => box.y + box.height));
  return { x: left, y: top, width: right - left, height: bottom - top };
}

function middle(box: Box): number {
  return box.y + box.height / 2;
}

function simplify(text: string): string {
  return text.normalize("NFKC").toLowerCase();
}

export function withoutSpaces(text: string): string {
  return simplify(text).replace(/\s+/g, "");
}
