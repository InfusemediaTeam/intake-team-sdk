# intake-team-sdk

A toolkit for building **intake MCP servers**: one [Model Context
Protocol](https://modelcontextprotocol.io) server per department, each of which
tells an intake host what its department asks for, whether a request is ready,
how its ticket reads — and then **creates the task itself**, wherever that
department keeps its work.

The SDK is the department-independent half of that, in two languages built from
one contract:

| Path               | What                                                                                                     |
| ------------------ | -------------------------------------------------------------------------------------------------------- |
| `spec/`            | The contract: JSON Schema (`intake-contract.schema.json`), tool list, fixtures                           |
| `packages/js/`     | The JavaScript/TypeScript SDK's source, tests and TypeScript config                                      |
| `packages/python/` | The Python SDK (`intake_team_sdk`) — see [packages/python/README.md](packages/python/README.md)          |
| `scripts/`         | `generate-contract.mjs`, which generates both SDKs' contract code from `spec/`                           |
| `package.json`     | The JavaScript SDK's npm manifest. It stays at the root because npm installs a Git dependency from there |

It knows nothing about any particular department, and nothing about Jira.

## What it provides (JavaScript/TypeScript)

| Area           | Exports                                                                                                                                                       |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Contract       | `INTAKE_CONTRACT_VERSION` (`2.2`), the five tool names, `CONTRACT_TOOL_NAMES`, `CONTRACT_TOOL_PREFIX`, `READ_SCOPE`/`CREATE_SCOPE`, `TOOL_CONTRACTS` (each tool's input/output schema), and the generated types    |
| Server         | `createTeamServer(definition, { caller })` — one `ITeamDefinition` published as an MCP server                                                                 |
| Transports     | `runStdioTeamServer(definition)`, `runHttpTeamServer(definition, { port, auth })`                                                                             |
| Authentication | HS256 service tokens: `verifyServiceToken`, `signServiceToken`, `taskIdsDigest`, `ServiceTokenError`, `serviceAuthFromEnv(prefix)`; enforced by the HTTP transport |
| Tasks          | `TaskError(code, message, retryable = false)` for failures the requester should hear about                                                                            |
| Drafts         | `toIntakeDraft` (tolerant parsing), `filled`, `fieldValue`, `draftProse`, `includesAny`                                                                       |
| Readiness      | `readiness(draft)` — a chainable report that collects blockers and warnings                                                                                   |
| Rendering      | `section`, `bullets`, `labelled`, `compose` for a markdown ticket body                                                                                        |
| Configuration  | `requiredEnv`, `requiredEnvList`, `readPairs`                                                                                                                 |

## What it does not provide

- **No department rules.** No fields, readiness conditions, templates or
  destinations.
- **No task system.** The SDK never talks to Jira or anything else. A department
  that keeps its work in Jira, or any other tracker, brings its own client.
- **No configuration values.** Every environment variable it reads is one the
  caller names; it holds no URLs, tokens or credentials.

## The contract

`spec/intake-contract.schema.json` (JSON Schema draft-07) is the single source of
truth. `spec/contract.json` lists the tools, which definition each takes and
returns, and the service-token rules. `npm run generate` turns them into
`packages/js/src/generated/contract.generated.ts` (TypeScript interfaces and
per-tool schemas) and `packages/python/src/intake_team_sdk/_generated.py`
(TypedDicts and the same
schemas); both are committed, and `npm run check:generated` fails when either is
stale. Do not edit either by hand: change `spec/` and run `npm run generate`.
`spec/fixtures/` holds the values and tokens both SDKs' tests must judge
identically.

A server publishes these tools, with the schemas from `spec/` as each tool's
`inputSchema` and `outputSchema`. The whole `intake_` prefix is reserved: a host
calls these tools itself and must **never** expose them to a model.

| Tool                                  | Takes                                       | Returns                                             | Required |
| ------------------------------------- | ------------------------------------------- | --------------------------------------------------- | -------- |
| `intake_get_team_descriptor`          | —                                           | identity, fields, readiness notes, `acceptsAttachments?` | yes      |
| `intake_validate_definition_of_ready` | `{ draft }`                                 | `{ ready, blockers[], warnings[] }`                 | yes      |
| `intake_render_ticket`                | `{ draft }`                                 | `{ description, summary? }` — the requester preview | yes      |
| `intake_create_task`                  | `{ idempotencyKey, draft, requester, attachments?, conversation?, conversationTruncated? }` | `{ task: { id, displayKey, url, location } }`       | yes      |
| `intake_get_task_status`              | `{ taskIds }` (1–50)                        | `{ statuses: [{ taskId, category, label, assignee, lastChangedAt }] }` | no |

- `requester` is `{ userId, email }` (`email` a string or `null`, never absent), resolved by the host from its own records.
  The draft itself only carries a display name and department.
- `task.url` is an `http(s)` link or `null`; `task.location` says where it was
  filed (a board, queue or label) or is `null`.
- `category` is one of `todo`, `in_progress`, `done`; `label` is the
  department's own wording. A status for an id the department does not know is
  left out.
- `attachments` lists the files the requester attached; see
  [Attachments](#attachments).
- `conversation` is the interview as the requester saw it; see
  [Conversation](#conversation).

### Attachments

The host keeps each file in its own private storage and sends a temporary signed
link. Your `createTask` downloads the file and uploads it to your tracker; the
SDK neither downloads files nor checks whether a link has expired.

`attachments` is an optional array of at most 20 items. Every field of an item is
required:

| Field         | Value                                                                                          |
| ------------- | ---------------------------------------------------------------------------------------------- |
| `id`          | 1–128 characters, stable across retries of the same request, unique within a call              |
| `fileName`    | 1–255 characters, no `/`, `\` or control characters, and not `.` or `..`                     |
| `contentType` | A MIME type, at most 255 characters. Which types are allowed is the host's policy              |
| `sizeBytes`   | An integer from 1 to 26214400 (25 MB)                                                          |
| `downloadUrl` | An `http(s)` URL, at most 4096 characters. Production uses `https`; `http` is for local development only |
| `expiresAt`   | ISO-8601 date-time with a time zone, e.g. `2026-10-28T09:15:00.000Z`                           |

These are contract ceilings; the host enforces lower limits. A malformed
`attachments` value, a malformed item or a repeated `id` refuses the whole call
with `INVALID_INPUT`, so a file is never dropped silently. When the host sends no
`attachments`, your handler gets an empty list.

**Set `acceptsAttachments: true` in your descriptor once your `createTask` handles
files.** Missing means `false`, and the host uses it to warn the requester that
files will not reach you. `contractVersion` cannot tell it that: it becomes `2.1` or later
just by upgrading the SDK, even if your `createTask` ignores `attachments`.

```ts
createTask: async (input, { signal }) => {
  const task = await findOrCreateTask(input); // idempotent on input.idempotencyKey
  const handled = await handledFileIds(task); // from your own storage or tracker

  for (const file of input.attachments ?? []) {
    if (handled.has(file.id)) continue; // a retry: this file is already dealt with

    const response = await fetch(file.downloadUrl, { signal }).catch(() => null);

    if (!response || isTemporary(response.status, file)) {
      // Names the file, never the URL. The retry brings a new link.
      throw new TaskError(
        'DESTINATION_UNAVAILABLE',
        `Could not read ${file.fileName}`,
        true,
      );
    }

    // Each records file.id as handled. `uploadFile` answers false when the
    // tracker refuses the file for good, e.g. for its type or size.
    const attached =
      response.ok &&
      (await uploadFile(task, file, await response.arrayBuffer(), signal));

    if (!attached) await noteMissingFile(task, file, signal);
  }

  return { task };
},
```

```ts
/** Whether a retry, which brings a new link, may still succeed. */
const isTemporary = (status: number, file: ITaskAttachment): boolean =>
  status === 429 ||
  status >= 500 ||
  (status >= 400 && Date.now() >= Date.parse(file.expiresAt));
```

By the time a file fails, the task already exists. If every failure were
retryable, one file that can never be read would fail every retry, and the
requester would never get the task. So tell the two kinds apart:

| What happened                                                                    | What to do                                                                                          |
| -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| A network error, `429`, `5xx`, or the link has expired                           | Throw a retryable `TaskError`                                                                       |
| Any other `4xx` before `expiresAt`, or the tracker refuses the file for good     | Note the missing file on the task, record its `id` as handled, and go on to return the task         |

Judge by `expiresAt`, not by the status alone: storage may answer `403` both for
an expired link and for a file that is gone. The contract has no way yet to
report a skipped file to the host, so the note on the task is what tells people.

Your department's duties:

- **Download before `expiresAt`.** Download while creating the task; do not queue
  the link for later.
- **Never log or store `downloadUrl`.** Whoever has it can read the file. The SDK
  redacts this call's links from errors your `createTask` throws, but only where a
  link is quoted as it was sent, and it cannot see your own logs.
- **Finish within the host's create timeout**, downloads and uploads included.
  Agree on it with the host before you set `acceptsAttachments`.
- **Stop when the host gives up.** Pass `context.signal` to downloads and uploads:
  a retry with the same key waits until your `createTask` settles.
- **Do not upload the same file twice on a retry.** Recognise a file by its `id`.
  The host sends new URLs on every attempt, so never compare attachments by URL.
- **Treat `fileName` and `contentType` as the requester's claims**, not as facts
  about the content.

Over HTTP a request body may be at most 32 MB. Files are not part of it, only
their links.

### Conversation

The draft is what the assistant made of the interview. `conversation` is what was
actually said, so whoever works the task can check that nothing was lost or
changed: every message, verbatim and oldest first.

`conversation` is an optional array of at most 100 items. Every field of an item
is required:

| Field  | Value                                                                  |
| ------ | ---------------------------------------------------------------------- |
| `role` | `user` (the requester) or `assistant` (the intake assistant)            |
| `text` | 1–20000 characters, exactly as it was sent, line breaks included        |

**The host clips the conversation to these limits; it never fails creation over
them.** When an interview is longer, the host keeps the first 100 messages, which
hold the original request, cuts any message over 20000 characters, and sends
`conversationTruncated: true`. Missing means `false`; your handler always gets a
boolean. When it is `true`, say on the task that the record is incomplete.

A malformed `conversation`, item or `conversationTruncated` is a host bug and
refuses the whole call with `INVALID_INPUT`, naming the item and field but never
the text. When the host sends no conversation, your handler gets an empty list:
it has no record of the interview, e.g. because an external assistant ran it.

It is not part of the draft, so readiness and the preview never see it. Nothing
in the descriptor announces it either: a server that ignores it loses nothing.

**A host sends `conversation` only to a server whose descriptor reports
`contractVersion` 2.2 or later.** A 2.1 server ignores the field, but it still
refuses bodies over 512 KB, and a long interview well inside these limits is
bigger than that, so the task would not be created.

```ts
createTask: async (input, { signal }) => {
  const transcript = (input.conversation ?? [])
    .map(({ role, text }) => `${role === 'user' ? 'User' : 'AI'}: ${text}`)
    .join('\n\n');
  const note = input.conversationTruncated
    ? '\n\n(The conversation was shortened.)'
    : '';

  // e.g. the rendered description, then "Real conversation:", the transcript
  // and the note.
  const task = await findOrCreateTask(input, transcript, signal);

  return { task };
},
```

- **It is personal data.** Show it on the task, but never log it.
- **It may not fit your tracker.** A long interview can pass a description limit,
  such as Jira's 32,767 characters. Shorten it or attach it as a file rather than
  fail the creation over it.

### Errors

A failure is an MCP result with `isError: true` whose text content is the JSON
`{ "error": { "code", "message", "retryable" } }` — never `structuredContent`,
which a client validates against the success schema. Codes: `INVALID_INPUT`,
`UNAUTHORIZED`, `FORBIDDEN`, `NOT_READY`, `REQUESTER_UNRESOLVED`,
`DESTINATION_REJECTED`, `DESTINATION_UNAVAILABLE`, `INTERNAL`.

Throw `TaskError` from your handlers to report one; its message must be safe to
show a requester. Anything else thrown is logged to stderr (message only) and
reported as `INTERNAL`, retryable, with a generic message.

Every structured result is checked against its tool's output schema, with the
validator the MCP client itself uses, before it is sent. A result the host's
client would reject (an overlong string, too many items, a malformed task
reference) is reported as `INTERNAL` instead, with where it failed written to
stderr; a status that fails is dropped like any other malformed status. A
descriptor that fails stops the server from being built.

### Idempotency

`idempotencyKey` is the same for every attempt at one request. **Your
`createTask` must return the task it already created for a key it has seen**,
from your own storage (for example, label each task `intake-id-<key>` in your
tracker and search for that label before creating). The SDK also merges concurrent calls
with the same key inside one process, whoever the requester, but only your storage can
recognise a task created before a restart or by another replica. If the call that
started a merged creation is aborted before your `createTask` answers, a call
still waiting with the same key starts it again rather than sharing the abort; a
`createTask` that fails on its own is shared with every waiting call.

## Installing

Both SDKs install straight from this public repository at a Git tag. Nothing is
published to npm or PyPI.

JavaScript/TypeScript — the source is in `packages/js/`, but the npm manifest
stays at the repository root: npm installs a Git dependency from the root and
has no way to install from a subdirectory. The root `package.json` builds
`packages/js/` and points `main` and `types` at its output:

```
npm install git+https://github.com/InfusemediaTeam/intake-team-sdk.git#v2.2.0
```

npm builds it from source on install (`prepare`). Node 24 or newer;
`@modelcontextprotocol/sdk` and `express` come with it.

Python 3.11 or newer — the package lives in `packages/python/`:

```
pip install "git+https://github.com/InfusemediaTeam/intake-team-sdk.git@v2.2.0#subdirectory=packages/python"
```

## A minimal department server

```ts
// example.team.ts
import {
  INTAKE_CONTRACT_VERSION,
  TaskError,
  compose,
  fieldValue,
  readiness,
  section,
} from 'intake-team-sdk';
import type { ITeamDefinition, ITaskReference } from 'intake-team-sdk';

/** Stand-in storage; a real department uses its own task system. */
const tasksByKey = new Map<string, ITaskReference>();

export const EXAMPLE_TEAM: ITeamDefinition = {
  descriptor: {
    contractVersion: INTAKE_CONTRACT_VERSION,
    team: { key: 'EXAMPLE', title: 'Example department', subtitle: 'What it does' },
    fields: [
      {
        key: 'affectedSystem',
        label: 'Affected system',
        description: 'The system this is about.',
        kind: 'text',
        required: true,
      },
    ],
    readinessNotes: [],
  },

  validate: (draft) =>
    readiness(draft)
      .requireCore('title', 'The ticket needs a short title.')
      .requireField('affectedSystem', 'Name the affected system.')
      .verdict(),

  render: (draft) => ({
    description: compose([
      section('What is needed', draft.core.whatNeeded),
      section('Affected system', fieldValue(draft, 'affectedSystem')),
    ]),
  }),

  // Called only after the draft passed `validate` again and the caller was
  // authorized. Must be idempotent on `input.idempotencyKey`.
  createTask: async (input) => {
    const existing = tasksByKey.get(input.idempotencyKey);

    if (existing) return { task: existing };
    if (!input.requester.email) {
      throw new TaskError('REQUESTER_UNRESOLVED', 'We could not identify you.');
    }

    const task: ITaskReference = {
      id: String(tasksByKey.size + 1),
      displayKey: `EX-${tasksByKey.size + 1}`,
      url: null,
      location: 'Example queue',
    };

    tasksByKey.set(input.idempotencyKey, task);

    return { task };
  },

  // Optional: without it the host shows the status as unavailable.
  getTaskStatus: async (taskIds) => ({
    statuses: [...tasksByKey.values()]
      .filter((task) => taskIds.includes(task.id))
      .map((task) => ({
        taskId: task.id,
        category: 'todo' as const,
        label: 'Open',
        assignee: null,
        lastChangedAt: null,
      })),
  }),
};
```

The entry point is only a transport choice:

```ts
// main.ts — stdio, for a host that spawns the server as a child process
import { runStdioTeamServer } from 'intake-team-sdk';
import { EXAMPLE_TEAM } from './example.team';

void runStdioTeamServer(EXAMPLE_TEAM);
```

```ts
// main.ts — streamable HTTP, for a host that reaches the server over a network
import { runHttpTeamServer, serviceAuthFromEnv } from 'intake-team-sdk';
import { EXAMPLE_TEAM } from './example.team';

const listener = runHttpTeamServer(EXAMPLE_TEAM, {
  port: Number(process.env.EXAMPLE_MCP_PORT ?? 3000),
  // EXAMPLE_MCP_JWT_SECRET, EXAMPLE_MCP_JWT_ISSUER, EXAMPLE_MCP_JWT_AUDIENCE
  auth: serviceAuthFromEnv('EXAMPLE'),
});

process.once('SIGTERM', () => listener.close());
```

`runHttpTeamServer` serves `POST /mcp` and answers `GET /health` with the
department key (both paths overridable). It is stateless, returns the
`http.Server`, and installs no signal handlers unless you pass
`handleSignals: true`. It listens on every interface (there is no host option,
unlike the Python SDK, which defaults to `127.0.0.1`).

## Service tokens and the requester

Over HTTP every request must carry `Authorization: Bearer <jwt>`: an HS256 token
the host signs per request with a secret it shares with **this department
only**. The check runs before the body is parsed; any failure is a `401` with a
JSON-RPC `Unauthorized` body, and the reason is not disclosed. Checked:

- algorithm pinned to HS256 and the signature (constant-time);
- `iss` and `aud` equal to your configured issuer and audience;
- integer `exp` and `iat` within 30 seconds of clock tolerance, and a lifetime of
  at most 300 seconds;
- `jti` and `scope` present; `sub`, if present, non-empty; `task_ids_sha256`,
  if present, a base64url SHA-256.

**Tokens are not single-use.** No `jti` is remembered, so whoever holds a valid
token (the host, or anything that intercepts or logs it) can send it again until
it expires: up to 300 seconds after `iat`, plus the 30 seconds of clock
tolerance. The token's claims bound what a replay can do: the same scopes, the
same `sub`, the same `task_ids_sha256`. They do not bound how often it can be
done. Idempotency is not replay protection: it only merges calls that reuse an
`idempotencyKey`, so a replayed create token sent with a new key and any draft
creates another task for that requester. Keep the HTTP leg on TLS, keep token
lifetimes as short as your host allows, never log tokens, and mint a token per
call. A department that needs one-time use must remember `context.caller.tokenId`
itself, until `expiresAt` plus the tolerance; the SDK does not.

The verified caller then authorizes each call. A contract tool needs the scope
`spec/contract.json` declares for it: `intake_create_task` needs `intake:create`,
every other contract tool `intake:read`. A team tool with `readOnly: false` needs
`intake:create`, so a token minted only to read cannot change state through it;
a read-only team tool needs `intake:read`. Scopes are compared exactly, and any
other scope a token carries grants nothing. **A create whose
`requester.userId` differs from the token's `sub` (or whose token has no `sub`)
is refused with `FORBIDDEN`**,
so whatever wrote the arguments cannot file a task under someone else.

**`intake_get_task_status` answers only the tasks the token was issued for.** The
host knows whose task is whose, so it signs the requester as `sub` and the ids it
found owned by them as `task_ids_sha256`: the base64url SHA-256 of the exact
`taskIds` array it sends, as compact JSON (`taskIdsDigest` computes it). A token
with no `sub`, no `task_ids_sha256`, or a digest that does not match the call's
own `taskIds` is refused with `FORBIDDEN` before your `getTaskStatus` runs, so a
token for discovery or a preview reads no task, and no id can be added to a call
after signing. Your handler should still only look where your own tasks live
(e.g. your own project or queue). The secret
must be at least 32 characters; a shorter one, or a blank issuer or audience,
stops the server starting.

Over stdio there is no token: only the host that spawned the process can write
to it, so every tool is allowed and `context.caller` is `null`.

The host is expected to take `userId` from its own authenticated records, never
from a model or a caller. Treat it as an identifier, not as permission to act
for that user.

## The integration flow

1. **Discover** — the host calls `tools/list` and `intake_get_team_descriptor`.
   A server without `intake_create_task` is not offered.
2. **Interview** — the host collects a draft; your fields and readiness notes
   shape what it asks.
3. **Check and preview** — `intake_validate_definition_of_ready` and
   `intake_render_ticket`, on every change. Keep both fast and free of network
   calls: a host bounds them and treats an overrun as the server being down.
4. **Create** — after the requester confirms, the host calls `intake_create_task`
   once per attempt, with the request's stable idempotency key. The SDK checks
   the caller, re-runs your `validate` (refusing with `NOT_READY` without calling
   you), merges concurrent duplicates, calls your `createTask`, and checks the
   reference you return.
5. **Track** — `intake_get_task_status` with the ids you returned.

In a stdio server stdout is the protocol: write diagnostics to stderr.

## Who implements what

|                                                                   | SDK | Department |
| ----------------------------------------------------------------- | --- | ---------- |
| MCP server, tool publishing and dispatch, schemas from `spec/`    | ✅  |            |
| stdio and streamable HTTP transports                              | ✅  |            |
| Service-token verification, scopes, requester/subject check       | ✅  |            |
| Readiness re-check before creation; concurrent-duplicate merging  | ✅  |            |
| Error results, and hiding unexpected errors                       | ✅  |            |
| Draft parsing, readiness bookkeeping, markdown primitives         | ✅  |            |
| Checking attachment metadata                                      | ✅  |            |
| Checking the conversation's shape and limits                      | ✅  |            |
| Identity, fields, readiness rules, ticket template                |     | ✅         |
| Creating the task — destination, formatting, notifications        |     | ✅         |
| Idempotency across restarts, in its own storage                   |     | ✅         |
| Downloading attachments and uploading each one once               |     | ✅         |
| Showing the conversation on the task, within the tracker's limits |     | ✅         |
| Status lookup and its wording                                     |     | ✅         |
| Its own credentials and environment variables                     |     | ✅         |

## What's new in 2.2

2.2 only adds to 2.1. No migration is needed: existing department code compiles
and runs unchanged, and 2.1 and 2.2 hosts and servers work together, as long as
a host sends `conversation` only to a server whose descriptor reports 2.2 or
later: a 2.1 server refuses bodies over 512 KB.

- `intake_create_task` takes optional `conversation`, the interview verbatim, and
  `conversationTruncated`, set when the host shortened it
  ([Conversation](#conversation)); `IConversationLine` is exported.
- The HTTP transport accepts bodies up to 32 MB instead of 512 KB, enough for
  every call the contract allows. The Python transport also raises the MCP
  library's own 4 MiB ceiling to match.
- A malformed `attachments` value is now refused as "must be a list of at most
  20 files" instead of "must list at most 20 files".

## What's new in 2.1

2.1 only adds to 2.0. No migration is needed: existing department code compiles
and runs unchanged, and 2.0 and 2.1 hosts and servers work together.

- `intake_create_task` takes optional `attachments`
  ([Attachments](#attachments)); `ITaskAttachment` is exported.
- The descriptor takes optional `acceptsAttachments`; missing means `false`. A 2.0
  server ignores `attachments`, so a host should warn the requester whenever the
  flag is not `true`.
- The HTTP transport accepts bodies up to 512 KB instead of 256 KB.

## Migrating from 1.x

2.0 is a breaking release; the host must accept contract major 2 first.

- Remove `jira` from the descriptor and `customFields` from `render`'s result.
  Where tasks land is now decided inside `createTask`.
- Implement `createTask` (required) and, ideally, `getTaskStatus`.
- `jiraMappingFromEnv`, `jiraFieldIdsFromEnv` and `customField` are no longer in
  the SDK; keep equivalents in your own package if you still use Jira.
- `runHttpTeamServer` takes `auth: { secret, issuer, audience }` instead of
  `authToken`, and `isBearerAuthorized` is gone: the host now sends a signed,
  short-lived token rather than a static one.
- Team tools may not start with `intake_`, and `execute` may return a promise.
  Over HTTP, a team tool with `readOnly: false` needs a token with `intake:create`.

## Working on the SDK

```
npm run generate         # spec/ + package.json version -> packages/js/src/generated + packages/python/src/intake_team_sdk/_generated.py
npm run check:generated  # fails when either generated file is stale
npm run build            # packages/js/tsconfig.build.json -> packages/js/dist/, src only
npm run typecheck
npm run lint
npm test                 # packages/js/tsconfig.json -> packages/js/dist-test/, then node:test over it
```

Python: see [packages/python/README.md](packages/python/README.md#tests). CI runs both on every
pull request and push to `main` (`.github/workflows/ci.yml`).

## License

MIT
