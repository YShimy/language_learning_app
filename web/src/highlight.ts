// Split a sentence around the first occurrence of `highlight` so it can be marked.
export function splitHighlight(text: string, highlight: string | null | undefined): [string, string, string] {
  const i = highlight ? text.indexOf(highlight) : -1;
  if (!highlight || i < 0) return [text, "", ""];
  return [text.slice(0, i), highlight, text.slice(i + highlight.length)];
}
