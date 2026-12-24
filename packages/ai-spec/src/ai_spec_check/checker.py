"""Check specification records against a project's checker configuration."""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import unquote

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry

from . import __version__
from .readers import heading_anchors, parse_json, parse_tables, parse_yaml, prose_lines

SCHEMAS = {
    "document-envelope": "ai-spec/document-envelope.schema.json",
    "knowledge-record": "domain/knowledge-record.schema.json",
    "change-contract": "semantic/change-contract.schema.json",
}
CONFIG_VERSIONS = ("0.1",)
CONFIG_SCHEMA = "ai-spec/checker-config.schema.json"

# ADR-015: these characters mark paths, headings, versions, and other projects.
RESERVED = re.compile(r"[\s/#@:]")
PROJECT = r"[a-z][a-z0-9-]*:"
VERSION = r"@[A-Za-z0-9_]+(?:[.+-][A-Za-z0-9_]+)*"
REFERENCE = re.compile(rf"(?P<project>{PROJECT})?(?P<id>[^\s/#@:]+)(?P<version>{VERSION})?")

CODE_SPAN = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")

FORMATS = FormatChecker(formats=["date"])


@FORMATS.checks("date-time")
def _is_date_time(value: object) -> bool:
    """jsonschema ignores date-time unless an extra package is installed."""
    if not isinstance(value, str):
        return True
    match = re.fullmatch(
        r"(\d{4}-\d\d-\d\d)[Tt](\d\d:\d\d:\d\d)(?:\.\d+)?(?:[Zz]|[+-](?:[01]\d|2[0-3]):[0-5]\d)", value
    )
    try:
        return bool(match and datetime.fromisoformat(f"{match[1]}T{match[2]}"))
    except ValueError:
        return False


class ConfigError(Exception):
    """The configuration cannot be used, so nothing was checked."""


@dataclass(frozen=True, order=True)
class Finding:
    where: str
    code: str
    message: str


@dataclass
class Record:
    where: str
    path: str
    data: dict[str, Any]


@dataclass
class Report:
    errors: set[Finding] = field(default_factory=set)
    warnings: set[Finding] = field(default_factory=set)
    accepted: dict[Finding, str] = field(default_factory=dict)  # finding -> reason
    summary: list[str] = field(default_factory=list)


def bundled_schema(name: str) -> dict:
    here = Path(__file__).resolve()
    for folder in (here.parent / "schemas", here.parents[4] / "schemas"):
        if (folder / name).is_file():
            return json.loads((folder / name).read_text(encoding="utf-8"))
    raise ConfigError(f"bundled schema {name} is missing; reinstall ai-spec-check")


def schema_errors(schema: dict, record: Any) -> list[str]:
    # An explicit empty registry stops a $ref from being fetched over the network.
    validator = Draft202012Validator(schema, format_checker=FORMATS, registry=Registry())
    return [f"{error.json_path}: {error.message}" for error in validator.iter_errors(record)]


def select(value: Any, parts: list[str]) -> Iterator[Any]:
    """Yield the values at a dotted path, looking inside lists on the way."""
    if not parts:
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from select(item, parts)
    elif isinstance(value, dict):
        whole = ".".join(parts)
        if whole in value:
            yield value[whole]
        elif parts[0] in value:
            yield from select(value[parts[0]], parts[1:])


def holders(value: Any, parts: list[str]) -> Iterator[tuple[dict, str]]:
    """Yield each mapping, and its key, that select() takes a value from."""
    if isinstance(value, list):
        for item in value:
            yield from holders(item, parts)
    elif isinstance(value, dict):
        whole = ".".join(parts)
        if whole in value:
            yield value, whole
        elif len(parts) > 1 and parts[0] in value:
            yield from holders(value[parts[0]], parts[1:])


def leaves(value: Any) -> Iterator[Any]:
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from leaves(item)
    elif value is not None:
        yield value


