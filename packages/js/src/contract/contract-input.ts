import { AjvJsonSchemaValidator } from '@modelcontextprotocol/sdk/validation/ajv-provider.js';
import type { JsonSchemaType } from '@modelcontextprotocol/sdk/validation/types.js';

import { TOOL_CONTRACTS } from '../generated/contract.generated';
import { CREATE_TASK_TOOL } from './contract.constants';

interface ICreateInputSchema {
  readonly properties: {
    readonly attachments: { readonly maxItems: number };
  };
  readonly definitions: {
    readonly TaskAttachment: {
      readonly properties: Readonly<Record<string, JsonSchemaType>>;
    };
  };
}

/**
 * The attachment rules as `intake_create_task` publishes them, so the limits
 * live only in `spec/` and both SDKs judge a file the same way.
 */
const { properties, definitions } = TOOL_CONTRACTS.find(
  (tool) => tool.name === CREATE_TASK_TOOL,
)?.inputSchema as unknown as ICreateInputSchema;

const validator = new AjvJsonSchemaValidator();

const attachmentChecks = Object.entries(
  definitions.TaskAttachment.properties,
).map(([field, schema]) => [field, validator.getValidator(schema)] as const);

export const MAX_ATTACHMENTS = properties.attachments.maxItems;

/**
 * The first field of an attachment that is missing or breaks the contract, or
 * `null` when every one is sound. Only the name: the value may be a signed URL.
 */
export function malformedAttachmentField(
  attachment: Readonly<Record<string, unknown>>,
): string | null {
  const failed = attachmentChecks.find(
    ([field, check]) => !check(attachment[field]).valid,
  );

  return failed ? failed[0] : null;
}
