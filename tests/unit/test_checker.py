"""Behavior tests for ai-spec-check, driven by tests/fixtures/checker.cases.json."""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
if not os.environ.get("AI_SPEC_CHECK_INSTALLED"):  # CI sets this to test the installed package
    sys.path.insert(0, str(ROOT / "packages/ai-spec/src"))

from ai_spec_check.__main__ import main  # noqa: E402
from ai_spec_check.checker import ConfigError, check, load_config  # noqa: E402
from ai_spec_check.readers import heading_anchors, parse_tables, parse_yaml  # noqa: E402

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


class ConfigTests(ProjectTestCase):
    def test_unusable_configurations_are_refused(self):
        def unknown_set(c): c["mentions"][0]["sets"] = ["nope"]
        def undeclared_field(c): c["coverage"][0]["field"] = "Rules"
        def bad_regex(c): c["sets"]["rules"]["id"]["pattern"] = "("
        def bad_group(c): c["numbered_sections"][0]["heading"] = "## "
        def missing_schema(c): c["sets"]["features"]["schema"] = "gone.json"
        def remote_ref(c): c["sets"]["features"]["schema"] = "remote.json"

        for change in (unknown_set, undeclared_field, bad_regex, bad_group, missing_schema, remote_ref):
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


class ReaderTests(unittest.TestCase):
    def test_yaml_dates_stay_text_and_merges_may_be_overridden(self):
        self.assertEqual(parse_yaml("a: 2026-12-23"), {"a": "2026-12-23"})
        self.assertEqual(parse_yaml("a: &x {k: 1, j: 2}\nb: {<<: *x, k: 3}")["b"], {"k": 3, "j": 2})

    def test_heading_anchors(self):
        text = "# A `b` & C\n## Same\n## Same\n```\n# code\n```\n## [Link](x.md)\n<a id=\"own\"></a>\n"
        self.assertEqual(heading_anchors(text), {"a-b--c", "same", "same-1", "link", "own"})

    def test_table_cells_keep_escaped_pipes(self):
        self.assertEqual(parse_tables("| A | B |\n|---|---|\n| x \\| y | `z` |\n", ["A"]), [(3, {"A": "x | y", "B": "z"})])


if __name__ == "__main__":
    unittest.main()
