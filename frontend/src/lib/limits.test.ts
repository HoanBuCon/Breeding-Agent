import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import * as limits from "./limits";
import { PAGE_SIZES } from "./useSearchParam";

type Rule = { maxLength?: number; maximum?: number; pattern?: string; anyOf?: Rule[] };
interface OpenApi {
  components: { schemas: Record<string, { properties: Record<string, Rule> }> };
  paths: Record<string, Record<string, { parameters?: { name: string; schema: Rule }[] }>>;
}

const openapi = JSON.parse(readFileSync(join(import.meta.dirname, "../../openapi.json"), "utf8")) as OpenApi;

/** An optional field is written as "this or null"; the rule is on the first choice. */
const unwrap = (rule: Rule | undefined): Rule => rule?.anyOf?.[0] ?? rule ?? {};
const field = (schema: string, name: string) => unwrap(openapi.components.schemas[schema]?.properties[name]);
const queryRules = (name: string) =>
  Object.entries(openapi.paths).flatMap(([path, methods]) => {
    const rule = methods.get?.parameters?.find((parameter) => parameter.name === name)?.schema;
    return rule ? [{ path, rule: unwrap(rule) }] : [];
  });

describe("limits shared with the server", () => {
  it.each([
    ["MESSAGE_MAX_CHARS", "SendMessageRequest", "text"],
    ["NOTE_MAX_CHARS", "AddNoteRequest", "text"],
    ["NOTE_MAX_CHARS", "TriageRequest", "note"],
    ["NOTE_MAX_CHARS", "ChangeStatusRequest", "note"],
    ["DECISION_NOTE_MAX_CHARS", "DecisionRequest", "note"],
    ["REOPEN_REASON_MAX_CHARS", "ReopenRequest", "reason"],
    ["REPLY_MAX_CHARS", "ReplyRequest", "text"],
    ["GROUP_REASON_MAX_CHARS", "ChangeGroupRequest", "reason"],
    ["VERIFICATION_NOTE_MAX_CHARS", "UnlockRequest", "verification_note"],
    ["TICKET_NUMBER_MAX_CHARS", "LinkDuplicateRequest", "parent_number"],
    ["PHONE_MAX_CHARS", "OnboardRequest", "phone_number"],
    ["USERNAME_MAX_CHARS", "LoginRequest", "username"],
    ["PASSWORD_FIELD_MAX_CHARS", "LoginRequest", "password"],
    ["PASSWORD_FIELD_MAX_CHARS", "ChangePasswordRequest", "new_password"],
  ] as const)("%s is the limit of %s.%s", (name, schema, property) => {
    expect(field(schema, property).maxLength).toBe(limits[name]);
  });

  it("caps the search text of every list as the server does", () => {
    const rules = queryRules("q");
    expect(rules.map(({ path }) => path).sort()).toEqual([
      "/api/desk/locked-accounts",
      "/api/desk/tickets",
      "/api/people",
    ]);
    for (const { rule } of rules) expect(rule.maxLength).toBe(limits.SEARCH_MAX_CHARS);
  });

  it("asks no list for a page the server refuses", () => {
    const offsets = queryRules("offset");
    expect(offsets.length).toBeGreaterThan(0);
    for (const { rule } of offsets) expect(rule.maximum).toBe(limits.PAGE_MAX_OFFSET);
    for (const { path } of offsets) {
      const limit = queryRules("limit").find((candidate) => candidate.path === path);
      expect(limit?.rule.maximum).toBeGreaterThanOrEqual(Math.max(...PAGE_SIZES));
    }
  });

  it.each([
    ["/api/desk/audit", "actor"],
    ["/api/desk/audit", "rule_id"],
    ["/api/desk/audit", "ticket"],
    ["/api/desk/trace", "ticket"],
    ["/api/desk/trace", "employee"],
  ])("takes the same codes as %s?%s", (path, name) => {
    const rule = queryRules(name).find((candidate) => candidate.path === path)?.rule;
    expect(limits.CODE_PATTERN.source).toBe(rule?.pattern?.replace("+$", `{1,${rule.maxLength}}$`));
  });
});
