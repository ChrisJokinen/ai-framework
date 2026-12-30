"""Behavior tests for ai-spec-check, driven by tests/fixtures/checker.cases.json."""
import contextlib
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[2]
if not os.environ.get("AI_SPEC_CHECK_INSTALLED"):  # CI sets this to test the installed package
    sys.path.insert(0, str(ROOT / "packages/ai-spec/src"))

from ai_spec_check.__main__ import main  # noqa: E402
from ai_spec_check.checker import CRITERION_STATUSES, ConfigError, bundled_schema, check, load_config  # noqa: E402
from ai_spec_check.history import HistoryError  # noqa: E402
from ai_spec_check.readers import heading_anchors, leftover_conflict, link_targets, parse_tables, parse_yaml  # noqa: E402

CASES = json.loads((ROOT / "tests/fixtures/checker.cases.json").read_text(encoding="utf-8"))


def merge(target, patch):
    """Merge nested mappings in place; any other value replaces the old one."""
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            merge(target[key], value)
        else:
            target[key] = value


class ProjectTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, files):
        for name, content in files.items():
            if content is not None:
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")

    def config(self, change=lambda config: None):
        config = yaml.safe_load(CASES["config"])
        change(config)
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(config)})
        return load_config(self.root / ".ai-spec/checker.yaml")

    def git(self, *arguments, folder=None):
        settings = ["user.name=t", "user.email=t@example.com", "commit.gpgsign=false", "core.hooksPath=/dev/null"]
        options = [part for setting in settings for part in ("-c", setting)]
        done = subprocess.run(
            ["git", *options, *arguments], cwd=folder or self.root, check=True, capture_output=True, text=True
        )
        return done.stdout.strip()

    def commit(self, message="change"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)


class CaseTests(ProjectTestCase):
    def test_each_case_reports_exactly_the_expected_findings(self):
        for case in CASES["cases"]:
            with self.subTest(case["name"]), tempfile.TemporaryDirectory() as folder:
                self.root = Path(folder)
                self.write({**CASES["files"], **case["change"]})
                config = self.config(lambda c, patch=case.get("config_change", {}): merge(c, patch))
                report = check(self.root, config)
                for kind in ("errors", "warnings", "accepted"):
                    found = sorted([f.code, f.where] for f in getattr(report, kind))
                    self.assertEqual(found, sorted(case.get(kind, [])), kind)


class FormatTests(ProjectTestCase):
    """ADR-030: a record that states no version may be an old one."""

    RULE = {"id": "R-1", "kind": "rule", "status": "proposed", "title": "t", "payload": {}}
    UNFIT = RULE | {"lifecycle": "approved"}  # without an approval

    def hints(self, records, schema="document-envelope"):
        self.write({"r.json": json.dumps(records)})
        spec = {"files": ["r.json"], "id": {"field": "id", "pattern": r"\w-\d+"}, "schema": schema}
        report = check(self.root, {"version": "0.1", "sets": {"r": spec}})
        return [line for line in report.summary if "states no format version" in line or "state no format version" in line], report

    def test_records_that_do_not_fit_and_state_no_version_get_one_hint(self):
        found, report = self.hints([self.UNFIT, self.UNFIT | {"id": "R-2"}, self.RULE | {"id": "R-3"}])
        self.assertEqual(len(found), 1)
        self.assertIn("2 records that do not fit their schema state no format version", found[0])
        self.assertIn("/schemas/README.md", found[0])
        problems = {(finding.code, finding.where) for finding in [*report.errors, *report.warnings]}
        self.assertEqual(problems, {("schema", "r.json R-1"), ("schema", "r.json R-2")}, "the hint is not a problem itself")
        self.assertIn("1 record that does not fit its schema states no format version", self.hints([self.UNFIT])[0][0])

    def test_no_hint_where_the_format_cannot_be_the_reason(self):
        result = {"id": "V-1", "check": "C-1@1"}
        for name, record, schema in (
            ("a record that fits", self.RULE, "document-envelope"),
            ("the current version", self.UNFIT | {"schema_version": "0.9"}, "document-envelope"),
            ("an older version, which gets its own message", self.UNFIT | {"schema_version": "0.3"}, "document-envelope"),
            ("a result, which no new format rejects", result, "verification-result"),
        ):
            with self.subTest(name):
                self.assertEqual(self.hints([record], schema)[0], [])

    def test_no_hint_for_a_schema_of_the_project(self):
        self.write({"own.json": json.dumps({"required": ["owner"]})})
        found, report = self.hints([self.RULE], "own.json")
        self.assertEqual(found, [])
        self.assertEqual([finding.code for finding in report.errors], ["schema"])


class FileTests(ProjectTestCase):
    """ADR-031: records must not vanish because of a leftover conflict marker or a file that nothing reads."""

    TABLE = "| ID | Item |\n| --- | --- |\n| T-1 | one |\n"
    LEFTOVER = "<<<<<<< HEAD\n| T-2 | ours |\n=======\n| T-2 | theirs |\n>>>>>>> branch\n"
    RULE = "{id: R-1, kind: rule, status: proposed, title: t, payload: {}}\n"
    SETS = {
        "t": {"files": ["docs/t.md"], "table": ["ID", "Item"], "id": {"field": "ID", "pattern": r"T-\d+"}},
        "r": {"files": ["rules/*.yaml"], "id": {"field": "id", "pattern": r"R-\d+"}, "schema": "document-envelope"},
    }

    def report(self, files, **settings):
        self.write({"docs/t.md": self.TABLE, "rules/a.yaml": self.RULE} | files)
        return check(self.root, {"version": "0.1", "sets": self.SETS} | settings)

    def problems(self, files, **settings):
        return sorted((finding.code, finding.where) for finding in self.report(files, **settings).errors)

    def test_a_leftover_marker_is_an_error_in_every_file_that_is_read(self):
        rule = "<<<<<<< HEAD\n" + self.RULE + "=======\n" + self.RULE + ">>>>>>> branch\n"
        for name, files, where in (
            ("table", {"docs/t.md": self.TABLE + self.LEFTOVER + "| T-3 | three |\n"}, "docs/t.md:4"),
            ("only the end is left", {"docs/t.md": self.TABLE + ">>>>>>> branch\n"}, "docs/t.md:4"),
            ("a marker without a name", {"docs/t.md": self.TABLE + "<<<<<<<\n"}, "docs/t.md:4"),
            ("YAML, reported once", {"rules/a.yaml": rule}, "rules/a.yaml:1"),
            ("a YAML comment that looks like a code block", {"rules/a.yaml": "# x\n```\n" + rule}, "rules/a.yaml:3"),
            ("Windows line ends", {"docs/t.md": (self.TABLE + self.LEFTOVER).replace("\n", "\r\n")}, "docs/t.md:4"),
        ):
            with self.subTest(name):
                self.assertEqual(self.problems(files), [("merge-conflict", where)])
        self.write({"docs/note.md": "Text\n" + self.LEFTOVER})
        self.assertEqual(self.problems({}), [], "nothing reads this file")
        self.assertEqual(self.problems({}, links={"files": ["docs/note.md"]}), [("merge-conflict", "docs/note.md:2")])

    def test_a_single_leftover_line_is_an_error_in_a_table_and_in_a_document(self):
        for line in ("=======", "||||||| 1a2b3c4", "||||||| merged common ancestors"):
            text = self.TABLE + line + "\n| T-2 | two |\n"
            with self.subTest(line):
                self.assertEqual(self.problems({"docs/t.md": text}), [("merge-conflict", "docs/t.md:4")])
                self.assertEqual(
                    self.problems({"docs/t.md": self.TABLE, "docs/n.md": text}, links={"files": ["docs/n.md"]}),
                    [("merge-conflict", "docs/n.md:4")],
                )

    def test_text_that_only_looks_like_a_marker_is_fine(self):
        for name, text in (
            ("a code block", "\n```\n" + self.LEFTOVER + "```\n"),
            ("a heading underlined with seven signs", "\nHeading\n=======\n"),
            ("in a line", "\nGit writes <<<<<<< HEAD\n"),
            ("a row of empty cells", "\n| A | B | C | D | E | F |\n|---|---|---|---|---|---|\n|||||||\n||||||| \n"),
            ("a row with one full cell", "\n| A | B | C | D | E | F | G |\n|---|---|---|---|---|---|---|\n||||||| x |\n"),
            ("the same row without its last pipe", "\n| A | B | C | D | E | F | G |\n|---|---|---|---|---|---|---|\n| short |\n||||||| x\n"),
            ("other markers in a code block", "\n```\n| a |\n=======\n||||||| base\n```\n"),
            ("eight signs", "\n<<<<<<<< HEAD\n"),
        ):
            with self.subTest(name):
                self.assertEqual(self.problems({"docs/t.md": self.TABLE + text}), [])

    def unread(self, files, **settings):
        report = self.report(files, **settings)
        self.assertEqual([*report.errors, *report.warnings], [])
        return [line for line in report.summary if line.startswith("not read:")]

    def test_files_beside_records_that_nothing_reads_are_listed(self):
        found = self.unread({"rules/b.yml": self.RULE, "rules/c.json": "{}", "rules/README.md": "x", "other/d.yaml": "a: 1"})
        self.assertEqual(found, ["not read: 2 files beside your records match no setting: rules/b.yml, rules/c.json"])

    def test_a_long_list_of_unread_files_is_cut(self):
        found = self.unread({f"rules/{n}.yml": self.RULE for n in range(7)})
        self.assertIn("7 files beside your records match no setting: rules/0.yml", found[0])
        self.assertTrue(found[0].endswith("rules/4.yml, and 2 more"), found[0])

    def test_files_with_a_reason_to_be_there_are_not_listed(self):
        extra = {"rules/b.yml": self.RULE}
        self.assertEqual(self.unread({}), [])
        self.assertEqual(self.unread(extra, links={"files": ["rules/*.yml"]}), [], "another setting reads it")
        self.assertEqual(self.unread(extra, code={"files": ["rules/*.yml"]}), [], "it is code")
        sets = copy.deepcopy(self.SETS)
        sets["r"] |= {"files": ["rules/*.y*ml"], "exclude": ["rules/b.yml"]}
        self.assertEqual(self.unread(extra, sets=sets), [], "it is left out on purpose")

    def test_files_that_the_checker_itself_uses_or_a_record_names_are_not_listed(self):
        own = {"files": ["own/own.yaml"], "schema": "own/own.json", "fields": {"file": {}}, "paths": [{"field": "file"}]}
        files = {"own/own.yaml": "{file: own/named.json}", "own/own.json": "{}", "own/named.json": "{}"}
        self.assertEqual(self.unread(files, sets=self.SETS | {"own": own}), [])
        self.write({"rules/settings.yaml": yaml.safe_dump({"version": "0.1", "sets": {"r": self.SETS["r"] | {"files": ["rules/a.yaml"]}}})})
        path = self.root / "rules/settings.yaml"
        report = check(self.root, load_config(path), config_path=path)
        self.assertEqual([line for line in report.summary if line.startswith("not read:")], [])

    def test_the_top_folder_is_left_out(self):
        """It usually has settings of other tools, such as package.json."""
        sets = {"r": self.SETS["r"] | {"files": ["r.yaml"]}}
        self.assertEqual(self.unread({"r.yaml": self.RULE, "package.json": "{}"}, sets=sets), [])


class LinkTests(ProjectTestCase):
    def check_dependencies(self, links):
        records = [
            {"kind": "feature", "id": f"X-{n}", "status": "proposed", "title": "t", "payload": {},
             "relationships": [{"type": "depends_on", "target": f"X-{t}"} for t in targets]}
            for n, targets in links.items()
        ]
        self.write({"items.json": json.dumps(records)})
        items = {"files": ["items.json"], "id": {"field": "id", "pattern": r"X-\d+"}, "schema": "document-envelope"}
        return sorted((f.code, f.message) for f in check(self.root, {"version": "0.1", "sets": {"items": items}}).errors)

    def test_many_shared_dependencies_are_checked_quickly(self):
        """Following every route separately would take 2**60 steps."""
        links = {n: [n + 2, n + 3] if n % 2 else [n + 1, n + 2] for n in range(120)}
        self.assertEqual(self.check_dependencies({**links, 120: [], 121: [], 122: []}), [])

    def test_a_very_long_loop_is_reported(self):
        length = sys.getrecursionlimit() + 100
        chain = {n: [n + 1] for n in range(1, length)}
        [(code, message)] = self.check_dependencies({**chain, length: [1]})
        self.assertEqual(code, "link-loop")
        self.assertTrue(message.endswith(f"X-{length} -> X-1"), message[-40:])

    def test_separate_loops_are_each_reported(self):
        found = self.check_dependencies({1: [2], 2: [1], 3: [4], 4: [3], 5: [1, 3]})
        self.assertEqual([code for code, _ in found], ["link-loop"] * 2)


class CriteriaTests(ProjectTestCase):
    """ADR-024: the usual summary counts criteria by status, and none of them is a problem."""

    def summary(self, *records):
        self.write({"items.json": json.dumps(records), "test.py": ""})
        items = {"files": ["items.json"], "id": {"field": "id", "pattern": r"X-\d+"}, "schema": "document-envelope"}
        report = check(self.root, {"version": "0.1", "sets": {"items": items}})
        self.assertEqual((report.errors, report.warnings), (set(), set()))
        return [line for line in report.summary if "criteria" in line]

    def record(self, identifier, criteria, links=(), **fields):
        record = {"kind": "feature", "id": identifier, "status": "implemented", "title": "t", "payload": {}, **fields}
        if criteria:
            record["criteria"] = [{"id": name, "statement": "Holds."} for name in criteria]
        record["relationships"] = [
            {"type": kind, "target": "./test.py", **({"criteria": names} if names else {})} for kind, names in links
        ]
        return record

    def test_criteria_are_counted_by_status(self):
        self.assertEqual(self.summary(self.record("X-1", ["AC-1", "AC-2"], [("verified_by", ["AC-1", "AC-2"])])),
                         ["items: 2 criteria: 2 file only"])
        # A link that names no criteria, or another type of link, does not count; nor does the same ID elsewhere.
        self.assertEqual(self.summary(
            self.record("X-1", ["AC-1", "AC-2"], [("verified_by", ["AC-1"]), ("implemented_by", ["AC-2"])]),
            self.record("X-2", ["AC-1", "AC-2"], [("verified_by", None)]),
        ), ["items: 4 criteria: 1 file only, 3 not linked"])

    def test_records_no_longer_in_use_are_not_counted(self):
        old = self.record("X-1", ["AC-1"], lifecycle="withdrawn", lifecycle_reason="Not needed.")
        self.assertEqual(self.summary(old), [])
        self.assertEqual(self.summary(self.record("X-1", [])), [])


RESULT = {
    "id": "T-1", "check": "C-1@1", "specifications": ["F-1@1#AC-1"], "commit": "0123456789" * 4,
    "state": "failed", "summary": "Two fields were lost.", "ran_at": "2026-12-24", "ran_by": "CI",
}


class ResultTests(ProjectTestCase):
    """ADR-022: what a result names must exist, and an old result stays correct."""

    CHECK = {
        "kind": "check", "id": "C-1", "version": "1", "status": "implemented", "title": "Round trip",
        "payload": {"method": "test", "procedure": "make test", "passes_when": "Same values.", "required_evidence": ["Counts"]},
    }
    FEATURE = {
        "kind": "feature", "id": "F-1", "version": "1", "status": "implemented", "title": "Export", "payload": {},
        "criteria": [{"id": "AC-1", "statement": "Nothing is lost."}],
    }
    CONFIG = {"version": "0.1", "sets": {
        "specs": {"files": ["specs.json"], "id": {"field": "id", "pattern": r"[CF]-\d"}, "schema": "document-envelope"},
        "results": {"files": ["results.json"], "id": {"field": "id", "pattern": r"T-\d"}, "schema": "verification-result"},
    }}

    def report(self, *results, check_record=None, feature=None, more=(), config=None):
        """Check these changes to a valid result, check, and feature."""
        specs = [{**self.CHECK, **(check_record or {})}, {**self.FEATURE, **(feature or {})}, *more]
        specs = [{key: value for key, value in record.items() if value is not None} for record in specs]
        self.write({"specs.json": json.dumps(specs), "results.json": json.dumps([{**RESULT, **r} for r in results])})
        return check(self.root, config or self.CONFIG)

    def findings(self, *results, **changes):
        report = self.report(*results, **changes)
        return sorted([f.code, f.where] for f in report.errors | report.warnings)

    def summary(self, *results, **changes):
        report = self.report(*results, **changes)
        self.assertEqual((report.errors, report.warnings), (set(), set()))
        return [line.partition(": ")[2] for line in report.summary if line.startswith("results: ")][1:]

    def test_problems_with_what_a_result_names(self):
        where = "results.json T-1"
        correcting = {"id": "T-2", "corrects": "T-1"}
        cases = [
            ("nothing", [{}], []),
            ("made-up state", [{"state": "banana"}], [["schema", where]]),
            ("undefined check", [{"check": "C-9@1"}], [["unknown-id", where]]),
            ("a feature as the check", [{"check": "F-1@1"}], [["bad-target", where]]),
            ("undefined specification", [{"specifications": ["F-1@1", "F-9@1"]}], [["unknown-id", where]]),
            ("a result as the specification", [{}, {"id": "T-2", "specifications": ["T-1@1"]}], [["wrong-kind", "results.json T-2"]]),
            ("undefined criterion", [{"specifications": ["F-1@1#AC-9"]}], [["unknown-criterion", where]]),
            ("specification elsewhere", [{"specifications": ["shared:F-1@1"]}, {"id": "T-2", "specifications": ["shared:F-2@1"]}],
             [["unchecked", "sets.results"]]),
            ("output that is gone", [{"output": {"location": "logs/gone.txt"}}], []),
            ("correction", [{}, correcting], []),
            ("correction written first", [correcting, {}], []),
            ("correction of an undefined result", [{"corrects": "T-9"}], [["unknown-id", where]]),
            ("correction of a check", [{"corrects": "C-1"}], [["wrong-kind", where]]),
            ("correction of itself", [{"corrects": "T-1"}], [["self-link", where]]),
            ("corrections in a loop", [{"corrects": "T-2"}, correcting], [["link-loop", where]]),
            ("malformed values", [{"check": 1, "specifications": [2, None], "corrects": {}, "state": []}], [["schema", where]] * 6),
            ("specifications that are not a list", [{"specifications": "F-1@1"}], [["schema", where]]),
        ]
        for name, results, expected in cases:
            with self.subTest(name):
                self.assertEqual(self.findings(*results), expected)

    def test_a_correction_must_be_about_the_same_check(self):
        other = {**self.CHECK, "id": "C-2"}
        self.assertEqual(self.findings({}, {"id": "T-2", "corrects": "T-1", "check": "C-2@1"}, more=[other]),
                         [["bad-target", "results.json T-2"]])
        # The version may be what was wrong.
        self.assertEqual(self.findings({}, {"id": "T-2", "corrects": "T-1", "check": "C-1@2"}, check_record={"version": "2"}), [])

    def test_a_named_record_needs_a_version(self):
        mismatch = [["version-mismatch", "results.json T-1"]]
        self.assertEqual(self.findings({}, check_record={"version": None}), mismatch)
        self.assertEqual(self.findings({}, feature={"version": None}), mismatch)

    def test_records_in_another_format(self):
        config = copy.deepcopy(self.CONFIG)
        del config["sets"]["specs"]["schema"]
        self.assertEqual(self.findings({}, config=config), [["bad-target", "results.json T-1"], ["unchecked", "sets.results"]])
        later = {"schema_version": "9.0", "kind": "renamed-check"}  # not known to be the wrong kind
        self.assertEqual(self.findings({}, check_record=later), [["unsupported-version", "specs.json C-1"]])

    def test_an_old_result_is_counted_and_not_a_problem(self):
        """Nobody may edit it, so a warning could never be resolved."""
        self.assertEqual(self.summary({}), ["1 result: 1 failed; 1 not known"])
        for changes in (
            {"check_record": {"version": "2"}},
            {"feature": {"version": "2", "criteria": None}},
            {"check_record": {"version": "2"}, "feature": {"version": "2"}},
        ):
            with self.subTest(changes):
                self.assertEqual(self.summary({}, **changes), ["1 result: 1 failed; 1 out of date"])

    def test_retired_specifications_do_not_make_a_result_wrong(self):
        retired = {"lifecycle": "withdrawn", "lifecycle_reason": "Not needed."}
        self.assertEqual(self.summary({}, check_record=retired, feature=retired), ["1 result: 1 failed; 1 not known"])

    def test_results_are_counted_by_state(self):
        self.assertEqual(self.summary(
            {}, {"id": "T-2", "state": "passed"}, {"id": "T-3", "state": "skipped"},
            {"id": "T-4", "state": "passed", "uncommitted": "A new test."},
            {"id": "T-5", "state": "passed", "corrects": "T-2"},
        ), ["4 results: 2 passed (1 with uncommitted changes), 1 failed, 1 skipped; 4 not known; 1 corrected and not counted"])

    def test_corrections_in_another_set_are_counted_the_same(self):
        self.write({"more.json": json.dumps([{**RESULT, "id": "T-2", "state": "passed", "corrects": "T-1"}])})
        more = {**self.CONFIG["sets"]["results"], "files": ["more.json"]}
        for order in (["specs", "results", "more"], ["more", "results", "specs"]):
            with self.subTest(order):
                sets = {**self.CONFIG["sets"], "more": more}
                config = {"version": "0.1", "sets": {name: sets[name] for name in order}}
                report = self.report({}, config=config)
                self.assertEqual((report.errors, report.warnings), (set(), set()))
                self.assertIn("results: 0 results: none; 1 corrected and not counted", report.summary)
                self.assertIn("more: 1 result: 1 passed; 1 not known", report.summary)

    def test_malformed_ids_are_reported(self):
        for identifier in ([], {}, 1, None):
            with self.subTest(identifier):
                self.assertEqual(self.findings({"id": identifier}, {"id": "T-2", "corrects": "T-1"}),
                                 [["bad-id", "results.json [0]"], ["schema", "results.json [0]"], ["unknown-id", "results.json T-2"]])

    def test_links_from_other_records(self):
        """A result can support a claim, but it is not a check."""
        def link(kind): return {"relationships": [{"type": kind, "target": "T-1"}]}
        self.assertEqual(self.findings({}, feature=link("supported_by")), [])
        self.assertEqual(self.findings({}, feature=link("verified_by")), [["bad-target", "specs.json F-1"]])
        self.assertEqual(self.findings({}, feature=link("constrained_by")), [["bad-target", "specs.json F-1"]])


