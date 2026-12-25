import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import * as limits from "./limits";

type Rule = { maxLength?: number; maximum?: number; anyOf?: Rule[] };
interface OpenApi {
  components: { schemas: Record<string, { properties: Record<string, Rule> }> };
  paths: Record<string, Record<string, { parameters?: { name: string; schema: Rule }[] }>>;
}

const openapi = JSON.parse(readFileSync(join(import.meta.dirname, "../../openapi.json"), "utf8")) as OpenApi;

/** An optional field is written as "this or null"; the rule is on the first choice. */
const unwrap = (rule: Rule | undefined): Rule => rule?.anyOf?.[0] ?? rule ?? {};
const queryRules = (name: string) =>
  Object.values(openapi.paths).flatMap((methods) => {
    const rule = methods.get?.parameters?.find((parameter) => parameter.name === name)?.schema;
    return rule ? [unwrap(rule)] : [];
  });

describe("limits shared with the server", () => {
  it("are the ones openapi.json declares", () => {
    const fields = [
      ["MESSAGE_MAX_CHARS", "SendMessageRequest", "text"],
      ["CONVERSATION_TITLE_MAX_CHARS", "RenameConversationRequest", "title"],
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
      ["PHONE_MAX_CHARS", "ChangeDeviceRequest", "phone_number"],
      ["VERIFICATION_NOTE_MAX_CHARS", "ChangeDeviceRequest", "verification_note"],
      ["USERNAME_MAX_CHARS", "LoginRequest", "username"],
      ["PASSWORD_FIELD_MAX_CHARS", "LoginRequest", "password"],
      ["PASSWORD_FIELD_MAX_CHARS", "ChangePasswordRequest", "new_password"],
    ] as const;
    for (const [name, schema, property] of fields) {
      const rule = unwrap(openapi.components.schemas[schema]?.properties[property]);
      expect(rule.maxLength, `${schema}.${property}`).toBe(limits[name]);
    }
    for (const rule of queryRules("q")) expect(rule.maxLength).toBe(limits.SEARCH_MAX_CHARS);
    for (const rule of queryRules("offset")) expect(rule.maximum).toBe(limits.PAGE_MAX_OFFSET);
  });
});