class Checker:
    def __init__(self, root: Path, config: dict) -> None:
        self.root = root.resolve()
        self.config = config
        self.sets: dict[str, dict] = config["sets"]
        self.report = Report()
        self.records: dict[str, list[Record]] = {}
        self.ids: dict[str, dict[str, Record]] = {name: {} for name in self.sets}
        # (set, field) -> ID -> positions of the records that name it
        self.referenced: dict[tuple[str, str], dict[str, set[int]]] = {}
        self.cited_files: dict[tuple[str, str], set[Path]] = {}
        self.texts: dict[Path, str | None] = {}
        self.anchors: dict[Path, set[str]] = {}
        self.validate_config()

    def error(self, where: str, code: str, message: str) -> None:
        self.report.errors.add(Finding(where, code, message))

    def warn(self, where: str, code: str, message: str) -> None:
        self.report.warnings.add(Finding(where, code, message))

    # --- configuration -----------------------------------------------------

    def validate_config(self) -> None:
        def known(name: str, where: str, need_ids: bool = True) -> None:
            if name not in self.sets:
                raise ConfigError(f"{where} names unknown set '{name}'")
            if need_ids and "id" not in self.sets[name]:
                raise ConfigError(f"{where} needs set '{name}' to define an id")

        def declared(name: str, kind: str, value: str, where: str) -> None:
            known(name, where, need_ids=False)
            if value not in [item["field"] for item in self.sets[name].get(kind, [])]:
                raise ConfigError(f"{where}: '{value}' is not in the {kind} of set '{name}'")

        for name, spec in self.sets.items():
            for reference in spec.get("references", []):
                for target in reference["to"]:
                    known(target, f"sets.{name}.references")
        for item in self.config.get("mentions", []):
            for name in item["sets"]:
                known(name, "mentions")
        for item in self.config.get("coverage", []):
            known(item["every"], "coverage")
            for name in [item["field"]] + ([item["with"]] if "with" in item else []):
                declared(item["in"], "references", name, "coverage")
        for item in self.config.get("registered_files", []):
            declared(item["in"], "paths", item["field"], "registered_files")
        for item in self.config.get("numbered_sections", []):
            known(item["set"], "numbered_sections")
            declared(item["set"], "paths", item["field"], "numbered_sections")
            if re.compile(item["heading"]).groups != 1:
                raise ConfigError("numbered_sections.heading needs exactly one group, the number")
            groups = set(re.compile(item["citation"]).groupindex)
            if groups - {"occurrence"} != {"id", "section"}:
                raise ConfigError("numbered_sections.citation needs groups named id and section, and optionally occurrence")

    def schema(self, name: str) -> dict:
        if name in SCHEMAS:
            return bundled_schema(SCHEMAS[name])
        path = self.inside(name)
        try:
            schema = parse_json(path.read_text(encoding="utf-8")) if path else None
            if not isinstance(schema, dict):
                raise ValueError("not a JSON object inside the project")
            Draft202012Validator.check_schema(schema)
        except Exception as exc:
            raise ConfigError(f"schema {name} cannot be used: {str(exc).splitlines()[0]}") from exc
        return schema

    # --- files -------------------------------------------------------------

    def inside(self, relative: str) -> Path | None:
        """Resolve a project-relative path; None if it leaves the project."""
        path = (self.root / relative).resolve()
        return path if path == self.root or self.root in path.parents else None

    def name(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def files(self, item: dict, where: str) -> list[Path]:
        excluded = {p.resolve() for pattern in item.get("exclude", []) for p in self.root.glob(pattern)}
        found: set[Path] = set()
        for pattern in item["files"]:
            matches = {p for p in self.root.glob(pattern) if p.is_file()}
            if not matches:
                self.error(where, "no-files", f"'{pattern}' matches no files, so nothing was checked")
            for match in matches:
                if self.inside(str(match)) is None:
                    self.error(where, "outside-project", f"'{self.name(match)}' links outside the project")
                elif match.resolve() not in excluded:
                    found.add(match.resolve())
        return sorted(found)

    def text(self, path: Path) -> str | None:
        """Return the file's text, or report it as unreadable once."""
        if path not in self.texts:
            try:
                self.texts[path] = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                self.texts[path] = None
                self.error(self.name(path), "unreadable", f"cannot be read: {exc}")
        return self.texts[path]

    # --- records -----------------------------------------------------------

    def load_set(self, name: str, spec: dict) -> list[Record]:
        records: list[Record] = []
        for path in self.files(spec, f"sets.{name}"):
            text = self.text(path)
            if text is None:
                continue
            where = self.name(path)
            try:
                if "table" in spec:
                    rows = parse_tables(text, spec["table"])
                    records += [Record(f"{where}:{line}", where, row) for line, row in rows]
                    continue
                if path.suffix.lower() == ".json":
                    document = parse_json(text)
                elif path.suffix.lower() in (".yaml", ".yml"):
                    document = parse_yaml(text)
                else:
                    raise ValueError("only YAML, JSON, and Markdown tables (with 'table') are supported")
                if "records" in spec:
                    values = list(select(document, spec["records"].split(".")))
                    if len(values) != 1 or not isinstance(values[0], list):
                        raise ValueError(f"'{spec['records']}' is not a list of records")
                    document = values[0]
                entries = document if isinstance(document, list) else [document]
                if not all(isinstance(entry, dict) for entry in entries):
                    raise ValueError("expected a mapping or a list of mappings")
            except (ValueError, RecursionError) as exc:
                self.error(where, "unreadable", f"records cannot be read: {exc}")
                continue
            for index, entry in enumerate(entries):
                label = entry.get(spec["id"]["field"]) if "id" in spec else None
                suffix = f" {label}" if isinstance(label, str) and label else f" [{index}]"
                records.append(Record(where + (suffix if len(entries) > 1 or label else ""), where, entry))
        return records

    def register(self, name: str, spec: dict) -> None:
        for record in self.records[name]:
            identifier = record.data.get(spec["field"])
            if not isinstance(identifier, str) or not re.fullmatch(spec["pattern"], identifier):
                self.error(record.where, "bad-id", f"id {identifier!r} does not match {spec['pattern']}")
                continue
            if RESERVED.search(identifier):
                self.error(record.where, "bad-id", f"id {identifier!r} contains a space or one of / # @ :, which are reserved")
                continue
            first = next((ids[identifier] for ids in self.ids.values() if identifier in ids), None)
            if first:
                self.error(record.where, "duplicate-id", f"{identifier} is already defined in {first.where}")
            else:
                self.ids[name][identifier] = record

    def unused(self, where: str, field_name: str) -> None:
        self.error(
            where, "field-never-used",
            f"no record has '{field_name}', so it was not checked; fix the name or mark it optional",
        )

    def items(self, name: str, spec: dict, kind: str) -> Iterator[tuple[int, Record, Any]]:
        """Yield each value of a configured field, split when a separator is set."""
        present = False
        for position, record in enumerate(self.records[name]):
            for value in select(record.data, spec["field"].split(".")):
                present = True
                if kind == "paths":
                    values = list(self.locators(value))
                else:
                    values = list(leaves(value))
                for item in values:
                    parts = item.split(spec["separator"]) if "separator" in spec and isinstance(item, str) else [item]
                    for part in parts:
                        part = part.strip() if isinstance(part, str) else part
                        if part not in spec.get("none", []):
                            yield position, record, part
        if self.records[name] and not present and not spec.get("optional"):
            self.unused(f"sets.{name}", spec["field"])

    def locators(self, value: Any) -> Iterator[Any]:
        """Like leaves, but joins {path, locator: '#heading'} into one locator."""
        if isinstance(value, dict) and isinstance(value.get("path"), str):
            locator = value.get("locator")
            if locator is None:
                yield value["path"]
            else:
                yield value["path"] + (locator if str(locator).startswith("#") else f"#{locator}")
        elif isinstance(value, (dict, list)):
            for item in value.values() if isinstance(value, dict) else value:
                yield from self.locators(item)
        elif value is not None:
            yield value

    def check_fields(self, name: str, spec: dict) -> None:
        for field_name, rule in spec.get("fields", {}).items():
            present = False
            for record in self.records[name]:
                matches = list(select(record.data, field_name.split(".")))
                present = present or bool(matches)
                values = [v for found in matches for v in leaves(found)]
                values = [v for v in values if not (isinstance(v, str) and not v.strip())]
                if not values and rule.get("required"):
                    self.error(record.where, "missing-field", f"'{field_name}' is required")
                for value in values:
                    if "values" in rule and value not in rule["values"]:
                        self.error(record.where, "bad-value", f"'{field_name}' is {value!r}, not one of {rule['values']}")
                    if "pattern" in rule and not re.fullmatch(rule["pattern"], str(value)):
                        self.error(record.where, "bad-value", f"'{field_name}' {value!r} does not match {rule['pattern']}")
            if self.records[name] and not present and not (rule.get("required") or rule.get("optional")):
                self.unused(f"sets.{name}", field_name)

    def check_references(self, name: str, spec: dict) -> int:
        count = 0
        for reference in spec.get("references", []):
            targets = reference["to"]
            seen = self.referenced.setdefault((name, reference["field"]), {})
            for position, record, value in self.items(name, reference, "references"):
                count += 1
                if reference.get("paths") and isinstance(value, str) and "/" in value:
                    self.check_path(record.where, reference["field"], self.root, value)
                    continue
                parsed = REFERENCE.fullmatch(value) if isinstance(value, str) else None
                if parsed and parsed["project"]:
                    self.warn(record.where, "unchecked", f"{value} is in another project and was not checked")
                elif parsed and any(parsed["id"] in self.ids[target] for target in targets):
                    seen.setdefault(parsed["id"], set()).add(position)
                    self.check_version(record.where, parsed["id"], parsed["version"])
                else:
                    found = next((n for n, ids in self.ids.items() if parsed and parsed["id"] in ids), None)
                    self.error(
                        record.where, "wrong-kind" if found else "unknown-id",
                        f"'{reference['field']}' names {value!r}, which is "
                        + (f"in {found}, not " if found else "not defined in ") + ", ".join(targets),
                    )
            for record in self.records[name]:
                self.check_stated_versions(record, reference["field"], targets)
        return count

    def check_stated_versions(self, record: Record, field_name: str, targets: list[str]) -> None:
        """Check a version kept beside a reference, such as target_version beside target."""
        for holder, key in holders(record.data, field_name.split(".")):
            for version in leaves(holder.get(f"{key}_version")):
                for value in leaves(holder[key]):
                    identifier = str(value).strip()
                    if any(identifier in self.ids[target] for target in targets):
                        self.check_version(record.where, identifier, f"@{str(version).strip()}")

    def check_version(self, where: str, identifier: str, version: str | None) -> None:
        """Warn when a reference such as '@2' names a version that is not the current one."""
        if version is None:
            return
        current = next(ids[identifier] for ids in self.ids.values() if identifier in ids).data.get("version")
        if current is None or str(current) != version[1:]:
            states = "states no version" if current is None else f"is now version {current}"
            self.warn(where, "version-mismatch", f"names {identifier} version {version[1:]}, but {identifier} {states}")

    # --- evidence ----------------------------------------------------------

    def check_target(self, where: str, base: Path, target: str, code: str) -> Path | None:
        """Check a path with an optional #heading; return the file if it exists."""
        path_text, _, fragment = target.partition("#")
        path = (base / path_text).resolve() if path_text else base
        if path != self.root and self.root not in path.parents:
            self.error(where, code, f"'{target}' is outside the project")
            return None
        if not path.exists():
            self.error(where, code, f"'{path_text}' does not exist")
            return None
        if fragment and path.suffix.lower() == ".md" and path.is_file():
            if path not in self.anchors:
                text = self.text(path)
                if text is None:
                    return None
                self.anchors[path] = heading_anchors(text)
            if fragment not in self.anchors[path]:
                self.error(where, "missing-heading", f"'{path_text or self.name(path)}' has no heading '#{fragment}'")
        elif fragment:
            self.warn(where, "unchecked", f"'#{fragment}' in {path_text} was not checked; only Markdown headings are")
        return path

    def check_paths(self, name: str, spec: dict) -> int:
        count = 0
        for item in spec.get("paths", []):
            files = self.cited_files.setdefault((name, item["field"]), set())
            base = self.root / item.get("base", ".")
            for _, record, value in self.items(name, item, "paths"):
                count += 1
                path = self.check_path(record.where, item["field"], base, value)
                if path:
                    files.add(path)
        return count

    def check_path(self, where: str, field_name: str, base: Path, value: Any) -> Path | None:
        if not isinstance(value, str) or not value or value.startswith("#"):
            self.error(where, "missing-file", f"'{field_name}' value {value!r} is not a path")
        elif re.match(r"[a-z][a-z0-9+.-]*://", value, re.I):
            self.warn(where, "unchecked", f"{value} is external and was not checked")
        else:
            return self.check_target(where, base, value, "missing-file")
        return None

    def check_registered_files(self) -> None:
        for item in self.config.get("registered_files", []):
            for path in self.files(item, "registered_files"):
                if path not in self.cited_files[(item["in"], item["field"])]:
                    self.error(self.name(path), "unregistered-file", f"is not listed in '{item['field']}' of {item['in']}")

    def check_numbered_sections(self) -> None:
        for item in self.config.get("numbered_sections", []):
            spec = next(p for p in self.sets[item["set"]]["paths"] if p["field"] == item["field"])
            sections: dict[str, Counter[str]] = {}
            for identifier, record in self.ids[item["set"]].items():
                counts: Counter[str] = Counter()
                for value in select(record.data, item["field"].split(".")):
                    for locator in self.locators(value):
                        path = self.inside(f"{spec.get('base', '.')}/{str(locator).partition('#')[0]}")
                        text = self.text(path) if path and path.is_file() else None
                        for _, line in prose_lines(text or ""):
                            match = re.match(item["heading"], line)
                            if match:
                                counts[match.group(1)] += 1
                sections[identifier] = counts
            total = 0
            for path in self.files(item, "numbered_sections"):
                for number, line in enumerate((self.text(path) or "").splitlines(), 1):
                    where = f"{self.name(path)}:{number}"
                    matches = list(re.finditer(item["citation"], line))
                    self.check_markers(where, line, item.get("marker"), matches)
                    for match in matches:
                        total += 1
                        cited, section = match["id"], match["section"]
                        occurrence = match.groupdict().get("occurrence")
                        if cited not in sections:
                            self.error(where, "unknown-id", f"{cited} is not defined")
                        elif not sections[cited][section]:
                            self.error(where, "missing-section", f"{cited} has no section {section}")
                        elif occurrence:
                            if not 1 <= int(occurrence) <= sections[cited][section]:
                                self.error(
                                    where, "missing-section",
                                    f"{cited} has {sections[cited][section]} sections numbered {section}, not {occurrence}",
                                )
                        elif sections[cited][section] > 1:
                            self.warn(where, "ambiguous-section", f"{cited} has {sections[cited][section]} sections numbered {section}")
            self.report.summary.append(f"numbered sections: {total} citations")

    def check_markers(self, where: str, line: str, marker: str | None, citations: list[re.Match]) -> None:
        """Report a marker such as '§' that no citation covers, except in code spans."""
        if not marker:
            return
        read = [match.span() for match in citations]
        read += [match.span() for match in CODE_SPAN.finditer(line)]
        for match in re.finditer(re.escape(marker), line):
            if not any(start <= match.start() < end for start, end in read):
                text = line[max(0, match.start() - 12):match.end() + 8].strip()
                self.error(where, "unread-citation", f"'{marker}' in '{text}' is not a complete citation, so it was not checked")

    # --- documents ---------------------------------------------------------

    def check_mentions(self) -> None:
        for item in self.config.get("mentions", []):
            defined = set().union(*(self.ids[name] for name in item["sets"]))
            patterns = "|".join(f"(?:{self.sets[name]['id']['pattern']})" for name in item["sets"])
            pattern = re.compile(rf"(?<![\w-])(?:{PROJECT})?(?:{patterns})(?:{VERSION})?(?!\w)")
            total = 0
            for path in self.files(item, "mentions"):
                for number, line in enumerate((self.text(path) or "").splitlines(), 1):
                    for match in pattern.finditer(line):
                        total += 1
                        where, (identifier, at, version) = f"{self.name(path)}:{number}", match.group().partition("@")
                        if ":" in identifier:
                            self.warn(where, "unchecked", f"{match.group()} is in another project and was not checked")
                        elif identifier not in defined:
                            self.error(where, "unknown-id", f"{identifier} is not defined")
                        else:
                            self.check_version(where, identifier, at + version or None)
            self.report.summary.append(f"mentions: {total} IDs in text")

    def check_links(self) -> None:
        if "links" not in self.config:
            return
        total = 0
        for path in self.files(self.config["links"], "links"):
            for number, line in prose_lines(self.text(path) or ""):
                line = CODE_SPAN.sub("", line)
                targets = re.findall(r"\]\(\s*(?:<([^>]*)>|([^\s)]+))", line)
                targets += re.findall(r"^ {0,3}\[[^\]]+\]:\s*(?:<([^>]*)>|(\S+))", line)
                for bracketed, plain in targets:
                    target = unquote(bracketed or plain)
                    if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("//"):
                        continue
                    total += 1
                    base = path if target.startswith("#") else path.parent
                    self.check_target(f"{self.name(path)}:{number}", base, target, "broken-link")
        self.report.summary.append(f"links: {total} relative links (external links are not checked)")

    def check_coverage(self) -> None:
        for item in self.config.get("coverage", []):
            covered = self.referenced[(item["in"], item["field"])]
            condition, extra = item.get("where"), item.get("with")
            filled = {p for ps in self.referenced[(item["in"], extra)].values() for p in ps} if extra else set()
            needed = 0
            present = not (condition and self.ids[item["every"]])
            for identifier, record in self.ids[item["every"]].items():
                if condition:
                    matches = list(select(record.data, condition["field"].split(".")))
                    present = present or bool(matches)
                    values = [v for found in matches for v in leaves(found)]
                    if not set(map(str, values)) & set(condition["values"]):
                        continue
                needed += 1
                if identifier not in covered:
                    self.error(record.where, "not-covered", f"{identifier} is not in '{item['field']}' of {item['in']}")
                elif extra and not covered[identifier] & filled:
                    self.error(record.where, "not-covered", f"{identifier} has no valid '{extra}' in {item['in']}")
            if not present:
                self.unused("coverage", condition["field"])
            self.report.summary.append(f"coverage: {needed} {item['every']} checked against {item['in']}")

    def accept_warnings(self) -> None:
        """Move expected warnings aside, but only while exactly the expected number match."""
        for item in self.config.get("accepted_warnings", []):
            matches = {
                f for f in self.report.warnings
                if f.code == item["code"] and item["text"] in f.message
                and re.match(re.escape(item["where"]) + r"(?=[: ]|$)", f.where)
            }
            expected = item.get("count", 1)
            if len(matches) < expected:
                self.warn(
                    item["where"], "stale-acceptance",
                    f"accepts {expected} {item['code']} warnings with '{item['text']}', but there are {len(matches)}",
                )
            elif len(matches) == expected:
                self.report.warnings -= matches
                self.report.accepted.update({finding: item["reason"] for finding in matches})

    # --- run ---------------------------------------------------------------

    def run(self) -> Report:
        for name, spec in self.sets.items():
            self.records[name] = self.load_set(name, spec)
            if "id" in spec:
                self.register(name, spec["id"])
        for name, spec in self.sets.items():
            if "schema" in spec:
                schema = self.schema(spec["schema"])
                for record in self.records[name]:
                    try:
                        found = schema_errors(schema, record.data)
                    except Exception as exc:  # such as a $ref that cannot be resolved
                        raise ConfigError(f"schema {spec['schema']} cannot be used: {exc}") from exc
                    for message in found:
                        self.error(record.where, "schema", message)
            self.check_fields(name, spec)
            references, paths = self.check_references(name, spec), self.check_paths(name, spec)
            self.report.summary.append(f"{name}: {len(self.records[name])} records, {references} references, {paths} paths")
            if not self.records[name]:
                self.warn(f"sets.{name}", "empty-set", "has no records")
        self.check_registered_files()
        self.check_numbered_sections()
        self.check_mentions()
        self.check_links()
        self.check_coverage()
        self.accept_warnings()
        return self.report


def load_config(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
        config = parse_json(text) if path.suffix.lower() == ".json" else parse_yaml(text)
    except (OSError, ValueError) as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    version = config.get("version") if isinstance(config, dict) else None
    if version is not None and version not in CONFIG_VERSIONS:
        raise ConfigError(
            f"{path}: configuration version {version!r} is not supported; "
            f"ai-spec-check {__version__} reads {', '.join(CONFIG_VERSIONS)}"
        )
    problems = schema_errors(bundled_schema(CONFIG_SCHEMA), config)
    if problems:
        raise ConfigError(f"{path} is not a valid configuration:\n  " + "\n  ".join(problems))
    return config


def check(root: Path, config: dict) -> Report:
    try:
        return Checker(root, config).run()
    except re.error as exc:
        raise ConfigError(f"invalid regular expression {exc.pattern!r}: {exc}") from exc
