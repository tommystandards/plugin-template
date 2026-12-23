"""Apply or check the contributor plugins selected by the repository's files."""

import argparse
import shlex
import subprocess
import sys
from pathlib import Path

from marketplace.errors import MarketplaceError
from tomlkit.exceptions import TOMLKitError

from repo_standards.errors import RepoStandardsError
from repo_standards.updates import setup_lock, update


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("apply", "check"))
    parser.add_argument("root", nargs="?", type=Path, default=Path("."))
    parser.add_argument(
        "--select",
        action="append",
        default=[],
        metavar="PLUGIN",
        help="adopt a plugin by name before its files exist, such as rust or diesel",
    )
    parser.add_argument(
        "--workflow", action="store_true", help="include the standards CI workflow"
    )
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        if args.mode == "apply":
            with setup_lock(root):
                update(root, None, args.select, True, args.workflow)
        elif not update(root, None, args.select, False, args.workflow):
            print(
                "Run " + shlex.join(["repo-standards", "apply", *sys.argv[2:]]),
                file=sys.stderr,
            )
            return 1
    except (
        RepoStandardsError,
        MarketplaceError,
        ValueError,
        TypeError,
        OSError,
        TOMLKitError,
        subprocess.CalledProcessError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    return 0
