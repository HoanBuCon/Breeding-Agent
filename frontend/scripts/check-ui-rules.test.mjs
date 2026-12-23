import { describe, expect, it } from "vitest";
import { checkSource, isScanned } from "./check-ui-rules.mjs";

const violationIds = (source, path = "components/Sample.tsx") => checkSource(path, source).map((v) => v.rule);

const cases = [
  {
    rule: "8-spacing-scale",
    violating: [
      '<div className="p-5" />',
      '<div className="px-2.5" />',
      '<div className="gap-1.5" />',
      '<div className="md:pt-10" />',
      '<div className="-mx-7" />',
      '<div className="space-y-3.5" />',
    ],
    valid: [
      '<div className="p-0.5 px-1 py-2 gap-3 m-4 pr-8 -mb-px" />',
      '<div className="w-72 h-5 size-10 top-5 max-w-40" />',
    ],
  },
  {
    rule: "3-radius-scale",
    violating: ['<div className="rounded" />', '<div className="border rounded-lg" />', 'cn("rounded-t", open)'],
    valid: ['<div className="rounded-sm rounded-md rounded-full rounded-none" />', "// numbers are rounded down"],
  },
  {
    rule: "1-gradient",
    violating: [
      '<div className="bg-gradient-to-r" />',
      '<div className="bg-linear-to-r" />',
      '<div className="bg-radial-[at_top]" />',
      '<div className="bg-conic-180" />',
      '<div className="from-primary" />',
      '<div className="hover:via-info" />',
      '<h1 className="bg-clip-text">x</h1>',
      '<h1 className="text-transparent">x</h1>',
      "background: linear-gradient(red, blue)",
    ],
    valid: ['const note = "copied from the clipboard";', 'import { x } from "./y";', '<div className="bg-card" />'],
  },
  {
    rule: "2-blur",
    violating: ['<div className="backdrop-blur-sm" />', 'const css = "backdrop-filter: blur(4px)"'],
    valid: ['<div className="bg-popover" />'],
  },
  {
    rule: "3-radius-shadow",
    violating: [
      '<div className="rounded-xl" />',
      '<div className="rounded-t-2xl" />',
      '<div className="rounded-3xl" />',
      '<div className="shadow-lg" />',
      '<div className="shadow-xl" />',
      '<div className="shadow-2xl" />',
      '<img className="drop-shadow" />',
    ],
    valid: ['<div className="rounded-md shadow-sm" />', '<div className="rounded-sm shadow-md" />'],
  },
  {
    rule: "4-raw-color",
    violating: [
      '<p className="text-gray-500" />',
      '<p className="hover:bg-blue-50" />',
      '<p className="border-red-300" />',
      '<p className="ring-indigo-500" />',
      '<p className="fill-slate-900" />',
      '<p className="bg-white" />',
      '<p className="bg-black" />',
      '<p className="text-white" />',
      '<p className="text-black" />',
    ],
    valid: [
      '<p className="text-muted-foreground bg-card" />',
      '<p className="border-border-strong" />',
      'const scale = "bg-redundant"',
    ],
  },
  {
    rule: "4-hex-color",
    violating: ['const color = "#1F4FD8";', 'style={{ color: "#fff" }}'],
    valid: ['<a href="#main-content">Bỏ qua</a>', "const issue = `#${number}`;"],
  },
  {
    rule: "4-manual-dark",
    violating: ['<p className="dark:bg-card" />', '<p className="md:dark:text-foreground" />'],
    valid: [
      '<p className="bg-card" />',
      'const mode = "dark";',
      'root.classList.toggle("dark", on)',
      "const THEME = { light: 1, dark: 2 };",
    ],
  },
  {
    rule: "10-caps",
    violating: [
      '<h2 className="uppercase" />',
      '<p className="md:tracking-wide" />',
      '<p className="tracking-widest" />',
    ],
    valid: ["const text = value.toUpperCase();", '<p className="tracking-tight" />'],
  },
  {
    rule: "5-motion",
    violating: [
      '<div className="transition-all" />',
      '<div className="animate-bounce" />',
      '<div className="hover:scale-105" />',
      'import { motion } from "framer-motion";',
      'import "framer-motion/dom";',
    ],
    valid: ['<div className="transition-opacity duration-150" />', '<Loader2 className="animate-spin" />'],
  },
  {
    rule: "6-emoji",
    violating: ["<span>🚀 Nhanh</span>", 'const icon = "✅";'],
    valid: ["<span>Tiếng Việt có dấu: Ệ ở ữ ặ Ỹ</span>", "<span>Mã 1 – 2 · 3 → 4</span>"],
  },
  {
    rule: "7-marketing-copy",
    violating: [
      "<h1>Chào mừng trở lại</h1>",
      "<button>Get started</button>",
      "<p>Hệ thống mạnh mẽ</p>",
      "<p>Lorem ipsum</p>",
    ],
    valid: ["<h1>Hàng đợi IT</h1>", "<button>Gửi yêu cầu</button>"],
  },
  {
    rule: "8-arbitrary-value",
    violating: ['<div className="p-[13px]" />', '<div className="bg-[#fff]" />', '<div className="w-[22rem]" />'],
    valid: ['<div className="p-3 w-(--sidebar-width)" />', "const first = list[0];", '<div className="w-[85%]" />'],
  },
  {
    rule: "11-scroll-area",
    violating: [
      '<div className="overflow-auto" />',
      '<div className="md:overflow-y-auto" />',
      '<pre className="overflow-x-scroll" />',
      'style={{ overflowY: "auto" }}',
    ],
    valid: ['<div className="overflow-hidden" />', '<ScrollArea orientation="both" />'],
  },
  {
    rule: "12-side-stripe",
    violating: [
      '<li className="border-l-2" />',
      '<a className="before:bg-brand" />',
      '<div className="lg:border-r-4" />',
    ],
    valid: [
      '<aside className="border-l border-border" />',
      '<div className="lg:border-r" />',
      '<button className="border-b-2" />',
    ],
  },
  {
    rule: "9-text-opacity",
    violating: [
      '<p className="opacity-50" />',
      '<p className="text-muted-foreground/70" />',
      '<p className="text-foreground/80" />',
      '<p className="text-sm text-primary/50" />',
    ],
    valid: ['<p className="text-muted-foreground" />', '<p className="bg-card" />', "const opacityLabel = 1;"],
  },
];

