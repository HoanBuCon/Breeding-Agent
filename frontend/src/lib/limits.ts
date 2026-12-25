/** What the server accepts. `limits.test.ts` compares these with openapi.json, so a change there fails here. */

export const MESSAGE_MAX_CHARS = 4000;
export const CONVERSATION_TITLE_MAX_CHARS = 80;
export const NOTE_MAX_CHARS = 1000;
export const DECISION_NOTE_MAX_CHARS = 500;
export const REOPEN_REASON_MAX_CHARS = 300;
export const REPLY_MAX_CHARS = 1000;
export const GROUP_REASON_MAX_CHARS = 300;
export const VERIFICATION_NOTE_MAX_CHARS = 500;
export const TICKET_NUMBER_MAX_CHARS = 20;
export const PHONE_MAX_CHARS = 20;
/** Counted in characters, not UTF-16 units. */
export const SEARCH_MAX_CHARS = 100;
export const USERNAME_MAX_CHARS = 100;
/** What a password field takes; the rule for a new password is stricter (`passwordRules.ts`). */
export const PASSWORD_FIELD_MAX_CHARS = 200;
export const PAGE_MAX_OFFSET = 1_000_000;

/** An employee code, ticket number, rule or conversation id typed as a filter. */
export const CODE_PATTERN = /^[A-Za-z0-9._-]{1,64}$/;
export const isCode = (text: string) => CODE_PATTERN.test(text);

/** Rows in one CSV download (MAX_EXPORT_ROWS in services/oversight/audit_log.py); openapi.json does not say it. */
export const EXPORT_MAX_ROWS = 10_000;
