"""
The attachment and conversation rules as `intake_create_task` publishes them,
so the limits live only in `spec/` and both SDKs judge an item the same way.
"""

from __future__ import annotations

from typing import Any

from jsonschema.validators import validator_for  # type: ignore[import-untyped]

from ._generated import TOOL_CONTRACTS
from .contract import CREATE_TASK_TOOL

_INPUT_SCHEMA: dict[str, Any] = next(
    tool["inputSchema"] for tool in TOOL_CONTRACTS if tool["name"] == CREATE_TASK_TOOL
)



def _checks_for(definition: str) -> dict[str, Any]:
    return {
        field: validator_for(schema)(schema)
        for field, schema in _INPUT_SCHEMA["definitions"][definition]["properties"].items()
    }


_ATTACHMENT_CHECKS = _checks_for("TaskAttachment")

_CONVERSATION_LINE_CHECKS = _checks_for("ConversationLine")

MAX_ATTACHMENTS: int = _INPUT_SCHEMA["properties"]["attachments"]["maxItems"]

MAX_CONVERSATION_LINES: int = _INPUT_SCHEMA["properties"]["conversation"]["maxItems"]


def malformed_attachment_field(attachment: dict[str, Any]) -> str | None:
    """
    The first field of an attachment that is missing or breaks the contract, or
    `None` when every one is sound. Only the name: the value may be a signed URL.
    """
    return _first_malformed(_ATTACHMENT_CHECKS, attachment)


def malformed_conversation_line_field(line: dict[str, Any]) -> str | None:
    """
    The first field of a conversation line that is missing or breaks the
    contract, or `None` when every one is sound. Only the name: the value is
    what the requester said.
    """
    return _first_malformed(_CONVERSATION_LINE_CHECKS, line)


def _first_malformed(checks: dict[str, Any], item: dict[str, Any]) -> str | None:
    for field, check in checks.items():
        if field not in item or not check.is_valid(item[field]):
            return field

    return None