describe.each(cases)("rule $rule", ({ rule, violating, valid }) => {
  it.each(violating)("flags %s", (source) => {
    expect(violationIds(source)).toContain(rule);
  });

  it.each(valid)("accepts %s", (source) => {
    expect(violationIds(source)).not.toContain(rule);
  });
});

describe("hex colors", () => {
  it("are allowed only in the theme module", () => {
    expect(violationIds('export const c = "#1F4FD8";', "lib/theme.ts")).toEqual([]);
  });

  it("are checked in .ts files outside the theme module too", () => {
    expect(violationIds('export const c = "#1F4FD8";', "lib/other.ts")).toContain("4-hex-color");
  });
});

describe("files with an exemption", () => {
  it.each([
    ["components/ui/scroll-area.tsx", '<div className="overflow-auto" />', "11-scroll-area"],
    ["components/ui/input.tsx", '<div className="rounded-lg" />', "3-radius-scale"],
  ])("%s may hold %s", (path, source, rule) => {
    expect(violationIds(source, path)).not.toContain(rule);
  });
});

describe("line-height shorthand", () => {
  it.each(["text-sm/6", "text-xl/7", "text-base/snug-6", "text-2xl/8", "text-cell/5"])(
    "is not an opacity on text: %s",
    (token) => {
      expect(violationIds(`<p className="${token}" />`)).not.toContain("9-text-opacity");
    },
  );
});

describe("reporting", () => {
  it("names the file and the one-based line", () => {
    const [found] = checkSource("pages/A.tsx", 'const ok = 1;\n<p className="rounded-2xl" />');
    expect(found).toMatchObject({ path: "pages/A.tsx", line: 2, rule: "3-radius-shadow", found: "rounded-2xl" });
  });
});

describe("which files are scanned", () => {
  it.each(["App.tsx", "lib/format.ts", "api/client.ts"])("scans %s", (path) => {
    expect(isScanned(path)).toBe(true);
  });

  it.each(["lib/format.test.ts", "test/harness.tsx", "api/schema.d.ts", "index.css"])("skips %s", (path) => {
    expect(isScanned(path)).toBe(false);
  });
});