class FreshnessTests(ProjectTestCase):
    """ADR-023: whether a result still applies to the current commit."""

    CONFIG = ResultTests.CONFIG

    def start(self, affected_by=("src",), folder=None, files=None):
        """Commit some files, and remember that commit as the one that was tested."""
        self.git("init", "-q", "-b", "main", folder=folder)
        self.write({"src/a.py": "1", "src/deep/b.py": "1", "docs/c.md": "1", **(files or {})})
        self.commit()
        self.tested = self.git("rev-parse", "HEAD")
        self.affected_by = affected_by

    def report(self, *results, check_record=None, feature=None, more=()):
        payload = {**ResultTests.CHECK["payload"]}
        if self.affected_by is not None:
            payload["affected_by"] = list(self.affected_by) if isinstance(self.affected_by, tuple) else self.affected_by
        specs = [{**ResultTests.CHECK, "payload": payload, **(check_record or {})}, {**ResultTests.FEATURE, **(feature or {})}, *more]
        self.write({
            "specs.json": json.dumps(specs),
            "results.json": json.dumps([{**RESULT, "commit": self.tested, "state": "passed", **result} for result in results]),
        })
        return check(self.root, self.CONFIG)

    def lines(self, *results, **changes):
        """The summary of the results, and the lines about checks with no current result."""
        report = self.report(*results, **changes)
        self.assertEqual((report.errors, report.warnings), (set(), set()))
        return [line for line in report.summary if re.match(r"results: \d+ results?:|C-", line)]

    def assertCurrent(self, *results, **changes):
        self.assertEqual(self.lines(*(results or [{}]), **changes), ["results: 1 result: 1 passed; 1 current"])

    def assertOutdated(self, reason, *results, **changes):
        self.assertEqual(self.lines(*(results or [{}]), **changes), [
            "results: 1 result: 1 passed; 1 out of date", f"C-1 has no current result: T-1 is out of date, because {reason}",
        ])

    def assertUnknown(self, reason, *results, **changes):
        self.assertEqual(self.lines(*(results or [{}]), **changes), [
            "results: 1 result: 1 passed; 1 not known", f"C-1 has no current result: T-1 is not known to be current, because {reason}",
        ])

    def test_only_listed_files_matter(self):
        self.start()
        self.assertCurrent()
        self.write({"docs/c.md": "2"})
        self.commit()
        self.assertCurrent()
        self.write({"src/a.py": "2"})
        self.assertCurrent()  # not committed yet
        self.commit()
        self.assertOutdated("src/a.py changed")
        self.write({"src/a.py": "1"})
        self.commit()
        self.assertCurrent()  # the change was undone

    def test_added_removed_and_renamed_files(self):
        self.start()
        self.write({"src/new.py": "1"})
        self.commit()
        self.assertOutdated("src/new.py changed")
        self.git("rm", "-q", "src/new.py", "src/a.py")
        self.commit()
        self.assertOutdated("src/a.py changed")
        self.git("mv", "src/deep/b.py", "docs/b.py")
        self.write({"src/keep.py": "1"})
        self.commit()
        self.assertOutdated("src/a.py and 2 more files changed")

    def test_ways_to_name_files(self):
        self.start(files={"app/[slug]/page.ts": "1", "app/s/page.ts": "1", "src/é b.py": "1"})
        for path in ("src/deep/b.py", "app/[slug]/page.ts", "src/é b.py"):
            self.write({path: "2"})
        self.commit()
        cases = [
            ("src/a.py", None), ("src/*.py", "src/é b.py changed"), ("src/deep/b.py", "src/deep/b.py changed"),
            ("src/deep/", "src/deep/b.py changed"), ("./src/deep", "src/deep/b.py changed"),
            ("src/**/b.py", "src/deep/b.py changed"), ("docs/**", None), ("src/é b.py", "src/é b.py changed"),
            ("app/[slug]/page.ts", "app/[slug]/page.ts changed"), ("app/s/page.ts", None),
            ("**/*.md", None), ("**", "app/[slug]/page.ts and 2 more files changed"),
            (".", "app/[slug]/page.ts and 2 more files changed"),
        ]
        for entry, reason in cases:
            with self.subTest(entry):
                self.affected_by = (entry,)
                self.assertOutdated(reason) if reason else self.assertCurrent()

    def test_a_name_with_brackets_is_not_a_pattern(self):
        self.start(affected_by=("app/[slug]/page.ts",), files={"app/[slug]/page.ts": "1", "app/s/page.ts": "1"})
        self.write({"app/s/page.ts": "2"})
        self.commit()
        self.assertCurrent()

    def test_git_settings_do_not_change_the_answer(self):
        self.start(affected_by=("src/**/b.py",))
        self.write({"src/deep/b.py": "2"})
        self.commit()
        for setting in ("GIT_LITERAL_PATHSPECS", "GIT_NOGLOB_PATHSPECS"):
            with self.subTest(setting), mock.patch.dict(os.environ, {setting: "1"}):
                self.assertOutdated("src/deep/b.py changed")

    def test_entries_that_would_never_notice_a_change(self):
        self.start(files={"empty/.keep": ""})
        for entry, code in (
            ("scr", "missing-file"), ("src/*.txt", "missing-file"), ("nowhere/**", "missing-file"), ("src/a.py/x", "missing-file"),
            ("../other", "outside-project"), ("/etc/passwd", "outside-project"), ("src/../../x", "outside-project"),
            ("../*", "outside-project"), (str(self.root / "src"), "outside-project"), ("src/**.txt", "missing-file"), ("a\0b", "missing-file"), ("x" * 5000, "missing-file"),
        ):
            with self.subTest(entry):
                self.affected_by = ("src", entry)
                report = self.report({})
                self.assertEqual([[f.code, f.where] for f in report.errors | report.warnings], [[code, "specs.json C-1"]])
                self.assertIn(entry, next(iter(report.errors)).message)
        retired = {"lifecycle": "withdrawn", "lifecycle_reason": "Not needed."}
        self.affected_by = ("src", "scr")
        self.assertEqual(self.report({}, check_record=retired).errors, set())
        self.assertEqual(self.lines({}, check_record=retired), ["results: 1 result: 1 passed; 1 not known"])

    def test_malformed_lists(self):
        self.start()
        for value in ("src", [], [""], [1], [None, "src"], {"src": 1}, ["src", "src"]):
            with self.subTest(value):
                self.affected_by = value
                report = self.report({})
                self.assertEqual({(f.code, f.where) for f in report.errors | report.warnings}, {("schema", "specs.json C-1")})

    def test_files_that_git_does_not_track(self):
        self.start(files={".gitignore": "build\n"})
        self.write({"build/x.js": "1"})
        self.affected_by = ("src", "build")
        self.assertUnknown("'build' is not in Git")
        self.write({"src/a.py": "2"})
        self.git("add", "src/a.py")
        self.git("commit", "-q", "-m", "change")
        self.assertOutdated("src/a.py changed")  # known, whatever is in the other one

    def test_a_deleted_name_with_brackets_is_not_a_pattern(self):
        self.start(affected_by=("app/[slug]/page.ts",), files={"app/[slug]/page.ts": "1", "app/s/page.ts": "1"})
        self.git("rm", "-q", ":(literal)app/[slug]/page.ts")
        self.commit()
        self.assertOutdated("app/[slug]/page.ts changed")

    def test_links_among_the_matching_files(self):
        """A change to what a link points to must not go unnoticed."""
        self.start(files={"other/x.py": "1"})
        for link, target in (("src/link.py", "../other/x.py"), ("src/again.py", "link.py"), ("src/folder", "../other")):
            (self.root / link).symlink_to(target)
        (self.root / "docs/broken").symlink_to("gone")
        (self.root / "docs/away").symlink_to("/etc")
        (self.root / "docs/up").symlink_to("../../..")
        self.commit()
        self.tested = self.git("rev-parse", "HEAD")
        for entries, link in (
            (("src",), "src/folder"), (("src/*.py",), "src/link.py"), (("src/again.py",), "src/again.py"),
            (("docs/brok*",), "docs/broken"), (("docs/awa*",), "docs/away"), (("docs/u*",), "docs/up"),
        ):
            with self.subTest(entries):
                self.affected_by = entries
                self.assertUnknown(f"'{link}' is a link to something that is not listed")
        self.affected_by = ("src", "other")  # everything the links lead to is compared as well
        self.assertCurrent()
        self.write({"other/x.py": "2"})
        self.commit()
        self.assertOutdated("other/x.py changed")

    def test_linked_folders(self):
        """Git compares a link, not what it points to."""
        self.start()
        (self.root / "link").symlink_to("src")
        self.commit()
        self.tested = self.git("rev-parse", "HEAD")
        for entry, reason in (
            ("link", "'link' is a link to something that is not listed"),
            ("link/a.py", "'link/a.py' is not in Git"), ("link/*.py", "'link/*.py' is not in Git"),
        ):
            with self.subTest(entry):
                self.affected_by = (entry,)
                self.assertUnknown(reason)

    def test_newer_versions(self):
        self.start()
        self.assertOutdated("C-1 is now version 2", check_record={"version": "2"})
        self.assertOutdated("F-1 is now version 2", feature={"version": "2"})
        self.assertOutdated("F-1 is now version 2", {"specifications": ["F-1@1#AC-1"]}, feature={"version": "2"})
        self.write({"src/a.py": "2"})
        self.commit()
        self.assertOutdated("F-1 is now version 2", feature={"version": "2"})  # the first thing to look at
        self.affected_by = None  # out of date, even though the files are not known
        self.assertOutdated("F-1 is now version 2", feature={"version": "2"})

    def test_what_cannot_be_compared(self):
        self.start()
        gone = "1" * 40
        self.assertUnknown(f"commit {gone[:7]} is not in the local Git history", {"commit": gone})
        self.assertEqual(self.lines({"uncommitted": "A new test."}), [
            "results: 1 result: 1 passed (1 with uncommitted changes); 1 not known",
            "C-1 has no current result: T-1 is not known to be current, because it had uncommitted changes",
        ])
        self.write({"src/a.py": "2"})
        self.commit()
        self.assertEqual(self.lines({"uncommitted": "A new test."})[1:],
                         ["C-1 has no current result: T-1 is out of date, because src/a.py changed"])
        self.affected_by = None
        self.assertUnknown("C-1 has no 'affected_by'")
        self.affected_by = ("docs",)
        report = self.report({"specifications": ["shared:F-1@1"]})
        self.assertIn("results: 1 result: 1 passed; 1 not known", report.summary)
        report = self.report({}, feature={"version": None})
        self.assertIn("results: 1 result: 1 passed; 1 not known", report.summary)
        report = self.report({"specifications": ["F-9@1"]})
        self.assertIn("results: 1 result: 1 passed; 1 not known", report.summary)

    def test_specifications_that_were_not_checked(self):
        self.start()
        unknown = "results: 1 result: 1 passed; 1 not known"
        for changes in ({"feature": {"schema_version": "9.0"}}, {"check_record": {"schema_version": "9.0"}}):
            with self.subTest(changes):
                self.assertIn(unknown, self.report({}, **changes).summary)
        self.assertIn(unknown, self.report({"specifications": ["F-1@1#AC-9"]}).summary)
        own = {"files": ["own.json"], "id": {"field": "id", "pattern": r"W-\d"}}
        config = {**self.CONFIG, "sets": {**self.CONFIG["sets"], "own": own}}
        self.write({"own.json": json.dumps([{"id": "W-1", "version": "1"}])})
        self.report({"specifications": ["W-1@1#AC-9"]})
        self.assertIn(unknown, check(self.root, config).summary)
        self.report({"specifications": ["W-1@1"]})
        self.assertIn("results: 1 result: 1 passed; 1 current", check(self.root, config).summary)

    def test_a_commit_must_be_a_commit(self):
        self.start()
        tree = self.git("rev-parse", "HEAD^{tree}")
        self.assertUnknown(f"commit {tree[:7]} is not in the local Git history", {"commit": tree})

    def test_a_shallow_clone(self):
        self.start()
        self.report({})
        self.commit()
        with tempfile.TemporaryDirectory() as folder:
            self.git("clone", "-q", "--depth", "1", f"file://{self.root}", folder)
            report = check(Path(folder), self.CONFIG)
        self.assertIn("results: 1 result: 1 passed; 1 not known", report.summary)

    def test_without_git(self):
        self.start()
        shutil.rmtree(self.root / ".git")
        self.assertUnknown("there is no local Git history")
        with mock.patch("ai_spec_check.history.subprocess.run", side_effect=FileNotFoundError("git")):
            self.assertUnknown("there is no local Git history")

    def test_a_project_in_a_folder_of_the_repository(self):
        top = self.root
        self.write({"src/a.py": "1"})
        self.root = top / "app"
        self.root.mkdir()
        self.start(folder=top)
        (top / "src/a.py").write_text("2")
        self.commit()
        self.assertCurrent()
        self.write({"src/a.py": "2"})
        self.commit()
        self.assertOutdated("src/a.py changed")

    def test_the_latest_result_explains_why(self):
        self.start()
        first = self.tested
        self.write({"src/a.py": "2"})
        self.commit()
        second = self.git("rev-parse", "HEAD")
        old, new = {"commit": first, "ran_at": "2026-12-24"}, {"id": "T-2", "commit": second, "ran_at": "2026-12-25"}
        for results in ([old, new], [new, old]):
            self.assertEqual(self.lines(*results), ["results: 2 results: 2 passed; 1 current, 1 out of date"])
        self.write({"src/deep/b.py": "2"})
        self.commit()
        for results in ([old, new], [new, old]):
            self.assertEqual(self.lines(*results), [
                "results: 2 results: 2 passed; 2 out of date",
                "C-1 has no current result: T-2 is out of date, because src/deep/b.py changed",
            ])

    def test_the_latest_result_in_different_time_zones(self):
        self.start()
        for early, late in (
            ("2026-12-25T10:00:00+02:00", "2026-12-25T09:00:00Z"), ("2026-12-25T23:30:00-05:00", "2026-12-26T05:00:00Z"),
            ("2026-12-25T09:00:00Z", "2026-12-25T09:00:00.5Z"), ("2026-12-25", "2026-12-25T00:30:00Z"),
            ("2026-12-24T23:30:00-05:00", "2026-12-26"),
        ):
            gone = [{"commit": "1" * 40, "ran_at": early}, {"id": "T-2", "commit": "2" * 40, "ran_at": late}]
            for results in (gone, gone[::-1]):
                with self.subTest([result["ran_at"] for result in results]):
                    self.assertIn("because commit 2222222", self.lines(*results)[1])

    def test_corrected_results_do_not_count(self):
        self.start()
        lines = self.lines({}, {"id": "T-2", "corrects": "T-1", "uncommitted": "A new test."})
        self.assertEqual(lines, [
            "results: 1 result: 1 passed (1 with uncommitted changes); 1 not known; 1 corrected and not counted",
            "C-1 has no current result: T-2 is not known to be current, because it had uncommitted changes",
        ])

    def test_the_repository_is_not_changed(self):
        self.start()
        self.report({})
        index = self.root / ".git/index"
        os.utime(self.root / "src/a.py", (1, 1))  # Git would refresh its index
        before = index.read_bytes(), index.stat().st_mtime_ns
        self.assertCurrent()
        self.assertEqual((index.read_bytes(), index.stat().st_mtime_ns), before)


