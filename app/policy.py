"""The approved list: which tool may receive which kind of data, in which field.

It lives in `policy.json` so a reviewer can read the rules without reading any
code. The shape is:

    {"<tool name>": {"<field name>": ["<data type>", ...]}}

Everything not written there is refused. Adding a tool to the file is not enough
to make it work: the code in `tools.py` must also know how to run it. That way a
careless edit to this file cannot invent a new action.
"""

import json
from functools import lru_cache
from pathlib import Path

POLICY_FILE = Path(__file__).resolve().parent / "policy.json"


@lru_cache
def policy() -> dict[str, dict[str, list[str]]]:
    return json.loads(POLICY_FILE.read_text(encoding="utf-8"))


def fields_for(tool: str) -> dict[str, list[str]] | None:
    """Which data types each field of this tool may receive, or None when the
    tool is not on the list at all."""
    return policy().get(tool)
