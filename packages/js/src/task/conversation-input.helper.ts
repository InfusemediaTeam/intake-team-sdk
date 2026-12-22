import type { IConversationLine } from '../contract/contract.types';
import {
  MAX_CONVERSATION_LINES,
  malformedConversationLineField,
} from '../contract/contract-input';
import { isRecord } from '../record/record.helper';
import { TaskError } from './task-error';

/**
 * The call's interview, or an empty list when it carries none.
 *
 * A malformed line refuses the whole call rather than being dropped: a record
 * of what was said is only worth having whole. A refusal names the line and
 * field, never the text, which is the requester's own words.
 *
 * @throws TaskError `INVALID_INPUT`.
 */
export function toConversation(value: unknown): readonly IConversationLine[] {
  if (value === undefined) return [];

  if (!Array.isArray(value) || value.length > MAX_CONVERSATION_LINES) {
    throw new TaskError(
      'INVALID_INPUT',
      `conversation must be a list of at most ${MAX_CONVERSATION_LINES} messages`,
    );
  }

  return value.map((item: unknown, index) => {
    if (!isRecord(item)) {
      throw new TaskError(
        'INVALID_INPUT',
        `conversation[${index}] must be an object`,
      );
    }

    const field = malformedConversationLineField(item);

    if (field !== null) {
      throw new TaskError(
        'INVALID_INPUT',
        `conversation[${index}].${field} is missing or malformed`,
      );
    }

    const { role, text } = item as unknown as IConversationLine;

    return { role, text };
  });
}

/**
 * Whether the host shortened the conversation; `false` when it does not say.
 *
 * @throws TaskError `INVALID_INPUT`.
 */
export function toConversationTruncated(value: unknown): boolean {
  if (value === undefined) return false;

  if (typeof value !== 'boolean') {
    throw new TaskError(
      'INVALID_INPUT',
      'conversationTruncated must be a boolean',
    );
  }

  return value;
}
