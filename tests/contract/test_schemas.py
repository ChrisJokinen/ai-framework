"""Contract tests for the provisional schemas, their examples, and the project rules.

Run from the repository root:

    python3 -m pip install -r tests/requirements.txt
    python3 -m unittest discover -s tests/contract -v
"""
import copy
import json
import re
import sys
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages/ai-spec/src"))

from ai_spec_check import __version__  # noqa: E402
from ai_spec_check.checker import FORMAT_VERSION, OLDER_FORMATS  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
SCHEMAS = {
    "document-envelope": ROOT / "schemas/ai-spec/document-envelope.schema.json",
    "knowledge-record": ROOT / "schemas/domain/knowledge-record.schema.json",
    "change-contract": ROOT / "schemas/semantic/change-contract.schema.json",
    "verification-result": ROOT / "schemas/ai-spec/verification-result.schema.json",
    "checker-config": ROOT / "schemas/ai-spec/checker-config.schema.json",
}
SCHEMA_BASE = "https://raw.githubusercontent.com/ChrisJokinen/ai-framework/main/"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def errors(schema, record):
    """Validate against a schema, or the current one with this name."""
    validator = Draft202012Validator(
        load(SCHEMAS[schema]) if isinstance(schema, str) else schema, format_checker=Draft202012Validator.FORMAT_CHECKER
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


def places(value, path=""):
    """Yield the field and text of each scalar, such as 'criteria.id'. A link's target is under its type."""
    if isinstance(value, dict):
        kind = value.get("type") if path == "relationships" else None
        for name, child in value.items():
            if kind and name == "target":
                yield f"{path}.{kind}", child
            elif not (kind and name == "type"):
                yield from places(child, f"{path}.{name}" if path else name)
    elif isinstance(value, list):
        for child in value:
            yield from places(child, path)
    else:
        yield path, " ".join(str(value).split())


def positions(value, path=()):
    """Yield the exact position and text of each scalar, so that two entries of a list are not mixed up."""
    if isinstance(value, (dict, list)):
        for key, child in value.items() if isinstance(value, dict) else enumerate(value):
            yield from positions(child, (*path, key))
    else:
        yield path, " ".join(str(value).split())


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


def meaning(schema):
    """The schema without its explanatory text."""
    if isinstance(schema, dict):
        return {k: meaning(v) for k, v in schema.items() if not (k in ("$comment", "description") and isinstance(v, str))}
    return [meaning(item) for item in schema] if isinstance(schema, list) else schema


class ReleasedFormatTests(unittest.TestCase):
    """ADR-018: a change that breaks released records comes with a new version and a written fix."""

    RELEASED = {path.stem: load(path) for path in sorted((FIXTURES / "released").glob("v*.json"))}
    RECORDS = ("document-envelope", "knowledge-record", "change-contract", "verification-result")

    def test_every_record_schema_states_the_format_version(self):
        for name in self.RECORDS:
            with self.subTest(name):
                self.assertIn(f"version {FORMAT_VERSION}.", load(SCHEMAS[name])["$comment"])

    def test_this_release_is_stored(self):
        project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        version = re.search(r'^version = "(.+)"', project, re.M)[1]
        self.assertEqual(version, __version__, "pyproject.toml and ai_spec_check/__init__.py differ")
        self.assertIn(f"v{version}", sorted(self.RELEASED), "run python3 tests/store_release.py")

    def test_the_checker_knows_every_released_format(self):
        formats = {release["format_version"] for release in self.RELEASED.values()}
        self.assertEqual(formats - {FORMAT_VERSION}, set(OLDER_FORMATS))

    def test_a_changed_schema_has_a_new_version(self):
        """Compare with every release of this format: the newest was stored from the current schemas."""
        for release, content in self.RELEASED.items():
            for name in self.RECORDS if content["format_version"] == FORMAT_VERSION else []:
                with self.subTest(f"{release} {name}"):
                    self.assertEqual(meaning(load(SCHEMAS[name])), meaning(content["schemas"][name]))

    def test_released_samples_fit_their_own_format(self):
        for release, content in self.RELEASED.items():
            for name, cases in content["samples"].items():
                for case in cases:
                    with self.subTest(f"{release} {name}: {case['name']}"):
                        self.assertEqual(errors(content["schemas"][name], case["record"]), [])

    def test_released_samples_still_fit_or_have_a_fix(self):
        fixes = {(fix["schema"], fix["sample"]): fix for fix in load(FIXTURES / "released/fixes.json")}
        used = set()
        for release, content in self.RELEASED.items():
            for name, cases in content["samples"].items():
                for case in cases:
                    with self.subTest(f"{release} {name}: {case['name']}"):
                        found, key = errors(name, case["record"]), (name, case["name"])
                        if found:
                            self.assertIn(key, fixes, f"add a fix to released/fixes.json for: {found}")
                            self.assertEqual(errors(name, patched(case["record"], fixes[key]["fix"])), [])
                            used.add(key)
        self.assertEqual(used, set(fixes), "every fix is still needed")


    def test_no_format_rejects_a_result_that_an_earlier_one_accepted(self):
        """ADR-030: a recorded result cannot be edited, so nobody could apply a fix."""
        found = 0
        for release, content in self.RELEASED.items():
            for case in content["samples"].get("verification-result", []):
                found += 1
                with self.subTest(f"{release}: {case['name']}"):
                    self.assertEqual(errors("verification-result", case["record"]), [])
        self.assertTrue(found)
        self.assertNotIn("verification-result", [fix["schema"] for fix in load(FIXTURES / "released/fixes.json")])

    def test_a_fix_says_which_values_it_loses(self):
        """ADR-030: 'loses' gives each value of the old sample that the fixed one no longer has, and why."""
        fixes = {(fix["schema"], fix["sample"]): fix for fix in load(FIXTURES / "released/fixes.json")}
        for release, content in self.RELEASED.items():
            for name, cases in content["samples"].items():
                for case in cases:
                    fix = fixes.get((name, case["name"]))
                    if fix and errors(name, case["record"]):
                        with self.subTest(f"{release} {name}: {case['name']}"):
                            kept = set(positions(patched(case["record"], fix["fix"])))
                            lost = {value for place, value in positions(case["record"]) if (place, value) not in kept}
                            self.assertEqual(lost, set(fix.get("loses", {})))
                            self.assertTrue(all(reason.strip() for reason in fix.get("loses", {}).values()))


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

    def test_every_mapped_value_is_stated_or_listed_as_inferred(self):
        """A value is stated if the source has it in a field that 'fields' maps to its place."""
        mapping = load(FIXTURES / "mapped/openapprentice.json")
        used = set()
        for item in mapping["records"]:
            with self.subTest(item["record"]["id"]):
                record, listed = copy.deepcopy(item["record"]), set(item["inferred"])
                links = {f"{link['type']} {link['target']}": link for link in record.get("relationships", [])}
                for name in listed & set(links):
                    self.assertEqual(links[name].get("confidence"), "inferred", "or a report would count the link")
                    record["relationships"].remove(links[name])
                for kind in {link["type"] for link in record.get("relationships", [])}:
                    sure = {link.get("confidence") for link in record["relationships"] if link["type"] == kind}
                    self.assertEqual(len(sure), 1, f"some '{kind}' links lost the confidence that the source gives them")
                stated = set()
                for field, value in places(yaml.safe_load(item["source_text"])):
                    for place in mapping["fields"].get(field, []):
                        stated.add((place, value))
                        used |= {(field, place)} if (place, value) in set(places(record)) else set()
                added = {place for place, value in places(record) if (place, value) not in stated}
                added -= set(mapping["framework_words"])
                self.assertEqual(added, listed - set(links))
                self.assertTrue(all(reason.strip() for reason in item["inferred"].values()))
        self.assertEqual(used, {(field, place) for field, to in mapping["fields"].items() for place in to})

    def test_mapped_criteria_keep_their_ids_and_wording_together(self):
        found = 0
        for item in load(FIXTURES / "mapped/openapprentice.json")["records"]:
            source = yaml.safe_load(item["source_text"])
            if isinstance(source, dict) and "acceptance_criteria" in source:
                found += 1
                with self.subTest(item["record"]["id"]):
                    self.assertEqual(item["record"]["criteria"], source["acceptance_criteria"])
        self.assertEqual(found, 2)

    def test_no_approval_is_inferred(self):
        """RULE-004: only a person approves, so a mapping may not work one out from other text."""
        for item in load(FIXTURES / "mapped/openapprentice.json")["records"]:
            with self.subTest(item["record"]["id"]):
                for place in item["inferred"]:
                    self.assertNotIn(place.split(".")[0], ("lifecycle", "approval", "decision_status"))

    def test_framework_records_for_openapprentice_are_kept_apart(self):
        """The check and result were written here. OpenApprentice does not have them."""
        mapping = load(FIXTURES / "mapped/openapprentice.json")
        feature = next(r["record"] for r in mapping["records"] if r["record"]["id"] == "FEATURE-033")
        check, result = (item["record"] for item in mapping["written_here"]["records"])
        self.assertEqual(errors("document-envelope", check), [])
        self.assertEqual(errors("verification-result", result), [])
        self.assertFalse({check["id"], result["id"]} & {r["record"]["id"] for r in mapping["records"]})
        link = next(r for r in feature["relationships"] if r["target"] == check["id"])
        self.assertEqual(result["check"], f"{check['id']}@{check['version']}")
        self.assertEqual(result["commit"], mapping["source"]["revision"])
        self.assertEqual(
            result["specifications"], [f"FEATURE-033@{feature['version']}#{name}" for name in link["criteria"]]
        )
        self.assertEqual(link["criteria"], [c["id"] for c in feature["criteria"]])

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

    def test_getting_started_examples_fit_their_schema(self):
        text = (ROOT / "docs/ai-spec/getting-started.md").read_text(encoding="utf-8")
        blocks = re.findall(r"^```yaml\n(.*?)^```", text, re.M | re.S)
        self.assertGreaterEqual(len(blocks), 2)
        for block in blocks:
            record = yaml.safe_load(block)
            with self.subTest(record.get("id") if isinstance(record, dict) else block[:40]):
                self.assertEqual(errors("document-envelope" if "kind" in record else "verification-result", record), [])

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

    def test_install_commands_name_this_release(self):
        """The guide tells readers to pin a release, so its own commands do. Change them with the version."""
        found = 0
        for path, text in self.markdown():
            for pin in re.findall(r"install \S*git\+https://github\.com/ChrisJokinen/ai-framework(\S*)", text):
                found += 1
                with self.subTest(str(path.relative_to(ROOT))):
                    self.assertEqual(pin, f"@v{__version__}")
        self.assertGreaterEqual(found, 2)

    def test_relative_links_resolve(self):
        for path, text in self.markdown():
            for link in re.findall(r"\]\(([^)#\s]+)", text):
                if "://" not in link and not link.startswith("mailto:"):
                    with self.subTest(f"{path.relative_to(ROOT)} -> {link}"):
                        self.assertTrue((path.parent / link).exists())


if __name__ == "__main__":
    unittest.main()