class CoverageTests(ProjectTestCase):
    """ADR-024: the status of each criterion and rule."""

    start = FreshnessTests.start
    LINK = {"type": "verified_by", "target": "C-1", "criteria": ["AC-1"]}
    CODE = {"type": "implemented_by", "target": "src/a.py", "criteria": ["AC-1"]}

    def setUp(self):
        super().setUp()
        self.start()

    def spec(self, identifier, *links, kind="feature", criteria=("AC-1",), **fields):
        record = {"kind": kind, "id": identifier, "version": "1", "status": "implemented", "title": "t", "payload": {}, **fields}
        if criteria:
            record["criteria"] = [{"id": name, "statement": "Holds."} for name in criteria]
        if links:
            record["relationships"] = list(links)
        return record

    def check_record(self, identifier="C-1", affected_by=("src",), **fields):
        return self.spec(identifier, kind="check", criteria=(), **{
            "payload": {**ResultTests.CHECK["payload"], "affected_by": list(affected_by)}, **fields})

    def report(self, specs, results=(), problems=()):
        self.write({"specs.json": json.dumps(specs), "results.json": json.dumps([
            {**RESULT, "id": f"T-{n}", "commit": self.tested, "state": "passed", **result} for n, result in enumerate(results, 1)
        ])})
        config = copy.deepcopy(ResultTests.CONFIG)
        config["sets"]["specs"]["id"]["pattern"] = r"[CFR]-\d"
        if not results:
            del config["sets"]["results"]
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(config)})
        report = check(self.root, config)
        self.assertEqual(sorted(f.code for f in report.errors | report.warnings), sorted(problems))
        return report

    def criterion(self, *results, links=None, checks=None, problems=()):
        """The report about AC-1 of F-1, without its indentation."""
        links = [self.LINK, self.CODE] if links is None else links
        specs = [self.spec("F-1", *links), *([self.check_record()] if checks is None else checks)]
        lines = self.report(specs, results, problems).coverage
        self.assertEqual(lines[1], "  F-1")
        return [re.sub(r"  +", "  ", line.strip()) for line in lines[2:]]

    def test_the_whole_report(self):
        specs = [
            self.spec(
                "F-1", {**self.LINK, "criteria": ["AC-1", "AC-10"]}, {**self.CODE, "criteria": ["AC-1", "AC-10"]},
                {"type": "constrained_by", "target": "R-1", "criteria": ["AC-1", "AC-10"]},
                criteria=("AC-1", "AC-10"), lifecycle="draft",
            ),
            self.check_record(), self.spec("R-1", kind="rule", criteria=()), self.spec("R-2", kind="rule", criteria=()),
            self.spec("R-3", kind="security-requirement", criteria=()),
        ]
        report = self.report(specs, [{}, {"specifications": ["F-1@1#AC-10"], "state": "failed"}])
        self.assertEqual(report.coverage, [
            "Criteria: 1 failing, 1 passing",
            "  F-1 (draft)",
            "    AC-1   passing      C-1: T-1 passed",
            "    AC-10  failing      C-1: T-2 failed",
            "Rules: 1 of 2 have no criterion",
            "  R-1  2 criteria: 1 failing, 1 passing",
            "  R-2  no criterion",
            "Security requirements: 1 of 1 have no criterion",
            "  R-3  no criterion",
        ])
        self.assertIn("specs: 2 criteria: 1 failing, 1 passing", report.summary)

    def test_each_state(self):
        for state, status in (
            ("passed", "passing"), ("failed", "failing"), ("inconclusive", "unsettled"), ("errored", "unsettled"),
            ("blocked", "unsettled"), ("skipped", "unsettled"),
        ):
            with self.subTest(state):
                self.assertEqual(self.criterion({"state": state}), [f"AC-1  {status}  C-1: T-1 {state}"])

    def test_without_a_result(self):
        self.assertEqual(self.criterion(), ["AC-1  not run  C-1: no result"])
        self.assertEqual(self.criterion(links=[self.CODE]), ["AC-1  not linked"])
        self.assertEqual(self.criterion(links=[self.CODE, {**self.LINK, "target": "docs/c.md"}]), ["AC-1  file only  docs/c.md"])

    def test_results_that_are_not_current(self):
        self.write({"src/a.py": "2"})
        self.commit()
        old, new = {}, {"ran_at": "2026-12-25", "state": "failed"}
        self.assertEqual(self.criterion(new, old),
                         ["AC-1  out of date  C-1: T-1 failed, but is out of date, because src/a.py changed"])
        self.tested = self.git("rev-parse", "HEAD")
        self.assertEqual(self.criterion({"uncommitted": "A new test."}),
                         ["AC-1  out of date  C-1: T-1 passed, but is not known to be current, because it had uncommitted changes"])

    def review(self, *results, method="review"):
        """The report about AC-1 when C-1 has this method. Each result is a state, an independence or None, and other fields."""
        check = self.check_record()
        check["payload"] = {**check["payload"], "method": method}
        return self.criterion(*[
            {"state": state, **({"independence": {"state": independence, "basis": "Why."}} if independence else {}), **fields}
            for state, independence, fields in results
        ], checks=[check])

    def test_a_passing_review_must_be_independent(self):
        """ADR-026."""
        for independence, line in (
            ("independent", "passing  C-1: T-1 passed"),
            ("not_independent", "not independent  C-1: T-1 passed, but the reviewer was not independent"),
            ("unknown", "not independent  C-1: T-1 passed, but it is not known whether the reviewer was independent"),
            (None, "not independent  C-1: T-1 passed, but it does not say whether the reviewer was independent"),
        ):
            with self.subTest(independence):
                self.assertEqual(self.review(("passed", independence, {})), [f"AC-1  {line}"])

    def test_independence_matters_only_for_passing_reviews(self):
        for method in ("test", "analysis", "acme:audit"):
            with self.subTest(method):
                self.assertEqual(self.review(("passed", "not_independent", {}), method=method), ["AC-1  passing  C-1: T-1 passed"])
        self.assertEqual(self.review(("failed", "not_independent", {})), ["AC-1  failing  C-1: T-1 failed"])
        self.assertEqual(self.review(("inconclusive", None, {})), ["AC-1  unsettled  C-1: T-1 inconclusive"])

    def test_a_pass_that_is_not_independent_clears_nothing(self):
        first, later = {"ran_at": "2026-12-24"}, {"ran_at": "2026-12-25"}
        self.assertEqual(self.review(("failed", "independent", first), ("passed", "not_independent", later)), [
            "AC-1  failing  C-1: T-1 failed; not counted: T-2 passed, but the reviewer was not independent"])
        self.assertEqual(self.review(("failed", None, first), ("passed", None, later)), [
            "AC-1  failing  C-1: T-1 failed; not counted: T-2 passed, but it does not say whether the reviewer was independent"])
        self.assertEqual(self.review(("inconclusive", "independent", first), ("passed", "unknown", later)), [
            "AC-1  unsettled  C-1: T-1 inconclusive; "
            "not counted: T-2 passed, but it is not known whether the reviewer was independent"])
        self.assertEqual(self.review(("failed", None, first), ("passed", "independent", later)),
                         ["AC-1  passing  C-1: T-2 passed; T-1 failed earlier"])

    def test_an_independent_pass_stands_beside_one_that_is_not(self):
        first, later = {"ran_at": "2026-12-24"}, {"ran_at": "2026-12-25"}
        self.assertEqual(self.review(("passed", "not_independent", first), ("passed", "independent", later)),
                         ["AC-1  passing  C-1: T-2 passed"])
        self.assertEqual(self.review(("passed", "independent", first), ("passed", "not_independent", later)), [
            "AC-1  passing  C-1: T-1 passed; not counted: T-2 passed, but the reviewer was not independent"])

    def test_an_out_of_date_independent_pass_does_not_support_a_current_one(self):
        old = self.tested
        self.write({"src/a.py": "2"})
        self.commit()
        self.tested = self.git("rev-parse", "HEAD")
        self.assertEqual(self.review(("passed", "independent", {"commit": old}), ("passed", "not_independent", {})),
                         ["AC-1  not independent  C-1: T-2 passed, but the reviewer was not independent"])

    def test_the_latest_of_several_that_are_not_independent_is_named(self):
        first, later = {"ran_at": "2026-12-24"}, {"ran_at": "2026-12-25"}
        self.assertEqual(self.review(("passed", None, first), ("passed", "unknown", later)),
                         ["AC-1  not independent  C-1: T-2 passed, but it is not known whether the reviewer was independent"])

    def test_a_review_that_is_not_linked_also_says_so(self):
        check = self.check_record()
        check["payload"] = {**check["payload"], "method": "review"}
        self.assertEqual(self.criterion({}, links=[self.CODE], checks=[check]), [
            "AC-1  not linked  not counted: T-1 passed, but it does not say whether the reviewer was independent (C-1 is not linked)"])

    def test_not_independent_ranks_between_not_run_and_passing(self):
        review = self.check_record("C-2")
        review["payload"] = {**review["payload"], "method": "review"}
        links = [self.LINK, {**self.LINK, "target": "C-2"}, self.CODE]
        checks = [self.check_record(), review]
        second = {"check": "C-2@1"}
        self.assertEqual(self.criterion({}, second, links=links, checks=checks)[0][:25], "AC-1  not independent  C-")
        self.assertEqual(self.criterion(second, links=links, checks=checks)[0], "AC-1  not run  C-1: no result")

    def test_the_columns_line_up_with_the_longest_status(self):
        review = self.check_record("C-2")
        review["payload"] = {**review["payload"], "method": "review"}
        spec = self.spec("F-1", self.LINK, self.CODE, {**self.LINK, "target": "C-2", "criteria": ["AC-2"]}, criteria=("AC-1", "AC-2"))
        report = self.report([spec, self.check_record(), review], [{}, {"check": "C-2@1", "specifications": ["F-1@1#AC-2"]}])
        self.assertEqual(report.coverage[0], "Criteria: 1 not independent, 1 passing")
        self.assertEqual(report.coverage[2:], [
            "    AC-1  passing          C-1: T-1 passed",
            "    AC-2  not independent  C-2: T-2 passed, but it does not say whether the reviewer was independent",
            "                           no code linked",
        ])

    def test_the_latest_current_result_decides(self):
        first, later = {"ran_at": "2026-12-24"}, {"ran_at": "2026-12-25"}
        failed = {"state": "failed"}
        self.assertEqual(self.criterion({**later, **failed}, first), ["AC-1  failing  C-1: T-1 failed"])
        self.assertEqual(self.criterion(later, {**first, **failed}), ["AC-1  passing  C-1: T-1 passed; T-2 failed earlier"])
        self.assertEqual(self.criterion(later, {**first, **failed}, {**failed, "ran_at": "2026-12-23"}),
                         ["AC-1  passing  C-1: T-1 passed; T-2 and 1 more failed earlier"])
        # A failure that no longer applies is not held against the check, however recent it is.
        self.assertEqual(self.criterion(first, {**later, **failed, "uncommitted": "A new test."}), ["AC-1  passing  C-1: T-1 passed"])

    def test_the_worst_result_counts_if_the_order_is_unknown(self):
        day, morning, evening = "2026-12-24", "2026-12-24T08:00:00Z", "2026-12-24T20:00:00Z"
        for failed, passed, status in (
            (day, day, "failing"), (day, evening, "failing"), (evening, day, "failing"), (morning, morning, "failing"),
            (morning, evening, "passing"), (evening, morning, "failing"), (day, "2026-12-25", "passing"),
            (day, "2026-12-25T00:00:00Z", "passing"), ("2026-12-24T23:30:00-01:00", day, "failing"),
            (day, "2026-12-24T23:59:59.9999995Z", "failing"),
        ):
            for order in (1, -1):
                with self.subTest(failed=failed, passed=passed, order=order):
                    results = [{"state": "failed", "ran_at": failed}, {"ran_at": passed}][::order]
                    self.assertEqual(self.criterion(*results)[0].split("  ")[1], status)
        self.assertEqual(self.criterion({"state": "skipped"}, {}), ["AC-1  unsettled  C-1: T-1 skipped"])

    def test_corrected_results_are_left_out(self):
        self.assertEqual(self.criterion({"state": "failed"}, {"corrects": "T-1"}), ["AC-1  passing  C-1: T-2 passed"])

    def test_the_worst_check_decides(self):
        """In the order failing, unsettled, out of date, not run, passing."""
        checks = [self.check_record(f"C-{n}") for n in (1, 2)]
        links = [self.LINK, {**self.LINK, "target": "C-2"}, self.CODE]
        kinds = [
            ("failing", {"state": "failed"}, "failed"), ("unsettled", {"state": "blocked"}, "blocked"),
            ("out of date", {"uncommitted": "x"}, "passed, but is not known to be current, because it had uncommitted changes"),
            ("not run", None, "no result"), ("passing", {}, "passed"),
        ]
        for n, (worst, first, text) in enumerate(kinds):
            for _, second, other in kinds[n:]:
                for one, two, says in ((first, second, (text, other)), (second, first, (other, text))):
                    given = [{**result, "check": f"C-{k}@1"} for k, result in ((1, one), (2, two)) if result is not None]
                    expected, count = [], 0
                    for k, (result, words) in enumerate(zip((one, two), says), 1):
                        count += result is not None
                        expected.append(f"C-{k}: {words}" if result is None else f"C-{k}: T-{count} {words}")
                    with self.subTest(expected):
                        self.assertEqual(self.criterion(*given, links=links, checks=checks), [f"AC-1  {worst}  {expected[0]}", expected[1]])

    def test_uncertain_links_are_shown_but_not_counted(self):
        for confidence in ("inferred", "uncertain", "unknown"):
            with self.subTest(confidence):
                weak = {"confidence": confidence}
                self.assertEqual(self.criterion({}, links=[{**self.LINK, **weak}, {**self.CODE, **weak}]), [
                    f"AC-1  not linked  not counted: C-1 ({confidence})",
                    "no code linked",
                    f"not counted: src/a.py ({confidence})",
                ])
        other = {**self.CODE, "target": "docs/c.md", "confidence": "inferred"}  # shown beside one that counts
        self.assertEqual(self.criterion({}, links=[self.LINK, self.CODE, other]),
                         ["AC-1  passing  C-1: T-1 passed", "not counted: docs/c.md (inferred)"])
        known = {"confidence": "known", "evidence": ["docs/c.md"]}
        self.assertEqual(self.criterion({}, links=[{**self.LINK, **known}, self.CODE]), ["AC-1  passing  C-1: T-1 passed"])

    def test_whole_records_are_shown_but_not_counted(self):
        links = [{"type": link["type"], "target": link["target"]} for link in (self.LINK, self.CODE)]
        specs = [self.spec("F-1", *links), self.check_record()]
        self.assertEqual(self.report(specs, [{"specifications": ["F-1@1"]}]).coverage[1:], [
            "  F-1",
            "    AC-1  not linked   no code linked",
            "    not counted, because they name no criterion: C-1, src/a.py, T-1",
        ])
        specs[0] = self.spec("F-1", *links, criteria=())
        self.assertEqual(self.report([*specs, self.spec("F-2", criteria=())], [{"specifications": ["F-1@1"]}]).coverage, [
            "Criteria: none", "  F-1", "    not counted, because they name no criterion: C-1, src/a.py, T-1",
        ])

    def test_results_of_a_check_that_is_not_linked(self):
        self.assertEqual(self.criterion({"state": "failed"}, links=[self.CODE]),
                         ["AC-1  not linked  not counted: T-1 failed (C-1 is not linked)"])

    def test_results_for_another_criterion_do_not_count(self):
        specs = [self.spec("F-1", self.LINK, self.CODE, criteria=("AC-1", "AC-2")), self.spec("F-2"), self.check_record()]
        lines = self.report(specs, [{"specifications": ["F-1@1#AC-2", "F-2@1#AC-1"]}]).coverage
        self.assertEqual(lines[2], "    AC-1  not run      C-1: no result")

    def test_checks_that_cannot_count(self):
        retired = self.check_record(lifecycle="withdrawn", lifecycle_reason="Not needed.")
        self.assertEqual(self.criterion({}, checks=[retired], problems=["retired-target"]),
                         ["AC-1  not linked  not counted: C-1 (withdrawn)"])
        self.assertEqual(self.criterion(links=[{**self.LINK, "target": "other:C-1"}, self.CODE], problems=["unchecked"]),
                         ["AC-1  not linked  not counted: other:C-1 (not a check in these records)"])
        for changes, problem in (({"kind": "decision"}, "bad-target"), ({"schema_version": "9.0"}, "unsupported-version")):
            with self.subTest(changes):
                self.assertEqual(self.criterion(checks=[{**self.check_record(), **changes}], problems=[problem]),
                                 ["AC-1  not linked  not counted: C-1 (not a check in these records)"])

    def test_a_check_in_another_format_cannot_count(self):
        self.write({"specs.json": json.dumps([self.spec("F-1", self.LINK, self.CODE)]), "own.json": json.dumps([{"id": "C-1", "kind": "check"}])})
        sets = {"specs": ResultTests.CONFIG["sets"]["specs"], "own": {"files": ["own.json"], "id": {"field": "id", "pattern": "C-1"}}}
        self.assertIn("    AC-1  not linked   not counted: C-1 (not a check in these records)",
                      check(self.root, {"version": "0.1", "sets": sets}).coverage)

    def test_records_of_another_project_with_the_same_id(self):
        link = {"type": "constrained_by", "target": "other:R-1", "criteria": ["AC-1"]}
        specs = [self.spec("F-1", link, self.LINK), self.check_record(), self.spec("R-1", kind="rule", criteria=())]
        lines = self.report(specs, [{"specifications": ["other:F-1@1#AC-1"]}], ["unchecked", "unchecked"]).coverage
        self.assertEqual(lines[2], "    AC-1  not run      C-1: no result")
        self.assertEqual(lines[-1], "  R-1  no criterion")

    def test_a_versioned_target_is_the_same_check(self):
        self.assertEqual(self.criterion({}, links=[{**self.LINK, "target": "C-1@1"}, self.CODE]), ["AC-1  passing  C-1: T-1 passed"])

    def test_code_is_separate_from_the_status(self):
        self.assertEqual(self.criterion({}, links=[self.LINK]), ["AC-1  passing  C-1: T-1 passed", "no code linked"])

    def rules(self, *specs):
        lines = self.report([*specs, self.spec("R-1", kind="rule", criteria=())]).coverage
        return lines[lines.index(next(line for line in lines if line.startswith("Rules: "))):]

    def test_links_that_cover_a_rule(self):
        for kind, target in (("constrained_by", "R-1"), ("satisfies", "R-1"), ("satisfies", "R-1@1"), ("satisfies", " R-1 ")):
            with self.subTest(kind=kind, target=target):
                self.assertEqual(self.rules(self.spec("F-1", {"type": kind, "target": target, "criteria": ["AC-1"]})),
                                 ["Rules: 0 of 1 have no criterion", "  R-1  1 criterion: 1 not linked"])
        both = [{"type": kind, "target": "R-1", "criteria": ["AC-1"]} for kind in ("constrained_by", "satisfies")]
        self.assertEqual(self.rules(self.spec("F-1", *both), self.spec("F-2", both[0]))[1], "  R-1  2 criteria: 2 not linked")
        self.assertEqual(self.rules(self.spec("F-1", {"type": "depends_on", "target": "R-1", "criteria": ["AC-1"]}))[1], "  R-1  no criterion")

    def test_a_rule_is_covered_by_its_own_criteria(self):
        report = self.report([self.spec("R-1", kind="requirement")])
        self.assertEqual(report.coverage[-2:], ["Requirements: 0 of 1 have no criterion", "  R-1  1 criterion: 1 not linked"])
        # What names only the rule is listed once, beside its criteria.
        whole = self.report([self.spec("R-1", {"type": "verified_by", "target": "C-1"}, kind="rule"), self.check_record()]).coverage
        self.assertEqual(len([line for line in whole if "not counted" in line]), 1)

    def test_links_that_do_not_cover_a_rule_are_shown(self):
        link = {"type": "constrained_by", "target": "R-1"}
        self.assertEqual(self.rules(self.spec("F-1", link), self.spec("F-2", {**link, "criteria": ["AC-1"], "confidence": "inferred"})), [
            "Rules: 1 of 1 have no criterion", "  R-1  no criterion",
            "       not counted: F-1 (names no criterion), F-2#AC-1 (inferred)",
        ])
        rule = self.spec("R-1", {"type": "verified_by", "target": "C-1"}, kind="rule", criteria=())
        self.assertEqual(self.report([rule, self.check_record()], [{"specifications": ["R-1@1"]}]).coverage, [
            "Criteria: none", "Rules: 1 of 1 have no criterion", "  R-1  no criterion",
            "       not counted: C-1 (names no criterion), T-1 (names no criterion)",
        ])

    def test_retired_records_are_left_out(self):
        retired = {"lifecycle": "deprecated", "lifecycle_reason": "Not needed."}
        link = {"type": "constrained_by", "target": "R-1", "criteria": ["AC-1"]}
        self.assertEqual(self.rules(self.spec("F-1", link, **retired))[1], "  R-1  no criterion")
        self.assertEqual(self.report([self.spec("F-1", **retired), self.spec("R-1", kind="rule", **retired)]).coverage, ["Criteria: none"])

    def test_malformed_records_are_reported_as_before(self):
        for change in (
            {"relationships": "x"}, {"relationships": [1, {"type": [], "target": {}}]}, {"criteria": "x"}, {"criteria": [1, {"id": 2}]},
            {"id": None}, {"id": []}, {"kind": []}, {"lifecycle": []}, {"relationships": [{**self.LINK, "criteria": "x", "confidence": []}]},
        ):
            with self.subTest(change):
                self.write({"specs.json": json.dumps([{**self.spec("F-1", self.LINK), **change}, self.check_record()]), "results.json": json.dumps(
                    [{**RESULT, "ran_at": 1, "state": [], "specifications": ["F-1@1#AC-1", 2]}, {**RESULT, "id": "T-2", "check": []}])})
                self.assertIn("schema", {f.code for f in check(self.root, ResultTests.CONFIG).errors})

    def test_a_malformed_state_is_not_a_pass(self):
        self.assertEqual(self.criterion({"state": []}, problems=["schema", "schema"]), ["AC-1  unsettled  C-1: T-1 []"])

    def test_a_link_about_an_undefined_criterion_covers_nothing(self):
        link = {"type": "constrained_by", "target": "R-1", "criteria": ["AC-9"]}
        report = self.report([self.spec("F-1", link), self.spec("R-1", kind="rule", criteria=())], problems=["unknown-criterion"])
        self.assertEqual(report.coverage[-1], "  R-1  no criterion")

    def test_only_the_option_prints_it_and_the_exit_code_stays_the_same(self):
        self.report([self.spec("F-1", self.LINK), self.check_record()], [{"state": "failed"}])

        def run_main(*arguments):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main([str(self.root), "--strict", *arguments])
            return code, output.getvalue()
        (plain_code, plain), (code, text) = run_main(), run_main("--report")
        self.assertEqual((plain_code, code), (0, 0))
        self.assertNotIn("AC-1", plain)
        self.assertIn("\n      AC-1  failing      C-1: T-1 failed\n", text)
        self.assertIn("not that the criterion is met", text)
        self.assertTrue(text.endswith(plain[plain.rindex("\n\n"):]))

    def test_a_project_with_its_own_format_is_told_why_there_is_no_report(self):
        self.write({"specs.json": "[{\"id\": \"F-1\"}]"})
        config = {"version": "0.1", "sets": {"specs": {"files": ["specs.json"], "id": {"field": "id", "pattern": "F-1"}}}}
        self.assertEqual(check(self.root, config).coverage, ["No set uses the document-envelope schema, so there are no criteria or rules to report"])


