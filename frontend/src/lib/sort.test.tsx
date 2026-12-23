import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useSearchParams } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { nextSort, parseSort, useSort } from "./sort";

const KEYS = ["number", "priority", "updated_at"] as const;

describe("parseSort", () => {
  it("reads a key of the list with its direction, ascending by default", () => {
    expect(parseSort("priority", "", KEYS)).toEqual({ key: "priority", order: "asc" });
    expect(parseSort("priority", "desc", KEYS)).toEqual({ key: "priority", order: "desc" });
    expect(parseSort("priority", "sideways", KEYS)).toEqual({ key: "priority", order: "asc" });
  });

  it.each(["", "subject", "PRIORITY", "constructor", "__proto__", "priority ", "id;drop"])(
    "ignores the key %j",
    (key) => {
      expect(parseSort(key, "desc", KEYS)).toBeNull();
    },
  );
});

describe("nextSort", () => {
  it("goes from not sorted to ascending to descending and back to not sorted", () => {
    const first = nextSort(null, "number");
    const second = nextSort(first, "number");
    expect(first).toEqual({ key: "number", order: "asc" });
    expect(second).toEqual({ key: "number", order: "desc" });
    expect(nextSort(second, "number")).toBeNull();
  });

  it("starts another column in ascending order", () => {
    expect(nextSort({ key: "number", order: "desc" }, "priority")).toEqual({ key: "priority", order: "asc" });
  });
});

describe("useSort", () => {
  const setup = (initial: string) =>
    renderHook(() => ({ sorting: useSort(KEYS), params: useSearchParams()[0] }), {
      wrapper: ({ children }: { children: ReactNode }) => (
        <MemoryRouter initialEntries={[initial]}>{children}</MemoryRouter>
      ),
    });

  it("keeps the sort in the address and returns to the first page with each change", () => {
    const { result } = setup("/?status=new&page=4");
    act(() => result.current.sorting.toggle("priority"));
    expect(result.current.params.get("sort")).toBe("priority");
    expect(result.current.params.has("order")).toBe(false);
    expect(result.current.params.has("page")).toBe(false);
    expect(result.current.params.get("status")).toBe("new");
    act(() => result.current.sorting.toggle("priority"));
    expect(result.current.params.get("order")).toBe("desc");
    act(() => result.current.sorting.toggle("priority"));
    expect([...result.current.params.keys()]).toEqual(["status"]);
  });

  it("shows the default order for a key it does not offer", () => {
    const { result } = setup("/?sort=assignee_name&order=desc");
    expect(result.current.sorting.sort).toBeNull();
  });
});
