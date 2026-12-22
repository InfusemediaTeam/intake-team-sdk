from __future__ import annotations

import unittest
from typing import Any

from support import connect, error_of, read_spec

from example_team import ABSENT, ExampleTeam, create_args, example_team
from intake_team_sdk import CREATE_TASK_TOOL

MAX_LINES = 100

MAX_TEXT_LENGTH = 20000

GREETING: dict[str, Any] = {"role": "assistant", "text": "Hi! What do you need?"}

REQUEST: dict[str, Any] = {
    "role": "user",
    "text": "The CSV export drops rows since Monday.\nSee the attached log.",
}

CASES = read_spec("fixtures/contract-cases.json")["cases"]


async def create(conversation: Any, **extra: Any) -> tuple[ExampleTeam, Any]:
    team = example_team()

    async with connect(team) as client:
        result = await client.call_tool(
            CREATE_TASK_TOOL, create_args(conversation=conversation, **extra)
        )

    return team, result


def lines(count: int, text: str) -> list[dict[str, Any]]:
    return [
        {"role": "assistant" if index % 2 == 0 else "user", "text": text} for index in range(count)
    ]


class ConversationTest(unittest.IsolatedAsyncioTestCase):
    async def test_reaches_create_task_unchanged_and_in_order(self) -> None:
        team, result = await create([GREETING, REQUEST])

        self.assertFalse(result.isError)
        self.assertEqual(team.calls[0]["conversation"], [GREETING, REQUEST])

    async def test_reaches_create_task_as_an_empty_list_when_missing(self) -> None:
        team, result = await create(ABSENT)

        self.assertFalse(result.isError)
        self.assertEqual(team.calls[0]["conversation"], [])

    async def test_parser_judges_every_shared_case_as_the_fixture_says(self) -> None:
        judged = 0

        for case in CASES:
            if case["definition"] == "ConversationLine":
                conversation = [case["value"]]
            elif "conversation" in case["value"]:
                conversation = case["value"]["conversation"]
            else:
                continue

            judged += 1

            with self.subTest(case["name"]):
                team, result = await create(conversation)

                self.assertEqual(not result.isError, case["valid"])
                self.assertEqual(len(team.calls), 1 if case["valid"] else 0)

                if not case["valid"]:
                    self.assertEqual(error_of(result)["code"], "INVALID_INPUT")

        self.assertGreater(judged, 0)

    async def test_accepts_a_conversation_at_its_contract_limits(self) -> None:
        team, result = await create(lines(MAX_LINES, "x" * MAX_TEXT_LENGTH))

        self.assertFalse(result.isError)
        self.assertEqual(len(team.calls[0]["conversation"]), MAX_LINES)

    async def test_refuses_one_message_too_many(self) -> None:
        team, result = await create(lines(MAX_LINES + 1, "ok"))

        self.assertEqual(
            error_of(result),
            {
                "code": "INVALID_INPUT",
                "message": f"conversation must be a list of at most {MAX_LINES} messages",
                "retryable": False,
            },
        )
        self.assertEqual(team.calls, [])

    async def test_refuses_a_message_one_character_too_long(self) -> None:
        _team, result = await create([{"role": "user", "text": "x" * (MAX_TEXT_LENGTH + 1)}])

        self.assertEqual(
            error_of(result)["message"], "conversation[0].text is missing or malformed"
        )

    async def test_names_the_message_and_field_it_refuses_without_the_text(self) -> None:
        _team, result = await create(
            [REQUEST, {"role": "system", "text": "placeholder-private-words"}]
        )

        self.assertEqual(
            error_of(result),
            {
                "code": "INVALID_INPUT",
                "message": "conversation[1].role is missing or malformed",
                "retryable": False,
            },
        )
        self.assertNotIn("placeholder-private-words", result.content[0].text)


class ConversationTruncatedTest(unittest.IsolatedAsyncioTestCase):
    async def test_reaches_create_task_as_sent(self) -> None:
        team, result = await create([REQUEST], conversationTruncated=True)

        self.assertFalse(result.isError)
        self.assertIs(team.calls[0]["conversationTruncated"], True)

    async def test_reaches_create_task_as_false_when_missing(self) -> None:
        team, _result = await create([REQUEST])

        self.assertIs(team.calls[0]["conversationTruncated"], False)

    async def test_parser_judges_every_shared_case_as_the_fixture_says(self) -> None:
        judged = 0

        for case in CASES:
            if "conversationTruncated" not in case["value"]:
                continue

            judged += 1

            with self.subTest(case["name"]):
                team, result = await create(
                    ABSENT, conversationTruncated=case["value"]["conversationTruncated"]
                )

                self.assertEqual(not result.isError, case["valid"])

                if not case["valid"]:
                    self.assertEqual(
                        error_of(result),
                        {
                            "code": "INVALID_INPUT",
                            "message": "conversationTruncated must be a boolean",
                            "retryable": False,
                        },
                    )
                    self.assertEqual(team.calls, [])

        self.assertGreater(judged, 0)


if __name__ == "__main__":
    unittest.main()