class GateTests(ProjectTestCase):
    """ADR-027: a gate turns the statuses in the coverage report into problems."""

    start, spec, check_record = FreshnessTests.start, CoverageTests.spec, CoverageTests.check_record
    LINK, CODE = CoverageTests.LINK, CoverageTests.CODE
    ALL = ("failing", "unsettled", "out of date", "not run", "not independent", "file only", "not linked", "no criterion")

    def setUp(self):
        super().setUp()
        self.start()

    def run_gates(self, specs, results=(), names=("merge",), gates=None, **entry):
        """The report with these gates. 'entry' is the only entry of the gate 'merge', unless 'gates' is given."""
        self.write({"specs.json": json.dumps(specs), "results.json": json.dumps([
            {**RESULT, "id": f"T-{n}", "commit": self.tested, "state": "passed", **result} for n, result in enumerate(results, 1)
        ])})
        config = copy.deepcopy(ResultTests.CONFIG)
        config["sets"]["specs"]["id"]["pattern"] = r"[CFR]-\d"
        config["gates"] = gates or {"merge": [{"in": ["specs"], **entry}]}
        if not results:
            del config["sets"]["results"]
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(config)})
        return check(self.root, config, gates=names)

    def blocked(self, *arguments, **options):
        report = self.run_gates(*arguments, **options)
        self.assertEqual({f.code for f in report.errors} - {"gate"}, set())
        return sorted(f"{f.where.split()[-1]}: {f.message}" for f in report.errors)

    def feature(self, *links, **fields):
        return self.spec("F-1", *(links or (self.LINK, self.CODE)), **fields)

    def test_a_gate_applies_only_when_asked_for(self):
        specs, results = [self.feature(), self.check_record()], [{"state": "failed"}]
        report = self.run_gates(specs, results, names=())
        self.assertEqual((report.errors, [line for line in report.summary if "gate" in line]), (set(), []))
        report = self.run_gates(specs, results)
        self.assertEqual([(f.code, f.message) for f in report.errors], [
            ("gate", "F-1#AC-1 is failing, which the gate 'merge' blocks: C-1: T-1 failed")])
        self.assertIn("gate 'merge': 1 criteria judged, 1 blocked", report.summary)

    def test_only_passing_gets_through_unless_statuses_are_listed(self):
        review = self.check_record()
        review["payload"] = {**review["payload"], "method": "review"}
        old = {"uncommitted": "A new test."}
        for status, feature, checked, results in (
            ("failing", self.feature(), self.check_record(), [{"state": "failed"}]),
            ("unsettled", self.feature(), self.check_record(), [{"state": "skipped"}]),
            ("out of date", self.feature(), self.check_record(), [old]),
            ("not run", self.feature(), self.check_record(), []),
            ("not independent", self.feature(), review, [{}]),
            ("file only", self.feature({**self.LINK, "target": "docs/c.md"}), self.check_record(), []),
            ("not linked", self.feature(self.CODE), self.check_record(), []),
            ("no criterion", self.spec("F-1", criteria=()), self.check_record(), []),
        ):
            others = [name for name in self.ALL if name != status]
            with self.subTest(status):
                self.assertEqual(len(self.blocked([feature, checked], results)), 1)
                self.assertEqual(len(self.blocked([feature, checked], results, blocks=[status])), 1)
                self.assertEqual(self.blocked([feature, checked], results, blocks=others), [])
        self.assertEqual(self.blocked([self.feature(), self.check_record()], [{}]), [])

    def test_the_configuration_knows_every_status(self):
        """A gate without 'blocks' stops a new status anyway, but a project must also be able to name it."""
        listed = bundled_schema("ai-spec/checker-config.schema.json")
        listed = listed["properties"]["gates"]["additionalProperties"]["items"]["properties"]["blocks"]["items"]["enum"]
        self.assertEqual(listed, [*(name for name in CRITERION_STATUSES if name != "passing"), "no criterion"])
        self.assertEqual(listed, list(self.ALL))

    def test_the_message_gives_the_reason_if_there_is_one(self):
        second = {**self.LINK, "target": "C-2"}
        self.assertEqual(
            self.blocked([self.feature(self.LINK, second), self.check_record(), self.check_record("C-2")], [{}]),
            ["F-1: F-1#AC-1 is not run, which the gate 'merge' blocks: C-1: T-1 passed; C-2: no result"])
        self.assertEqual(self.blocked([self.feature(self.CODE)]), ["F-1: F-1#AC-1 is not linked, which the gate 'merge' blocks"])
        self.assertEqual(self.blocked([self.spec("F-1", criteria=())]), ["F-1: F-1 has no criterion, which the gate 'merge' blocks"])

    def test_a_rule_is_judged_by_the_criteria_that_cover_it(self):
        cover = {"type": "constrained_by", "target": "R-1", "criteria": ["AC-1"]}
        for kind in ("rule", "requirement", "security-requirement"):
            rules = [self.spec("R-1", kind=kind, criteria=()), self.spec("R-2", kind=kind, criteria=())]
            only = {"where": {"field": "kind", "values": [kind]}}
            with self.subTest(kind):
                self.assertEqual(
                    self.blocked([self.feature(self.LINK, self.CODE, cover), self.check_record(), *rules], [{"state": "failed"}], **only),
                    ["R-1: F-1#AC-1 is failing, which the gate 'merge' blocks: C-1: T-1 failed",
                     "R-2: R-2 has no criterion, which the gate 'merge' blocks"])
        rule = self.spec("R-1", kind="rule", criteria=())
        self.assertEqual(self.blocked([rule, self.feature(self.LINK, self.CODE, cover), self.check_record()], [{}]), [],
                         "a rule may come before the record that covers it")
        doubtful = {**cover, "confidence": "inferred"}
        self.assertEqual(
            self.blocked([self.feature(self.LINK, self.CODE, doubtful), self.check_record(), self.spec("R-1", kind="rule", criteria=())],
                         [{}], **{"where": {"field": "id", "values": ["R-1"]}}),
            ["R-1: R-1 has no criterion, which the gate 'merge' blocks"])

    def test_where_limits_the_records(self):
        specs = [self.feature(lifecycle="draft"), self.spec("F-2", self.CODE, lifecycle="draft", payload={"level": 2}), self.check_record()]
        where = {"field": "payload.level", "values": ["2"]}
        self.assertEqual(self.blocked(specs, where=where), ["F-2: F-2#AC-1 is not linked, which the gate 'merge' blocks"])
        self.assertEqual(len(self.blocked(specs)), 2)

    def test_records_no_longer_in_use_are_left_out(self):
        for lifecycle in ("deprecated", "withdrawn"):
            old = self.spec("F-2", lifecycle=lifecycle, lifecycle_reason="Not needed.")
            with self.subTest(lifecycle):
                self.assertEqual(self.blocked([self.feature(), old, self.check_record()], [{}]), [])

    def test_the_summary_counts_each_criterion_once(self):
        """AC-1 is judged for the feature and for the rule it covers."""
        cover = {"type": "constrained_by", "target": "R-1", "criteria": ["AC-1"]}
        both = {**self.LINK, "criteria": ["AC-1", "AC-2"]}
        specs = [self.feature(both, self.CODE, cover, criteria=("AC-1", "AC-2")), self.check_record(), self.spec("R-1", kind="rule", criteria=())]
        report = self.run_gates(specs, [{"state": "failed"}, {"specifications": ["F-1@1#AC-2"]}])
        self.assertIn("gate 'merge': 2 criteria judged, 1 blocked", report.summary)
        self.assertEqual(sorted(f.where for f in report.errors), ["specs.json F-1", "specs.json R-1"])

    def test_a_gate_with_nothing_to_judge_is_an_error(self):
        for specs, where in (
            ([self.feature(), self.check_record()], {"field": "lifecycle", "values": ["aproved"]}),
            ([self.feature(), self.check_record()], {"field": "lifecicle", "values": ["draft"]}),
            ([self.check_record()], None),
        ):
            with self.subTest(where):
                report = self.run_gates(specs, **({"where": where} if where else {}))
                self.assertEqual([(f.where, f.code, f.message) for f in report.errors], [
                    ("gates.merge", "empty-gate", "found nothing to judge in specs, so it cannot be passed")])

    def test_each_entry_must_find_something(self):
        entries = [{"in": ["specs"]}, {"in": ["specs"], "where": {"field": "kind", "values": ["rule"]}}]
        report = self.run_gates([self.feature(), self.check_record()], [{}], gates={"merge": entries})
        self.assertEqual([f.code for f in report.errors], ["empty-gate"])

    def test_several_gates(self):
        gates = {"merge": [{"in": ["specs"], "blocks": ["failing"]}], "release": [{"in": ["specs"]}]}
        specs = [self.feature(), self.check_record()]
        self.assertEqual(self.blocked(specs, gates=gates), [])
        self.assertEqual(self.blocked(specs, gates=gates, names=("merge", "release")),
                         ["F-1: F-1#AC-1 is not run, which the gate 'release' blocks: C-1: no result"])

    def test_gates_that_cannot_be_used_are_refused(self):
        with self.assertRaisesRegex(ConfigError, "no gate 'relase'; there are: merge"):
            self.run_gates([self.feature()], names=("relase",))
        for sets in (["nope"], ["results"]):
            with self.subTest(sets), self.assertRaisesRegex(ConfigError, "gates.merge"):
                self.run_gates([self.feature()], [{}], names=(), gates={"merge": [{"in": sets}]})

    def test_a_gate_name_that_yaml_does_not_read_as_text_is_refused(self):
        """Unquoted, YAML reads these as a number and as true."""
        for name in ("1", "on"):
            text = "version: '0.1'\nsets: {specs: {files: [specs.json], schema: document-envelope}}\ngates:\n  %s: [{in: [specs]}]\n"
            for written in (name, f"'{name}'"):
                self.write({".ai-spec/checker.yaml": text % written})
                with self.subTest(written):
                    if written == name:
                        with self.assertRaises(ConfigError):
                            load_config(self.root / ".ai-spec/checker.yaml")
                    else:
                        self.assertEqual(list(load_config(self.root / ".ai-spec/checker.yaml")["gates"]), [name])

    def test_the_option(self):
        self.run_gates([self.feature(), self.check_record()], [{"state": "failed"}])
        run = CommandTests.run_main
        self.assertEqual(run(self, "--strict")[0], 0)
        code, output = run(self, "--gate", "merge")
        self.assertEqual(code, 1, output)
        self.assertIn("F-1#AC-1 is failing, which the gate 'merge' blocks: C-1: T-1 failed [gate]", output)
        code, output = run(self, "--gate", "merge", "--gate", "nope")
        self.assertEqual(code, 2, output)
        self.assertIn("no gate 'nope'", output)


class ExpiryTests(ProjectTestCase):
    """ADR-028: results about facts outside the repository count for a limited time."""

    start = FreshnessTests.start
    OUTSIDE = {"affected_by": [], "valid_for_days": 30, "settled_by": "The water supplier"}

    def setUp(self):
        super().setUp()
        self.start()

    def report(self, *results, as_of="2026-12-27", payload=OUTSIDE, problems=(), gates=()):
        """Check results of C-1, which tests AC-1 of F-1. They ran on 2026-12-24, unless they say otherwise."""
        link = {"type": "verified_by", "target": "C-1", "criteria": ["AC-1"]}
        checked = {**ResultTests.CHECK, "payload": {**ResultTests.CHECK["payload"], **payload}}
        self.write({
            "specs.json": json.dumps([checked, {**ResultTests.FEATURE, "relationships": [link]}]),
            "results.json": json.dumps([
                {**RESULT, "id": f"T-{n}", "commit": self.tested, "state": "passed", **result} for n, result in enumerate(results, 1)
            ]),
        })
        config = {**ResultTests.CONFIG, "gates": {"launch": [{"in": ["specs"]}]}}
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(config)})
        report = check(self.root, config, gates=gates, as_of=date.fromisoformat(as_of) if as_of else None)
        self.assertEqual(sorted(f.code for f in report.errors | report.warnings), sorted(problems))
        return report

    def criterion(self, *results, **options):
        """The status of AC-1, and what explains it."""
        line = next(line for line in self.report(*(results or [{}]), **options).coverage if line.startswith("    AC-1"))
        return re.split("  +", line.strip())[1:]

    def assertExpired(self, day, *results, state="passed", **options):
        self.assertEqual(self.criterion(*results, **options), [
            "out of date", f"C-1: T-1 {state}, but is out of date, because it counted through {day}"])

    def assertCounts(self, day, *results, **options):
        self.assertEqual(self.criterion(*results, **options), ["passing", f"C-1: T-1 passed, and counts through {day}"])

    def assertUnknown(self, reason, *results, **options):
        self.assertEqual(self.criterion(*results, **options), [
            "out of date", f"C-1: T-1 passed, but is not known to be current, because {reason}"])

    def test_a_result_counts_through_its_last_day(self):
        self.assertCounts("2027-01-23", as_of="2027-01-23")
        self.assertExpired("2027-01-23", as_of="2027-01-24")

    def test_the_summary_says_why_a_check_has_no_current_result(self):
        self.assertIn("C-1 has no current result: T-1 is out of date, because it counted through 2027-01-23",
                      self.report({}, as_of="2027-01-24").summary)

    def test_days_are_counted_in_utc(self):
        self.assertCounts("2027-01-24", {"ran_at": "2026-12-24T23:30:00-05:00"})
        self.assertCounts("2027-01-22", {"ran_at": "2026-12-24T01:00:00+09:00"})

    def test_a_gate_closes_when_a_result_expires(self):
        self.report({}, gates=["launch"])
        report = self.report({}, gates=["launch"], as_of="2027-02-01", problems=["gate"])
        self.assertIn("F-1#AC-1 is out of date, which the gate 'launch' blocks", next(iter(report.errors)).message)

    def test_a_result_can_end_sooner_but_not_later(self):
        self.assertCounts("2026-12-31", {"valid_until": "2026-12-31"}, as_of="2026-12-31")
        self.assertExpired("2026-12-31", {"valid_until": "2026-12-31"}, as_of="2027-01-01")
        self.assertExpired("2027-01-23", {"valid_until": "2028-01-01"}, as_of="2027-01-24")

    def test_a_result_can_end_without_a_limit_in_the_check(self):
        inside = {"affected_by": ["src"]}
        self.assertCounts("2026-12-31", {"valid_until": "2026-12-31"}, payload=inside)
        self.assertExpired("2026-12-31", {"valid_until": "2026-12-31"}, payload=inside, as_of="2027-01-01")

    def test_results_without_a_limit_never_expire(self):
        inside = {"affected_by": ["src"]}
        self.assertEqual(self.criterion(payload=inside, as_of="2099-01-01"), ["passing", "C-1: T-1 passed"])
        self.assertEqual(self.criterion({"ran_at": "2098-01-01"}, payload=inside), ["passing", "C-1: T-1 passed"])

    def test_files_and_time_both_count(self):
        both = {"affected_by": ["src"], "valid_for_days": 30}
        self.assertCounts("2027-01-23", payload=both)
        self.assertExpired("2027-01-23", payload=both, as_of="2027-01-24")
        self.write({"src/a.py": "2"})
        self.commit()
        for day in ("2026-12-27", "2027-01-24"):
            self.assertEqual(self.criterion(payload=both, as_of=day), [
                "out of date", "C-1: T-1 passed, but is out of date, because src/a.py changed"])

    def test_an_expired_result_is_out_of_date_even_if_files_cannot_be_compared(self):
        self.assertExpired("2027-01-23", {"commit": "0" * 40}, payload={"affected_by": ["src"], "valid_for_days": 30}, as_of="2027-01-24")

    def test_no_files_are_compared_for_an_outside_fact(self):
        self.write({"src/a.py": "2"})
        self.commit()
        self.assertCounts("2027-01-23")
        self.assertCounts("2027-01-23", {"commit": "0" * 40})

    def test_a_missing_list_of_files_is_still_not_known(self):
        self.assertUnknown("C-1 has no 'affected_by'", payload={"valid_for_days": 30, "settled_by": "The supplier"})

    def test_an_empty_list_of_files_needs_a_limit(self):
        self.assertUnknown("C-1 has no 'affected_by'", payload={"affected_by": [], "settled_by": "x"}, problems=["schema"])

    def test_failures_expire_too(self):
        self.assertEqual(self.criterion({"state": "failed"}), ["failing", "C-1: T-1 failed"])
        self.assertExpired("2027-01-23", {"state": "failed"}, state="failed", as_of="2027-01-24")

    def test_a_new_result_takes_over(self):
        self.assertEqual(self.criterion({}, {"ran_at": "2027-01-20"}, as_of="2027-02-01"),
                         ["passing", "C-1: T-2 passed, and counts through 2027-02-19"])

    def test_a_result_from_the_future_is_not_known(self):
        self.assertCounts("2027-01-27", {"ran_at": "2026-12-28"})  # already tomorrow in some places
        self.assertUnknown("its date, 2026-12-29, is after 2026-12-27", {"ran_at": "2026-12-29"})
        self.assertUnknown("its date, 2026-12-29, is after 2026-12-27",
                           {"ran_at": "2026-12-29", "valid_until": "2027-01-01"}, payload={"affected_by": ["src"]})

    def test_a_result_cannot_end_before_it_ran(self):
        for result, problems in (
            ({"valid_until": "2026-12-23"}, ["bad-date"]), ({"valid_until": "2026-12-24"}, []),
            ({"valid_until": "2026-12-24", "ran_at": "2026-12-24T23:30:00-05:00"}, []),  # the same day where it ran
        ):
            with self.subTest(result):
                report = self.report(result, problems=problems)
                self.assertEqual([f.message for f in report.errors],
                                 ["'valid_until' is 2026-12-23, before it ran on 2026-12-24"] if problems else [])

    def test_a_whole_number_can_be_written_with_a_decimal_point(self):
        """JSON Schema counts 30.0 as an integer."""
        self.assertCounts("2027-01-23", payload={**self.OUTSIDE, "valid_for_days": 30.0})
        self.assertExpired("2027-01-23", payload={**self.OUTSIDE, "valid_for_days": 30.0}, as_of="2027-01-24")

    def test_malformed_values_never_make_a_result_current(self):
        for value in ("30", 0, -1, True, 1.5, None, [], 10**30, float("inf"), float("nan")):
            with self.subTest(valid_for_days=value):
                self.assertUnknown("the 'valid_for_days' of C-1 could not be used",
                                   payload={"affected_by": ["src"], "valid_for_days": value},
                                   problems=["schema"] * (2 if value == float("inf") else 1))  # not whole, and too large
        for value in ("2027-02-30", "2027-03-01T00:00:00Z", "soon", 30, None, []):
            with self.subTest(valid_until=value):
                self.assertUnknown("its 'valid_until' could not be used", {"valid_until": value}, problems=["schema"])
        for value in ("yesterday", 20261224, "2999-02-30"):
            with self.subTest(ran_at=value):
                self.assertUnknown("its 'ran_at' could not be used", {"ran_at": value, "valid_until": "2027-03-01"}, problems=["schema"])

    def test_the_last_dates_that_exist(self):
        self.assertCounts("9999-12-31", {"ran_at": "9999-12-20"}, as_of="9999-12-31")

    def test_today_is_used_by_default(self):
        today = datetime.now(timezone.utc).date()
        recent, old = (str(today - timedelta(days)) for days in (5, 40))
        self.assertEqual(self.criterion({"ran_at": recent}, as_of=None)[0], "passing")
        self.assertEqual(self.criterion({"ran_at": old}, as_of=None)[0], "out of date")
        self.assertEqual([line for line in self.report({}, as_of=None).summary if "as of" in line], [])

    def test_the_option(self):
        self.report({})
        run = CommandTests.run_main
        code, output = run(self, "--strict", "--gate", "launch", "--as-of", "2027-01-23")
        self.assertEqual(code, 0, output)
        self.assertIn("expiry judged as of 2027-01-23, as asked", output)
        self.assertEqual(run(self, "--strict", "--gate", "launch", "--as-of", "2027-01-24")[0], 1)
        for value in ("tomorrow", "2027-02-30", "20270101", "2027-W01-1", ""):
            with self.subTest(value):
                code, output = run(self, "--as-of", value)
                self.assertEqual(code, 2, output)
                self.assertIn("--as-of needs a date such as 2027-03-01", output)


