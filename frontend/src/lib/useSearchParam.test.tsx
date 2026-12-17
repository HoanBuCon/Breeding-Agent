import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, useSearchParams } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { useClearSearchParams, useSearchParam, useUpdateSearchParams } from "./useSearchParam";

const wrap = (initial: string) =>
  function Wrapper({ children }: { children: ReactNode }) {
    return <MemoryRouter initialEntries={[initial]}>{children}</MemoryRouter>;
  };

describe("query-string hooks", () => {
  it("reads and writes one value", () => {
    const { result } = renderHook(() => ({ value: useSearchParam("status"), params: useSearchParams()[0] }), { wrapper: wrap("/?status=new") });
    expect(result.current.value[0]).toBe("new");
    act(() => result.current.value[1]("closed"));
    expect(result.current.params.get("status")).toBe("closed");
    act(() => result.current.value[1](""));
    expect(result.current.params.has("status")).toBe(false);
  });

  it("clears two parameters in one update and keeps the others", () => {
    const names = ["status", "priority"];
    const { result } = renderHook(() => ({ clear: useClearSearchParams(names), params: useSearchParams()[0] }), {
      wrapper: wrap("/?status=new&priority=P1&page=3&keep=1"),
    });
    act(() => result.current.clear());
    expect(result.current.params.has("status")).toBe(false);
    expect(result.current.params.has("priority")).toBe(false);
    expect(result.current.params.get("page")).toBe("3");
    expect(result.current.params.get("keep")).toBe("1");
  });

  it("sets and removes several values at once", () => {
    const { result } = renderHook(() => ({ update: useUpdateSearchParams(), params: useSearchParams()[0] }), { wrapper: wrap("/?page=4") });
    act(() => result.current.update({ priority: "P2", page: "" }));
    expect(result.current.params.get("priority")).toBe("P2");
    expect(result.current.params.has("page")).toBe(false);
  });
});
