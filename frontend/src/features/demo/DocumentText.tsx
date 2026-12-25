import { SafeMarkdown } from "@/components/SafeMarkdown";
import { ScrollArea } from "@/components/ui/scroll-area";

type Part = { kind: "text"; text: string } | { kind: "table"; rows: string[][] };

const isRow = (line: string) => line.trimStart().startsWith("|");
const isRule = (line: string) => /^[\s|:-]+$/.test(line);
const cellsOf = (line: string) =>
  line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((cell) => cell.trim());

/** The Markdown renderer of the chat knows no tables, and the documents have some. */
export function splitTables(text: string): Part[] {
  const parts: Part[] = [];
  for (const line of text.split("\n")) {
    const last = parts.at(-1);
    if (isRow(line)) {
      if (isRule(line)) continue;
      if (last?.kind === "table") last.rows.push(cellsOf(line));
      else parts.push({ kind: "table", rows: [cellsOf(line)] });
    } else if (last?.kind === "text") last.text += `\n${line}`;
    else parts.push({ kind: "text", text: line });
  }
  return parts;
}

const CELL = "border-b border-border py-1 pr-4 text-left align-top";

export function DocumentText({ text }: { text: string }) {
  return splitTables(text).map((part, index) => {
    if (part.kind === "text") return <SafeMarkdown key={index} text={part.text} />;
    const [head = [], ...rows] = part.rows;
    return (
      <ScrollArea key={index} orientation="horizontal" size="sm" className="my-2">
        <table className="w-full border-collapse text-cell">
          <thead>
            <tr>
              {head.map((cell, column) => (
                <th key={column} scope="col" className={`${CELL} font-medium`}>
                  {cell}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, line) => (
              <tr key={line}>
                {row.map((cell, column) => (
                  <td key={column} className={CELL}>
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollArea>
    );
  });
}
