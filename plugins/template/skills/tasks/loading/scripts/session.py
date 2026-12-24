"""Show which skills a Claude Code session listed and opened, or cut it for a replay.

Runs on any Python from 3.9 with no packages. Reads a saved transcript, or the
output of a headless run with `--output-format stream-json --verbose`.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

WIDTH = 160
CONVERSATION = {"user", "assistant", "attachment", "system"}
COMMAND = re.compile(r"<command-name>/?([^<]+)</command-name>")
SKILL_FILE = re.compile(r"[^\s'\"]*[\\/]([\w-]+)[\\/]+SKILL\.md")
ENTRY = re.compile(r"^- ([\w.:-]*[\w.-])(?: \([\w-]+\))?(?:: |$)", re.MULTILINE)
NOTICE = (
    "<task-notification>",
    "<local-command-",
    "Base directory for this skill:",
)


class SessionError(Exception):
    """The transcript can't answer the question."""


@dataclass(frozen=True)
class Record:
    line: int
    data: dict[str, Any]

    @property
    def kind(self) -> str:
        return str(self.data.get("type"))

    @property
    def attachment(self) -> dict[str, Any]:
        value = self.data.get("attachment")
        return value if isinstance(value, dict) else {}

    @property
    def blocks(self) -> list[dict[str, Any]]:
        message = self.data.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if self.attachment.get("type") == "queued_command":
            content = self.attachment.get("prompt")
        if isinstance(content, str):
            return [{"type": "text", "text": content}]
        if not isinstance(content, list):
            return []
        return [block for block in content if isinstance(block, dict)]


def records(transcript: Path) -> list[Record]:
    found = []
    with transcript.open(encoding="utf-8") as lines:
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError as error:
                raise SessionError(f"line {number} is not JSON: {error}") from error
            if isinstance(data, dict):
                found.append(Record(number, data))
    if not any(record.kind == "assistant" for record in found):
        raise SessionError(f"{transcript} holds no Claude Code conversation")
    return found


def listed(attachment: dict[str, Any]) -> dict[str, str]:
    """Each listed skill's description, empty where the client dropped it."""
    content = str(attachment.get("content", ""))
    names = attachment.get("names")
    entries = [
        entry
        for entry in ENTRY.finditer(content)
        if not isinstance(names, list) or entry.group(1) in names
    ]
    ends = [entry.start() for entry in entries[1:]] + [len(content)]
    return {
        entry.group(1): content[entry.end() : end].strip()
        for entry, end in zip(entries, ends)
    }


def concerns(skill: str, wanted: list[str]) -> bool:
    """Whether `skill`, which a file's path gives without its plugin, is wanted."""
    if not wanted:
        return True
    return any(
        skill == name or (":" not in skill and skill == name.split(":")[-1])
        for name in wanted
    )


def listing_events(record: Record, wanted: list[str]) -> Iterator[str]:
    skills = listed(record.attachment)
    if not skills:
        raise SessionError(f"line {record.line} has a skill listing in a new format")
    bare = sum(not description for description in skills.values())
    yield f"LISTED {len(skills)} skills, {bare} without a description"
    for name in wanted:
        if name not in skills:
            yield f"  {name}: not in this listing"
        else:
            yield f"  {name}: {skills[name] or 'name only, description dropped'}"


def call_events(
    block: dict[str, Any], failed: set[str], wanted: list[str], calls: bool
) -> Iterator[str]:
    tool = str(block.get("name"))
    given = block.get("input")
    values = given if isinstance(given, dict) else {}
    if tool == "Skill":
        skill = str(values.get("skill"))
        if calls or concerns(skill, wanted):
            verb = "FAILED to open" if block.get("id") in failed else "OPENED"
            yield f"{verb} {skill}"
        return
    text = json.dumps(values, ensure_ascii=False)
    files = [
        match.group(0)
        for match in SKILL_FILE.finditer(text)
        if concerns(match.group(1), wanted)
    ]
    if files:
        yield f"NAMED IN {tool}: {', '.join(dict.fromkeys(files))}"
    if calls:
        yield f"{tool} {text}"


def prompt_events(record: Record) -> Iterator[str]:
    attachment = record.attachment
    if attachment.get("type") == "queued_command":
        if attachment.get("commandMode") != "prompt" or attachment.get("isMeta"):
            return
    elif record.kind != "user" or record.data.get("isCompactSummary"):
        return
    for block in record.blocks:
        text = str(block.get("text", ""))
        command = COMMAND.search(text)
        if command:
            yield f"USER TYPED /{command.group(1)}"
        elif text and not record.data.get("isMeta") and not text.startswith(NOTICE):
            yield f"USER {text}"


