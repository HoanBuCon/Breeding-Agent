/** A `matchMedia` for a window of this width. It only knows `max-width`; any other query does not match. */
export function matchMediaAt(width: number): typeof window.matchMedia {
  return (query) => {
    const limit = /max-width:\s*(\d+)px/.exec(query);
    return {
      media: query,
      matches: limit !== null && width <= Number(limit[1]),
      onchange: null,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
    };
  };
}
