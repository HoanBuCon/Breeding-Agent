"""The hash that binds an approval to exactly one action and one beneficiary (BR-09).

It is a fingerprint, not a signature: whoever can write the table can recompute it. Its jobs are
to refuse a live duplicate (unique index) and to notice, right before execution, that the
parameters no longer match what the approver was shown.
"""

import hashlib
import json
from collections.abc import Mapping
from typing import Any


def action_hash(action_type: str, params: Mapping[str, Any]) -> str:
    canonical = json.dumps(
        {"action_type": action_type, "params": params},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()
