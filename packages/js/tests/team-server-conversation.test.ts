import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, it } from 'node:test';

import { CREATE_TASK_TOOL } from '../src/contract/contract.constants';
import type { IConversationLine } from '../src/contract/contract.types';
import { exampleTeam } from './example-team.fixture';
import { connect, createArgs, errorOf } from './team-server.fixture';

const MAX_LINES = 100;

const MAX_TEXT_LENGTH = 20000;

const GREETING: IConversationLine = {
  role: 'assistant',
  text: 'Hi! What do you need?',
};

const REQUEST: IConversationLine = {
  role: 'user',
  text: 'The CSV export drops rows since Monday.\nSee the attached log.',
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

const create = async (
  conversation: unknown,
  extra: Record<string, unknown> = {},
) => {
  const team = exampleTeam();
  const client = await connect(team);
  const result = await client.callTool({
    name: CREATE_TASK_TOOL,
    arguments: createArgs({ conversation, ...extra }),
  });

  await client.close();

  return { team, result };
};

const lines = (count: number, text: string): IConversationLine[] =>
  Array.from({ length: count }, (_, index) => ({
    role: index % 2 === 0 ? 'assistant' : 'user',
    text,
  }));

describe('conversation', () => {
  it('reaches createTask unchanged and in order', async () => {
    const { team, result } = await create([GREETING, REQUEST]);

    assert.equal(result.isError, undefined);
    assert.deepEqual(team.calls[0].conversation, [GREETING, REQUEST]);
  });

  it('reaches createTask as an empty list when the call has none', async () => {
    const { team, result } = await create(undefined);

    assert.equal(result.isError, undefined);
    assert.deepEqual(team.calls[0].conversation, []);
  });

  // The parser and the published schema must agree on every shared case.
  for (const testCase of cases) {
    const isLine = testCase.definition === 'ConversationLine';

    if (!isLine && !('conversation' in testCase.value)) continue;

    it(`${testCase.valid ? 'accepts' : 'refuses'} ${testCase.name}`, async () => {
      const { team, result } = await create(
        isLine ? [testCase.value] : testCase.value.conversation,
      );

      if (testCase.valid) {
        assert.equal(result.isError, undefined);
        assert.equal(team.calls.length, 1);

        return;
      }

      assert.equal(errorOf(result).code, 'INVALID_INPUT');
      assert.equal(team.calls.length, 0);
    });
  }

  it('accepts a conversation at its contract limits', async () => {
    const full = lines(MAX_LINES, 'x'.repeat(MAX_TEXT_LENGTH));
    const { team, result } = await create(full);

    assert.equal(result.isError, undefined);
    assert.equal(team.calls[0].conversation?.length, MAX_LINES);
  });

  it('refuses one message too many', async () => {
    const { team, result } = await create(lines(MAX_LINES + 1, 'ok'));

    assert.deepEqual(errorOf(result), {
      code: 'INVALID_INPUT',
      message: `conversation must be a list of at most ${MAX_LINES} messages`,
      retryable: false,
    });
    assert.equal(team.calls.length, 0);
  });

  it('refuses a message one character too long', async () => {
    const { result } = await create([
      { role: 'user', text: 'x'.repeat(MAX_TEXT_LENGTH + 1) },
    ]);

    assert.equal(
      errorOf(result).message,
      'conversation[0].text is missing or malformed',
    );
  });

  it('names the message and field it refuses, without the text', async () => {
    const { result } = await create([
      REQUEST,
      { role: 'system', text: 'placeholder-private-words' },
    ]);

    assert.deepEqual(errorOf(result), {
      code: 'INVALID_INPUT',
      message: 'conversation[1].role is missing or malformed',
      retryable: false,
    });
    assert.doesNotMatch(JSON.stringify(result), /placeholder-private-words/);
  });
});

describe('conversationTruncated', () => {
  it('reaches createTask as sent', async () => {
    const { team, result } = await create([REQUEST], {
      conversationTruncated: true,
    });

    assert.equal(result.isError, undefined);
    assert.equal(team.calls[0].conversationTruncated, true);
  });

  it('reaches createTask as false when the call does not say', async () => {
    const { team } = await create([REQUEST]);

    assert.equal(team.calls[0].conversationTruncated, false);
  });

  // The parser and the published schema must agree on every shared case.
  for (const testCase of cases) {
    if (!('conversationTruncated' in testCase.value)) continue;

    it(`${testCase.valid ? 'accepts' : 'refuses'} ${testCase.name}`, async () => {
      const { team, result } = await create(undefined, {
        conversationTruncated: testCase.value.conversationTruncated,
      });

      if (testCase.valid) {
        assert.equal(result.isError, undefined);

        return;
      }

      assert.deepEqual(errorOf(result), {
        code: 'INVALID_INPUT',
        message: 'conversationTruncated must be a boolean',
        retryable: false,
      });
      assert.equal(team.calls.length, 0);
    });
  }
});
