# Generated from spec/ and the package.json version by scripts/generate-contract.mjs. Do not edit.
# ruff: noqa

from __future__ import annotations

import json
from typing import Any, Literal, NotRequired, TypedDict

SDK_VERSION = "2.2.0"

CONTRACT_VERSION = "2.2"

RESERVED_TOOL_PREFIX = "intake_"

SCOPES: dict[str, str] = json.loads(r'''{"read":"intake:read","create":"intake:create"}''')

SERVICE_TOKEN_RULES: dict[str, Any] = json.loads(r'''{"algorithm":"HS256","minSecretLength":32,"maxLifetimeSeconds":300,"clockToleranceSeconds":30}''')


class TeamIdentity(TypedDict):
    key: str
    title: str
    subtitle: str


class TeamField(TypedDict):
    key: str
    label: str
    description: str
    kind: Literal["text", "longText", "enum"]
    required: bool
    options: NotRequired[list[str]]


class TeamDescriptor(TypedDict):
    contractVersion: str
    team: TeamIdentity
    fields: list[TeamField]
    readinessNotes: list[str]
    acceptsAttachments: NotRequired[bool]
    """Whether creation uses the files in CreateTaskInput.attachments. Missing means false: contractVersion alone does not say so, because it follows the SDK version."""


NullableText = str | None


class IntakeCoreFields(TypedDict):
    title: NullableText
    whatNeeded: NullableText
    urgency: NullableText
    businessValue: NullableText
    approver: NullableText


class IntakeRequester(TypedDict):
    """Who asked, as shown on a draft. Display data only: the identity a department may act on is TaskRequester, sent with creation."""
    displayName: NullableText
    department: NullableText


class IntakeDraft(TypedDict):
    core: IntakeCoreFields
    fieldValues: dict[str, str]
    requester: IntakeRequester


class EmptyInput(TypedDict):
    pass


class DraftInput(TypedDict):
    draft: IntakeDraft


class ReadinessIssue(TypedDict):
    field: NotRequired[str]
    message: str


class ReadinessVerdict(TypedDict):
    ready: bool
    blockers: list[ReadinessIssue]
    warnings: list[ReadinessIssue]


class RenderedTicket(TypedDict):
    description: str
    summary: NotRequired[str]


class TaskRequester(TypedDict):
    """The authenticated requester, resolved by the host from its own records. Over HTTP, userId must equal the service token's sub claim."""
    userId: str
    email: NullableText


class TaskAttachment(TypedDict):
    """One file the requester attached. The host stores it and sends a temporary link; the department downloads it before expiresAt."""
    id: str
    """Stable across retries of the same request and unique within a call, so a department can recognise a file it has already uploaded."""
    fileName: str
    """A bare file name: no slash, backslash or control character, and not . or .., which name a directory."""
    contentType: str
    """MIME type, e.g. image/png. Which types are allowed is the host's policy."""
    sizeBytes: int
    """Size in bytes, at most 25 MB."""
    downloadUrl: str
    """Temporary signed http(s) link to the file; https in production, http for local development only. Whoever has it can read the file, so never log or store it. It differs on every attempt, so never compare attachments by it."""
    expiresAt: str
    """ISO-8601 date-time with a time zone, when downloadUrl stops working."""


class ConversationLine(TypedDict):
    """One message of the interview, exactly as it was sent."""
    role: Literal["user", "assistant"]
    """Who sent it: the requester or the intake assistant."""
    text: str


class CreateTaskInput(TypedDict):
    idempotencyKey: str
    """Stable for every attempt at one request. A department must return the same task for a key it has already created."""
    draft: IntakeDraft
    requester: TaskRequester
    attachments: NotRequired[list[TaskAttachment]]
    """The files the requester attached; missing means none. Their ids must be unique. The limits are contract ceilings, and a host may enforce lower ones."""
    conversation: NotRequired[list[ConversationLine]]
    """The interview as the requester saw it, verbatim and oldest first, so the task can show what was actually said next to the summary. Missing means the host has no record of it, e.g. when an external assistant ran the interview. The host clips it to these limits rather than fail creation over it: it keeps the first messages, which hold the original request, cuts a longer message, and sets conversationTruncated. It holds personal data: never log it."""
    conversationTruncated: NotRequired[bool]
    """Whether the host shortened conversation to fit its limits, dropping later messages or cutting a long one. Missing means false. When true, the task should say the record is incomplete."""


class TaskReference(TypedDict):
    id: str
    """The department's own id for the task. The host passes it back to intake_get_task_status."""
    displayKey: str
    """What the requester sees, e.g. PROJ-123."""
    url: str | None
    """An http(s) link to the task, or null when it has none."""
    location: str | None
    """Where the task was filed, in the department's words: a board, queue or label."""


