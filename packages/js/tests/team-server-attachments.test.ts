import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, it } from 'node:test';

import {
  CREATE_TASK_TOOL,
  GET_TEAM_DESCRIPTOR_TOOL,
} from '../src/contract/contract.constants';
import type {
  ITaskAttachment,
  ITeamDescriptor,
} from '../src/contract/contract.types';
import { TaskError } from '../src/task/task-error';
import { EXAMPLE_TEAM, exampleTeam } from './example-team.fixture';
import { MINIMAL, connect, createArgs, errorOf } from './team-server.fixture';

const ATTACHMENT: ITaskAttachment = {
  id: 'file-1',
  fileName: 'screenshot.png',
  contentType: 'image/png',
  sizeBytes: 48213,
  downloadUrl:
    'https://files.example.com/placeholder?signature=placeholder-one',
  expiresAt: '2026-10-28T09:15:00.000Z',
};

const SECOND: ITaskAttachment = {
  ...ATTACHMENT,
  id: 'file-2',
  fileName: 'log.txt',
  contentType: 'text/plain; charset=utf-8',
  downloadUrl:
    'https://files.example.com/placeholder?signature=placeholder-two',
};

interface ICase {
  readonly name: string;
  readonly definition: string;
  readonly valid: boolean;
  readonly value: Record<string, unknown>;
}

// The repository root, from packages/js/dist-test/tests.
const { cases } = JSON.parse(
  readFileSync(
    join(__dirname, '../../../../spec/fixtures/contract-cases.json'),
    'utf8',
  ),
) as { cases: ICase[] };

/** Everything written to stderr while `run` runs. */
const stderrOf = async (run: () => Promise<void>): Promise<string> => {
  const original = process.stderr.write.bind(process.stderr);
  let written = '';

  process.stderr.write = (chunk: string | Uint8Array) => {
    written += String(chunk);

    return true;
  };

  try {
    await run();
  } finally {
    process.stderr.write = original;
  }

  return written;
};

const create = async (attachments: unknown) => {
  const team = exampleTeam();
  const client = await connect(team);
  const result = await client.callTool({
    name: CREATE_TASK_TOOL,
    arguments: createArgs({ attachments }),
  });

  await client.close();

  return { team, result };
};