class CodeTests(ProjectTestCase):
    """ADR-025: which files of code no record mentions."""

    def feature(self, *targets, identifier="F-1", kind="implemented_by", confidence=None, **fields):
        extra = {"confidence": confidence} if confidence else {}
        return {"kind": "feature", "id": identifier, "status": "implemented", "title": "t", "payload": {},
                "relationships": [{"type": kind, "target": target, **extra} for target in targets], **fields}

    def start(self, *records, code=None, more=None, folder="."):
        """Commit three files of code and these records on main, then switch to a branch."""
        self.folder = self.root / folder
        self.records = {"files": ["specs.json"], "id": {"field": "id", "pattern": r"F-\d"}, "schema": "document-envelope"}
        self.settings = {"version": "0.1", "sets": {"specs": self.records, **(more or {})}, "code": code or {"files": ["src/**/*.py"]}}
        self.save({"src/a.py": "1", "src/deep/b.py": "1", "src/deep/c.py": "1", "docs/d.md": "1", "specs.json": json.dumps(records)})
        self.git("init", "-q", "-b", "main")
        self.commit()
        self.git("switch", "-q", "-c", "work")

    def save(self, files):
        self.write({f"{self.folder.relative_to(self.root).as_posix()}/{name}": text for name, text in files.items()})

    def lines(self, since=None, problems=()):
        """The part of the report about code; its counts must be in the summary as well."""
        report = check(self.folder, self.settings, since)
        self.assertEqual(sorted(f.code for f in report.errors | report.warnings), sorted(problems))
        self.summary = [line for line in report.summary if line.startswith("code: ")]
        start = next((n for n, line in enumerate(report.coverage) if re.match("Code|Changed code", line)), None)
        return [] if start is None else report.coverage[start:]

    def test_files_that_no_record_names(self):
        self.start(self.feature("src/a.py"))
        self.assertEqual(self.lines(), ["Code: 2 of 3 files not linked", "  src/deep/b.py", "  src/deep/c.py"])
        self.assertEqual(self.summary, ["code: 3 files, 2 not linked"])

    def test_without_the_setting_nothing_is_reported(self):
        self.start(self.feature())
        del self.settings["code"]
        self.assertEqual((self.lines(), self.summary), ([], []))
        self.assertEqual((self.lines("main"), self.summary), ([], []))

    def test_links_that_count(self):
        self.start()
        for targets, options, missing in (
            (["src"], {}, 3),  # not a path: it has no slash
            (["src/"], {}, 0), (["./src"], {}, 0), (["src/deep"], {}, 1), (["src/dee"], {}, 3), (["src/deep/b.py"], {}, 2),
            (["src/deep"], {"kind": "verified_by"}, 1), (["src/deep"], {"kind": "supported_by"}, 3),
            (["src/a.py", "src/deep"], {}, 0), (["https://example.com/src"], {}, 3), (["src/a.py#L1"], {}, 2),
            (["src/a.py"], {"lifecycle": "withdrawn", "lifecycle_reason": "x"}, 3),
        ):
            with self.subTest(targets=targets, **options):
                self.save({"specs.json": json.dumps([self.feature(*targets, **options)])})
                report = check(self.folder, self.settings)
                self.assertIn(f"code: 3 files, {missing} not linked", report.summary)

    def test_uncertain_links_are_shown_but_not_counted(self):
        self.start(self.feature("src/deep/b.py", confidence="inferred"), self.feature("src/deep", identifier="F-2", confidence="unknown"),
                   self.feature("src/a.py", identifier="F-3", confidence="uncertain"), self.feature("src/a.py", identifier="F-4"))
        self.assertEqual(self.lines(), [
            "Code: 2 of 3 files not linked", "  src/deep/b.py  not counted: F-1 (inferred), F-2 (unknown)",
            "  src/deep/c.py  not counted: F-2 (unknown)",
        ])
        both = self.feature("src/deep/b.py")
        both["relationships"].append({"type": "implemented_by", "target": "src/deep", "confidence": "inferred"})
        self.save({"specs.json": json.dumps([both, self.feature("src/a.py", identifier="F-2", confidence="inferred")]), "src/a.py": "2", "src/deep/b.py": "2"})
        self.assertEqual(self.lines(), [
            "Code: 2 of 3 files not linked", "  src/a.py  not counted: F-2 (inferred)", "  src/deep/c.py  not counted: F-1 (inferred)",
        ])
        self.commit()
        self.assertEqual(self.lines("main"),
                         ["Changed code: 1 of 2 files not linked", "  src/a.py  not counted: F-2 (inferred)", "  F-1  1 changed file"])

    def test_a_link_without_a_file_name_covers_nothing(self):
        self.start(self.feature("#src/a"))
        self.assertIn("code: 3 files, 3 not linked", check(self.folder, self.settings).summary)

    def test_it_fails_to_run_when_the_changes_cannot_be_listed(self):
        self.start(self.feature())
        with mock.patch("ai_spec_check.checker.changed_files", side_effect=HistoryError("gone")):
            with self.assertRaisesRegex(ConfigError, "cannot list the changed files: gone"):
                check(self.folder, self.settings, "main")

    def test_only_changed_files_are_listed(self):
        self.start(self.feature("src/a.py"), self.feature("src/a.py", "src/deep/c.py", identifier="F-2"), self.feature("docs/d.md", identifier="F-3"))
        self.assertEqual(self.lines("main"), ["Changed code: none"])
        self.assertEqual(self.summary, ["code: 3 files, 1 not linked", "code: 0 files changed, 0 not linked"])
        self.save({"src/a.py": "2", "src/new.py": "1", "src/deep/c.py": "2", "docs/d.md": "2"})
        self.assertEqual(self.lines("main"), ["Changed code: none"])  # not committed yet
        self.commit()
        self.assertEqual(self.lines("main"), [
            "Changed code: 1 of 3 files not linked", "  src/new.py", "  F-1  1 changed file", "  F-2  2 changed files",
        ])
        self.assertEqual(self.summary, ["code: 4 files, 2 not linked", "code: 3 files changed, 1 not linked"])

    def test_changes_on_main_are_not_part_of_the_branch(self):
        self.start(self.feature())
        self.git("switch", "-q", "main")
        self.save({"src/a.py": "2"})
        self.commit()
        self.git("switch", "-q", "work")
        self.assertEqual(self.lines("main"), ["Changed code: none"])

    def test_renamed_and_deleted_files(self):
        self.start(self.feature())
        self.git("mv", "src/a.py", "src/z.py")
        self.git("rm", "-q", "src/deep/b.py")
        self.commit()
        self.assertEqual(self.lines("main"), ["Changed code: 1 of 1 files not linked", "  src/z.py"])

    def test_excluded_files_are_left_out(self):
        self.start(self.feature(), code={"files": ["src/**/*.py"], "exclude": ["src/deep/*"]})
        self.save({"src/a.py": "2", "src/deep/b.py": "2"})
        self.commit()
        self.assertEqual(self.lines("main"), ["Changed code: 1 of 1 files not linked", "  src/a.py"])

    def test_a_pattern_that_matches_nothing_is_a_problem(self):
        self.start(self.feature(), code={"files": ["scr/**/*.py"]})
        self.assertEqual(self.lines(problems=["no-files"]), ["Code: 0 of 0 files not linked"])

    def test_a_project_in_a_folder_of_the_repository(self):
        self.start(self.feature("src/deep"), folder="app")
        self.save({"src/a.py": "2", "src/deep/b.py": "2"})
        self.write({"src/other.py": "1"})
        self.commit()
        self.assertEqual(self.lines("main"), ["Changed code: 1 of 2 files not linked", "  src/a.py", "  F-1  1 changed file"])

    def test_records_in_another_format(self):
        rows = {"files": ["matrix.json"], "paths": [{"field": "code"}, {"field": "tests"}]}
        named = {"files": ["own.json"], "id": {"field": "id", "pattern": r"M-\d"}, "paths": [{"field": "code"}]}
        self.start(code={"files": ["src/**/*.py"], "linked_by": [{"in": "rows", "field": "code"}, {"in": "named", "field": "code"}]},
                   more={"rows": rows, "named": named})
        del self.settings["sets"]["specs"]
        self.save({
            "matrix.json": json.dumps([{"code": ["src/deep/"], "tests": ["src/a.py"]}, {"code": ["src/deep/b.py#x"], "tests": ["src/a.py"]}]),
            "own.json": json.dumps([{"id": "M-1", "code": ["src/deep/b.py"]}]), "src/a.py": "2", "src/deep/b.py": "2",
        })
        self.commit()
        self.assertEqual(self.lines("main", ["unchecked"]), [
            "Changed code: 1 of 2 files not linked", "  src/a.py",
            "  M-1  1 changed file", "  matrix.json [0]  1 changed file", "  matrix.json [1]  1 changed file",
        ])

    def test_a_field_can_name_records_without_an_id(self):
        rows = {"files": ["matrix.json"], "paths": [{"field": "code"}], "references": [{"field": "feature", "to": ["specs"]}]}
        self.start(self.feature(), self.feature(identifier="F-2"), more={"rows": rows},
                   code={"files": ["src/**/*.py"], "linked_by": [{"in": "rows", "field": "code", "name": "feature"}]})
        self.save({"src/a.py": "2", "src/deep/b.py": "2", "matrix.json": json.dumps([
            {"feature": "F-1", "code": ["src/a.py"]}, {"feature": "F-1", "code": ["src/a.py", "src/deep"]},
            {"feature": ["F-2", "F-1"], "code": ["src/deep/b.py"]}, {"code": ["src/deep/b.py"]},
        ])})
        self.commit()
        self.assertEqual(self.lines("main"), [
            "Changed code: 0 of 2 files not linked", "  F-1  2 changed files", "  F-2  1 changed file", "  matrix.json [3]  1 changed file",
        ])

    def test_names_are_split_like_other_references(self):
        name = {"field": "feature", "to": ["specs"], "separator": ",", "none": ["-"]}
        rows = {"files": ["matrix.json"], "paths": [{"field": "code"}], "references": [name]}
        self.start(self.feature(version="1"), self.feature(identifier="F-2"), more={"rows": rows},
                   code={"files": ["src/**/*.py"], "linked_by": [{"in": "rows", "field": "code", "name": "feature"}]})
        self.save({"src/a.py": "2", "src/deep/b.py": "2", "matrix.json": json.dumps([
            {"feature": "F-1, F-2", "code": ["src/a.py"]}, {"feature": "F-1@1", "code": ["src/deep/b.py"]}, {"feature": "-", "code": ["src/a.py"]},
        ])})
        self.commit()
        self.assertEqual(self.lines("main")[1:], ["  F-1  2 changed files", "  F-2  1 changed file", "  matrix.json [2]  1 changed file"])

    def test_a_changed_link_counts_as_the_file_it_points_to(self):
        self.start(self.feature())
        (self.root / "src/link.py").symlink_to("a.py")
        (self.root / "src/loop.py").symlink_to("loop.py")
        self.commit()
        self.assertEqual(self.lines("main"), ["Changed code: 1 of 1 files not linked", "  src/a.py"])

    def test_it_never_changes_the_exit_code(self):
        self.start(self.feature())
        self.save({"src/a.py": "2", ".ai-spec/checker.yaml": yaml.safe_dump(self.settings)})
        self.commit()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main([str(self.folder), "--strict", "--report", "--since", "main"])
        self.assertEqual(code, 0)
        self.assertIn("\n  Changed code: 1 of 1 files not linked\n    src/a.py\n", output.getvalue())


class RemovedLinkTests(ProjectTestCase):
    """ADR-029: links that a change removes, and links in doubt in a project's own format."""

    start, spec, check_record = FreshnessTests.start, CoverageTests.spec, CoverageTests.check_record
    LINK, CODE = CoverageTests.LINK, CoverageTests.CODE
    ROWS = {"files": ["matrix.json"], "paths": [{"field": "code"}, {"field": "tests"}], "references": [{"field": "feature", "to": ["specs"]}]}

    def setUp(self):
        super().setUp()
        self.start()
        self.settings = copy.deepcopy(ResultTests.CONFIG)
        self.settings["sets"]["specs"]["id"]["pattern"] = r"[CFR]-\d"
        self.settings["gates"] = {"merge": [{"in": ["specs"], "blocks": ["failing", "unsettled"]}]}

    def save(self, *specs, results=(), files=None):
        self.write({"specs.json": json.dumps(specs), ".ai-spec/checker.yaml": yaml.safe_dump(self.settings), **(files or {}),
                    "results.json": json.dumps([{**RESULT, "id": f"T-{n}", "commit": self.tested, "state": "passed", **result}
                                                for n, result in enumerate(results, 1)])})

    def branch(self):
        self.commit()
        self.git("switch", "-q", "-c", "work")

    def check(self, problems=(), gates=(), since="main"):
        self.commit()
        report = check(self.root, self.settings, since, self.root / ".ai-spec/checker.yaml", gates)
        self.assertEqual(sorted(f.code for f in report.errors | report.warnings if f.code != "empty-set"), sorted(problems), report.errors)
        return report

    def removed(self, **options):
        """The part of the report about removed links; the summary must have the same count."""
        report = self.check(**options)
        lines = report.coverage[next(n for n, line in enumerate(report.coverage) if line.startswith("Removed links")):]
        lines = lines[:next((n for n, line in enumerate(lines) if n and not line.startswith(" ")), None)]
        self.assertIn(f"history: {len(lines) - 1} link{'' if len(lines) == 2 else 's'} removed", report.summary)
        self.assertEqual(lines[0], f"Removed links: {len(lines) - 1 or 'none'}")
        return [re.sub(r"  +", "  ", line.strip()) for line in lines[1:]]

    def change(self, before, after, **options):
        """What the report lists when the links of F-1 change like this."""
        rules = [self.check_record(), self.spec("R-1", kind="rule", criteria=())]
        self.git("switch", "-q", "main")
        self.git("branch", "-q", "-D", "work") if self.git("branch", "--list", "work") else None
        self.save(self.spec("F-1", *before, criteria=("AC-1", "AC-2")), *rules)
        self.branch()
        self.save(self.spec("F-1", *after, criteria=("AC-1", "AC-2")), *rules)
        return self.removed(**options)

    def test_removed_links_are_listed(self):
        cover = {"type": "constrained_by", "target": "R-1", "criteria": ["AC-1"]}
        needs = {"type": "satisfies", "target": "R-1"}
        other = {"type": "supported_by", "target": "docs/c.md"}
        self.assertEqual(self.change([self.LINK, self.CODE, cover, needs, other], []), [
            "F-1#AC-1  implemented_by src/a.py", "F-1#AC-1  verified_by C-1",
            "F-1#AC-1  constrained_by R-1", "F-1  satisfies R-1",
        ])
        self.assertEqual(self.change([self.LINK, self.CODE], [self.CODE, self.LINK, cover]), [])

    def test_a_record_of_another_project_is_another_target(self):
        cover = {"type": "constrained_by", "target": "acme:R-1", "criteria": ["AC-1"]}
        self.assertEqual(self.change([cover], [{**cover, "target": "R-1"}]), ["F-1#AC-1  constrained_by acme:R-1"])

    def test_each_criterion_counts(self):
        both = {**self.LINK, "criteria": ["AC-1", "AC-2"]}
        plain = {"type": "verified_by", "target": "C-1"}
        for before, after, expected in (
            (both, self.LINK, ["F-1#AC-2  verified_by C-1"]),
            (self.LINK, both, []),
            (both, plain, ["F-1#AC-1  verified_by C-1", "F-1#AC-2  verified_by C-1"]),
            (plain, self.LINK, []),
        ):
            with self.subTest(before=before, after=after):
                self.assertEqual(self.change([before], [after]), expected)

    def test_a_link_that_is_now_in_doubt_counts_as_removed(self):
        for doubt in ("inferred", "uncertain", "unknown"):
            with self.subTest(doubt):
                doubtful = {**self.LINK, "confidence": doubt}
                self.assertEqual(self.change([self.LINK], [doubtful]), [f"F-1#AC-1  verified_by C-1 (now {doubt})"])
                self.assertEqual(self.change([doubtful], []), [], "it did not count before")
                self.assertEqual(self.change([doubtful], [self.LINK]), [])

    def test_the_same_target_can_be_written_in_other_ways(self):
        def code(target): return {**self.CODE, "target": target}
        for before, after, expected in (
            ("src/a.py", "./src/a.py", []), ("src/deep", "src/deep/", []), ("src/deep/b.py", "src/deep", []), ("src/deep/b.py", "./", []),
            ("src/deep", "src/deep/b.py", ["F-1#AC-1  implemented_by src/deep"]), ("src/a.py", "src/deep", ["F-1#AC-1  implemented_by src/a.py"]),
            ("src/a.py#x", "src/a.py", []), ("src/deep/b.py", "src/dee/", ["F-1#AC-1  implemented_by src/deep/b.py"]),
        ):
            self.write({"src/dee/x.py": "1"})
            with self.subTest(before=before, after=after):
                self.assertEqual(self.change([code(before)], [code(after)]), expected)
        doubtful = {**code("src/a.py"), "confidence": "inferred"}
        self.assertEqual(self.change([code("src/a.py")], [doubtful, code("src/")]), [], "one link that counts is enough")
        self.assertEqual(self.change([self.LINK], [{**self.LINK, "target": "C-1@1"}]), [])
        cover = {"type": "constrained_by", "target": "R-1", "criteria": ["AC-1"]}
        rules = [self.spec("R-1", kind="rule")]
        for before, after in ((cover, {**cover, "target": "R-1#AC-1"}), ({**cover, "target": "R-1@1#AC-1"}, cover)):
            with self.subTest(before=before, after=after):
                self.git("switch", "-q", "main")
                self.git("branch", "-q", "-D", "work")
                self.save(self.spec("F-1", before), *rules)
                self.branch()
                self.save(self.spec("F-1", after), *rules)
                self.assertEqual(self.removed(), [], "it is still a link to the same record")

    def test_web_addresses_are_kept_as_written(self):
        def code(target): return {**self.CODE, "target": target}
        page = "https://example.com/a/b"
        self.assertEqual(self.change([code(page)], []), [f"F-1#AC-1  implemented_by {page}"])
        self.assertEqual(self.change([code(page)], [code(page)], problems=["unchecked"]), [])
        for other in ("https://example.com/a", "./"):
            with self.subTest(other):
                problems = ["unchecked"] if "example" in other else []
                self.assertEqual(self.change([code(page)], [code(other)], problems=problems), [f"F-1#AC-1  implemented_by {page}"])

    def test_a_link_through_a_symbolic_link_is_another_way_to_name_a_file(self):
        """Only the names are compared, so this is listed. A gate is not affected, because a check is named by its ID."""
        (self.root / "src/link.py").symlink_to("a.py")
        self.assertEqual(self.change([{**self.CODE, "target": "src/link.py"}], [self.CODE]), ["F-1#AC-1  implemented_by src/link.py"])

    def test_records_that_are_gone_or_retired(self):
        self.save(self.spec("F-1", self.CODE), self.spec("F-2", self.CODE), self.spec("F-3", self.CODE, lifecycle="withdrawn", lifecycle_reason="x"))
        self.branch()
        self.save(self.spec("F-1", lifecycle="withdrawn", lifecycle_reason="x"))
        self.assertEqual(self.removed(), ["F-2#AC-1  implemented_by src/a.py"])

    def test_records_that_cannot_be_read_now(self):
        self.save(self.spec("F-1", self.CODE))
        self.branch()
        self.save(self.spec("F-1", schema_version="9.9"))
        self.assertEqual(self.removed(problems=["unsupported-version"]), [])
        self.write({"specs.json": "{"})
        self.assertEqual(self.removed(problems=["unreadable"]), [])

    def test_only_with_an_earlier_commit(self):
        self.save(self.spec("F-1", self.CODE))
        self.commit()
        report = check(self.root, self.settings)
        self.assertNotIn("removed", " ".join(report.summary).lower())
        self.assertNotIn("Removed", " ".join(report.coverage))

    def judged(self, *after, results=({"state": "failed"},), before=None, checks=None, problems=(), blocks=None):
        """The status of AC-1 of F-1 after its links changed to these, and what the gate blocks."""
        checks = [self.check_record(), self.check_record("C-2")] if checks is None else checks
        if blocks:
            self.settings["gates"]["merge"][0]["blocks"] = blocks
        self.save(self.spec("F-1", *(before or [self.LINK, self.CODE])), self.check_record(), self.check_record("C-2"), results=results)
        self.branch()
        self.save(self.spec("F-1", *after), *checks, results=results)
        report = self.check([*problems], gates=["merge"])
        blocked = [f.message for f in report.errors if f.code == "gate"]
        lines = report.coverage[2:next(n for n, line in enumerate(report.coverage) if line.startswith("Removed"))]
        return [re.sub(r"  +", "  ", line.strip()) for line in lines], blocked

    def test_removing_the_link_to_a_failing_check_does_not_open_a_gate(self):
        self.assertEqual(self.judged(self.CODE, problems=["gate"]), (
            ["AC-1  failing  C-1: T-1 failed (this change removes the link)"],
            ["F-1#AC-1 is failing, which the gate 'merge' blocks: C-1: T-1 failed (this change removes the link)"]))

    def test_nor_does_marking_it_as_doubtful(self):
        lines, blocked = self.judged(self.CODE, {**self.LINK, "confidence": "inferred"}, problems=["gate"])
        self.assertEqual((lines, len(blocked)), (["AC-1  failing  C-1: T-1 failed (this change removes the link)"], 1))

    def test_nor_does_a_passing_check_in_its_place(self):
        other = {**self.LINK, "target": "C-2"}
        lines, blocked = self.judged(self.CODE, other, results=[{"state": "failed"}, {"check": "C-2@1"}], problems=["gate"])
        self.assertEqual(lines, ["AC-1  failing  C-2: T-2 passed", "C-1: T-1 failed (this change removes the link)"])
        self.assertEqual(len(blocked), 1)

    def test_a_kept_link_does_not_hide_a_worse_check(self):
        old = {"uncommitted": "A new test."}
        lines, blocked = self.judged(self.CODE, {**self.LINK, "target": "C-2"}, problems=["gate"],
                                     results=[old, {"check": "C-2@1", "state": "failed"}])
        self.assertEqual(lines[0], "AC-1  failing  C-2: T-2 failed")
        self.assertIn("F-1#AC-1 is failing", blocked[0])

    def test_a_link_to_a_criterion_of_the_check_is_a_link_to_the_check(self):
        checks = [{**self.check_record(), "criteria": [{"id": "QA", "statement": "Holds."}]}, self.check_record("C-2")]
        precise = {**self.LINK, "target": "C-1#QA"}
        for before, after, lines in (
            (precise, [], ["AC-1  failing  C-1: T-1 failed (this change removes the link)"]),
            (self.LINK, [precise], ["AC-1  failing  C-1: T-1 failed"]),
            (precise, [self.LINK], ["AC-1  failing  C-1: T-1 failed"]),
            (self.LINK, [{**self.LINK, "target": "C-1@1#QA"}], ["AC-1  failing  C-1: T-1 failed"]),
        ):
            with self.subTest(before=before, after=after):
                self.save(self.spec("F-1", before, self.CODE), *checks, results=[{"state": "failed"}])
                self.branch()
                self.save(self.spec("F-1", *after, self.CODE), *checks, results=[{"state": "failed"}])
                report = self.check(["gate"], gates=["merge"])
                self.assertEqual([re.sub(r"  +", "  ", line.strip()) for line in report.coverage if "T-1" in line], lines)
                self.assertIn("Removed links: none" if after else "Removed links: 1", report.coverage)
                self.git("switch", "-q", "main")
                self.git("branch", "-q", "-D", "work")

    def test_a_path_does_not_replace_a_record_with_the_same_name(self):
        self.write({"C-1": "A file.", "src/x.py": "1"})
        for target in ("./", "./C-1"):
            with self.subTest(target):
                self.assertEqual(self.change([self.LINK], [{**self.LINK, "target": target}]), ["F-1#AC-1  verified_by C-1"])
                self.assertEqual(self.change([{**self.LINK, "target": target}], [self.LINK]), [f"F-1#AC-1  verified_by {target}"])
        self.assertEqual(self.change([{**self.CODE, "target": "./C-1"}], [{**self.CODE, "target": "./"}]), [])
        self.assertEqual(self.change([self.CODE], [{**self.CODE, "target": "./src"}]), [])
        self.assertEqual(self.change([self.CODE], [{**self.CODE, "target": "src"}], problems=["bad-target"]), ["F-1#AC-1  implemented_by src/a.py"])
        self.assertEqual(self.change([{**self.CODE, "target": "./src"}], [{**self.CODE, "target": "src/"}]), [])

    def test_only_the_same_criterion_of_the_same_record_is_kept(self):
        cover = {"type": "satisfies", "target": "C-1", "criteria": ["AC-2"]}  # not a link to a check, although it names one
        self.save(self.spec("F-1", self.LINK, cover, criteria=("AC-1", "AC-2")), self.spec("F-2"), self.check_record())
        self.branch()
        results = [{"state": "failed", "specifications": [name]} for name in ("F-1@1#AC-1", "F-1@1#AC-2", "F-2@1#AC-1")]
        self.save(self.spec("F-1", criteria=("AC-1", "AC-2")), self.spec("F-2"), self.check_record(), results=results)
        self.assertIn("specs: 3 criteria: 1 failing, 2 not linked", self.check().summary)

    def test_moving_the_link_to_another_criterion_does_not_open_a_gate(self):
        both = ("AC-1", "AC-2")
        self.save(self.spec("F-1", self.LINK, criteria=both), self.check_record(), results=[{"state": "failed"}])
        self.branch()
        self.save(self.spec("F-1", {**self.LINK, "criteria": ["AC-2"]}, criteria=both), self.check_record(), results=[{"state": "failed"}])
        self.assertIn("specs: 2 criteria: 1 failing, 1 not run", self.check(["gate"], gates=["merge"]).summary)

    def test_a_retired_check_may_be_replaced(self):
        retired = self.check_record(lifecycle="withdrawn", lifecycle_reason="Replaced by C-2.")
        results = [{"state": "failed"}, {"check": "C-2@1"}]
        lines, blocked = self.judged(self.CODE, {**self.LINK, "target": "C-2"}, results=results, checks=[retired, self.check_record("C-2")])
        self.assertEqual((lines[0], blocked), ("AC-1  passing  C-2: T-2 passed", []))

    def test_a_removed_link_never_improves_the_status(self):
        lines, blocked = self.judged(self.CODE, results=[{}])
        self.assertEqual((lines, blocked), (["AC-1  not linked  not counted: T-1 passed (C-1 is not linked)"], []))

    def test_a_removed_link_without_a_result_changes_nothing(self):
        lines, _ = self.judged(self.CODE, results=[{"check": "C-2@1"}])
        self.assertEqual(lines, ["AC-1  not linked  not counted: T-1 passed (C-2 is not linked)"])

    def test_a_gate_also_sees_the_status_without_the_removed_link(self):
        """Otherwise a removed link with an old result would hide that nothing is linked any more."""
        old = {"uncommitted": "A new test."}
        lines, blocked = self.judged(self.CODE, results=[old], blocks=["failing", "not linked"], problems=["gate"])
        self.assertTrue(lines[0].startswith("AC-1  out of date  C-1: T-1 passed, but is not known to be current"), lines)
        self.assertEqual(len(blocked), 1)
        self.assertTrue(blocked[0].startswith("F-1#AC-1 is not linked, which the gate 'merge' blocks"), blocked)

    def test_a_rule_sees_the_same_status(self):
        cover = {"type": "constrained_by", "target": "R-1", "criteria": ["AC-1"]}
        rule = self.spec("R-1", kind="rule", criteria=())
        self.save(self.spec("F-1", self.LINK, cover), self.check_record(), rule, results=[{"state": "failed"}])
        self.branch()
        self.save(self.spec("F-1", cover), self.check_record(), rule, results=[{"state": "failed"}])
        self.assertIn("  R-1  1 criterion: 1 failing", self.check().coverage)

    def test_after_the_merge_the_link_is_gone(self):
        self.save(self.spec("F-1", self.LINK), self.check_record(), results=[{"state": "failed"}])
        self.commit()
        self.save(self.spec("F-1"), self.check_record(), results=[{"state": "failed"}])
        self.commit()
        self.assertIn("specs: 1 criteria: 1 not linked", self.check(gates=["merge"]).summary)

    def rows(self, before, after, link=None, problems=(), files=None):
        """What the report lists when a matrix in the project's own format changes like this."""
        self.settings["sets"]["rows"] = copy.deepcopy(self.ROWS)
        self.settings["code"] = {"files": ["src/**/*.py"], "linked_by": [
            {"in": "rows", "field": field, "name": "feature", **(link or {})} for field in ("code", "tests")]}
        features = [self.spec("F-1", criteria=()), self.spec("F-2", criteria=())]
        self.save(*features, files={"matrix.json": json.dumps(before)})
        self.branch()
        self.save(*features, files={"matrix.json": after if isinstance(after, str) else json.dumps(after), **(files or {})})
        return self.removed(problems=problems)

    def test_links_in_another_format(self):
        before = [{"feature": "F-1", "code": ["src/a.py", "src/deep/b.py"], "tests": ["docs/c.md"]}, {"feature": "F-2", "code": ["src/"], "tests": ["docs/c.md"]}]
        after = [{"feature": "F-2", "code": ["src"], "tests": ["src/a.py"]}, {"feature": "F-1", "code": ["src/deep"], "tests": ["docs/c.md"]}]
        self.assertEqual(self.rows(before, after), ["F-1  code: src/a.py", "F-2  tests: docs/c.md"])

    def test_rows_without_a_name_may_move(self):
        rows = [{"feature": "F-1", "code": [code], "tests": ["docs/c.md"]} for code in ("src/a.py", "src/deep/b.py")]
        self.assertEqual(self.rows(rows, rows[::-1], {"name": "feature"}), [])
        self.git("switch", "-q", "main")
        self.git("branch", "-q", "-D", "work")
        for item in self.settings["code"]["linked_by"]:
            del item["name"]
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(self.settings), "matrix.json": json.dumps(rows)})
        self.branch()
        self.write({"matrix.json": json.dumps(rows[::-1])})
        self.assertEqual(self.removed(), [])
        self.write({"matrix.json": json.dumps(rows[1:])})
        self.assertEqual(self.removed(), ["matrix.json  code: src/a.py"])

    def test_paths_with_a_base_folder(self):
        self.ROWS = {**self.ROWS, "paths": [{"field": "code", "base": "src"}, {"field": "tests", "optional": True}]}
        self.assertEqual(self.rows([{"feature": "F-1", "code": ["a.py", "deep/b.py"]}], [{"feature": "F-1", "code": ["../src/a.py"]}]),
                         ["F-1  code: src/deep/b.py"])

    def test_rows_with_a_schema_of_the_project(self):
        self.ROWS = {**self.ROWS, "schema": "schemas/matrix.schema.json"}
        self.write({"schemas/matrix.schema.json": '{"type": "object", "required": ["code"]}'})
        row = {"feature": "F-1", "code": ["src/a.py"], "tests": ["docs/c.md"]}
        self.assertEqual(self.rows([row], [{**row, "code": ["src/deep/b.py"]}]), ["F-1  code: src/a.py"])

    def test_web_addresses_in_another_format(self):
        page = "https://example.com/a"
        rows = [{"feature": "F-1", "code": [page, "src/a.py"], "tests": ["docs/c.md"]}]
        self.assertEqual(self.rows(rows, [{**rows[0], "code": ["src/a.py"]}]), [f"F-1  code: {page}"])

    def test_a_row_file_that_cannot_be_read_now(self):
        self.assertEqual(self.rows([{"feature": "F-1", "code": ["src/a.py"], "tests": ["docs/c.md"]}], "{", problems=["unreadable"]), [])

    DOUBT = {"doubt": {"field": "confidence", "values": ["inferred", "guess"]}}

    def test_a_project_can_say_which_of_its_words_mean_doubt(self):
        row = {"feature": "F-1", "code": ["src/a.py"], "tests": ["docs/c.md"]}
        lines = self.rows([{**row, "confidence": "observed"}], [{**row, "confidence": "guess"}], self.DOUBT)
        self.assertEqual(lines, ["F-1  code: src/a.py (now guess)", "F-1  tests: docs/c.md (now guess)"])
        report = check(self.root, self.settings)
        self.assertIn("  src/a.py  not counted: F-1 (guess)", report.coverage)
        self.write({"matrix.json": json.dumps([{**row, "confidence": "guess"}, {**row, "feature": "F-2", "confidence": "observed"}])})
        self.assertNotIn("src/a.py", " ".join(check(self.root, self.settings).coverage))

    def test_a_doubt_field_that_no_record_has_is_a_problem(self):
        row = {"feature": "F-1", "code": ["src/a.py"], "tests": ["docs/c.md"]}
        self.rows([row], [row], self.DOUBT, problems=["field-never-used"])

    def test_a_doubt_field_is_not_missing_if_there_are_no_records(self):
        self.assertEqual(self.rows([], [], self.DOUBT), [])

    def test_the_configuration_of_doubt_is_checked(self):
        for doubt in ({}, {"field": "confidence"}, {"field": "confidence", "values": []}, {"field": "confidence", "values": [""]}, {"values": ["x"]}, {**self.DOUBT["doubt"], "other": 1}):
            with self.subTest(doubt), self.assertRaises(ConfigError):
                self.config(lambda c, d=doubt: c.update(code={"files": ["**/*"], "linked_by": [{"in": "features", "field": "x", "doubt": d}]}))

    def test_a_setting_added_by_the_change_removes_nothing(self):
        row = {"feature": "F-1", "code": ["src/a.py"], "tests": ["docs/c.md"]}
        self.settings["sets"]["rows"] = self.ROWS
        self.save(self.spec("F-1", criteria=()), files={"matrix.json": json.dumps([row])})
        self.branch()
        self.settings["code"] = {"files": ["src/**/*.py"], "linked_by": [{"in": "rows", "field": "code"}]}
        self.save(self.spec("F-1", criteria=()), files={"matrix.json": json.dumps([row])})
        self.assertEqual(self.removed(), [])

    def test_the_earlier_configuration_decides_what_was_linked(self):
        """Its records may refer to sets that are not compared, and the setting itself may be what the change removes."""
        row = {"feature": "B-1", "code": ["src/a.py"], "tests": ["docs/c.md"]}
        self.settings["sets"]["own"] = {"files": ["own.json"], "id": {"field": "id", "pattern": r"B-\d"}}
        self.settings["sets"]["rows"] = {**self.ROWS, "references": [{"field": "feature", "to": ["own"]}]}
        self.settings["code"] = {"files": ["src/**/*.py"], "linked_by": [{"in": "rows", "field": "code", "name": "feature"}]}
        files = {"matrix.json": json.dumps([row]), "own.json": '[{"id": "B-1"}]'}
        self.save(self.spec("F-1", criteria=()), files=files)
        self.branch()
        del self.settings["code"]["linked_by"]
        self.save(self.spec("F-1", criteria=()), files=files)
        self.assertEqual(self.removed(), ["B-1  code: src/a.py"])

    def test_the_command(self):
        self.save(self.spec("F-1", self.LINK), self.check_record(), results=[{"state": "failed"}])
        self.branch()
        self.save(self.spec("F-1"), self.check_record(), results=[{"state": "failed"}])
        self.commit()
        for options, expected in (([], 0), (["--gate", "merge"], 1)):
            output = io.StringIO()
            with self.subTest(options), contextlib.redirect_stdout(output):
                code = main([str(self.root), "--strict", "--report", "--since", "main", *options])
            self.assertEqual(code, expected)
            self.assertIn("\n  Removed links: 1\n    F-1#AC-1  verified_by C-1\n", output.getvalue())


