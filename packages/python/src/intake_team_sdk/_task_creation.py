"""The generic gates and concurrent-call merging in front of a team's `create_task`."""

from __future__ import annotations

import weakref

import anyio

from ._generated import CreateTaskInput, CreateTaskResult
from ._url_redaction import without_download_urls
from .task import TaskError, checked_task_reference
from .team import TaskCallContext, TeamDefinition


class _Flight:
    """One creation in flight, awaited by every concurrent call with its key."""

    def __init__(self) -> None:
        self.done = anyio.Event()
        self.settled = False
        self.result: CreateTaskResult | None = None
        self.error: BaseException | None = None


# Creations in flight per team and key, shared by every server built for the
# same definition: a host's concurrent retries must meet here whichever server
# object or HTTP request carries them.
_in_flight: weakref.WeakKeyDictionary[TeamDefinition, dict[str, _Flight]] = (
    weakref.WeakKeyDictionary()
)


async def create_task(
    definition: TeamDefinition, input: CreateTaskInput, context: TaskCallContext
) -> CreateTaskResult:
    """
    The generic gates in front of a team's own `create_task`.

    The requester must be the token's subject, so a host cannot be tricked into
    filing a task under someone else by whatever wrote the arguments. The draft
    must pass the team's own readiness check again: confirmation at the host is
    a claim about the draft, and this is where it is checked.

    Concurrent calls are merged by `idempotencyKey` alone, the contract's
    identifier for one creation request, as the team's own storage recognises it.
    """
    if context.caller is not None and context.caller.subject != input["requester"]["userId"]:
        raise TaskError("FORBIDDEN", "The requester does not match the authenticated caller")

    verdict = definition.validate(input["draft"])

    if not verdict.get("ready"):
        raise TaskError("NOT_READY", "The draft does not meet the Definition of Ready")

    pending = _in_flight.setdefault(definition, {})
    key = input["idempotencyKey"]

    while (running := pending.get(key)) is not None:
        await running.done.wait()

        if running.settled:
            if running.error is not None:
                raise running.error

            assert running.result is not None

            return running.result

        # The call that owned the creation was cancelled before it settled, so
        # nothing is known about the task; this call takes the creation over.

    flight = _Flight()
    pending[key] = flight

    try:
        result = await definition.create_task(input, context)
        flight.result = {"task": checked_task_reference(result["task"])}
        flight.settled = True

        return flight.result
    except Exception as error:
        # Redacted here, where this attempt's own URLs are known: a call that
        # joined it carries different ones for the same files.
        reported = without_download_urls(error, input.get("attachments", []))
        flight.error = reported
        flight.settled = True

        if reported is error:
            raise

        raise reported from None
    finally:
        if pending.get(key) is flight:
            del pending[key]

        flight.done.set()
