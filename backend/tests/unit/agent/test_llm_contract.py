"""What the model reads is frozen: the evaluation results hold only for this text.

After a deliberate change, measure again on the ``dev`` sets, then rewrite the file with
``UPDATE_LLM_CONTRACT=1 uv run pytest tests/unit/agent/test_llm_contract.py``.
"""

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path

from helpdesk.agent.prompts import DEFAULT_VERSION, load_prompt_file
from helpdesk.agent.toolset import build_registry

CONTRACT = Path(__file__).with_name("llm_contract.json")
PROMPTS = (
    f"system.{DEFAULT_VERSION}.md",
    "doc_qa_decompose.v1.md",
    "doc_qa_generate.v1.md",
    "doc_qa_rewrite.v1.md",
)


def test_the_prompts_and_tool_schemas_are_the_measured_ones() -> None:
    contract = {
        "prompts_sha256": {
            name: hashlib.sha256(load_prompt_file(name).encode()).hexdigest() for name in PROMPTS
        },
        "tools": [asdict(schema) for schema in build_registry().schemas()],
    }
    text = json.dumps(contract, ensure_ascii=False, indent=2) + "\n"
    if os.environ.get("UPDATE_LLM_CONTRACT"):
        CONTRACT.write_text(text, encoding="utf-8", newline="\n")

    assert text == CONTRACT.read_text(encoding="utf-8")