def events(
    record: Record, failed: set[str], wanted: list[str], calls: bool
) -> Iterator[str]:
    if record.attachment.get("type") == "skill_listing":
        yield from listing_events(record, wanted)
    if record.data.get("subtype") == "compact_boundary":
        yield "COMPACTED: skills opened above may be cut or gone below"
    yield from prompt_events(record)
    if record.kind == "assistant":
        for block in record.blocks:
            if block.get("type") == "tool_use":
                yield from call_events(block, failed, wanted, calls)


def show(transcript: Path, wanted: list[str], calls: bool) -> None:
    session = records(transcript)
    failed = {
        str(block.get("tool_use_id"))
        for record in session
        for block in record.blocks
        if block.get("type") == "tool_result" and block.get("is_error")
    }
    if not any(r.attachment.get("type") == "skill_listing" for r in session):
        print("no skill listing is recorded here")
    for record in session:
        time = str(record.data.get("timestamp", ""))[11:19]
        inner = "  subagent" if record.data.get("parent_tool_use_id") else ""
        for event in events(record, failed, wanted, calls):
            line = " ".join(event.split()) if not event.startswith("  ") else event
            limit = None if event.startswith("  ") else WIDTH
            print(f"{record.line:>6} {time}{inner} {line[:limit]}".rstrip())
    for agent in sorted((transcript.with_suffix("") / "subagents").glob("*.jsonl")):
        print(f"subagent transcript: {agent}")


def instructions(transcript: Path) -> None:
    shapes = [r for r in records(transcript) if r.kind == "api-request-shape"]
    if not shapes:
        raise SessionError("no system prompt is recorded here")
    for block in shapes[-1].data["shape"]["system"]:
        print(block["text"])


def rewritten(value: Any, folder: re.Pattern[str], new: str) -> Any:
    """`value` with every path under `folder` moved to `new`."""
    if isinstance(value, str):
        return folder.sub(lambda _: new, value)
    if isinstance(value, list):
        return [rewritten(item, folder, new) for item in value]
    if isinstance(value, dict):
        return {key: rewritten(item, folder, new) for key, item in value.items()}
    return value


def cut(transcript: Path, line: int, output: Path, moves: list[list[str]]) -> None:
    """Copy what came before `line`, with each moved folder's paths rewritten."""
    kept: list[Any] = [
        record.data
        for record in records(transcript)
        if record.line < line and record.kind in CONVERSATION
    ]
    if not kept:
        raise SessionError(f"no conversation comes before line {line}")
    folders = {data["cwd"] for data in kept if data.get("cwd")}
    roots = [(old.rstrip("/\\"), str(Path(new).resolve())) for old, new in moves]
    for old, new in sorted(roots, key=lambda root: -len(root[0])):
        folder = re.compile(rf"(?<![\w.-]){re.escape(old)}(?![\w-]|\.\w)")
        moved = rewritten(kept, folder, new)
        if moved == kept:
            raise SessionError(f"nothing before line {line} is under {old}")
        kept = moved
    left = sorted(folders & {data.get("cwd") for data in kept})
    if left:
        raise SessionError(f"add a --move for {', '.join(left)}")
    session = str(uuid.uuid4())
    with output.open("w", encoding="utf-8") as copy:
        for data in kept:
            copy.write(json.dumps({**data, "sessionId": session}) + "\n")
    print(output.resolve())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    shown = commands.add_parser("show", help="print listings, prompts and openings")
    shown.add_argument("transcript", type=Path)
    shown.add_argument("skills", nargs="*", metavar="PLUGIN:SKILL")
    shown.add_argument("--calls", action="store_true", help="print every tool call")
    told = commands.add_parser("instructions", help="print the last system prompt")
    told.add_argument("transcript", type=Path)
    cutter = commands.add_parser("cut", help="copy what came before a line")
    cutter.add_argument("transcript", type=Path)
    cutter.add_argument("line", type=int)
    cutter.add_argument("output", type=Path)
    cutter.add_argument(
        "--move",
        nargs=2,
        action="append",
        default=[],
        metavar=("REPOSITORY", "CLONE"),
        help="the root of a repository or worktree the session used, and its copy",
    )
    given = parser.parse_args()
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if given.command == "show":
            show(given.transcript, given.skills, given.calls)
        elif given.command == "instructions":
            instructions(given.transcript)
        else:
            cut(given.transcript, given.line, given.output, given.move)
    except (SessionError, OSError) as error:
        print(f"session: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