class CreateTaskResult(TypedDict):
    task: TaskReference


class TaskStatusInput(TypedDict):
    taskIds: list[str]


class TaskStatus(TypedDict):
    taskId: str
    category: Literal["todo", "in_progress", "done"]
    label: str
    """The department's own wording for the state."""
    assignee: str | None
    lastChangedAt: str | None
    """ISO-8601, when the department last changed the task."""


class TaskStatusResult(TypedDict):
    """One entry per task the department knows. An id it does not know is left out."""
    statuses: list[TaskStatus]


ToolErrorCode = Literal["INVALID_INPUT", "UNAUTHORIZED", "FORBIDDEN", "NOT_READY", "REQUESTER_UNRESOLVED", "DESTINATION_REJECTED", "DESTINATION_UNAVAILABLE", "INTERNAL"]


class ToolErrorBody(TypedDict):
    code: ToolErrorCode
    message: str
    """Safe to show the requester: no credentials, stack traces or upstream payloads."""
    retryable: bool
    """Whether the same call may succeed later unchanged."""


class ToolError(TypedDict):
    """Sent as the JSON text of an isError result, never as structuredContent: an MCP client validates structuredContent against the success outputSchema."""
    error: ToolErrorBody


class ServiceTokenClaims(TypedDict):
    """Payload of the HS256 JWT a host sends as Authorization: Bearer on every HTTP request."""
    iss: str
    aud: str
    sub: NotRequired[str]
    """The requester's userId. Required for intake:create and intake_get_task_status."""
    task_ids_sha256: NotRequired[str]
    """The task ids the host found owned by sub, as the base64url SHA-256 of the exact taskIds array it sends, serialised as compact JSON. Required for intake_get_task_status."""
    scope: str
    """Space-separated: intake:read, intake:create."""
    iat: int
    exp: int
    jti: str


