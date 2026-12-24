/** Words for matching, in lower case. */
function words(text: string): string[] {
  return text.toLowerCase().split(/\s+/).filter(Boolean);
}

/**
 * The entries where every word of `query` starts a word of the label or of a keyword, so parts of
 * words are enough ("go cal"). The order is kept.
 */
export function search<T extends { label: string; keywords?: readonly string[] }>(
  entries: readonly T[],
  query: string,
): T[] {
  const typed = words(query);
  return entries.filter((entry) => {
    const known = words([entry.label, ...(entry.keywords ?? [])].join(" "));
    return typed.every((part) => known.some((word) => word.startsWith(part)));
  });
}
