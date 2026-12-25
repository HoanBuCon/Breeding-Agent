import type { RefObject } from "react";
import { Input } from "@/components/ui/input";
import { SEARCH_MAX_CHARS } from "@/lib/limits";

interface PersonSearchProps {
  inputRef: RefObject<HTMLInputElement | null>;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}

/** The search of a list held whole or by one text: people by default, by code or name. */
export function PersonSearch({
  inputRef,
  value,
  onChange,
  placeholder = "Mã nhân viên hoặc họ tên",
}: PersonSearchProps) {
  return (
    <label className="flex items-center gap-2 text-cell">
      Tìm
      <Input
        ref={inputRef}
        type="search"
        className="w-64 max-w-full"
        placeholder={placeholder}
        maxLength={SEARCH_MAX_CHARS}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}
