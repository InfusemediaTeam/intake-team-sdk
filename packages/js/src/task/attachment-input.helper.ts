import type { ITaskAttachment } from '../contract/contract.types';
import {
  MAX_ATTACHMENTS,
  malformedAttachmentField,
} from '../contract/contract-input';
import { isRecord } from '../record/record.helper';
import { TaskError } from './task-error';

/**
 * The call's files, or an empty list when it names none.
 *
 * A refusal says which file and field, never the value, which may be a signed
 * URL. A repeated id is refused too: a department recognises a file it already
 * uploaded by its id, so it would skip the second one.
 *
 * @throws TaskError `INVALID_INPUT`.
 */
export function toAttachments(value: unknown): readonly ITaskAttachment[] {
  if (value === undefined) return [];

  if (!Array.isArray(value) || value.length > MAX_ATTACHMENTS) {
    throw new TaskError(
      'INVALID_INPUT',
      `attachments must be a list of at most ${MAX_ATTACHMENTS} files`,
    );
  }

  const seen = new Set<string>();

  return value.map((item: unknown, index) => {
    if (!isRecord(item)) {
      throw new TaskError(
        'INVALID_INPUT',
        `attachments[${index}] must be an object`,
      );
    }

    const field = malformedAttachmentField(item);

    if (field !== null) {
      throw new TaskError(
        'INVALID_INPUT',
        `attachments[${index}].${field} is missing or malformed`,
      );
    }

    const { id, fileName, contentType, sizeBytes, downloadUrl, expiresAt } =
      item as unknown as ITaskAttachment;

    if (seen.has(id)) {
      throw new TaskError(
        'INVALID_INPUT',
        `attachments[${index}].id repeats an earlier attachment's id`,
      );
    }

    seen.add(id);

    return { id, fileName, contentType, sizeBytes, downloadUrl, expiresAt };
  });
}
