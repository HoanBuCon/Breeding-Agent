import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useSearchParams } from "react-router-dom";
import { describe, expect, it } from "vitest";
import {
  PAGE_SIZES,
  parsePage,
  parsePageSize,
  useClearFilters,
  useFilterUpdate,
  usePage,
  usePageSize,
  useSearchParam,
  useUpdateSearchParams,
} from "./useSearchParam";
import { PAGE_MAX_OFFSET } from "./limits";

const wrap = (initial: string) =>
  function Wrapper({ children }: { children: ReactNode }) {
    return <MemoryRouter initialEntries={[initial]}>{children}</MemoryRouter>;
  };

describe("query-string hooks", () => {
  it("reads and writes one value", () => {
    const { result } = renderHook(() => ({ value: useSearchParam("status"), params: useSearchParams()[0] }), {
      wrapper: wrap("/?status=new"),
    });
    expect(result.current.value[0]).toBe("new");
    act(() => result.current.value[1]("closed"));
    expect(result.current.params.get("status")).toBe("closed");
    act(() => result.current.value[1](""));
    expect(result.current.params.has("status")).toBe(false);
  });

  it("sets and removes several values at once", () => {
    const { result } = renderHook(() => ({ update: useUpdateSearchParams(), params: useSearchParams()[0] }), {
      wrapper: wrap("/?page=4"),
    });
    act(() => result.current.update({ priority: "P2", page: "" }));
    expect(result.current.params.get("priority")).toBe("P2");
    expect(result.current.params.has("page")).toBe(false);
  });
});

describe("parsePage", () => {
  it("counts from 1 in the URL and from 0 in the code", () => {
    expect(parsePage("1", 25)).toBe(0);
    expect(parsePage("2", 25)).toBe(1);
    expect(parsePage("40", 25)).toBe(39);
  });

  it.each(["", "abc", "0", "-3", "2.5", "1e3", " 2", "2 ", "0x10", "+2", "NaN", "٣"])(
    "falls back to the first page for %j",
    (value) => {
      expect(parsePage(value, 25)).toBe(0);
    },
  );

  it("never lets the offset pass what the server accepts", () => {
    for (const value of ["40001", "999999999", "99999999999999999999999"]) {
      const page = parsePage(value, 25);
      expect(page * 25).toBeLessThanOrEqual(PAGE_MAX_OFFSET);
    }
    expect(parsePage("40001", 25)).toBe(40_000);
    expect(parsePage("999999999", 100)).toBe(10_000);
  });
});

describe("paging in the URL", () => {
  it("gives the offset of the page", () => {
    const { result } = renderHook(() => usePage(25), { wrapper: wrap("/?page=3") });
    expect(result.current.page).toBe(2);
    expect(result.current.offset).toBe(50);
  });

  it("writes the page from 1 and drops the parameter for the first page", () => {
    const { result } = renderHook(() => ({ paging: usePage(25), params: useSearchParams()[0] }), {
      wrapper: wrap("/?status=new"),
    });
    act(() => result.current.paging.goToPage(3));
    expect(result.current.params.get("page")).toBe("4");
    expect(result.current.params.get("status")).toBe("new");
    act(() => result.current.paging.goToPage(0));
    expect(result.current.params.has("page")).toBe(false);
  });

  it("returns to the first page when a filter changes, in the same update", () => {
    const { result } = renderHook(() => ({ change: useFilterUpdate(), params: useSearchParams()[0] }), {
      wrapper: wrap("/?page=5&q=a"),
    });
    act(() => result.current.change({ status: "closed" }));
    expect(result.current.params.get("status")).toBe("closed");
    expect(result.current.params.has("page")).toBe(false);
    expect(result.current.params.get("q")).toBe("a");
  });

  it("clears the filters and the page together", () => {
    const names = ["status", "q"];
    const { result } = renderHook(() => ({ clear: useClearFilters(names), params: useSearchParams()[0] }), {
      wrapper: wrap("/?status=new&q=vpn&page=5&keep=1"),
    });
    act(() => result.current.clear());
    expect([...result.current.params.keys()]).toEqual(["keep"]);
    expect(result.current.params.get("keep")).toBe("1");
  });
});

describe("rows per page", () => {
  it.each(PAGE_SIZES)("accepts %i", (size) => {
    expect(parsePageSize(String(size))).toBe(size);
  });

  it.each(["", "10", "101", "0", "-25", "25.0", "abc", "1000000", " 50"])("falls back to 25 for %j", (value) => {
    expect(parsePageSize(value)).toBe(25);
  });

  it("is kept in the address, returns to the first page and drops the parameter for the default", () => {
    const { result } = renderHook(() => ({ size: usePageSize(), params: useSearchParams()[0] }), {
      wrapper: wrap("/?status=new&page=3"),
    });
    act(() => result.current.size.setPageSize(100));
    expect(result.current.params.get("size")).toBe("100");
    expect(result.current.params.has("page")).toBe(false);
    expect(result.current.params.get("status")).toBe("new");
    expect(result.current.size.pageSize).toBe(100);
    act(() => result.current.size.setPageSize(25));
    expect(result.current.params.has("size")).toBe(false);
  });
});
