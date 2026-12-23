import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// `text-cell` is a size of this theme; unknown to tailwind-merge, it would be taken for a colour and drop the text colour.
const twMerge = extendTailwindMerge({ extend: { theme: { text: ["cell"] } } });

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
