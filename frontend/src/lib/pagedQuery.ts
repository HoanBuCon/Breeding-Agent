type ListFilter = { readonly [name: string]: unknown };

/** Keys that change how the same rows are shown (which page, how many, in which order), not which rows there are. */
const VIEW_KEYS = ["offset", "limit", "sort", "order"] as const;

function withoutView(filter: unknown): string {
  const rest = { ...(filter as ListFilter) };
  for (const key of VIEW_KEYS) delete rest[key];
  return JSON.stringify(rest);
}

/**
 * `placeholderData` for a list query whose key ends with its filter: moving to another page, or
 * changing the order or the page size, keeps the rows on screen until the new ones arrive, so the
 * header button or select the user just used stays in the page and keeps focus. A changed filter
 * or tab shows nothing old.
 */
export function keepRowsOfSameList<Data>(filter: ListFilter) {
  return (
    previous: Data | undefined,
    previousQuery: { queryKey: readonly unknown[] } | undefined,
  ): Data | undefined => {
    const previousFilter = previousQuery?.queryKey.at(-1);
    return previousFilter !== undefined && withoutView(previousFilter) === withoutView(filter) ? previous : undefined;
  };
}
