"""Command line entry point. Exit codes: 0 passed, 1 problems found, 2 could not check."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .checker import ConfigError, check, load_config

NOT_READ = ("merge-conflict", "unreadable")  # their records are missing, which causes other problems


def parse_day(text: str | None) -> date | None:
    try:
        if text is None or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            return text and date.fromisoformat(text)
    except ValueError:  # such as a day that does not exist
        pass
    raise ConfigError(f"--as-of needs a date such as 2027-03-01, not {text!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ai-spec-check",
        description="Check a project's specification records. Reads files only; changes nothing.",
        epilog="Exit codes: 0 passed, 1 problems found, 2 the check could not run.",
    )
    parser.add_argument("root", nargs="?", default=".", type=Path, help="project folder (default: current)")
    parser.add_argument("--config", type=Path, help="configuration file (default: ROOT/.ai-spec/checker.yaml)")
    parser.add_argument("--strict", action="store_true", help="also fail on warnings that are not accepted")
    parser.add_argument(
        "--since", metavar="COMMIT",
        help="also report approved records and results edited since this branch split off from COMMIT",
    )
    parser.add_argument(
        "--report", action="store_true",
        help="also print the status of each criterion and rule; this option does not change the exit code",
    )
    parser.add_argument(
        "--gate", metavar="NAME", action="append", default=[],
        help="also apply this gate from the configuration, which blocks criteria by their status; can be repeated",
    )
    parser.add_argument(
        "--as-of", metavar="DATE",
        help="judge which results have expired as of this day, such as 2027-03-01, instead of today",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    options = parser.parse_args(argv)
    try:
        if not options.root.is_dir():
            raise ConfigError(f"{options.root} is not a folder")
        config_path = options.config or options.root / ".ai-spec/checker.yaml"
        as_of = parse_day(options.as_of)
        report = check(options.root, load_config(config_path), options.since, config_path, options.gate, as_of)
    except ConfigError as exc:
        print(f"ai-spec-check could not run: {exc}", file=sys.stderr)
        return 2
    print("Checked")
    for line in report.summary:
        print(f"  {line}")
    if options.report:
        print("\nCoverage (passing means that the checks passed, not that the criterion is met)")
        for line in report.coverage:
            print(f"  {line}")
    if report.accepted:
        print(f"\nAccepted warnings: {len(report.accepted)}")
        for finding in sorted(report.accepted):
            print(f"  {finding.where}: {finding.message} [{finding.code}] Accepted: {report.accepted[finding]}")
    for title, findings in (("Warnings", report.warnings), ("Problems", report.errors)):
        if findings:
            print(f"\n{title}: {len(findings)}")
            unread = sorted(finding for finding in findings if finding.code in NOT_READ)
            for finding in unread:
                print(f"  {finding.where}: {finding.message} [{finding.code}]")
            if unread and len(unread) < len(findings):
                count = len({f.where.rpartition(":")[0] if f.code == "merge-conflict" else f.where for f in unread})
                text = "1 file was" if count == 1 else f"{count} files were"
                print(f"  ({text} not read, so some of the problems below may only be caused by that)")
            for finding in sorted(findings - set(unread)):
                print(f"  {finding.where}: {finding.message} [{finding.code}]")
    failed = bool(report.errors or (options.strict and report.warnings))
    print(
        f"\n{'FAILED' if failed else 'PASSED'}: {len(report.errors)} problems, "
        f"{len(report.warnings)} warnings, {len(report.accepted)} accepted"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