class ConfigTests(ProjectTestCase):
    def test_unusable_configurations_are_refused(self):
        def unknown_set(c): c["mentions"][0]["sets"] = ["nope"]
        def undeclared_field(c): c["coverage"][0]["field"] = "Rules"
        def bad_regex(c): c["sets"]["rules"]["id"]["pattern"] = "("
        def bad_group(c): c["numbered_sections"][0]["heading"] = "## "
        def missing_schema(c): c["sets"]["features"]["schema"] = "gone.json"
        def remote_ref(c): c["sets"]["features"]["schema"] = "remote.json"
        def unknown_code_set(c): c["code"] = {"files": ["**/*"], "linked_by": [{"in": "nope", "field": "code"}]}
        def undeclared_code_field(c): c["code"] = {"files": ["**/*"], "linked_by": [{"in": "features", "field": "nope"}]}
        def undeclared_code_name(c):
            c["sets"]["features"]["paths"] = [{"field": "code", "optional": True}]
            c["code"] = {"files": ["**/*"], "linked_by": [{"in": "features", "field": "code", "name": "nope"}]}

        for change in (unknown_set, undeclared_field, bad_regex, bad_group, missing_schema, remote_ref, unknown_code_set, undeclared_code_field, undeclared_code_name):
            with self.subTest(change.__name__), tempfile.TemporaryDirectory() as folder:
                self.root = Path(folder)
                self.write({**CASES["files"], "remote.json": '{"$ref": "https://example.com/x.json"}'})
                with self.assertRaises(ConfigError):
                    check(self.root, self.config(copy.copy(change)))

    def test_example_configurations_are_valid(self):
        examples = sorted((ROOT / "examples/checker").glob("*.yaml"))
        self.assertEqual(len(examples), 2)
        for path in examples:
            with self.subTest(path.name):
                load_config(path)


class ReadingTests(ProjectTestCase):
    """Text that GitHub or JSON Schema reads in one way is not read in another way here."""

    TABLE = "| ID | F |\n| --- | --- |\n| R-1 | {} |\n"
    SET = {"files": ["t.md"], "table": ["ID"], "id": {"field": "ID", "pattern": r"R-\d"}}

    def found(self, files, **config):
        self.write({"t.md": self.TABLE.format("a"), **files})
        report = check(self.root, {"version": "0.1", "sets": {"s": self.SET}, **config})
        return sorted((finding.code, finding.message) for finding in report.errors | report.warnings)

    def test_a_number_is_not_true_or_false(self):
        self.write({"a.yaml": "- {a: 1, b: 2}\n- {a: 0, b: 2.0}\n- {a: true, b: 2}\n"})
        sets = {"s": {"files": ["a.yaml"], "fields": {"a": {"values": [True, False]}, "b": {"values": [2]}}}}
        report = check(self.root, {"version": "0.1", "sets": sets})
        self.assertEqual([(f.where, f.code) for f in sorted(report.errors)], [("a.yaml [0]", "bad-value"), ("a.yaml [1]", "bad-value")])

    def test_numbered_sections_in_a_list_of_files(self):
        sections = [{"set": "s", "field": "F", "heading": r"## (\d+)\.", "files": ["c.md"],
                     "citation": r"(?P<id>R-\d) §(?P<section>\d+)"}]
        spec = {**self.SET, "paths": [{"field": "F", "separator": ",", "none": ["n/a"]}]}
        files = {"t.md": self.TABLE.format("a.md, b.md#2-y, n/a"), "a.md": "## 1. X\n", "b.md": "## 2. Y\n", "n/a": "## 3. Z\n",
                 "c.md": "R-1 §1, R-1 §2, R-1 §3\n"}
        self.assertEqual(self.found(files, sets={"s": spec}, numbered_sections=sections),
                         [("missing-section", "R-1 has no section 3")])

    def test_an_id_pattern_with_anchors_still_finds_mentions(self):
        mentions = [{"files": ["c.md"], "sets": ["s", "q"]}]
        other = {**self.SET, "files": ["q.md"], "id": {"field": "ID", "pattern": r"Q-\d"}}
        files = {"c.md": "See R-1, R-9 and Q-9.\n", "q.md": self.TABLE.format("a").replace("R-1", "Q-1")}
        expected = [("unknown-id", "Q-9 is not defined"), ("unknown-id", "R-9 is not defined")]
        for pattern in (r"R-\d", r"^R-\d$", r"\AR-\d\Z", r"^R-\d", r"R-\d$", r"^(R|S)-\d$", r"^S-\d$|^R-\d$", r"(^R-\d$)", r"\bR-\d\b", r"R-[^$^,]",
                        r"R-\d(?# no $ suffix)", r"^(?!.*8$)R-\d$", r"(?<!.)R-\d", r"^R$|R-\d"):
            with self.subTest(pattern):
                spec = {**self.SET, "id": {"field": "ID", "pattern": pattern}}
                self.assertEqual(self.found(files, sets={"s": spec, "q": other}, mentions=mentions), expected)

    def test_anchors_inside_conditions_keep_their_meaning(self):
        for pattern in (r"^(?!R-0+$)R-\d+$", r"\A(?!R-0+\Z)R-\d+\Z", r"(?!$)(?!R-0+$)R-\d+"):
            with self.subTest(pattern):
                spec = {**self.SET, "id": {"field": "ID", "pattern": pattern}}
                found = self.found({"c.md": "R-1, R-002, R-000 and R-30.\n"}, sets={"s": spec}, mentions=[{"files": ["c.md"], "sets": ["s"]}])
                self.assertEqual(found, [("unknown-id", "R-002 is not defined"), ("unknown-id", "R-30 is not defined")])

    def test_ids_in_text(self):
        """Each is found on its own: neither a longer word nor the rest of the line decides."""
        spec = {**self.SET, "id": {"field": "ID", "pattern": r"R-\d(?:\.\d)?"}}
        for text, expected in (
            ("(R-2), R-3.4. R-5.x `R-6`/R-7 é R-8", ["R-2", "R-3.4", "R-5", "R-6", "R-7", "R-8"]),
            ("xR-2 R-33 -R-2 R-2é R-2_ x-R-2", []),
            ("R-2-3 R-2:3", ["R-2", "R-2"]),
            ("R-2" + "," * 300 + "R-3", ["R-2", "R-3"]),
            ("x:R-2 X:R-3 https://R-4", ["R-3", "R-4"]),  # the first is in another project
            ("x:y R-2@3é R-3@", ["R-2", "R-3"]),
        ):
            with self.subTest(text[:20]):
                found = self.found({"c.md": text + "\n"}, sets={"s": spec}, mentions=[{"files": ["c.md"], "sets": ["s"]}])
                self.assertEqual([m for code, m in found if code == "unknown-id"], [f"{i} is not defined" for i in dict.fromkeys(expected)])

    def test_an_id_of_many_parts_is_found(self):
        for pattern in (r"R-(?:\d-){40}\d", r"R-[\d-]+", r"R-[\d-]+\d"):
            with self.subTest(pattern):
                spec = {**self.SET, "id": {"field": "ID", "pattern": pattern}}
                good, bad = "R-" + "1-" * 40 + "1", "R-" + "1-" * 40 + "2"
                files = {"t.md": self.TABLE.format("a").replace("R-1", good), "c.md": f"See {good} and {bad}.\n"}
                self.assertEqual(self.found(files, sets={"s": spec}, mentions=[{"files": ["c.md"], "sets": ["s"]}]),
                                 [("unknown-id", f"{bad} is not defined")])

    def test_a_line_that_is_not_searched_is_reported(self):
        found = self.found({"c.md": "a," * 20_000 + "\nR-2\n"}, mentions=[{"files": ["c.md"], "sets": ["s"]}])
        self.assertEqual([code for code, _ in found], ["unchecked", "unknown-id"])
        self.assertIn("too long to look for IDs", found[0][1])

    def test_a_long_line_is_searched_for_ids_quickly(self):
        for text in ("a," * 20_000, "R-1," * 10_000, "a-" * 20_000, "R" * 40_000, "a.b:" * 10_000):
            with self.subTest(text[:4]):
                start = time.monotonic()
                self.found({"c.md": text + "\n"}, mentions=[{"files": ["c.md"], "sets": ["s"]}])
                self.assertLess(time.monotonic() - start, 4)

    def test_unusual_ids_in_text(self):
        for pattern, text, expected in (
            (r"(?:X\.)?R-\d", "X.R-2 R-1", ["X.R-2 is not defined"]),  # the R-2 in it is not another one
            (r"[rR]-\d", "r-2:x", ["r-2 is not defined"]),  # not a project
            (r"R-\d.*", "R-2 and more", ["R-2 is not defined"]),  # an ID has no spaces
            (r"R-\d", "R-2@R-3", ["R-2 is not defined"]),  # R-3 is the version
            (r"R-\d", "R-1@3é", []),  # not a version
        ):
            with self.subTest(text):
                spec = {**self.SET, "id": {"field": "ID", "pattern": pattern}}
                found = self.found({"c.md": text + "\n"}, sets={"s": spec}, mentions=[{"files": ["c.md"], "sets": ["s"]}])
                self.assertEqual([message for _, message in found], expected)

    def test_a_condition_does_not_see_the_rest_of_the_line(self):
        spec = {**self.SET, "id": {"field": "ID", "pattern": r"^(?!.*000$)R-\d+$"}}
        found = self.found({"c.md": "See R-9 and R-000.\n"}, sets={"s": spec}, mentions=[{"files": ["c.md"], "sets": ["s"]}])
        self.assertEqual(found, [("unknown-id", "R-9 is not defined")])

    def test_a_file_named_twice_is_read_once_for_its_sections(self):
        sections = [{"set": "s", "field": "F", "heading": r"## (\d+)\.", "files": ["c.md"],
                     "citation": r"(?P<id>R-\d) §(?P<section>\d+)(?:\((?P<occurrence>\d+)\))?"}]
        spec = {**self.SET, "paths": [{"field": "F", "separator": ","}]}
        files = {"t.md": self.TABLE.format("a.md#1-one, ./a.md#2-two"), "a.md": "## 1. One\n## 2. Two\n", "c.md": "R-1 §1, R-1 §2(2)\n"}
        self.assertEqual(self.found(files, sets={"s": spec}, numbered_sections=sections),
                         [("missing-section", "R-1 has 1 sections numbered 2, not 2")])

    def test_an_escaped_anchor_is_part_of_the_id(self):
        spec = {**self.SET, "id": {"field": "ID", "pattern": r"R-\d\$"}}
        files = {"t.md": self.TABLE.format("a").replace("R-1", "R-1$"), "c.md": "R-1$ and R-2$ and R-3\n"}
        self.assertEqual(self.found(files, sets={"s": spec}, mentions=[{"files": ["c.md"], "sets": ["s"]}]),
                         [("unknown-id", "R-2$ is not defined")])

    def links(self, text, **files):
        return sorted(message for _, message in self.found({"c.md": text, **files}, links={"files": ["c.md"]}))

    def test_brackets_in_a_link(self):
        for name in ("n/r(d).md", "n/a(b(c)).md", "n/o(.md", "n/c).md", "n/p q.md", "n/p](q.md"):
            self.write({name: "# X\n"})
        fine = r"""[a](n/r(d).md) [b](n/r\(d\).md#x) [c](n/a(b(c)).md "a (b)") ([d](t.md)) [e](n/o\(.md) [f](n/c\).md) [g](<n/o(.md>)
[h]: n/r(d).md
[i]: <n/p q.md> "title"
[m](<n/p](q.md>)
[j](n/p%20q.md) [k](<n/r\(d\).md>) [![l](n/r(d).md)](n/r(d).md)
"""
        self.assertEqual(self.links(fine), [])
        self.assertEqual(self.links("[a](n/r(e).md) [b](n/a(b(c)).md#y) [c](gone(.md) [d](t.md)\n"), [
            "'gone(.md' does not exist", "'n/a(b(c)).md' has no heading '#y'", "'n/r(e).md' does not exist"])

    def test_a_link_that_cannot_be_a_file_name_is_reported(self):
        self.assertEqual(self.links(f"[a]({'x' * 5000}) [b](a%00b)\n"), ["'a\x00b' cannot be a file name", f"'{'x' * 100}' cannot be a file name"])

    def test_a_long_line_of_brackets_is_read_quickly(self):
        for text in ("](" * 10_000, "](" + "(" * 20_000, "](a" * 10_000, "](\\" * 10_000, "](<" * 10_000, "]((a)" * 10_000):
            with self.subTest(text[:6]):
                start = time.monotonic()
                link_targets(text)
                self.assertLess(time.monotonic() - start, 3)

    def test_a_link_with_a_query(self):
        self.write({"g.md": "# Limits\n", "q?.md": "", "h#.md": "# Y\n"})
        self.assertEqual(self.links("# Own\n[a](g.md?plain=1#limits) [b](?plain=1#own) [c](q%3F.md) [d](h%23.md#y) [e](g.md#l%69mits)\n"), [])
        self.assertEqual(self.links("[a](g.md?plain=1#x) [b](x.md?plain=1) [c](?a=1#x) [d](h%23.md#z)\n"), [
            "'c.md' has no heading '#x'", "'g.md' has no heading '#x'", "'h#.md' has no heading '#z'", "'x.md' does not exist"])