TOOL_CONTRACTS: list[dict[str, Any]] = json.loads(
    r'''[
  {
    "name": "intake_get_team_descriptor",
    "title": "Team descriptor",
    "description": "This team's identity, intake fields and readiness rules.",
    "scope": "intake:read",
    "readOnly": true,
    "required": true,
    "inputSchema": {
      "type": "object",
      "properties": {}
    },
    "outputSchema": {
      "type": "object",
      "required": [
        "contractVersion",
        "team",
        "fields",
        "readinessNotes"
      ],
      "properties": {
        "contractVersion": {
          "type": "string",
          "pattern": "^2\\.\\d+$"
        },
        "team": {
          "$ref": "#/definitions/TeamIdentity"
        },
        "fields": {
          "type": "array",
          "items": {
            "$ref": "#/definitions/TeamField"
          },
          "maxItems": 25
        },
        "readinessNotes": {
          "type": "array",
          "items": {
            "type": "string",
            "maxLength": 500
          },
          "maxItems": 10
        },
        "acceptsAttachments": {
          "type": "boolean",
          "description": "Whether creation uses the files in CreateTaskInput.attachments. Missing means false: contractVersion alone does not say so, because it follows the SDK version."
        }
      },
      "definitions": {
        "TeamField": {
          "type": "object",
          "required": [
            "key",
            "label",
            "description",
            "kind",
            "required"
          ],
          "properties": {
            "key": {
              "type": "string",
              "pattern": "^[a-zA-Z][a-zA-Z0-9_]*$",
              "maxLength": 64
            },
            "label": {
              "type": "string",
              "minLength": 1,
              "maxLength": 500
            },
            "description": {
              "type": "string",
              "maxLength": 500
            },
            "kind": {
              "type": "string",
              "enum": [
                "text",
                "longText",
                "enum"
              ]
            },
            "required": {
              "type": "boolean"
            },
            "options": {
              "type": "array",
              "items": {
                "type": "string",
                "minLength": 1,
                "maxLength": 500
              },
              "maxItems": 25
            }
          }
        },
        "TeamIdentity": {
          "type": "object",
          "required": [
            "key",
            "title",
            "subtitle"
          ],
          "properties": {
            "key": {
              "type": "string",
              "pattern": "^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*$",
              "maxLength": 32
            },
            "title": {
              "type": "string",
              "minLength": 1,
              "maxLength": 500
            },
            "subtitle": {
              "type": "string",
              "maxLength": 500
            }
          }
        }
      }
    }
  },
  {
    "name": "intake_validate_definition_of_ready",
    "title": "Definition of Ready",
    "description": "Whether a draft meets this team's Definition of Ready.",
    "scope": "intake:read",
    "readOnly": true,
    "required": true,
    "inputSchema": {
      "type": "object",
      "required": [
        "draft"
      ],
      "properties": {
        "draft": {
          "$ref": "#/definitions/IntakeDraft"
        }
      },
      "definitions": {
        "IntakeCoreFields": {
          "type": "object",
          "required": [
            "title",
            "whatNeeded",
            "urgency",
            "businessValue",
            "approver"
          ],
          "properties": {
            "title": {
              "$ref": "#/definitions/NullableText"
            },
            "whatNeeded": {
              "$ref": "#/definitions/NullableText"
            },
            "urgency": {
              "$ref": "#/definitions/NullableText"
            },
            "businessValue": {
              "$ref": "#/definitions/NullableText"
            },
            "approver": {
              "$ref": "#/definitions/NullableText"
            }
          }
        },
        "IntakeDraft": {
          "type": "object",
          "required": [
            "core",
            "fieldValues",
            "requester"
          ],
          "properties": {
            "core": {
              "$ref": "#/definitions/IntakeCoreFields"
            },
            "fieldValues": {
              "type": "object",
              "additionalProperties": {
                "type": "string",
                "maxLength": 5000
              }
            },
            "requester": {
              "$ref": "#/definitions/IntakeRequester"
            }
          }
        },
        "IntakeRequester": {
          "type": "object",
          "description": "Who asked, as shown on a draft. Display data only: the identity a department may act on is TaskRequester, sent with creation.",
          "required": [
            "displayName",
            "department"
          ],
          "properties": {
            "displayName": {
              "$ref": "#/definitions/NullableText"
            },
            "department": {
              "$ref": "#/definitions/NullableText"
            }
          }
        },
        "NullableText": {
          "type": [
            "string",
            "null"
          ]
        }
      }
    },
    "outputSchema": {
      "type": "object",
      "required": [
        "ready",
        "blockers",
        "warnings"
      ],
      "properties": {
        "ready": {
          "type": "boolean"
        },
        "blockers": {
          "type": "array",
          "items": {
            "$ref": "#/definitions/ReadinessIssue"
          },
          "maxItems": 25
        },
        "warnings": {
          "type": "array",
          "items": {
            "$ref": "#/definitions/ReadinessIssue"
          },
          "maxItems": 25
        }
      },
      "definitions": {
        "ReadinessIssue": {
          "type": "object",
          "required": [
            "message"
          ],
          "properties": {
            "field": {
              "type": "string"
            },
            "message": {
              "type": "string",
              "minLength": 1,
              "maxLength": 500
            }
          }
        }
      }
    }
  },
  {
    "name": "intake_render_ticket",
    "title": "Render ticket",
    "description": "Renders the ticket body in this team's own template, for the requester to preview.",
    "scope": "intake:read",
    "readOnly": true,
    "required": true,
    "inputSchema": {
      "type": "object",
      "required": [
        "draft"
      ],
      "properties": {
        "draft": {
          "$ref": "#/definitions/IntakeDraft"
        }
      },
      "definitions": {
        "IntakeCoreFields": {
          "type": "object",
          "required": [
            "title",
            "whatNeeded",
            "urgency",
            "businessValue",
            "approver"
          ],
          "properties": {
            "title": {
              "$ref": "#/definitions/NullableText"
            },
            "whatNeeded": {
              "$ref": "#/definitions/NullableText"
            },
            "urgency": {
              "$ref": "#/definitions/NullableText"
            },
            "businessValue": {
              "$ref": "#/definitions/NullableText"
            },
            "approver": {
              "$ref": "#/definitions/NullableText"
            }
          }
        },
        "IntakeDraft": {
          "type": "object",
          "required": [
            "core",
            "fieldValues",
            "requester"
          ],
          "properties": {
            "core": {
              "$ref": "#/definitions/IntakeCoreFields"
            },
            "fieldValues": {
              "type": "object",
              "additionalProperties": {
                "type": "string",
                "maxLength": 5000
              }
            },
            "requester": {
              "$ref": "#/definitions/IntakeRequester"
            }
          }
        },
        "IntakeRequester": {
          "type": "object",
          "description": "Who asked, as shown on a draft. Display data only: the identity a department may act on is TaskRequester, sent with creation.",
          "required": [
            "displayName",
            "department"
          ],
          "properties": {
            "displayName": {
              "$ref": "#/definitions/NullableText"
            },
            "department": {
              "$ref": "#/definitions/NullableText"
            }
          }
        },
        "NullableText": {
          "type": [
            "string",
            "null"
          ]
        }
      }
    },
    "outputSchema": {
      "type": "object",
      "required": [
        "description"
      ],
      "properties": {
        "description": {
          "type": "string",
          "minLength": 1,
          "maxLength": 30000
        },
        "summary": {
          "type": "string",
          "minLength": 1,
          "maxLength": 500
        }
      }
    }
  },
  {
    "name": "intake_create_task",
    "title": "Create task",
    "description": "Creates the task for a confirmed draft, wherever this team keeps its work. Idempotent per idempotencyKey. Called by the host only.",
    "scope": "intake:create",
    "readOnly": false,
    "required": true,
    "inputSchema": {
      "type": "object",
      "required": [
        "idempotencyKey",
        "draft",
        "requester"
      ],
      "properties": {
        "idempotencyKey": {
          "type": "string",
          "description": "Stable for every attempt at one request. A department must return the same task for a key it has already created.",
          "pattern": "^[A-Za-z0-9._:-]{1,128}$"
        },
        "draft": {
          "$ref": "#/definitions/IntakeDraft"
        },
        "requester": {
          "$ref": "#/definitions/TaskRequester"
        },
        "attachments": {
          "type": "array",
          "description": "The files the requester attached; missing means none. Their ids must be unique. The limits are contract ceilings, and a host may enforce lower ones.",
          "items": {
            "$ref": "#/definitions/TaskAttachment"
          },
          "maxItems": 20
        },
        "conversation": {
          "type": "array",
          "description": "The interview as the requester saw it, verbatim and oldest first, so the task can show what was actually said next to the summary. Missing means the host has no record of it, e.g. when an external assistant ran the interview. The host clips it to these limits rather than fail creation over it: it keeps the first messages, which hold the original request, cuts a longer message, and sets conversationTruncated. It holds personal data: never log it.",
          "items": {
            "$ref": "#/definitions/ConversationLine"
          },
          "maxItems": 100
        },
        "conversationTruncated": {
          "type": "boolean",
          "description": "Whether the host shortened conversation to fit its limits, dropping later messages or cutting a long one. Missing means false. When true, the task should say the record is incomplete."
        }
      },
      "definitions": {
        "ConversationLine": {
          "type": "object",
          "description": "One message of the interview, exactly as it was sent.",
          "required": [
            "role",
            "text"
          ],
          "properties": {
            "role": {
              "type": "string",
              "description": "Who sent it: the requester or the intake assistant.",
              "enum": [
                "user",
                "assistant"
              ]
            },
            "text": {
              "type": "string",
              "minLength": 1,
              "maxLength": 20000
            }
          }
        },
        "IntakeCoreFields": {
          "type": "object",
          "required": [
            "title",
            "whatNeeded",
            "urgency",
            "businessValue",
            "approver"
          ],
          "properties": {
            "title": {
              "$ref": "#/definitions/NullableText"
            },
            "whatNeeded": {
              "$ref": "#/definitions/NullableText"
            },
            "urgency": {
              "$ref": "#/definitions/NullableText"
            },
            "businessValue": {
              "$ref": "#/definitions/NullableText"
            },
            "approver": {
              "$ref": "#/definitions/NullableText"
            }
          }
        },
        "IntakeDraft": {
          "type": "object",
          "required": [
            "core",
            "fieldValues",
            "requester"
          ],
          "properties": {
            "core": {
              "$ref": "#/definitions/IntakeCoreFields"
            },
            "fieldValues": {
              "type": "object",
              "additionalProperties": {
                "type": "string",
                "maxLength": 5000
              }
            },
            "requester": {
              "$ref": "#/definitions/IntakeRequester"
            }
          }
        },
        "IntakeRequester": {
          "type": "object",
          "description": "Who asked, as shown on a draft. Display data only: the identity a department may act on is TaskRequester, sent with creation.",
          "required": [
            "displayName",
            "department"
          ],
          "properties": {
            "displayName": {
              "$ref": "#/definitions/NullableText"
            },
            "department": {
              "$ref": "#/definitions/NullableText"
            }
          }
        },
        "NullableText": {
          "type": [
            "string",
            "null"
          ]
        },
        "TaskAttachment": {
          "type": "object",
          "description": "One file the requester attached. The host stores it and sends a temporary link; the department downloads it before expiresAt.",
          "required": [
            "id",
            "fileName",
            "contentType",
            "sizeBytes",
            "downloadUrl",
            "expiresAt"
          ],
          "properties": {
            "id": {
              "type": "string",
              "description": "Stable across retries of the same request and unique within a call, so a department can recognise a file it has already uploaded.",
              "minLength": 1,
              "maxLength": 128
            },
            "fileName": {
              "type": "string",
              "description": "A bare file name: no slash, backslash or control character, and not . or .., which name a directory.",
              "pattern": "^(?!\\.{1,2}(?![\\s\\S]))[^/\\\\\\u0000-\\u001f\\u007f-\\u009f]+(?![\\s\\S])",
              "minLength": 1,
              "maxLength": 255
            },
            "contentType": {
              "type": "string",
              "description": "MIME type, e.g. image/png. Which types are allowed is the host's policy.",
              "pattern": "^[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+(?:[ \\t]*;[ -~]*)?(?![\\s\\S])",
              "maxLength": 255
            },
            "sizeBytes": {
              "type": "integer",
              "description": "Size in bytes, at most 25 MB.",
              "minimum": 1,
              "maximum": 26214400
            },
            "downloadUrl": {
              "type": "string",
              "description": "Temporary signed http(s) link to the file; https in production, http for local development only. Whoever has it can read the file, so never log or store it. It differs on every attempt, so never compare attachments by it.",
              "pattern": "^https?://[A-Za-z0-9\\[][!-~]*(?![\\s\\S])",
              "maxLength": 4096
            },
            "expiresAt": {
              "type": "string",
              "description": "ISO-8601 date-time with a time zone, when downloadUrl stops working.",
              "pattern": "^[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])(?![\\s\\S])",
              "maxLength": 64
            }
          }
        },
        "TaskRequester": {
          "type": "object",
          "description": "The authenticated requester, resolved by the host from its own records. Over HTTP, userId must equal the service token's sub claim.",
          "required": [
            "userId",
            "email"
          ],
          "properties": {
            "userId": {
              "type": "string",
              "minLength": 1,
              "maxLength": 128
            },
            "email": {
              "$ref": "#/definitions/NullableText"
            }
          }
        }
      }
    },
    "outputSchema": {
      "type": "object",
      "required": [
        "task"
      ],
      "properties": {
        "task": {
          "$ref": "#/definitions/TaskReference"
        }
      },
      "definitions": {
        "TaskReference": {
          "type": "object",
          "required": [
            "id",
            "displayKey",
            "url",
            "location"
          ],
          "properties": {
            "id": {
              "type": "string",
              "description": "The department's own id for the task. The host passes it back to intake_get_task_status.",
              "minLength": 1,
              "maxLength": 256
            },
            "displayKey": {
              "type": "string",
              "description": "What the requester sees, e.g. PROJ-123.",
              "minLength": 1,
              "maxLength": 64
            },
            "url": {
              "type": [
                "string",
                "null"
              ],
              "description": "An http(s) link to the task, or null when it has none.",
              "pattern": "^https?://",
              "maxLength": 2048
            },
            "location": {
              "type": [
                "string",
                "null"
              ],
              "description": "Where the task was filed, in the department's words: a board, queue or label.",
              "maxLength": 500
            }
          }
        }
      }
    }
  },
  {
    "name": "intake_get_task_status",
    "title": "Task status",
    "description": "The current state of tasks this team created.",
    "scope": "intake:read",
    "readOnly": true,
    "required": false,
    "inputSchema": {
      "type": "object",
      "required": [
        "taskIds"
      ],
      "properties": {
        "taskIds": {
          "type": "array",
          "items": {
            "type": "string",
            "minLength": 1,
            "maxLength": 256
          },
          "minItems": 1,
          "maxItems": 50
        }
      }
    },
    "outputSchema": {
      "type": "object",
      "description": "One entry per task the department knows. An id it does not know is left out.",
      "required": [
        "statuses"
      ],
      "properties": {
        "statuses": {
          "type": "array",
          "items": {
            "$ref": "#/definitions/TaskStatus"
          },
          "maxItems": 50
        }
      },
      "definitions": {
        "TaskStatus": {
          "type": "object",
          "required": [
            "taskId",
            "category",
            "label",
            "assignee",
            "lastChangedAt"
          ],
          "properties": {
            "taskId": {
              "type": "string",
              "minLength": 1,
              "maxLength": 256
            },
            "category": {
              "type": "string",
              "enum": [
                "todo",
                "in_progress",
                "done"
              ]
            },
            "label": {
              "type": "string",
              "description": "The department's own wording for the state.",
              "minLength": 1,
              "maxLength": 100
            },
            "assignee": {
              "type": [
                "string",
                "null"
              ],
              "maxLength": 200
            },
            "lastChangedAt": {
              "type": [
                "string",
                "null"
              ],
              "description": "ISO-8601, when the department last changed the task.",
              "maxLength": 64
            }
          }
        }
      }
    }
  }
]'''
)
