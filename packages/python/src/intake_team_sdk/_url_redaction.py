"""Download URLs kept out of what a failed creation logs or reports."""

from __future__ import annotations

import re
from collections.abc import Sequence

from ._generated import TaskAttachment
from .task import TaskError

_REDACTED = "[redacted]"

# What follows the host in a URL, up to any fragment.
_AFTER_HOST = re.compile(r"https?://[^/?#]*([^#]*)")


def without_download_urls(error: Exception, attachments: Sequence[TaskAttachment]) -> Exception:
    """
    A team's own failure with the call's download URLs taken out of its message.

    HTTP clients often name the URL they failed on, and the message goes to
    stderr or to the requester, while whoever reads a signed URL can read the
    file. A safety net for a URL quoted as it was sent, not a licence to quote
    one: a client that re-encodes or shortens it, or quotes a single query
    parameter, is not recognised.
    """
    message = error.message if isinstance(error, TaskError) else str(error)
    safe = message
    parts = {part for item in attachments for part in _revealing_parts(item["downloadUrl"])}

    # Longest first, so no part is left over from a longer one.
    for part in sorted(parts, key=len, reverse=True):
        safe = safe.replace(part, _REDACTED)

    if safe == message:
        return error

    if isinstance(error, TaskError):
        return TaskError(error.code, safe, error.retryable)

    return RuntimeError(safe)


def _revealing_parts(url: str) -> list[str]:
    """
    The whole URL, and the path and query some clients quote on their own. The
    query goes without its `?`, so it is found with or without one.
    """
    match = _AFTER_HOST.match(url)
    after_host = match.group(1) if match is not None else ""
    _, _, query = after_host.partition("?")

    return [part for part in (url, url.split("#")[0], after_host, query) if len(part) > 1]