class CommandTests(ProjectTestCase):
    def run_main(self, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main([str(self.root), *arguments])
        return code, output.getvalue()

    def test_exit_codes(self):
        code, output = self.run_main()
        self.assertEqual(code, 2, output)
        self.write(CASES["files"])
        self.config()
        code, output = self.run_main()
        self.assertEqual(code, 0, output)
        (self.root / "notes/a.md").unlink()
        code, output = self.run_main()
        self.assertEqual(code, 1, output)
        self.assertIn("FAILED", output)

    def test_a_file_that_was_not_read_is_listed_before_what_it_causes(self):
        table = "| ID | T |\n| --- | --- |\n| REQ-1 | a |\n"
        self.write({
            ".ai-spec/checker.yaml": "version: '0.1'\nsets:\n  reqs: {files: [z/*.md], table: [ID], id: {field: ID, pattern: 'REQ-\\d'}}\n"
                                     "mentions: [{files: ['*.md'], sets: [reqs]}]\n",
            "a.md": "REQ-1 and REQ-2\n", "z/reqs.md": table, "z/more.md": table.replace("REQ-1", "REQ-2"),
        })
        code, output = self.run_main()
        self.assertEqual(code, 0, output)
        self.assertNotIn("not read", output)
        for name, broken in (("reqs", "<<<<<<< HEAD\n" + table), ("more", "| ID | T |\n| --- |\n")):
            before = (self.root / f"z/{name}.md").read_text()
            self.write({f"z/{name}.md": broken})
            code, output = self.run_main()
            listed = output.partition("Problems: ")[2].splitlines()
            with self.subTest(name):
                self.assertEqual(code, 1)
                self.assertIn(f"z/{name}.md", listed[1])
                self.assertIn("1 file was not read", listed[2])
                self.assertIn("REQ-", listed[3])
                self.assertEqual(output.count(listed[1]), 1)
            self.write({f"z/{name}.md": before})
        self.write({"z/reqs.md": "<<<<<<< HEAD\n", "z/more.md": "x\n"})
        self.assertIn("2 files were not read", self.run_main()[1])
        more = {"z/re:a.md": "<<<<<<< HEAD\n", "z/re:b.md": "<<<<<<< HEAD\n", "z/re:c.md": "x\n", "z/re:d.md": "x\n"}
        self.write(more)
        self.assertIn("6 files were not read", self.run_main()[1])  # a name can contain a colon
        for name in more:
            (self.root / name).unlink()
        self.write({"a.md": "Nothing.\n"})
        code, output = self.run_main()
        self.assertEqual(code, 1)
        self.assertNotIn("not read, so", output)  # nothing else to explain

    def test_strict_fails_on_warnings_unless_accepted(self):
        self.write({**CASES["files"], "notes/a.md": "## 1. First\n## 1. Again\n# A\n"})
        self.config()
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(self.run_main("--strict")[0], 1)
        accepted = {"code": "ambiguous-section", "where": "docs/guide.md", "text": "E001", "reason": "Kept as written."}
        self.config(lambda config: config.update(accepted_warnings=[accepted]))
        code, output = self.run_main("--strict")
        self.assertEqual(code, 0, output)
        self.assertIn("Kept as written.", output)

    def test_unsupported_version_is_named(self):
        self.write({".ai-spec/checker.yaml": "version: '7.0'\nsets: {}\n"})
        code, output = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("version '7.0' is not supported", output)

    def test_link_out_of_the_project_is_not_read(self):
        self.write(CASES["files"])
        with tempfile.TemporaryDirectory() as outside:
            (Path(outside) / "x.json").write_text("{}", encoding="utf-8")
            (self.root / "spec/features/x.json").symlink_to(Path(outside) / "x.json")
            report = check(self.root, self.config())
        self.assertEqual([f.code for f in report.errors], ["outside-project"])


class HistoryTests(ProjectTestCase):
    """ADR-020: approved records compared with an earlier commit, in a real Git repository."""

    APPROVAL = {"approved_by": "Sam Lee", "approved_at": "2026-12-01", "version": "1"}
    RULE = {
        "kind": "rule", "id": "R-1", "version": "1", "title": "Exports", "status": "designed",
        "lifecycle": "approved", "approval": APPROVAL, "payload": {"rule": "Use an open format.", "limit": 1},
    }
    CONFIG = {"version": "0.1", "sets": {"rules": {
        "files": ["spec/*.json"], "schema": "document-envelope", "id": {"field": "id", "pattern": r"R-\d"},
    }}}

    def rules(self, *records, path="spec/rules.json"):
        self.write({path: json.dumps(list(records))})

    def start(self, *records, config=None):
        """Commit the records on main, then switch to a branch."""
        self.git("init", "-q", "-b", "main")
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(config or self.CONFIG)})
        self.rules(*records)
        self.commit()
        self.git("switch", "-q", "-c", "work")

    def run_main(self, *arguments, root=None):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = main([str(root or self.root), *arguments])
        return code, output.getvalue()

    def findings(self, since="main", config=".ai-spec/checker.yaml"):
        path = self.root / config
        report = check(self.root, load_config(path), since, path)
        self.summary = report.summary
        return sorted([f.code, f.where] for f in report.errors | report.warnings)

    def changed(self, **fields):
        record = copy.deepcopy(self.RULE)
        merge(record, fields)
        return {key: value for key, value in record.items() if value is not None}

    def test_a_leftover_conflict_marker_is_not_a_deletion_and_not_a_clean_comparison(self):
        self.start(self.RULE)
        good = (self.root / "spec/rules.json").read_text(encoding="utf-8")
        self.write({"spec/rules.json": f"<<<<<<< HEAD\n{good}\n>>>>>>> branch\n"})
        self.assertEqual(self.findings(), [["empty-set", "sets.rules"], ["merge-conflict", "spec/rules.json:1"]])
        self.commit()
        self.write({"spec/rules.json": good})
        self.assertEqual(self.findings("HEAD"), [["not-compared", "spec/rules.json:1"]])

    def test_a_leftover_marker_in_a_table_is_not_a_removed_link(self):
        table = "| ID | Tests |\n| --- | --- |\n| F-1 | docs/a.md |\n{}| F-2 | docs/a.md |\n"
        config = {"version": "0.1", "code": {"files": ["docs/a.md"], "linked_by": [{"in": "m", "field": "Tests"}]}, "sets": {
            "m": {"files": ["m.md"], "table": ["ID", "Tests"], "id": {"field": "ID", "pattern": r"F-\d"}, "paths": [{"field": "Tests"}]},
        }}
        self.write({"m.md": table.format(""), "docs/a.md": "x"})
        self.start(config=config)
        self.write({"m.md": table.format("=======\n")})
        self.assertIn(["merge-conflict", "m.md:4"], self.findings())
        self.assertIn("history: 0 links removed", self.summary)

    def test_changes_to_an_approved_record(self):
        edited = [["edited-after-approval", "spec/rules.json R-1"]]
        text = {"payload": {"rule": "Use any format."}}
        draft = {"lifecycle": "draft", "approval": None}
        renewed = {"approval": {"approved_at": "2026-12-02"}}
        cases = [
            ("nothing", {}, []),
            ("payload", text, edited),
            ("title", {"title": "Export files"}, edited),
            ("a new field", {"summary": "Short."}, edited),
            ("a number that became true", {"payload": {"limit": True}}, edited),
            ("status", {"status": "implemented"}, []),
            ("links", {"relationships": [{"type": "implemented_by", "target": "spec/rules.json"}]}, []),
            ("format version", {"schema_version": "0.4"}, []),
            ("a criterion", {"criteria": [{"id": "AC-1", "statement": "The format has a public description."}]}, edited),
            ("links about a criterion", {"relationships": [{"type": "verified_by", "target": "spec/rules.json"}]}, []),
            ("withdrawn", {"lifecycle": "withdrawn", "lifecycle_reason": "Not needed."}, []),
            ("text, with a renewed approval", {**text, **renewed}, []),
            ("text, with only the approval's scope changed", {**text, "approval": {"scope": "Pilot."}}, edited),
            ("text, as a new draft version", {**text, **draft, "version": "2"}, []),
            ("text, as a draft of the same version", {**text, **draft}, edited),
            ("text, as a new approved version", {**text, "version": "2", "approval": {**renewed["approval"], "version": "2"}}, []),
            ("text, as a new version with the old approval date", {**text, "version": "2", "approval": {"version": "2"}}, edited),
        ]
        self.start(self.RULE)
        for name, change, expected in cases:
            with self.subTest(name):
                self.rules(self.changed(**change))
                self.assertEqual(self.findings(), expected)

    RESULTS = {"version": "0.1", "sets": {"results": {
        "files": ["spec/*.json"], "schema": "verification-result", "id": {"field": "id", "pattern": r"T-\d"},
    }, "specs": {"files": ["specs.json"], "schema": "document-envelope", "id": {"field": "id", "pattern": r"[CF]-\d"}}}}

    def start_results(self, *results):
        self.write({"specs.json": json.dumps([ResultTests.CHECK, ResultTests.FEATURE])})
        self.start(*results, config=self.RESULTS)

    def test_changes_to_a_result(self):
        """ADR-022: a result may only lose secret or personal data, and must then say so."""
        edited = [["result-edited", "spec/rules.json T-1"]]
        note = {"redacted": "An API key."}
        cases = [
            ("nothing", {}, []),
            ("the state", {"state": "passed"}, edited),
            ("the summary", {"summary": "Fine."}, edited),
            ("output removed", {"output": None}, edited),
            ("a new field", {"counts": {"failed": 2}}, edited),
            ("the format version", {"schema_version": "0.9"}, edited),
            ("the summary, redacted", {"summary": "Failed.", **note}, []),
            ("output and environment, redacted", {"output": None, "environment": {"host": "removed"}, **note}, []),
            ("the state, with a redaction", {"state": "passed", **note}, edited),
            ("the counts, with a redaction", {"counts": {"failed": 1}, **note}, edited),
            ("the check, with a redaction", {"check": "C-1@2", **note}, edited),
        ]
        old = {**RESULT, "output": {"location": "https://ci.example.com/1?key=abc"}, "environment": {"host": "sam-laptop"}}
        self.start_results(old)
        for name, change, expected in cases:
            with self.subTest(name):
                self.rules({key: value for key, value in {**old, **change}.items() if value is not None})
                self.assertEqual(self.findings(), expected)

    def test_a_second_redaction_needs_its_own_note(self):
        edited = [["result-edited", "spec/rules.json T-1"]]
        old = {**RESULT, "redacted": "An API key."}
        self.start_results(old)
        self.rules({**old, "summary": "Failed."})
        self.assertEqual(self.findings(), edited)
        self.rules({**old, "summary": "Failed.", "redacted": "An API key and a name."})
        self.assertEqual(self.findings(), [])
        self.rules(RESULT)
        self.assertEqual(self.findings(), edited)

    def test_results_are_added_and_never_removed(self):
        second = {**RESULT, "id": "T-2", "state": "passed"}
        gone = [["result-missing", "spec/rules.json T-1"]]
        self.start_results(RESULT)
        self.rules(RESULT, second)
        self.assertEqual(self.findings(), [])
        self.assertTrue(any(line.startswith("history: 0 approved records and 1 result compared") for line in self.summary), self.summary)
        self.rules(second)
        self.assertEqual(self.findings(), gone)
        # Moving a result is fine. Hiding it behind a changed configuration, or in another kind of set, is not.
        self.rules(second, RESULT, path="spec/moved.json")
        (self.root / "spec/rules.json").unlink()
        self.assertEqual(self.findings(), [])
        config = copy.deepcopy(self.RESULTS)
        del config["sets"]["results"]["schema"]
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(config)})
        self.assertEqual(self.findings(), gone)
        del config["sets"]["results"]
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(config)})
        self.assertEqual(self.findings(), gone)

    def test_records_without_an_approval_may_change(self):
        draft = self.changed(lifecycle="draft", approval=None)
        self.start(draft)
        self.rules({**draft, "title": "New"})
        self.assertEqual(self.findings(), [])
        self.rules()
        self.assertEqual(self.findings(), [["empty-set", "sets.rules"]])

    def test_deleted_moved_and_renamed_records(self):
        other = {**self.RULE, "id": "R-2"}
        self.start(self.RULE, other)
        self.rules(other)
        self.assertEqual(self.findings(), [["approved-record-missing", "spec/rules.json R-1"]])
        self.rules(other, {**self.RULE, "id": "R-3"})
        self.assertEqual(self.findings(), [["approved-record-missing", "spec/rules.json R-1"]])
        # Moving records with their configuration does not hide an edit.
        (self.root / "spec/rules.json").unlink()
        self.rules(self.changed(title="New"), other, path="moved/rules.json")
        config = copy.deepcopy(self.CONFIG)
        config["sets"]["rules"]["files"] = ["moved/*.json"]
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(config)})
        self.assertEqual(self.findings(), [["edited-after-approval", "moved/rules.json R-1"]])

    def move(self, config, old=".ai-spec/checker.yaml"):
        """Edit the approved rule while moving it and the configuration, which names its new place."""
        (self.root / "spec/rules.json").unlink()
        self.rules(self.changed(title="New"), path="moved/rules.json")
        settings = copy.deepcopy(self.CONFIG)
        settings["sets"]["rules"]["files"] = ["moved/*.json"]
        if old:
            (self.root / old).unlink()
        self.write({config: yaml.safe_dump(settings)})

    def test_a_moved_configuration_does_not_hide_an_edit(self):
        edited = [["edited-after-approval", "moved/rules.json R-1"]]
        for name, old in (("renamed", ".ai-spec/checker.yaml"), ("copied", None)):
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                self.root = Path(folder)
                self.start(self.RULE)
                self.move("config/checker.yaml", old)
                self.assertEqual(self.findings(config="config/checker.yaml"), edited)

    def test_a_configuration_link_is_followed_as_it_was(self):
        self.start(self.RULE)
        (self.root / ".ai-spec/checker.yaml").rename(self.root / ".ai-spec/first.yaml")
        (self.root / ".ai-spec/checker.yaml").symlink_to("first.yaml")
        self.commit()
        self.move(".ai-spec/second.yaml")
        (self.root / ".ai-spec/checker.yaml").symlink_to("second.yaml")
        self.assertEqual(self.findings("HEAD"), [["edited-after-approval", "moved/rules.json R-1"]])
        with tempfile.TemporaryDirectory() as folder:  # the project itself reached through a link
            self.root, real = Path(folder) / "link", self.root
            self.root.symlink_to(real)
            self.assertEqual(self.findings("HEAD"), [["edited-after-approval", "moved/rules.json R-1"]])

    def test_an_earlier_configuration_that_cannot_be_settled_fails(self):
        self.start(self.RULE)
        self.write({"other.yaml": yaml.safe_dump(self.CONFIG)})
        self.commit()
        (self.root / "other.yaml").unlink()
        self.move("config/checker.yaml")
        with self.assertRaisesRegex(ConfigError, "other.yaml"):
            self.findings("HEAD", "config/checker.yaml")
        with tempfile.TemporaryDirectory() as outside:
            self.root = Path(outside) / "project"
            self.root.mkdir()
            (Path(outside) / "checker.yaml").write_text(yaml.safe_dump(self.CONFIG), encoding="utf-8")
            self.start(self.RULE)
            (self.root / ".ai-spec/checker.yaml").unlink()
            (self.root / ".ai-spec/checker.yaml").symlink_to("../../checker.yaml")
            self.commit()
            with self.assertRaisesRegex(ConfigError, "outside"):
                self.findings("HEAD")

    def test_the_first_configuration_is_used_for_earlier_records(self):
        self.start(self.RULE)
        self.git("rm", "-q", ".ai-spec/checker.yaml")
        self.commit()
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(self.CONFIG)})
        self.rules(self.changed(title="New"))
        self.assertEqual(self.findings("HEAD"), [["edited-after-approval", "spec/rules.json R-1"]])
        self.assertIn("current configuration", " ".join(self.summary))

    def test_missing_files_are_never_downloaded(self):
        self.start(self.RULE)
        self.rules(self.changed(title="New"))
        self.commit()
        self.git("config", "uploadpack.allowFilter", "true")
        with tempfile.TemporaryDirectory() as folder:
            self.git("clone", "-q", "--filter=blob:none", f"file://{self.root}", folder)
            self.git("config", "protocol.file.allow", "always", folder=folder)
            before = self.git("count-objects", "-v", folder=folder)
            code, output = self.run_main("--since", "origin/main", root=folder)
            self.assertEqual(before, self.git("count-objects", "-v", folder=folder))
        self.assertEqual(code, 2, output)

    def test_many_records_are_compared(self):
        records = [{**self.RULE, "id": f"R-{number}"} for number in range(300)]
        config = copy.deepcopy(self.CONFIG)
        config["sets"]["rules"]["id"]["pattern"] = r"R-\d+"
        self.start(config=config)
        for record in records:
            self.rules(record, path=f"spec/{record['id']}.json")
        self.commit()
        self.rules({**records[299], "title": "New"}, path="spec/R-299.json")
        self.assertIn(["edited-after-approval", "spec/R-299.json R-299"], self.findings("HEAD"))
        self.assertIn("300 approved records", " ".join(self.summary))

    def test_a_broken_file_is_not_also_reported_as_deleted(self):
        self.start(self.RULE)
        self.write({"spec/rules.json": "{"})
        self.assertEqual([code for code, _ in self.findings()], ["empty-set", "unreadable"])

    def test_committed_edits_count_but_later_work_on_main_does_not(self):
        self.start(self.RULE)
        self.git("switch", "-q", "main")
        self.rules(self.changed(title="New", version="2", approval={"version": "2", "approved_at": "2026-12-05"}))
        self.commit()
        self.git("switch", "-q", "work")
        self.assertEqual(self.findings(), [])
        self.rules(self.changed(title="Edited"))
        self.commit()
        self.assertEqual(self.findings(), [["edited-after-approval", "spec/rules.json R-1"]])

    def test_earlier_records_that_cannot_be_read_are_named(self):
        self.start({**self.RULE, "schema_version": "9.9"})
        self.rules(self.changed(title="New"))
        self.assertEqual(self.findings(), [["not-compared", "spec/rules.json R-1"]])
        self.write({"spec/rules.json": "{"})
        self.commit()
        self.rules(self.RULE)
        self.assertEqual(self.findings("HEAD"), [["not-compared", "spec/rules.json"]])

    def test_a_project_inside_a_larger_repository(self):
        top = self.root
        self.root = top / "team/project"
        self.root.mkdir(parents=True)
        self.git("init", "-q", "-b", "main", folder=top)
        self.git("commit", "-q", "--allow-empty", "-m", "before the project existed")
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(self.CONFIG)})
        self.rules(self.RULE)
        self.assertEqual(self.findings(), [])
        self.commit()
        self.rules(self.changed(title="New"))
        self.assertEqual(self.findings("HEAD~1"), [])
        self.assertEqual(self.findings("HEAD"), [["edited-after-approval", "spec/rules.json R-1"]])

    def test_a_linked_file_is_followed(self):
        self.start(self.RULE)
        (self.root / "data").mkdir()
        (self.root / "spec/rules.json").rename(self.root / "data/rules.json")
        (self.root / "spec/rules.json").symlink_to("../data/rules.json")
        self.commit()
        self.rules(self.changed(title="New"), path="data/rules.json")
        self.assertEqual(self.findings("HEAD"), [["edited-after-approval", "data/rules.json R-1"]])

    def test_the_command_reports_what_it_compared_and_changes_nothing(self):
        self.start(self.RULE)
        self.rules(self.changed(title="New"))
        before = self.git("status", "--porcelain"), self.git("rev-parse", "HEAD")
        code, output = self.run_main("--since", "main")
        self.assertEqual(code, 1, output)
        self.assertIn("1 approved record", output)
        self.assertIn("title", output)
        self.assertEqual(before, (self.git("status", "--porcelain"), self.git("rev-parse", "HEAD")))
        self.assertEqual(self.run_main()[0], 0, "without --since, nothing is compared")

    def test_it_fails_to_run_when_it_cannot_compare(self):
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(self.CONFIG)})
        self.rules(self.RULE)
        code, output = self.run_main("--since", "main")
        self.assertEqual(code, 2, output)  # not a repository
        self.git("init", "-q", "-b", "main")
        self.assertEqual(self.run_main("--since", "main")[0], 2)  # no commits
        self.commit()
        for name in ("missing", "--all", ""):
            code, output = self.run_main(f"--since={name}")
            self.assertEqual(code, 2, output)
        self.assertEqual(self.run_main("--since", "main")[0], 0)
        self.git("switch", "-q", "--orphan", "other")
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(self.CONFIG)})
        self.rules(self.RULE)
        self.commit("unrelated")
        code, output = self.run_main("--since", "main")
        self.assertEqual(code, 2, output)  # nothing in common
        self.write({".ai-spec/checker.yaml": "version: '7.0'"})
        self.commit()
        self.write({".ai-spec/checker.yaml": yaml.safe_dump(self.CONFIG)})
        code, output = self.run_main("--since", "HEAD")
        self.assertEqual(code, 2, output)
        self.assertIn("'7.0' is not supported", output)

    def test_a_shallow_copy_says_how_to_get_the_history(self):
        self.start(self.RULE)
        self.commit()
        with tempfile.TemporaryDirectory() as folder:
            self.git("clone", "-q", "--depth", "1", f"file://{self.root}", folder)
            code, output = self.run_main("--since", "origin/main", root=folder)
        self.assertEqual(code, 2, output)
        self.assertIn("fetch-depth: 0", output)

    def test_git_settings_from_a_hook_are_ignored(self):
        self.start(self.RULE)
        self.rules(self.changed(title="New"))
        with mock.patch.dict(os.environ, {"GIT_DIR": "/nowhere", "GIT_INDEX_FILE": "/nowhere/index"}):
            path = self.root / ".ai-spec/checker.yaml"
            report = check(self.root, load_config(path), "main", path)
        self.assertEqual([f.code for f in report.errors], ["edited-after-approval"])


