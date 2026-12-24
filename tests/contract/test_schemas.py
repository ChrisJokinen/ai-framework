"""Contract tests for the provisional schemas, their examples, and the project rules.

Run from the repository root:

    python3 -m pip install -r tests/requirements.txt
    python3 -m unittest discover -s tests/contract -v
"""
import copy
import json
import re
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
SCHEMAS = {
    "document-envelope": ROOT / "schemas/ai-spec/document-envelope.schema.json",
    "knowledge-record": ROOT / "schemas/domain/knowledge-record.schema.json",
    "change-contract": ROOT / "schemas/semantic/change-contract.schema.json",
    "checker-config": ROOT / "schemas/ai-spec/checker-config.schema.json",
}
SCHEMA_BASE = "https://raw.githubusercontent.com/ChrisJokinen/ai-framework/main/"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def errors(schema_name, record):
    validator = Draft202012Validator(
        load(SCHEMAS[schema_name]), format_checker=Draft202012Validator.FORMAT_CHECKER
    )
    return [f"{e.json_path}: {e.message}" for e in validator.iter_errors(record)]


def patched(record, patch):
    """Apply a JSON merge patch (RFC 7396); null deletes a key."""
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    result = copy.deepcopy(record) if isinstance(record, dict) else {}
    for key, value in patch.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = patched(result.get(key), value)
    return result


def leaves(value, key=None):
    """Yield each scalar with its nearest field name, ignoring line wrapping."""
    if isinstance(value, dict):
        for name, child in value.items():
            yield from leaves(child, name)
    elif isinstance(value, list):
        for child in value:
            yield from leaves(child, key)
    else:
        yield key, " ".join(str(value).split())


class SchemaTests(unittest.TestCase):
    def test_schemas_are_valid_and_identified_by_their_path(self):
        for path in SCHEMAS.values():
            with self.subTest(path.name):
                schema = load(path)
                Draft202012Validator.check_schema(schema)
                self.assertEqual(schema["$id"], SCHEMA_BASE + path.relative_to(ROOT).as_posix())

    def test_every_schema_file_is_tested(self):
        self.assertEqual(set(SCHEMAS.values()), set((ROOT / "schemas").rglob("*.json")))

    def test_format_checking_is_active(self):
        """Without rfc3339-validator, bad timestamps would silently pass."""
        self.assertIn("date-time", Draft202012Validator.FORMAT_CHECKER.checkers)


class CaseTests(unittest.TestCase):
    def test_valid_cases_are_accepted(self):
        for name in SCHEMAS:
            for case in load(FIXTURES / f"{name}.cases.json")["valid"]:
                with self.subTest(f"{name}: {case['name']}"):
                    self.assertEqual(errors(name, case["record"]), [])

    def test_invalid_cases_are_rejected_for_the_stated_reason_only(self):
        """Each case is a valid base plus one change, so the change is what is rejected."""
        for name in SCHEMAS:
            cases = load(FIXTURES / f"{name}.cases.json")
            valid = {case["name"]: case["record"] for case in cases["valid"]}
            for case in cases["invalid"]:
                with self.subTest(f"{name}: {case['name']}"):
                    base = valid[case["base"]]
                    self.assertEqual(errors(name, base), [])
                    self.assertNotEqual(errors(name, patched(base, case["change"])), [])


class MappedRecordTests(unittest.TestCase):
    """Records from two real projects, expressed in the framework schemas."""

    def test_mapped_records_validate_and_keep_source_ids_and_wording(self):
        for path in sorted((FIXTURES / "mapped").glob("*.json")):
            mapping = load(path)
            self.assertTrue(mapping["records"])
            for item in mapping["records"]:
                record = item["record"]
                with self.subTest(f"{path.name}: {record['id']}"):
                    self.assertEqual(errors(item["schema"], record), [])
                    self.assertIn(record["id"], item["source_text"])
                    self.assertIn(item["preserves"], " ".join(item["source_text"].split()))
                    self.assertIn(item["preserves"], json.dumps(record, ensure_ascii=False))

    def test_every_yaml_source_value_is_kept_or_listed_as_unmapped(self):
        for item in load(FIXTURES / "mapped/openapprentice.json")["records"]:
            with self.subTest(item["record"]["id"]):
                kept = {value for _, value in leaves(item["record"])}
                source = leaves(yaml.safe_load(item["source_text"]))
                lost = {key for key, value in source if value not in kept}
                self.assertEqual(lost, set(item["unmapped"]))

    def test_verification_report_keeps_skipped_checks_apart_from_passes(self):
        records = [r["record"] for r in load(FIXTURES / "mapped/openapprentice.json")["records"]]
        reports = [r for r in records if r.get("kind") == "openapprentice:verification-report"]
        self.assertEqual(len(reports), 1)
        report, results = reports[0]["payload"]["report"], reports[0]["payload"]["results"]
        for state in ("passed", "skipped"):
            stated = re.findall(rf"(\d+)(?: examples)? {state}\b", report)
            recorded = [r["count"] for r in results if r["state"] == state and "count" in r]
            self.assertTrue(stated)
            self.assertEqual(sorted(map(int, stated)), sorted(recorded))
        for result in results:
            with self.subTest(result["quote"]):
                self.assertIn(result["state"], {"passed", "skipped"})
                self.assertTrue(result["quote"].strip())
                self.assertIn(result["quote"], report)
                if result["state"] == "skipped":
                    self.assertTrue(result["reason"].strip())
                    self.assertIn(result["reason"], report)


class DocumentTests(unittest.TestCase):
    def markdown(self):
        for path in sorted(ROOT.rglob("*.md")):
            if not {".git", ".venv"} & set(path.relative_to(ROOT).parts):
                yield path, path.read_text(encoding="utf-8")

    def test_getting_started_examples_fit_the_envelope(self):
        text = (ROOT / "docs/ai-spec/getting-started.md").read_text(encoding="utf-8")
        blocks = re.findall(r"^```yaml\n(.*?)^```", text, re.M | re.S)
        self.assertGreaterEqual(len(blocks), 2)
        for block in blocks:
            record = yaml.safe_load(block)
            with self.subTest(record.get("id") if isinstance(record, dict) else block[:40]):
                self.assertEqual(errors("document-envelope", record), [])

    def test_project_rules_fit_the_envelope_and_have_unique_ids(self):
        rules = yaml.safe_load((ROOT / ".ai-spec/rules/foundation.yaml").read_text(encoding="utf-8"))
        ids = [rule["id"] for rule in rules]
        self.assertEqual(len(ids), len(set(ids)))
        for rule in rules:
            with self.subTest(rule["id"]):
                self.assertEqual(errors("document-envelope", rule), [])

    def test_every_cited_rule_is_defined(self):
        rules = yaml.safe_load((ROOT / ".ai-spec/rules/foundation.yaml").read_text(encoding="utf-8"))
        defined = {rule["id"] for rule in rules}
        texts = list(self.markdown()) + [(p, p.read_text(encoding="utf-8")) for p in SCHEMAS.values()]
        for path, text in texts:
            with self.subTest(str(path.relative_to(ROOT))):
                self.assertEqual(set(re.findall(r"\bRULE-\d{3}\b", text)) - defined, set())

    def test_relative_links_resolve(self):
        for path, text in self.markdown():
            for link in re.findall(r"\]\(([^)#\s]+)", text):
                if "://" not in link and not link.startswith("mailto:"):
                    with self.subTest(f"{path.relative_to(ROOT)} -> {link}"):
                        self.assertTrue((path.parent / link).exists())


if __name__ == "__main__":
    unittest.main()
