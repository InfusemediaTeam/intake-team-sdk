from __future__ import annotations

import asyncio
import contextlib
import io
import json
import unittest
from typing import Any

from support import connect, error_of, read_spec

from example_team import (
    ABSENT,
    DESCRIPTOR,
    ExampleTeam,
    create_args,
    example_team,
    minimal_team,
)
from intake_team_sdk import CREATE_TASK_TOOL, GET_TEAM_DESCRIPTOR_TOOL, TaskError

ATTACHMENT: dict[str, Any] = {
    "id": "file-1",
    "fileName": "screenshot.png",
    "contentType": "image/png",
    "sizeBytes": 48213,
    "downloadUrl": "https://files.example.com/placeholder?signature=placeholder-one",
    "expiresAt": "2026-10-28T09:15:00.000Z",
}

SECOND: dict[str, Any] = {
    **ATTACHMENT,
    "id": "file-2",
    "fileName": "log.txt",
    "contentType": "text/plain; charset=utf-8",
    "downloadUrl": "https://files.example.com/placeholder?signature=placeholder-two",
}

CASES = read_spec("fixtures/contract-cases.json")["cases"]


async def create(attachments: Any) -> tuple[ExampleTeam, Any]:
    team = example_team()

    async with connect(team) as client:
        result = await client.call_tool(CREATE_TASK_TOOL, create_args(attachments=attachments))

    return team, result


class AttachmentsTest(unittest.IsolatedAsyncioTestCase):
    async def test_reach_create_task_unchanged_and_in_order(self) -> None:
        team, result = await create([ATTACHMENT, SECOND])

        self.assertFalse(result.isError)
        self.assertEqual(team.calls[0]["attachments"], [ATTACHMENT, SECOND])

    async def test_reach_create_task_as_an_empty_list_when_missing(self) -> None:
        team, result = await create(ABSENT)

        self.assertFalse(result.isError)
        self.assertEqual(team.calls[0]["attachments"], [])

    async def test_parser_judges_every_shared_case_as_the_fixture_says(self) -> None:
        judged = 0

        for case in CASES:
            if case["definition"] == "TaskAttachment":
                attachments = [case["value"]]
            elif "attachments" in case["value"]:
                attachments = case["value"]["attachments"]
            else:
                continue

            judged += 1

            with self.subTest(case["name"]):
                team, result = await create(attachments)

                self.assertEqual(not result.isError, case["valid"])
                self.assertEqual(len(team.calls), 1 if case["valid"] else 0)

                if not case["valid"]:
                    text = result.content[0].text

                    self.assertEqual(error_of(result)["code"], "INVALID_INPUT")
                    self.assertNotIn("files.example.com", text)
                    self.assertNotIn("placeholder", text)

        self.assertGreater(judged, 0)

    async def test_a_whole_number_size_reaches_the_team_as_an_int(self) -> None:
        team, _result = await create([{**ATTACHMENT, "sizeBytes": 48213.0}])

        self.assertIsInstance(team.calls[0]["attachments"][0]["sizeBytes"], int)

    async def test_names_the_file_and_field_it_refuses_without_the_link(self) -> None:
        _team, result = await create(
            [ATTACHMENT, {**SECOND, "downloadUrl": "ftp://files.example.com/placeholder"}]
        )

        self.assertEqual(
            error_of(result),
            {
                "code": "INVALID_INPUT",
                "message": "attachments[1].downloadUrl is missing or malformed",
                "retryable": False,
            },
        )

    async def test_refuses_two_attachments_with_the_same_id(self) -> None:
        team, result = await create([ATTACHMENT, {**SECOND, "id": ATTACHMENT["id"]}])

        self.assertEqual(error_of(result)["code"], "INVALID_INPUT")
        self.assertRegex(error_of(result)["message"], r"^attachments\[1\]\.id repeats")
        self.assertEqual(len(team.calls), 0)

    async def test_keeps_the_link_out_of_the_log(self) -> None:
        for quoted in (
            ATTACHMENT["downloadUrl"],
            "/placeholder?signature=placeholder-one",
            "?signature=placeholder-one",
            "signature=placeholder-one",
        ):
            with self.subTest(quoted):

                async def create_task(_input: Any, _context: Any, quoted: str = quoted) -> Any:
                    raise RuntimeError(f"403 Forbidden for {quoted}")

                log = io.StringIO()

                with contextlib.redirect_stderr(log):
                    async with connect(minimal_team(create_task=create_task)) as client:
                        result = await client.call_tool(
                            CREATE_TASK_TOOL, create_args(attachments=[ATTACHMENT])
                        )

                self.assertEqual(error_of(result)["code"], "INTERNAL")
                self.assertRegex(log.getvalue(), r"403 Forbidden for .*\[redacted\]")
                self.assertNotIn("placeholder-one", log.getvalue())

    async def test_keeps_the_link_out_of_a_task_error(self) -> None:
        async def create_task(input: Any, _context: Any) -> Any:
            url = input["attachments"][0]["downloadUrl"]

            raise TaskError("DESTINATION_UNAVAILABLE", f"Could not fetch {url}", True)

        async with connect(minimal_team(create_task=create_task)) as client:
            result = await client.call_tool(
                CREATE_TASK_TOOL, create_args(attachments=[ATTACHMENT])
            )

        self.assertEqual(
            error_of(result),
            {
                "code": "DESTINATION_UNAVAILABLE",
                "message": "Could not fetch [redacted]",
                "retryable": True,
            },
        )

    async def test_keeps_the_link_out_of_a_merged_call_with_another_link(self) -> None:
        team = example_team()
        joined = asyncio.Event()
        validated = 0
        attempts = 0

        def validate(draft: Any) -> Any:
            # The last step before a call joins the creation in flight.
            nonlocal validated
            validated += 1

            if validated == 2:
                joined.set()

            return team.validate(draft)

        async def create_task(input: Any, _context: Any) -> Any:
            nonlocal attempts
            attempts += 1
            await joined.wait()
            url = input["attachments"][0]["downloadUrl"]

            raise TaskError("DESTINATION_UNAVAILABLE", f"Could not fetch {url}", True)

        definition = minimal_team(validate=validate, create_task=create_task)

        async with connect(definition) as client:
            results = await asyncio.gather(
                *(
                    client.call_tool(
                        CREATE_TASK_TOOL,
                        create_args(attachments=[{**ATTACHMENT, "downloadUrl": url}]),
                    )
                    for url in (ATTACHMENT["downloadUrl"], SECOND["downloadUrl"])
                )
            )

        self.assertEqual(attempts, 1)

        for result in results:
            self.assertEqual(error_of(result)["message"], "Could not fetch [redacted]")

    async def test_publishes_accepts_attachments_as_declared(self) -> None:
        for declared in ({"acceptsAttachments": True}, {"acceptsAttachments": False}, {}):
            with self.subTest(json.dumps(declared)):
                team = minimal_team(descriptor={**DESCRIPTOR, **declared})

                async with connect(team) as client:
                    result = await client.call_tool(GET_TEAM_DESCRIPTOR_TOOL, {})

                self.assertEqual(
                    result.structuredContent.get("acceptsAttachments"),
                    declared.get("acceptsAttachments"),
                )


if __name__ == "__main__":
    unittest.main()
