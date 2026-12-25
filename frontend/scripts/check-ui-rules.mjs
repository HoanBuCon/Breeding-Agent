import { readdirSync, readFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const COLOR_FAMILIES =
  "slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";
const COLOR_UTILITIES = "bg|text|border|ring|fill|stroke|divide|outline|decoration|shadow|accent|caret|from|via|to";
const AFTER_CLASS = String.raw`(?![\w-])`;
const START_OF_CLASS = String.raw`(?<![\w-])`;

const MARKETING_PHRASES = [
  "Chào mừng trở lại",
  "Bắt đầu ngay",
  "Khám phá",
  "Mạnh mẽ",
  "Liền mạch",
  "Welcome",
  "Get started",
  "Lorem",
];

/** Rules follow docs/design/UI_DESIGN.md section 8. */
export const RULES = [
  {
    id: "1-gradient",
    message: "decorative gradient",
    pattern: new RegExp(
      `${START_OF_CLASS}(?:bg-(?:gradient|linear|radial|conic)-|via-|from-[a-z\\[(]|bg-clip-text${AFTER_CLASS}|text-transparent${AFTER_CLASS})|(?:linear|radial|conic)-gradient\\(`,
    ),
  },
  {
    id: "2-blur",
    message: "frosted glass",
    pattern: new RegExp(`${START_OF_CLASS}backdrop-(?:blur|filter)`),
  },
  {
    id: "3-radius-shadow",
    message: "large radius or heavy shadow",
    pattern: new RegExp(
      `${START_OF_CLASS}(?:rounded(?:-[a-z]{1,2})?-(?:xl|2xl|3xl)${AFTER_CLASS}|shadow-(?:lg|xl|2xl)${AFTER_CLASS}|drop-shadow)`,
    ),
  },
  {
    id: "4-raw-color",
    message: "raw color outside the tokens",
    pattern: new RegExp(
      `${START_OF_CLASS}(?:(?:${COLOR_UTILITIES})-(?:${COLOR_FAMILIES})-\\d{2,3}${AFTER_CLASS}|(?:bg|text|border|ring|fill|stroke)-(?:white|black)${AFTER_CLASS})`,
    ),
  },
  {
    id: "4-hex-color",
    message: "hex color outside the theme module",
    exemptPaths: ["lib/theme.ts"],
    pattern: /#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])/,
  },
  {
    id: "4-manual-dark",
    message: "dark: variant in a component",
    pattern: new RegExp(`${START_OF_CLASS}dark:(?=[\\w\\[!-])`),
  },
  {
    id: "10-caps",
    message: "tracked or all-caps label",
    pattern: new RegExp(`${START_OF_CLASS}(?:uppercase|tracking-(?:wide|wider|widest))${AFTER_CLASS}`),
  },
  {
    id: "text-overflow",
    message: "word breaking set outside index.css, which already breaks every long word",
    pattern: new RegExp(
      `${START_OF_CLASS}(?:break-(?:words|all|normal)|wrap-(?:anywhere|break-word|normal))${AFTER_CLASS}`,
    ),
  },
  {
    id: "5-motion",
    message: "excess motion",
    pattern: new RegExp(`${START_OF_CLASS}(?:transition-all|animate-bounce|hover:scale-)|framer-motion`),
  },
  {
    id: "6-emoji",
    message: "emoji",
    pattern: /\p{Extended_Pictographic}/u,
  },
  {
    id: "7-marketing-copy",
    message: "marketing or empty wording",
    pattern: new RegExp(MARKETING_PHRASES.join("|"), "i"),
  },
  {
    id: "8-arbitrary-value",
    message: "arbitrary value outside the scale",
    pattern: /(?<=[a-z0-9])-\[(?:\d+(?:\.\d+)?(?:px|rem)|#)/,
  },
  {
    // UI_DESIGN section 4: 2, 4, 8, 12, 16, 24 and 32 px only.
    id: "8-spacing-scale",
    message: "spacing outside the scale",
    pattern: new RegExp(
      `${START_OF_CLASS}-?(?:p[trblxy]?|m[trblxy]?|gap(?:-[xy])?|space-[xy])-(?:1\\.5|2\\.5|3\\.5|5|7|9|[1-9]\\d+)(?![\\w.-])`,
    ),
  },
  {
    id: "3-radius-scale",
    message: "radius outside the scale",
    // Only the large surfaces take the 12 px corner: dialogs and the two composers.
    exemptPaths: ["components/ui/dialog.tsx", "components/ui/input.tsx"],
    pattern: /(?<=(?:className=|cn\(|:\s|\s)["'`][^"'`]*)(?<![\w-])rounded(?:-[trbl]{1,2})?(?:-lg)?(?![\w-])/,
  },
  {
    id: "11-scroll-area",
    message: "scrolling outside components/ui/scroll-area.tsx",
    exemptPaths: ["components/ui/scroll-area.tsx"],
    pattern: new RegExp(
      `${START_OF_CLASS}overflow-(?:[xy]-)?(?:auto|scroll)${AFTER_CLASS}|overflow[XY]?:\\s*["'](?:auto|scroll)`,
    ),
  },
  {
    id: "12-side-stripe",
    message: "stripe along one side of a block or an entry",
    pattern: new RegExp(
      `${START_OF_CLASS}border-[lrse]-(?:[2-9]|\\[)|${START_OF_CLASS}(?:before|after):(?:bg-|border-)`,
    ),
  },
  {
    id: "9-text-opacity",
    message: "opacity applied to text",
    pattern: new RegExp(`${START_OF_CLASS}(?:opacity-\\d|text-(?!(?:xs|sm|base|lg|cell|\\d?xl)/)[a-z-]+/\\d)`),
  },
];

const SOURCE_FILE = /\.(?:ts|tsx)$/;
const TEST_FILE = /\.test\.(?:ts|tsx)$/;
const DECLARATION_FILE = /\.d\.ts$/;
const EXCLUDED_DIRECTORIES = new Set(["test"]);

export function isScanned(path) {
  const segments = path.split(/[\\/]/);
  return (
    SOURCE_FILE.test(path) &&
    !DECLARATION_FILE.test(path) &&
    !TEST_FILE.test(path) &&
    !segments.some((s) => EXCLUDED_DIRECTORIES.has(s))
  );
}

export function checkSource(path, text) {
  const violations = [];
  text.split("\n").forEach((line, index) => {
    for (const rule of RULES) {
      if (rule.exemptPaths?.includes(path)) continue;
      const match = rule.pattern.exec(line);
      if (match) violations.push({ path, line: index + 1, rule: rule.id, message: rule.message, found: match[0] });
    }
  });
  return violations;
}

function listFiles(directory) {
  return readdirSync(directory, { withFileTypes: true, recursive: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name));
}

export function checkDirectory(directory) {
  return listFiles(directory)
    .filter((file) => isScanned(relative(directory, file)))
    .flatMap((file) => checkSource(relative(directory, file).split(sep).join("/"), readFileSync(file, "utf8")));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = join(fileURLToPath(new URL("..", import.meta.url)), "src");
  const violations = checkDirectory(root);
  for (const v of violations) console.error(`src/${v.path}:${v.line}  [${v.rule}] ${v.message}: ${v.found}`);
  if (violations.length > 0) {
    console.error(`${violations.length} UI rule violation(s). See docs/design/UI_DESIGN.md section 8.`);
    process.exit(1);
  }
}
