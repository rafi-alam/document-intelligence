/** Marks the words that were searched for, also where only the beginning of a word was typed. */
export function Highlight({ text, words }: { text: string; words: string }) {
  const wanted = words
    .split(/\s+/)
    .map((word) => word.split(/[^\p{L}\p{N}]+/u).filter(Boolean))
    .filter((parts) => parts.length > 0)
    // INV-204 also stands for INV 204: the search does not look at punctuation either.
    .map((parts) => parts.join("[^\\p{L}\\p{N}]+"));
  if (wanted.length === 0) return text;
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])(${wanted.join("|")})`, "giu");
  // With one group in the pattern, every second part is a match.
  return text.split(pattern).map((part, index) =>
    index % 2 ? (
      <mark key={index} className="bg-mark px-0.5 text-ink">
        {part}
      </mark>
    ) : (
      part
    ),
  );
}