class ReaderTests(unittest.TestCase):
    def test_yaml_dates_stay_text_and_merges_may_be_overridden(self):
        self.assertEqual(parse_yaml("a: 2026-12-23"), {"a": "2026-12-23"})
        self.assertEqual(parse_yaml("a: &x {k: 1, j: 2}\nb: {<<: *x, k: 3}")["b"], {"k": 3, "j": 2})

    def test_deeply_nested_yaml_is_an_error_and_not_a_crash(self):
        """ADR-031: the faster C reader accepts this, and ends the whole program if there are many more."""
        with self.assertRaises((ValueError, RecursionError)):
            parse_yaml("[" * 2_000 + "]" * 2_000)

    def test_a_long_table_cell_is_scanned_quickly(self):
        start = time.monotonic()
        self.assertIsNone(leftover_conflict("||||||| " + "x" * 200_000 + " |\n", markdown=True))
        self.assertLess(time.monotonic() - start, 2)

    def test_heading_anchors(self):
        text = "# A `b` & C\n## Same\n## Same\n```\n# code\n```\n## [Link](x.md)\n<a id=\"own\"></a>\n"
        self.assertEqual(heading_anchors(text), {"a-b--c", "same", "same-1", "link", "own"})

    def test_repeated_headings_get_the_anchors_that_github_gives(self):
        """The expected values are from the fixtures of github-slugger, which are taken from GitHub."""
        self.assertEqual(heading_anchors("# echo\n# echo\n# echo 1\n# echo-1\n# echo\n"),
                         {"echo", "echo-1", "echo-1-1", "echo-1-2", "echo-2"})
        self.assertEqual(heading_anchors("# foxtrot-1\n# foxtrot\n# foxtrot\n"), {"foxtrot-1", "foxtrot", "foxtrot-2"})

    def test_a_long_line_is_searched_for_anchors_quickly(self):
        self.assertEqual(heading_anchors("# [![a](b)](c) d [e](f(g).md 'h')\n<a class='x' id='y'><b name=\"z\">\n"), {"ac-d-e", "y", "z"})
        for text in ("<" * 20_000, "# " + "[" * 20_000, "# " + "[a" * 20_000, "# " + "[](" * 20_000, "# " + "[](a" * 20_000, "# " + "[]((a)" * 20_000):
            with self.subTest(text[:4]):
                start = time.monotonic()
                heading_anchors(text)
                self.assertLess(time.monotonic() - start, 2)

    def test_escaped_brackets_in_the_link_of_a_heading(self):
        self.assertEqual(heading_anchors("# [Open](n/o\\(.md)\n# [Close](n/(c\\)).md) it\n"), {"open", "close-it"})

    def test_html_blocks_have_no_headings(self):
        for text, expected in (
            ("<pre>\n\nPhantom\n---\n# Phantom\n</pre>\nOwn\n---\n", {"own"}),
            ("<SCRIPT src='x'>\n\n# Phantom\n</Script>\n# Own\n", {"own"}),
            ("<style>a</style>\n# Own\n", {"own"}),
            ("<?x\n\n# Phantom\n?>\n# Own\n", {"own"}),
            ("<!DOCTYPE\n\n# Phantom\n>\n# Own\n", {"own"}),
            ("<![CDATA[\n\n# Phantom\n]]>\n# Own\n", {"own"}),
            ("<!--\n# Phantom\n-->\n# Own\n", {"own"}),
            ("<div>\n# Phantom\n\n# Own\n</div>\n", {"own"}),
            ("<b>\n# Phantom\n\n# Own\n", {"own"}),
            ("Text\n<b>\n# Own\n", {"own"}),  # part of the text
            ("Text\n<div>\n# Phantom\n", set()),
            ("Text\n</pre>\n# Own\n", {"own"}),
            ("<https://example.com>\n# Own\n", {"own"}),
            ("<b> x\n# Own\n", {"own"}),
            ("    <pre>\n# Own\n", {"own"}),
            ("- <pre>\n\n  x\n\n# Own\n", {"own"}),  # the block ends with its list item
            ("- <pre>\n\n# Own\n", {"own"}),
            ("<div>\n<a id='x'></a>\n", {"x"}),
        ):
            with self.subTest(text):
                self.assertEqual(heading_anchors(text), expected)

    def test_front_matter_has_no_headings(self):
        for text, expected in (
            ("---\ntitle: Limits\n---\n# Own\n", {"own"}),
            ("---\n# a comment\nlist:\n- a\n```: b\n---\nOwn\n---\n", {"own"}),
            ("---\nnot: [closed\n---\n# Own\n", {"own"}),
            ("---\nNext\n---\n", {"next"}),  # not a mapping, so a heading between two lines
            ("\n---\ntitle: Limits\n---\n", {"title-limits"}),  # not at the start
            ("---\ntitle: x\n\n# Own\n", {"own"}),  # never closed
        ):
            with self.subTest(text):
                self.assertEqual(heading_anchors(text), expected)

    def test_underlined_headings_have_anchors(self):
        for text, expected in (
            ("Limits\n------\n\nThe `top`\n===\n# Limits\n", {"limits", "the-top", "limits-1"}),
            ("text\n\n   Two\n  -\n", {"two"}),
            ("# A\nB\n---\n", {"a", "b"}),
            ("- Item\n\n  Part\n  ---\n", {"part"}),
            ("- Item\n  ---\n", {"item"}),
            ("- Item\n---\n", set()),  # a line across the page
            ("Text\n\n---\n", set()),
            ("    code\n---\n", set()),
            ("```\nCode\n---\n```\n", set()),
            ("<!--\nHidden\n---\n-->\n", set()),
            ("> Quote\n---\n", set()),
            ("| A |\n| --- |\n| x |\n---\n", set()),
            ("A | B\n--- | ---\nx | y\n---\n", set()),
            ("Top\n===\nNext\n---\nLast\n===\n", {"top", "next", "last"}),
            ("---\nNext\n---\n", {"next"}),
            ("<div>\nText\n---\n", set()),
            ("<!--\n\nHidden\n---\n-->\n", set()),
            ("Text\n```\n```\n---\n", set()),
            ("Text\n```\n```\nNext\n---\n", {"next"}),
            ("Text\n- Item\n  ---\n", {"item"}),
            ("    code\nNext\n---\n", {"next"}),
            ("Text\n    ---\nMore\n---\n", set()),
            ("One\n    two\n===\nNext\n===\n", {"next"}),
            ("Text\n<!-- note -->\nNext\n---\n", {"next"}),
            ("Text\n<!-- a\nnote -->\nNext\n---\n", {"next"}),
            ("> Quote\ntext\n---\n", set()),
            ("One\ntwo\n---\n", set()),  # a title of two lines is not read
        ):
            with self.subTest(text):
                self.assertEqual(heading_anchors(text), expected)

    def test_table_cells_keep_escaped_pipes(self):
        self.assertEqual(parse_tables("| A | B |\n|---|---|\n| x \\| y | `z` |\n", ["A"]), [(3, {"A": "x | y", "B": "z"})])


TABLE = "| ID | T |\n| --- | --- |\n| R-1 | a |\n"


class TableTests(unittest.TestCase):
    """Every row that GitHub shows is read, and a row that fell out of its table is an error, never ignored."""

    def ids(self, text):
        return [row["ID"] for _, row in parse_tables(text, ["ID", "T"])]

    def test_leading_pipes_are_optional(self):
        self.assertEqual(parse_tables(TABLE + "R-2 | b\n| R-3 | c |\n", ["ID"])[1:], [
            (4, {"ID": "R-2", "T": "b"}), (5, {"ID": "R-3", "T": "c"}),
        ])
        for row in ("**R-2** | b", "-1 | b", "3.5 | b", "#5 | b", "\u0662. | b", "-\u00a0R-2 | b", "<b>R-2</b> | b", "<\u017fection | b", "<record | b>", "<a =1>| b",
                    "\u00a0\u00a0\u00a0\u00a0R-2 | b", "x \\| y | b"):
            with self.subTest(row):
                self.assertEqual(len(self.ids(TABLE + row + "\n")), 2)

    def test_a_table_without_any_outer_pipes_is_read(self):
        self.assertEqual(self.ids(TABLE + "\nID | T\n--- | ---\nR-2 | b\n"), ["R-1", "R-2"])
        self.assertEqual(self.ids(TABLE + "\nID | T\n:-- | --:\nR-2 | b\n"), ["R-1", "R-2"])

    def test_text_that_is_not_a_table_header_is_not_one(self):
        for text in ("ID\n---\nR-2\n", "- ID | T\n--- | ---\nR-2 | b\n", "> ID | T\n--- | ---\nR-2 | b\n", "ID | T\n- | -\nR-2 | b\n",
                     "ID | T\n: | :\nR-2 | b\n", "ID | T\n```\n```\n--- | ---\nR-2 | b\n"):
            with self.subTest(text):
                self.assertEqual(self.ids(TABLE + "\n" + text), ["R-1"])
        for text in ("ID\n---\nR-2\n", "ID | T\n- | -\nR-2 | b\n", "- X | ID\n--- | ---\nR-2 | b\n", "ID | T\n```\n```\n--- | ---\nR-2 | b\n"):
            with self.subTest(text), self.assertRaisesRegex(ValueError, "no table has"):
                parse_tables(text, ["ID"])

    def test_a_table_with_one_column_needs_no_pipes_in_its_rows(self):
        self.assertEqual(parse_tables("| ID |\n| --- |\nR-1\n| R-2 |\n", ["ID"]), [(3, {"ID": "R-1"}), (4, {"ID": "R-2"})])
        self.assertEqual(parse_tables("ID\n--- |\nR-1\n", ["ID"]), [(3, {"ID": "R-1"})])

    def test_another_block_ends_the_table(self):
        for block in ("", "# H | x", "- a | b", "-", "+ a | b", "* a | b", "2. a | b", "3) a | b", "> a | b", "***", "___",
                      "<!-- a | b -->", "</details>", "<address>a | b", "<b>", "</b >", "<br/>", "<x-y a b='|' c=\"|\" d=1 />", "<div>a | b</div>", "    a | b", "\ta | b", "```\na | b\n```"):
            with self.subTest(block):
                self.assertEqual(self.ids(TABLE + block + "\n"), ["R-1"])

    def test_text_directly_after_a_table_is_an_error(self):
        for text in ("R-2", "Source: a report.", '<a id="x"></a>', "<https://example.com>", "<a@b.example>", "one \\| cell"):
            with self.subTest(text), self.assertRaisesRegex(ValueError, "line 4: .*blank line"):
                self.ids(TABLE + text + "\n")

    def test_text_after_a_table_that_is_not_read_is_no_error(self):
        self.assertEqual(self.ids("| X |\n| --- |\n| 1 |\nSource: a report.\n\n" + TABLE), ["R-1"])

    def test_a_row_that_fell_out_of_its_table_is_an_error(self):
        for between in ("\n", "\n--- |\n", "\n    # code\n\n", "\n\t# code\n\n", "\n    | X |\n    | --- |\n    | 1 |\n\n",
                        "\nwords\n\n---\n\n", "\n> quote\n---\n\n", "\nwords\n    ---\n\n", "\n- item\n\n  words\n---\n\n", "\nwords\n```\nx\n```\n---\n\n",
                        "\n-      x\n\n       # code\n\n", "\n- a\n  - b\n\nwords\n\n    # code\n\n", "\n- item\n\n      # code\n\n", "\n- item\n\nwords\n\n    # code\n\n", "\n<!--\n# note\n-->\n",
                        "\n<!--\n| X |\n| --- |\n-->\n", "\n\nSome words.\n\n", "<!-- note -->\n", "***\n", "```\nx\n```\n", "- item\n"):
            with self.subTest(between), self.assertRaisesRegex(ValueError, r"line \d+: .*not part of a table"):
                self.ids(TABLE + between + "| R-2 | b |\n")
        with self.assertRaisesRegex(ValueError, "not part of a table"):
            self.ids(TABLE + "\n| R-2 | b |\n---\n")

    def test_only_rows_of_the_table_above_are_looked_for(self):
        for text in ("\n## Next\n\n| R-2 | b |\n", "\nNext\n===\n\n| R-2 | b |\n", "\nNext\n---\n\n| R-2 | b |\n",
                     "\n10. item\n\n       # Next\n\n| R-2 | b |\n", "\n  - item\n\n       # Next\n\n| R-2 | b |\n",
                     "\n-    item\n\n        # Next\n\n| R-2 | b |\n", "\n- item\n\n  ## Next\n\n| R-2 | b |\n", "\n10. item\n\n    # Next\n\n| R-2 | b |\n", "\n| X |\n| --- |\n| 1 |\n\n| 2 |\n", "\n```\n| R-2 | b |\n```\n",
                     "\n<!--\n| R-2 | b |\n-->\n", "\n<!-- | R-2 | b |\n| R-3 | c | -->\n", "\n    | R-2 | b |\n"):
            with self.subTest(text):
                self.assertEqual(self.ids(TABLE + text), ["R-1"])
        with self.assertRaisesRegex(ValueError, "not part of a table"):
            self.ids(TABLE + "\n<!--\nx\n-->\n| R-2 | b |\n")

    def test_a_table_directly_after_another_is_an_error(self):
        glued = "| X |\n| --- |\n| 1 |\n"
        for text in (glued + TABLE + "\n" + TABLE, glued + "words\n" + TABLE, TABLE + TABLE):
            with self.subTest(text), self.assertRaisesRegex(ValueError, r"line \d: .*blank line"):
                self.ids(text)

    def test_a_header_whose_separator_does_not_fit_is_an_error(self):
        """GitHub shows no table then, so its rows would be read from text that nobody sees as one."""
        for text in ("| ID | T |\n| --- |\n| R-2 | b |\n", "ID | T\n--- | :\nR-2 | b\n", "| ID | T |\n| --- | |\n| R-2 | b |\n",
                     "| ID | T |\n| --- | - - |\n| R-2 | b |\n", "ID | T | U\n--- | ---\nR-2 | b | c\n"):
            with self.subTest(text), self.assertRaisesRegex(ValueError, "line 6: .*separator"):
                self.ids(TABLE + "\n" + text)
        self.assertEqual(self.ids(TABLE + "\n| X | Y |\n| --- |\n"), ["R-1"])

    def test_a_table_in_a_comment_is_not_read(self):
        self.assertEqual(self.ids(TABLE + "\n<!--\n" + TABLE.replace("R-1", "R-2") + "-->\n\n" + TABLE), ["R-1", "R-1"])
        self.assertEqual(self.ids("    <!--\n\n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("<!--\n```\n-->\n\n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("<!-- a -->\n```\n" + TABLE.replace("1", "2") + "```\n\n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("```\n<!--\n```\n\n" + TABLE), ["R-1"])

        self.assertEqual(self.ids("- item\n\n  <!--\n  x\n\nwords\n\n" + TABLE), ["R-1"])  # the end of the item ends it

    def test_a_table_in_indented_code_is_not_read(self):
        code = "".join(f"    {line}\n" for line in TABLE.replace("R-1", "R-2").splitlines())
        self.assertEqual(self.ids(TABLE + "\n" + code), ["R-1"])
        self.assertEqual(self.ids(TABLE + "\n- item\n\n" + code), ["R-1", "R-2"])
        self.assertEqual(self.ids(TABLE + "\n- item\n  - nested\n\n" + code), ["R-1", "R-2"])
        self.assertEqual(self.ids(TABLE + "\n- item\n\nwords\n\n" + code), ["R-1"])
        self.assertEqual(self.ids(TABLE + "\n- - -\n" + code), ["R-1"])
        self.assertEqual(self.ids(TABLE + "\n* * *\n" + code), ["R-1"])
        self.assertEqual(self.ids(TABLE + "\n-\titem\n\n" + code), ["R-1", "R-2"])
        self.assertEqual(self.ids(TABLE + "\n- - item\n\n" + code), ["R-1", "R-2"])
        for item, indent, ids in (("-\titem\n", 6, ["R-1", "R-2"]), ("- a\n\t- b\n", 8, ["R-1", "R-2"]), ("- a\n\t-  b\n", 9, ["R-1", "R-2"]), ("    - x\n", 6, ["R-1"]),
                                  ("-   ", 6, ["R-1"])):
            with self.subTest(item):
                self.assertEqual(self.ids(TABLE + "\n" + item + "\n" + code.replace("    ", " " * indent)), ids)
        self.assertEqual(self.ids(TABLE + "\n- - item\n\n" + code.replace("    ", " " * 7)), ["R-1", "R-2"])
        with self.assertRaisesRegex(ValueError, "line 5: comment"):
            self.ids(TABLE + "\n<!-- note\n\n| R-2 | b |\n")

    def test_a_table_in_a_code_block_is_not_read(self):
        example = TABLE.replace("R-1", "R-2")
        for before, indent in (("- item\n\n", 4), ("1. item\n   - nested\n\n", 5), ("-\titem\n\n", 4), ("- ", 2), ("", 0)):
            lines = f"```\n{example}```\n".splitlines()
            block = before + "".join(" " * indent * (number > 0 or before[-1:] != " ") + f"{line}\n" for number, line in enumerate(lines))
            with self.subTest(block):
                self.assertEqual(self.ids(TABLE + "\n" + block + "\n" + TABLE), ["R-1", "R-1"])
        self.assertEqual(self.ids("- item\n\n  ```\n  x\n\nwords\n\n" + TABLE), ["R-1"])  # the end of the item ends it
        self.assertEqual(self.ids("    ```\n\n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("```\n``` x\n" + example + "```\n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("```\n``` ```\n" + example + "```\n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("```\n``` x\n" + example + "````  \n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("```x``` is code\n\n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("~~~ `x`\n" + example + "~~~\n" + TABLE), ["R-1"])
        self.assertEqual(self.ids("````\n```\n" + example + "    ````\n" + example + "````\n" + TABLE), ["R-1"])

    def test_long_lines_are_read_quickly(self):
        start = time.monotonic()
        for line in ("-" * 100_000 + "x", "- " * 50_000 + "x", "|-" * 50_000 + "x", "x" + "| " * 50_000, " " * 100_000 + "x",
                     "<a" * 50_000):
            with self.subTest(line[:4]):
                self.assertEqual(self.ids(f"{TABLE}\n# H\n{line}\n{line}\n"), ["R-1"])
        self.assertLess(time.monotonic() - start, 2)

    def test_a_table_in_a_list_item_is_read(self):
        nested = "- item\n\n" + "".join(f"    {line}\n" for line in (TABLE + "R-2 | b").splitlines())
        self.assertEqual(self.ids(nested + "\nafter\n"), ["R-1", "R-2"])
        self.assertEqual(self.ids(nested + "- next | item\n"), ["R-1", "R-2"])
        self.assertEqual(self.ids(nested + "after \\| this\n"), ["R-1", "R-2"])
        self.assertEqual(self.ids(nested + "R-3 | c\n"), ["R-1", "R-2", "R-3"])  # not indented by mistake, so not ignored
        with self.assertRaisesRegex(ValueError, "not part of a table"):
            self.ids(nested + "\n    | R-3 | c |\n")


if __name__ == "__main__":
    unittest.main()
