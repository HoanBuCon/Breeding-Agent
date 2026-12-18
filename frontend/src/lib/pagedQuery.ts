type ListFilter = { readonly offset?: number; readonly [name: string]: unknown };

function withoutOffset(filter: unknown): string {
  return JSON.stringify({ ...(filter as ListFilter), offset: 0 });
}

/**
 * `placeholderData` for a list query whose key ends with its filter: moving to another page keeps
 * the rows on screen until the new page arrives, but a changed filter or tab shows nothing old.
 */
export function keepRowsOfSameList<Data>(filter: ListFilter) {
  return (previous: Data | undefined, previousQuery: { queryKey: readonly unknown[] } | undefined): Data | undefined => {
    const previousFilter = previousQuery?.queryKey.at(-1);
    return previousFilter !== undefined && withoutOffset(previousFilter) === withoutOffset(filter) ? previous : undefined;
  };
}
