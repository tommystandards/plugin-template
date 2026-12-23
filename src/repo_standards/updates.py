"""Plan and write the client settings that select a repository's plugins."""

import hashlib
import os
import subprocess
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, gettempdir

from filelock import FileLock
from marketplace.catalog import Catalog

from repo_standards.plugins import published_catalog
from repo_standards.selection import (
    CLAUDE,
    CODEX,
    WORKFLOW,
    is_moved_caller,
    render_updates,
    required_entries,
    workflow_text,
)


def project_paths(root: Path) -> list[str]:
    git = ["git", "-C", str(root)]
    probe = subprocess.run(
        [*git, "rev-parse", "--is-inside-work-tree"], capture_output=True, check=False
    )
    with TemporaryDirectory() as scratch:
        if probe.stdout.strip() != b"true":
            subprocess.run(["git", "init", "-q", "--bare", scratch], check=True)
            git.extend([f"--git-dir={scratch}", f"--work-tree={root}"])
        listing = subprocess.check_output(
            [
                *git,
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
                "--",
                ".",
            ]
        )
    return [
        os.fsdecode(name)
        for name in listing.split(b"\0")
        if name and (root / os.fsdecode(name)).is_file()
    ]


def update(
    root: Path,
    catalog: Catalog | None,
    selected: Sequence[str],
    apply: bool,
    workflow: bool = False,
) -> bool:
    updates = planned_updates(root, catalog, selected, workflow)
    for relative, body in updates.items():
        print(("Updating " if apply else "Update required in ") + relative)
        if apply:
            write(root / relative, body)
    return apply or not updates


def planned_updates(
    root: Path,
    catalog: Catalog | None,
    selected: Sequence[str],
    workflow: bool = False,
    planned: Iterable[str] = (),
) -> dict[str, str]:
    """Each settings file the selection changes, with its new text; writes nothing.

    `planned` names files about to be written, which detection counts as present.
    """
    paths = [*project_paths(root), *planned]
    catalog = published_catalog() if catalog is None else catalog
    required = required_entries(paths, catalog, selected)
    if required:
        print(
            "Selected " + ", ".join(sorted(required[CLAUDE]["enabledPlugins"])),
            file=sys.stderr,
        )
    else:
        print("No standards selected.", file=sys.stderr)
    existing = {}
    for relative in (CLAUDE, CODEX):
        path = root / relative
        if path.is_symlink() or path.parent.is_symlink():
            # With nothing selected for a linked file, there is nothing to add to it.
            if relative not in required:
                continue
            raise ValueError(f"Expected repository-owned settings at {path}")
        if path.exists():
            existing[relative] = path.read_text(encoding="utf-8-sig")
    updates = render_updates(required, existing, catalog.name)
    if workflow:
        path = root / WORKFLOW
        if path.is_symlink() or any(
            p.is_symlink() for p in path.parents if p.is_relative_to(root)
        ):
            raise ValueError(f"Expected repository-owned workflow at {path}")
        desired = workflow_text(selected)
        if not path.exists() or is_moved_caller(
            path.read_text(encoding="utf-8"), desired
        ):
            updates[WORKFLOW] = desired
        elif path.read_text(encoding="utf-8") != desired:
            raise ValueError(
                f"Existing workflow at {path} differs. Merge the standards job into it."
            )
    return updates


def write(path: Path, body: str) -> None:
    """Replace a file in one step, keeping its mode, so a failure leaves the old one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(body.encode("utf-8"))
            output.close()
            temporary.chmod(path.stat().st_mode if path.exists() else _new_file_mode())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _new_file_mode() -> int:
    """The mode the process's umask gives a new file, as `open` would."""
    mask = os.umask(0)
    os.umask(mask)
    return 0o666 & ~mask


def setup_lock(root: Path) -> FileLock:
    """Serialise setup runs at one root, so each keeps the other's selections."""
    lock = Path(gettempdir()) / (
        "repo-standards-" + hashlib.sha256(os.fsencode(root)).hexdigest() + ".lock"
    )
    return FileLock(str(lock), timeout=20)
