import type { ITaskAttachment } from '../contract/contract.types';
import { TaskError } from './task-error';

const REDACTED = '[redacted]';

/** What follows the host in a URL, up to any fragment. */
const AFTER_HOST = /^https?:\/\/[^/?#]*([^#]*)/;

/**
 * A team's own failure with the call's download URLs taken out of its message.
 *
 * HTTP clients often name the URL they failed on, and the message goes to
 * stderr or to the requester, while whoever reads a signed URL can read the
 * file. A safety net for a URL quoted as it was sent, not a licence to quote
 * one: a client that re-encodes or shortens it, or quotes a single query
 * parameter, is not recognised.
 */
export function withoutDownloadUrls(
  error: unknown,
  attachments: readonly ITaskAttachment[],
): unknown {
  const message = error instanceof Error ? error.message : String(error);
  const safe = attachments
    .flatMap(({ downloadUrl }) => revealingParts(downloadUrl))
    // Longest first, so no part is left over from a longer one.
    .sort((left, right) => right.length - left.length)
    .reduce((text, part) => text.replaceAll(part, REDACTED), message);

  if (safe === message) return error;

  return error instanceof TaskError
    ? new TaskError(error.code, safe, error.retryable)
    : new Error(safe);
}

/**
 * The whole URL, and the path and query some clients quote on their own. The
 * query goes without its `?`, so it is found with or without one.
 */
function revealingParts(url: string): string[] {
  const [withoutFragment] = url.split('#');
  const afterHost = AFTER_HOST.exec(url)?.[1] ?? '';
  const queryStart = afterHost.indexOf('?');
  const query = queryStart === -1 ? '' : afterHost.slice(queryStart + 1);

  return [url, withoutFragment, afterHost, query].filter(
    (part) => part.length > 1,
  );
}
