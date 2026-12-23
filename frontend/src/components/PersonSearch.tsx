import type { RefObject } from "react";
import { Input } from "@/components/ui/input";
import { SEARCH_MAX_CHARS } from "@/lib/limits";

interface PersonSearchProps {
  inputRef: RefObject<HTMLInputElement | null>;
  value: string;
  onChange: (value: string) => void;
}

/** The one filter of a list of people. */
export function PersonSearch({ inputRef, value, onChange }: PersonSearchProps) {
  return (
    <label className="flex items-center gap-2 text-cell">
      Tìm
      <Input
        ref={inputRef}
        type="search"
        className="w-64 max-w-full"
        placeholder="Mã nhân viên hoặc họ tên"
        maxLength={SEARCH_MAX_CHARS}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}
