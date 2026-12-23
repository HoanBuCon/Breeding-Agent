import type { TraceIdentity } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { identityLabel, identityTone } from "./labels";

const personText = (person: { code: string; name: string }) => `${person.name} (${person.code})`;

export function IdentityBadge({ identity }: { identity: TraceIdentity }) {
  // Signing in is the usual case, so only the weaker levels are marked.
  if (identity.level === "authenticated") return <span>{identityLabel(identity.level)}</span>;
  return <Badge tone={identityTone(identity.level)}>{identityLabel(identity.level)}</Badge>;
}

/** The person of the strongest level; a different claim or verification is named beside it, never merged. */
export function identityText(identity: TraceIdentity): string {
  const main = identity.authenticated ?? identity.verified ?? identity.claimed;
  if (!main) return "Không rõ người dùng";
  const others = (["verified", "claimed"] as const)
    .filter((level) => identity[level] && identity[level].code !== main.code)
    .map((level) => `${identityLabel(level).toLowerCase()}: ${personText(identity[level]!)}`);
  return [personText(main), ...others].join(", ");
}