describe('attachments', () => {
  it('reach createTask unchanged and in order', async () => {
    const { team, result } = await create([ATTACHMENT, SECOND]);

    assert.equal(result.isError, undefined);
    assert.deepEqual(team.calls[0].attachments, [ATTACHMENT, SECOND]);
  });

  it('reach createTask as an empty list when the call has none', async () => {
    const { team, result } = await create(undefined);

    assert.equal(result.isError, undefined);
    assert.deepEqual(team.calls[0].attachments, []);
  });

  // The parser and the published schema must agree on every shared case.
  for (const testCase of cases) {
    const isAttachment = testCase.definition === 'TaskAttachment';

    if (!isAttachment && !('attachments' in testCase.value)) continue;

    it(`${testCase.valid ? 'accepts' : 'refuses'} ${testCase.name}`, async () => {
      const { team, result } = await create(
        isAttachment ? [testCase.value] : testCase.value.attachments,
      );

      if (testCase.valid) {
        assert.equal(result.isError, undefined);
        assert.equal(team.calls.length, 1);

        return;
      }

      assert.equal(errorOf(result).code, 'INVALID_INPUT');
      assert.equal(team.calls.length, 0);
      assert.doesNotMatch(
        JSON.stringify(result),
        /files\.example\.com|placeholder/,
      );
    });
  }

  it('names the file and field it refuses, without the link', async () => {
    const { result } = await create([
      ATTACHMENT,
      { ...SECOND, downloadUrl: 'ftp://files.example.com/placeholder' },
    ]);

    assert.deepEqual(errorOf(result), {
      code: 'INVALID_INPUT',
      message: 'attachments[1].downloadUrl is missing or malformed',
      retryable: false,
    });
  });

  it('refuses two attachments with the same id', async () => {
    const { team, result } = await create([
      ATTACHMENT,
      { ...SECOND, id: ATTACHMENT.id },
    ]);

    assert.equal(errorOf(result).code, 'INVALID_INPUT');
    assert.match(errorOf(result).message, /^attachments\[1\]\.id repeats/);
    assert.equal(team.calls.length, 0);
  });

  for (const [label, quoted] of [
    ['the whole link', ATTACHMENT.downloadUrl],
    ['its path and query', '/placeholder?signature=placeholder-one'],
    ['its query', '?signature=placeholder-one'],
    ['its query without the question mark', 'signature=placeholder-one'],
  ] as const) {
    it(`keeps ${label} out of the log when a team's error quotes it`, async () => {
      const client = await connect({
        ...MINIMAL,
        createTask: () =>
          Promise.reject(new Error(`403 Forbidden for ${quoted}`)),
      });

      const log = await stderrOf(async () => {
        const result = await client.callTool({
          name: CREATE_TASK_TOOL,
          arguments: createArgs({ attachments: [ATTACHMENT] }),
        });

        assert.equal(errorOf(result).code, 'INTERNAL');
      });

      assert.match(log, /403 Forbidden for .*\[redacted\]/);
      assert.doesNotMatch(log, /placeholder-one/);

      await client.close();
    });
  }

  it("keeps the link out of a TaskError, with the rest of the team's answer intact", async () => {
    const client = await connect({
      ...MINIMAL,
      createTask: () =>
        Promise.reject(
          new TaskError(
            'DESTINATION_UNAVAILABLE',
            `Could not fetch ${ATTACHMENT.downloadUrl}`,
            true,
          ),
        ),
    });

    const result = await client.callTool({
      name: CREATE_TASK_TOOL,
      arguments: createArgs({ attachments: [ATTACHMENT] }),
    });

    assert.deepEqual(errorOf(result), {
      code: 'DESTINATION_UNAVAILABLE',
      message: 'Could not fetch [redacted]',
      retryable: true,
    });

    await client.close();
  });

  it('keeps the link out of a merged call that carries another link for the file', async () => {
    let validated = 0;
    let attempts = 0;
    let markJoined!: () => void;
    const joined = new Promise<void>((resolve) => {
      markJoined = resolve;
    });
    const client = await connect({
      ...MINIMAL,
      // The last step before a call joins the creation in flight.
      validate: (draft) => {
        validated += 1;

        if (validated === 2) markJoined();

        return MINIMAL.validate(draft);
      },
      createTask: async (input) => {
        attempts += 1;
        await joined;

        throw new TaskError(
          'DESTINATION_UNAVAILABLE',
          `Could not fetch ${input.attachments?.[0].downloadUrl}`,
          true,
        );
      },
    });

    const results = await Promise.all(
      [ATTACHMENT.downloadUrl, SECOND.downloadUrl].map((downloadUrl) =>
        client.callTool({
          name: CREATE_TASK_TOOL,
          arguments: createArgs({
            attachments: [{ ...ATTACHMENT, downloadUrl }],
          }),
        }),
      ),
    );

    assert.equal(attempts, 1);
    for (const result of results) {
      assert.equal(errorOf(result).message, 'Could not fetch [redacted]');
    }

    await client.close();
  });

  for (const acceptsAttachments of [true, false, undefined]) {
    it(`publishes acceptsAttachments ${acceptsAttachments} as declared`, async () => {
      const client = await connect({
        ...MINIMAL,
        descriptor: {
          ...EXAMPLE_TEAM.descriptor,
          ...(acceptsAttachments === undefined ? {} : { acceptsAttachments }),
        },
      });

      const result = await client.callTool({ name: GET_TEAM_DESCRIPTOR_TOOL });
      const descriptor = result.structuredContent as ITeamDescriptor;

      assert.equal(descriptor.acceptsAttachments, acceptsAttachments);

      await client.close();
    });
  }
});
