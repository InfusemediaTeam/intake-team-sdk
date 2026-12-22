import { AjvJsonSchemaValidator } from '@modelcontextprotocol/sdk/validation/ajv-provider.js';
import type { JsonSchemaType } from '@modelcontextprotocol/sdk/validation/types.js';

import { TOOL_CONTRACTS } from '../generated/contract.generated';
import { CREATE_TASK_TOOL } from './contract.constants';

interface IItemSchema {
  readonly properties: Readonly<Record<string, JsonSchemaType>>;
}

interface ICreateInputSchema {
  readonly properties: {
    readonly attachments: { readonly maxItems: number };
    readonly conversation: { readonly maxItems: number };
  };
  readonly definitions: {
    readonly TaskAttachment: IItemSchema;
    readonly ConversationLine: IItemSchema;
  };
}

type FieldChecks = readonly (readonly [
  string,
  (value: unknown) => { valid: boolean },
])[];

/**
 * The attachment and conversation rules as `intake_create_task` publishes
 * them, so the limits live only in `spec/` and both SDKs judge an item the
 * same way.
 */
const { properties, definitions } = TOOL_CONTRACTS.find(
  (tool) => tool.name === CREATE_TASK_TOOL,
)?.inputSchema as unknown as ICreateInputSchema;

const validator = new AjvJsonSchemaValidator();

const checksFor = (schema: IItemSchema): FieldChecks =>
  Object.entries(schema.properties).map(
    ([field, fieldSchema]) =>
      [field, validator.getValidator(fieldSchema)] as const,
  );

const attachmentChecks = checksFor(definitions.TaskAttachment);

const conversationLineChecks = checksFor(definitions.ConversationLine);

export const MAX_ATTACHMENTS = properties.attachments.maxItems;

export const MAX_CONVERSATION_LINES = properties.conversation.maxItems;

/**
 * The first field of an attachment that is missing or breaks the contract, or
 * `null` when every one is sound. Only the name: the value may be a signed URL.
 */
export function malformedAttachmentField(
  attachment: Readonly<Record<string, unknown>>,
): string | null {
  return firstMalformed(attachmentChecks, attachment);
}

/**
 * The first field of a conversation line that is missing or breaks the
 * contract, or `null` when every one is sound. Only the name: the value is
 * what the requester said.
 */
export function malformedConversationLineField(
  line: Readonly<Record<string, unknown>>,
): string | null {
  return firstMalformed(conversationLineChecks, line);
}

function firstMalformed(
  checks: FieldChecks,
  item: Readonly<Record<string, unknown>>,
): string | null {
  const failed = checks.find(([field, check]) => !check(item[field]).valid);

  return failed ? failed[0] : null;
}
