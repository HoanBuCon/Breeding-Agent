import { describe, expect, it } from "vitest";
import { splitCitations } from "./citations";

describe("splitCitations", () => {
  it("turns valid brackets into citations and keeps the text around them", () => {
    const parts = splitCitations("Tối thiểu 12 ký tự [KB-023#2][CS-001#2].");
    expect(parts.map((p) => p.kind)).toEqual(["text", "citation", "citation", "text"]);
    expect(parts[1]).toEqual({
      kind: "citation",
      refs: [{ ref: "KB-023#2", documentCode: "KB-023", passage: 2 }],
    });
  });

  it("reads several refs in one bracket", () => {
    const part = splitCitations("[KB-1#1, KB-2#3; POL.4#10]")[0];
    expect(part?.kind === "citation" && part.refs.map((r) => r.ref)).toEqual(["KB-1#1", "KB-2#3", "POL.4#10"]);
  });

  it.each(["[KB-023]", "[KB-023#]", "[#2]", "[KB-023#2 và hơn]", "[KB-023#2, abc]", "[]", "[link](x)", "[ ]"])(
    "leaves %s as plain text",
    (text) => expect(splitCitations(text)).toEqual([{ kind: "text", value: text }]),
  );

  it("returns nothing for empty text", () => {
    expect(splitCitations("")).toEqual([]);
  });
});
