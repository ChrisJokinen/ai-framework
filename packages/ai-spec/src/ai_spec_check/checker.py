"""Check specification records against a project's checker configuration."""
from __future__ import annotations

import json
import os.path
import re
import tempfile
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, NamedTuple
from urllib.parse import unquote

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry

from . import __version__
from .history import HistoryError, Snapshot, changed_files, tracked_files
from .readers import heading_anchors, leftover_conflict, link_targets, parse_json, parse_tables, parse_yaml, prose_lines

SCHEMAS = {
    "document-envelope": "ai-spec/document-envelope.schema.json",
    "knowledge-record": "domain/knowledge-record.schema.json",
    "change-contract": "semantic/change-contract.schema.json",
    "verification-result": "ai-spec/verification-result.schema.json",
}
FORMAT_VERSION = "0.9"  # of the record schemas; see ADR-018 for when it changes
OLDER_FORMATS = ("0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8")  # released before it, oldest first
CHANGES = f"https://github.com/ChrisJokinen/ai-framework/blob/v{__version__}/schemas/README.md"
CONFIG_VERSIONS = ("0.1",)
CONFIG_SCHEMA = "ai-spec/checker-config.schema.json"

# ADR-015: these characters mark paths, headings, versions, and other projects.
RESERVED = re.compile(r"[\s/#@:]")
PROJECT = r"[a-z][a-z0-9-]*:"
VERSION = r"@[A-Za-z0-9_]+(?:[.+-][A-Za-z0-9_]+)*"
REFERENCE = re.compile(
    rf"(?P<project>{PROJECT})?(?P<id>[^\s/#@:]+)(?P<version>{VERSION})?(?:#(?P<criterion>[^\s/#@:]+))?"
)

# ADR-016: the kinds of record each relationship type may point to, and whether it may point to a file.
RULES = {"rule", "requirement", "security-requirement"}
ANY = None
TARGETS: dict[str, tuple[set[str] | None, bool]] = {
    "constrained_by": (RULES | {"architecture", "decision"}, False),
    "depends_on": (ANY, False),
    "derived_from": (ANY, True),
    "satisfies": (RULES | {"feature"}, False),
    "implemented_by": (set(), True),
    "verified_by": ({"check"}, True),
    "supported_by": (ANY, True),
    "supersedes": (ANY, False),
    "conflicts_with": (ANY, False),
}
COMPARED = ("document-envelope", "verification-result")  # schemas whose records --since compares
MAY_BE_OLD = ("supersedes", "derived_from")  # types that may point to a record no longer in use
RETIRED = ("superseded", "deprecated", "withdrawn")
# ADR-020: changes to these fields do not need a new approval. The version is compared separately.
NOT_TEXT = {"status", "relationships", "lifecycle", "lifecycle_reason", "approval", "schema_version", "version"}
# ADR-022: secret or personal data may be taken out of these fields of a result, if 'redacted' says so.
REDACTABLE = {"summary", "environment", "output", "redacted"}
STATES = ("passed", "failed", "inconclusive", "errored", "blocked", "skipped")
ANSWERS = ("current", "out of date", "not known")  # whether a result still applies (ADR-023)
# ADR-024 and ADR-026, worst first
CRITERION_STATUSES = ("failing", "unsettled", "out of date", "not run", "not independent", "passing", "file only", "not linked")
NO_CRITERION = "no criterion"  # what a gate calls a record without any (ADR-027)
NO_CODE = "no code linked"
NOT_COUNTED = ("inferred", "uncertain", "unknown")  # the confidence of links that are not coverage
COVERAGE = ("implemented_by", "verified_by", "constrained_by", "satisfies")  # links that --since compares (ADR-029)
LONGEST_LIMIT = 36500  # days, as in the schema (ADR-028)
DATA_FILES = (".yaml", ".yml", ".json")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
NO_LOOPS = ("depends_on", "derived_from", "supersedes", "corrects")
KNOWLEDGE_KINDS = {
    "questioned": "question", "answered": "question", "decided": "decision",
    "assumed": "assumption", "conflicting": "conflict", "observed": "observation",
}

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


def instant(value: object) -> tuple[str, float]:
    """Put valid dates and timestamps in order. A date alone counts as the start of that day in UTC."""
    if not isinstance(value, str) or not (_is_date_time(value) or re.fullmatch(r"\d{4}-\d\d-\d\d", value)):
        return "", 0.0
    seconds, fraction, zone = re.fullmatch(r"([^.Zz+]{10}(?:[Tt][\d:]{8})?)(\.\d+)?(.*)", value).groups()
    offset = "+00:00" if zone in ("", "Z", "z") else zone
    try:
        moment = datetime.fromisoformat(f"{seconds.upper() if len(seconds) > 10 else f'{seconds}T00:00:00'}{offset}")
        return moment.astimezone(timezone.utc).isoformat(), float(fraction or 0)
    except (ValueError, OverflowError):  # such as a date that does not exist
        return "", 0.0


def latest_instant(value: object) -> tuple[str, float]:
    """The last moment that a date or timestamp can mean, to compare with instant()."""
    day = isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value)
    return (instant(f"{value}T23:59:59Z")[0], 1.0) if day else instant(value)


def day_of(value: object) -> date | None:
    """The day of a date or timestamp in UTC, or nothing if it is not one."""
    moment = instant(value)[0]
    return date.fromisoformat(moment[:10]) if moment else None


ID_START = re.compile(rf"(?<![\w-])(?P<project>{PROJECT})?(?=[^\s/#@:])")
ID_END = re.compile(r"[^\s/#@:](?!\w)")
VERSION_AFTER = re.compile(rf"{VERSION}(?!\w)")
MOST_TRIES = 200_000  # possible IDs in one line, so that a very long one does not take very long


def ids_in(line: str, pattern: re.Pattern) -> Iterator[tuple[int, int, str, str | None]]:
    """Yield where each ID in a line of text starts and ends, the ID with its project if it names one, and its version.

    The pattern judges each possible ID on its own, the longest first, as it does for the ID of a record. So '^', '$',
    and conditions such as '(?!...)' cannot see the text around it. What starts inside an ID can follow it as another one.
    Raise ValueError for a line with too many possible IDs.
    """
    ends = [match.end() for match in ID_END.finditer(line)]
    breaks = [match.start() for match in RESERVED.finditer(line)] + [len(line)]
    tries = 0
    for match in ID_START.finditer(line):
        for start, project in ((match.end(), match["project"] or ""), (match.start(), "")):
            first = bisect_right(ends, start)
            last = bisect_right(ends, breaks[bisect_left(breaks, start)])
            tries += last - first
            if tries > MOST_TRIES:
                raise ValueError("the line is too long to look for IDs in it")
            fits = (end for end in reversed(ends[first:last]) if pattern.fullmatch(line[start:end]))
            end = next(fits, None)
            if end:
                version = VERSION_AFTER.match(line, end)
                after = version.end() if version else end
                yield match.start(), after, project + line[start:end], version[0] if version else None
                break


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
    readable: bool = True  # False if written for a format this release does not know


class StatedLink(NamedTuple):
    """A link that says what covers what (ADR-029)."""

    source: str  # the record's ID, or what 'code.linked_by' calls it
    criterion: str | None
    kind: str  # the relationship type, or the field of a record in the project's own format
    target: str


@dataclass
class Report:
    errors: set[Finding] = field(default_factory=set)
    warnings: set[Finding] = field(default_factory=set)
    accepted: dict[Finding, str] = field(default_factory=dict)  # finding -> reason
    summary: list[str] = field(default_factory=list)
    coverage: list[str] = field(default_factory=list)  # the status of each criterion and rule (ADR-024)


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


def same(first: Any, second: Any) -> bool:
    """Equal in content and type; Python treats 1 and True as equal."""
    if type(first) is not type(second):
        return False
    if isinstance(first, dict):
        return first.keys() == second.keys() and all(same(value, second[key]) for key, value in first.items())
    if isinstance(first, list):
        return len(first) == len(second) and all(map(same, first, second))
    return first == second


def equal(first: Any, second: Any) -> bool:
    """Equal as in JSON Schema, where 1 is 1.0 but not true."""
    return first == second and isinstance(first, bool) == isinstance(second, bool)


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


def strings(value: Any) -> list[str]:
    """The text values of a list; the schema reports anything else."""
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def split(value: Any, spec: dict) -> list[Any]:
    """The parts of a configured field's value, if the field has a separator."""
    parts = value.split(spec["separator"]) if "separator" in spec and isinstance(value, str) else [value]
    return [part.strip() if isinstance(part, str) else part for part in parts]


def criteria_of(record: Record) -> list[str]:
    criteria = record.data.get("criteria")
    return strings([item.get("id") for item in criteria if isinstance(item, dict)] if isinstance(criteria, list) else [])


def links_of(record: Record, *kinds: str) -> Iterator[tuple[str, list[str], str | None]]:
    """The target of each link of these types, the criteria it names, and its confidence if that is too low to count."""
    links = record.data.get("relationships")
    for link in links if isinstance(links, list) else []:
        if isinstance(link, dict) and link.get("type") in kinds and isinstance(link.get("target"), str):
            confidence = link.get("confidence")
            yield link["target"].strip(), strings(link.get("criteria")), confidence if confidence in NOT_COUNTED else None


def plain_path(target: str, base: str = ".") -> str:
    """A path in one way of writing it. It always contains '/', so it cannot be taken for an ID. A web address stays as it is."""
    if "://" in target:
        return target
    path, mark, heading = target.partition("#")
    path = os.path.normpath(os.path.join(base, path))
    return ("./" if path == "." else path if "/" in path else f"./{path}") + mark + heading


def plain_id(target: str) -> str:
    """A reference to a record without the version or the criterion, because the report counts it for the whole record."""
    parsed = REFERENCE.fullmatch(target)
    return (parsed["project"] or "") + parsed["id"] if parsed else target


def names_it(link: str, target: str) -> bool:
    """Whether a link names this target, or a folder that contains it."""
    whole = target.partition("#")[0]
    paths = "/" in link and "/" in whole and "://" not in target
    in_folder = link == "./" or whole.startswith(link.removeprefix("./") + "/")
    return link in (target, whole) or paths and in_folder


def why_not_independent(result: dict) -> str:
    """Why a passing review does not count (ADR-026), or nothing if it is stated to be independent."""
    stated = result.get("independence")
    state = stated.get("state") if isinstance(stated, dict) else None
    if state == "independent":
        return ""
    if state == "not_independent":
        return "the reviewer was not independent"
    return ("it is not known" if state == "unknown" else "it does not say") + " whether the reviewer was independent"


def count_statuses(statuses: Iterable[str]) -> str:
    counts = Counter(statuses)
    return ", ".join(f"{counts[status]} {status}" for status in CRITERION_STATUSES if counts[status])


class Checker:
    def __init__(self, root: Path, config: dict, as_of: date | None = None) -> None:
        self.given = Path(os.path.abspath(root))  # as written, so without following links
        self.root = root.resolve()
        self.config = config
        self.sets: dict[str, dict] = config["sets"]
        self.report = Report()
        self.today = as_of or datetime.now(timezone.utc).date()  # the day that decides what has expired (ADR-028)
        if as_of:
            self.report.summary.append(f"expiry judged as of {as_of}, as asked")
        self.records: dict[str, list[Record]] = {}
        self.ids: dict[str, dict[str, Record]] = {name: {} for name in self.sets}
        # (set, field) -> ID -> positions of the records that name it
        self.referenced: dict[tuple[str, str], dict[str, set[int]]] = {}
        self.cited_files: dict[tuple[str, str], set[Path]] = {}
        self.cited_by: dict[tuple[str, str], list[tuple[Record, Path]]] = {}  # the same files, each with the record naming it
        self.compared: str | None = None  # the commit that --since compares with
        # ADR-029: each link that counted at that commit and does not now -> its confidence, if it is only in doubt now
        self.removed: dict[StatedLink, str | None] = {}
        # (record ID, criterion) -> its status without the links to checks that the change removes, if that differs
        self.without_removed: dict[tuple[str, str], str] = {}
        # relationship type -> ID -> the IDs it points to, for the types that may not form a loop
        self.links: dict[str, dict[str, list[str]]] = {kind: {} for kind in NO_LOOPS}
        # ID of a record in use -> (record ID, criterion) -> the status and what explains it, for the criteria it is judged by
        self.judged: dict[str, dict[tuple[str, str], tuple[str, list[str]]]] = {}
        self.corrected: set[str] = set()  # IDs of results that a later one corrects, in any set
        # (set, position) -> why a result is out of date, or cannot be compared (ADR-023)
        self.outdated: dict[tuple[str, int], str] = {}
        self.not_known: dict[tuple[str, int], str] = {}
        self.comparisons: dict[tuple[str, str], tuple[str, str]] = {}  # (commit, check ID) -> both reasons
        self.texts: dict[Path, str | None] = {}
        self.matched: set[Path] = set()  # by any setting, also if excluded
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
        for item in self.config.get("code", {}).get("linked_by", []):
            declared(item["in"], "paths", item["field"], "code.linked_by")
            if "name" in item:
                declared(item["in"], "references", item["name"], "code.linked_by")
        for gate, entries in self.config.get("gates", {}).items():
            for name in (name for entry in entries for name in entry["in"]):
                known(name, f"gates.{gate}")
                if self.sets[name].get("schema") != "document-envelope":
                    raise ConfigError(f"gates.{gate}: set '{name}' does not use the document-envelope schema, so it has no criteria")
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
        self.matched |= excluded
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
        self.matched |= found
        return sorted(found)

    def text(self, path: Path) -> str | None:
        """Return the file's text, or report it as unreadable once."""
        if path not in self.texts:
            try:
                self.texts[path] = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                self.texts[path] = None
                self.error(self.name(path), "unreadable", f"cannot be read: {exc}")
            line = leftover_conflict(self.texts[path] or "", markdown=path.suffix.lower() not in DATA_FILES)
            if line:
                self.texts[path] = None  # what it says is not settled, and records may be missing
                self.error(
                    f"{self.name(path)}:{line}", "merge-conflict",
                    "has a conflict marker that Git left here, so the file was not read; finish the merge",
                )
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

    def list_unread(self, config_path: Path | None) -> None:
        """Name the data files beside the records that no setting matches (ADR-031)."""
        folders = {(self.root / record.path).parent for records in self.records.values() for record in records
                   if Path(record.path).suffix.lower() in DATA_FILES} - {self.root}
        settings = [config_path or self.root / ".ai-spec/checker.yaml", *(self.root / spec.get("schema", "") for spec in self.sets.values())]
        known = self.matched.union(*self.cited_files.values(), (path.resolve() for path in settings))
        unread = sorted(
            self.name(path) for folder in folders for path in folder.iterdir()
            if path.is_file() and path.suffix.lower() in DATA_FILES and path.resolve() not in known
        )
        if unread:
            more = f", and {len(unread) - 5} more" if len(unread) > 5 else ""
            text = "1 file beside your records matches" if len(unread) == 1 else f"{len(unread)} files beside your records match"
            self.report.summary.append(f"not read: {text} no setting: {', '.join(unread[:5])}{more}")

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

    def readable(self, name: str) -> list[tuple[int, Record]]:
        """The set's records with their positions, without those in an unsupported format."""
        return [(position, record) for position, record in enumerate(self.records[name]) if record.readable]

    def unused(self, where: str, field_name: str) -> None:
        self.error(
            where, "field-never-used",
            f"no record has '{field_name}', so it was not checked; fix the name or mark it optional",
        )

    def items(self, name: str, spec: dict, kind: str) -> Iterator[tuple[int, Record, Any, list]]:
        """Yield each value of a configured field, split when a separator is set.

        With it come the versions kept beside it, such as target_version beside target. They are
        left out if one text lists several values, because they may not apply to all of them.
        """
        present = False
        for position, record in self.readable(name):
            for holder, key in holders(record.data, spec["field"].split(".")):
                present, value = True, holder[key]
                versions = list(leaves(holder.get(f"{key}_version")))
                if kind == "paths":
                    values = list(self.locators(value))
                else:
                    values = list(leaves(value))
                for item in values:
                    parts = split(item, spec)
                    for part in parts:
                        if part not in spec.get("none", []):
                            yield position, record, part, versions if len(parts) == 1 else []
        if self.readable(name) and not present and not spec.get("optional"):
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
            for _, record in self.readable(name):
                matches = list(select(record.data, field_name.split(".")))
                present = present or bool(matches)
                values = [v for found in matches for v in leaves(found)]
                values = [v for v in values if not (isinstance(v, str) and not v.strip())]
                if not values and rule.get("required"):
                    self.error(record.where, "missing-field", f"'{field_name}' is required")
                for value in values:
                    if "values" in rule and not any(equal(value, allowed) for allowed in rule["values"]):
                        self.error(record.where, "bad-value", f"'{field_name}' is {value!r}, not one of {rule['values']}")
                    if "pattern" in rule and not re.fullmatch(rule["pattern"], str(value)):
                        self.error(record.where, "bad-value", f"'{field_name}' {value!r} does not match {rule['pattern']}")
            if self.readable(name) and not present and not (rule.get("required") or rule.get("optional")):
                self.unused(f"sets.{name}", field_name)

    def check_references(self, name: str, spec: dict) -> int:
        count = 0
        for reference in spec.get("references", []):
            targets = reference["to"]
            seen = self.referenced.setdefault((name, reference["field"]), {})
            for position, record, value, versions in self.items(name, reference, "references"):
                count += 1
                if reference.get("paths") and isinstance(value, str) and "/" in value:
                    self.check_path(record.where, reference["field"], self.root, value)
                    continue
                identifier = self.check_reference(record.where, reference["field"], value, targets, versions)
                if identifier:
                    seen.setdefault(identifier, set()).add(position)
        return count

    def set_of(self, identifier: str) -> str | None:
        return next((name for name, ids in self.ids.items() if identifier in ids), None)

    def check_reference(
        self, where: str, field_name: str, value: Any, targets: list[str], versions: Iterable = (), hint: str = ""
    ) -> str | None:
        """Check an ID, with an optional project, version, and criterion; return the ID if the targets define it.

        'versions' are those stated beside the reference. A criterion of another version is not looked up.
        """
        parsed = REFERENCE.fullmatch(value) if isinstance(value, str) else None
        if parsed and parsed["project"]:
            self.warn(where, "unchecked", f"{value} is in another project and was not checked")
            return None
        found = self.set_of(parsed["id"]) if parsed else None
        if parsed and found in targets:
            stated = [parsed["version"], *(f"@{str(version).strip()}" for version in versions)]
            current = [self.check_version(where, parsed["id"], version) for version in stated]
            if parsed["criterion"] and all(current):
                self.check_criterion(where, parsed["id"], parsed["criterion"])
            return parsed["id"]
        self.error(
            where, "wrong-kind" if found else "unknown-id",
            f"'{field_name}' names {value!r}, which is "
            + (f"in {found}, not " if found else "not defined in ") + ", ".join(targets) + hint,
        )
        return None

    def check_version(self, where: str, identifier: str, version: str | None) -> bool:
        """Warn when a reference such as '@2' names a version that is not the current one; return if it is current."""
        if version is None:
            return True
        current = self.ids[self.set_of(identifier)][identifier].data.get("version")
        if current is None or str(current) != version[1:]:
            states = "states no version" if current is None else f"is now version {current}"
            self.warn(where, "version-mismatch", f"names {identifier} version {version[1:]}, but {identifier} {states}")
            return False
        return True

    def check_criterion(self, where: str, identifier: str, criterion: str) -> None:
        """Check the last part of a reference such as FEATURE-046#AC-4, which names the current version."""
        home = self.set_of(identifier)
        record, schema = self.ids[home][identifier], self.sets[home].get("schema")
        if schema not in SCHEMAS:
            self.warn(where, "unchecked", f"'{identifier}#{criterion}' names a record in its own format, so '{criterion}' was not checked")
        elif record.readable and criterion not in criteria_of(record):
            self.error(where, "unknown-criterion", f"{identifier} has no criterion '{criterion}'")

    def check_schema(self, name: str, spec: dict) -> None:
        schema = self.schema(spec["schema"])
        for record in self.records[name]:
            version = record.data.get("schema_version") if spec["schema"] in SCHEMAS else None
            if isinstance(version, str) and re.fullmatch(r"\d+\.\d+", version):
                record.readable = version in (*OLDER_FORMATS, FORMAT_VERSION)
            if not record.readable:
                self.error(
                    record.where, "unsupported-version",
                    f"is written for format {version}, so its contents were not checked; "
                    f"ai-spec-check {__version__} reads {', '.join([*OLDER_FORMATS, FORMAT_VERSION])}",
                )
                continue
            try:
                found = schema_errors(schema, record.data)
            except Exception as exc:  # such as a $ref that cannot be resolved
                raise ConfigError(f"schema {spec['schema']} cannot be used: {exc}") from exc
            for message in found:
                self.error(record.where, "schema", message)

    def explain_older_formats(self) -> None:
        """Point out an older format on records with problems that a format change may have caused."""
        codes = {"schema", "unknown-id", "missing-file", "bad-target", "duplicate-link", "self-link", "link-loop",
                 "duplicate-criterion", "unknown-criterion"}
        problems = {finding.where for finding in self.report.errors if finding.code in codes}
        unfit = {finding.where for finding in self.report.errors if finding.code == "schema"}
        unstated = 0
        for name, spec in self.sets.items():
            for record in self.records[name] if spec.get("schema") in SCHEMAS else []:
                version = record.data.get("schema_version")
                # ADR-030: no new format rejects an old result, so the format cannot be the reason there.
                if "schema_version" not in record.data and spec["schema"] != "verification-result":
                    unstated += record.where in unfit
                if version in OLDER_FORMATS and record.where in problems:
                    self.error(
                        record.where, "older-format",
                        f"is written for format {version}, and the format is now {FORMAT_VERSION}, "
                        f"which may explain its other problems; see what changed at {CHANGES}",
                    )
        if unstated:
            text = ("1 record that does not fit its schema states" if unstated == 1 else
                    f"{unstated} records that do not fit their schema state")
            self.report.summary.append(
                f"format: {text} no format version; if written for an older one, see what changed at {CHANGES}"
            )

    # --- relationships -----------------------------------------------------

    def check_relationships(self, name: str, spec: dict) -> int:
        """Apply ADR-016 to records in the envelope format. The schema reports malformed ones."""
        field_name = "relationships.target"
        # A configured reference already checks that the target exists.
        configured = field_name in [item["field"] for item in spec.get("references", [])]
        count = 0
        for _, record in self.readable(name):
            own_criteria = criteria_of(record)
            seen: set[tuple[str, str]] = set()
            relationships = record.data.get("relationships")
            for link in relationships if isinstance(relationships, list) else []:
                kind, target = (link.get("type"), link.get("target")) if isinstance(link, dict) else (None, None)
                if not (isinstance(kind, str) and isinstance(target, str) and target.strip()):
                    continue
                count += 1
                target = target.strip()
                self.check_link_evidence(record.where, link.get("evidence"))
                for criterion in strings(link.get("criteria")):
                    if criterion not in own_criteria:
                        self.error(
                            record.where, "unknown-criterion",
                            f"'{kind}' {target} is about '{criterion}', which is not one of this record's criteria",
                        )
                if "/" in target:
                    path, mark, heading = target.partition("#")
                    same = target if "://" in target else os.path.normpath(path) + mark + heading
                    if kind in TARGETS and not TARGETS[kind][1]:
                        self.error(record.where, "bad-target", f"'{kind}' names the file '{target}', but needs a record")
                    elif not configured:
                        self.check_path(record.where, field_name, self.root, target)
                else:
                    same = self.check_linked_record(name, record, kind, link, target, configured)
                if (kind, same) in seen:
                    self.error(record.where, "duplicate-link", f"'{kind}' names '{target}' more than once")
                seen.add((kind, same))
        return count

    def check_linked_record(self, name: str, record: Record, kind: str, link: dict, target: str, configured: bool) -> str:
        """Check a link to a record; return the target without its version."""
        parsed = REFERENCE.fullmatch(target)
        criterion = parsed["criterion"] if parsed else None
        partial = kind == "supersedes" and criterion
        if partial:
            self.error(record.where, "bad-target", f"'supersedes' names {target}, but replaces whole records, not one criterion")
        identifier = parsed["id"] if parsed and not parsed["project"] else None
        if kind in TARGETS and TARGETS[kind][0] == set():
            elsewhere = parsed and parsed["project"]
            if configured and not elsewhere and not (identifier and self.set_of(identifier)):
                return target  # already reported as undefined
            self.error(
                record.where, "bad-target",
                f"'{kind}' names '{target}', but needs a file; write './{target}' for a file in the top folder",
            )
            return target
        if not configured:
            versions = list(leaves(link.get("target_version")))
            hint = f"; write './{target}' for a file in the top folder" if kind in TARGETS and TARGETS[kind][1] else ""
            identifier = self.check_reference(record.where, "relationships.target", target, list(self.ids), versions, hint)
        if partial or not identifier or not self.set_of(identifier):
            return target
        own = record.data.get("id")
        if identifier == own:
            self.error(record.where, "self-link", f"'{kind}' names the record itself")
        elif kind in self.links and isinstance(own, str):
            self.links[kind].setdefault(own, []).append(identifier)
        if kind in TARGETS and identifier != own:
            self.check_target_kind(name, record, kind, identifier)
        if identifier != own:
            self.check_target_lifecycle(record, kind, identifier)
        return f"{identifier}#{criterion}" if criterion else identifier

    def check_target_kind(self, name: str, record: Record, kind: str, identifier: str) -> None:
        allowed = [record.data.get("kind")] if kind == "supersedes" else TARGETS[kind][0]
        if allowed is ANY:
            return
        home = self.set_of(identifier)
        if not self.ids[home][identifier].readable:
            return
        found = self.ids[home][identifier].data
        schema = self.sets[home].get("schema")
        if schema == "document-envelope":
            actual = found.get("kind")
        elif schema == "knowledge-record":
            actual = KNOWLEDGE_KINDS.get(str(found.get("status")))
        elif schema == "verification-result":
            actual = "verification result"
        else:
            self.warn(
                f"sets.{name}", "unchecked",
                f"'{kind}' names records in {home}, which has its own format, so their kind was not checked",
            )
            return
        if not isinstance(actual, str) or not all(isinstance(value, str) for value in allowed):
            return  # the schema reports a malformed kind or status
        own_kind = ":" in actual and kind not in ("supersedes", "verified_by")  # only a check has the contract's fields
        if actual not in allowed and not own_kind:
            expected = ", ".join(sorted(allowed))
            self.error(record.where, "bad-target", f"'{kind}' names {identifier}, a {actual}, but needs: {expected}")

    def check_criteria(self, name: str) -> None:
        """Apply ADR-021: criterion IDs are unique in a record."""
        for _, record in self.readable(name):
            for criterion, uses in Counter(criteria_of(record)).items():
                if uses > 1:
                    self.error(record.where, "duplicate-criterion", f"has {uses} criteria with the id '{criterion}'")

    # --- approval ----------------------------------------------------------

    def check_approvals(self, name: str) -> None:
        """Apply ADR-019: an approval covers one version. The schema reports a missing one."""
        for _, record in self.readable(name):
            approval, current = record.data.get("approval"), record.data.get("version")
            approved = approval.get("version") if isinstance(approval, dict) else None
            if isinstance(approved, str) and isinstance(current, str) and approved != current:
                self.error(
                    record.where, "approval-mismatch",
                    f"is version {current}, but its approval is for version {approved}; "
                    "approve the new version, or make it a draft without an approval",
                )

    def check_target_lifecycle(self, record: Record, kind: str, identifier: str) -> None:
        home = self.set_of(identifier)
        target = self.ids[home][identifier]
        if self.sets[home].get("schema") != "document-envelope" or not target.readable:
            return
        own, state = record.data.get("lifecycle"), target.data.get("lifecycle")
        if kind == "supersedes" and own == state == "approved":
            self.error(
                record.where, "still-approved",
                f"is approved and supersedes {identifier}, which is still approved; mark {identifier} as superseded",
            )
        elif kind not in MAY_BE_OLD and own not in RETIRED and state in RETIRED:
            self.warn(record.where, "retired-target", f"'{kind}' names {identifier}, which is {state}")

    def check_superseded(self) -> None:
        sets = self.sets_with("document-envelope")
        if any(not record.readable for name in sets for record in self.records[name]):
            return  # the replacement may be a record that could not be read
        replaced = {target for targets in self.links["supersedes"].values() for target in targets}
        for name in sets:
            for record in self.records[name]:
                own = record.data.get("id")
                if record.data.get("lifecycle") == "superseded" and isinstance(own, str) and own not in replaced:
                    self.warn(record.where, "not-replaced", "is superseded, but no record supersedes it")

    def check_link_evidence(self, where: str, evidence: Any) -> None:
        for value in leaves(evidence):
            if isinstance(value, str) and "/" in value:
                self.check_path(where, "relationships.evidence", self.root, value.strip())
            elif isinstance(value, str) and value.strip():
                self.check_reference(where, "relationships.evidence", value.strip(), list(self.ids))

    def check_knowledge(self, name: str, spec: dict) -> None:
        """Apply ADR-017 to knowledge records. The schema reports malformed ones."""
        paths = [item["field"] for item in spec.get("paths", [])]
        references = [item["field"] for item in spec.get("references", [])]
        count = external = 0
        for _, record in self.readable(name):
            evidence = record.data.get("evidence")
            for item in evidence if isinstance(evidence, list) else []:
                source = item.get("source") if isinstance(item, dict) else None
                if not isinstance(source, str) or not source.strip():
                    continue
                count += 1
                source = source.strip()
                if "://" in source:
                    external += 1
                elif item.get("method") != "ask" and not {"evidence.source", "evidence"} & {*paths, *references}:
                    self.check_source(record.where, source)
            self.check_correction(record, "supersedes" in references)
        self.report.summary.append(f"{name}: {count} pieces of evidence ({external} external, not checked)")

    def check_source(self, where: str, source: str) -> None:
        """Warn if a cited file is gone: the evidence may have been read at an older commit."""
        if "/" in source:
            self.check_target(where, self.root, source, "missing-source", gone=self.warn)
            return
        parsed = REFERENCE.fullmatch(source)
        if parsed and (parsed["project"] or self.set_of(parsed["id"])):
            self.check_reference(where, "evidence.source", source, list(self.ids))
        else:
            self.error(
                where, "unknown-id",
                f"'evidence.source' names {source!r}, which is not a defined record; "
                f"write './{source}' for a file in the top folder, or use method 'ask' for a person",
            )

    def check_correction(self, record: Record, configured: bool) -> None:
        own, earlier = record.data.get("id"), record.data.get("supersedes")
        if not isinstance(earlier, str) or not earlier.strip():
            return
        earlier = earlier.strip()
        parsed = REFERENCE.fullmatch(earlier)
        partial = parsed and parsed["criterion"]
        if partial:
            self.error(record.where, "bad-target", f"'supersedes' names {earlier}, but replaces whole records, not one criterion")
        if configured:
            identifier = parsed["id"] if parsed and not parsed["project"] and self.set_of(parsed["id"]) else None
        else:
            identifier = self.check_reference(record.where, "supersedes", earlier, list(self.ids))
        if partial:
            return
        if identifier and identifier == own:
            self.error(record.where, "self-link", "'supersedes' names the record itself")
        elif identifier and isinstance(own, str):
            self.links["supersedes"].setdefault(own, []).append(identifier)

    # --- results -----------------------------------------------------------

    def check_results(self, name: str) -> None:
        """Apply ADR-022 to verification results. The schema reports malformed ones.

        A result is never edited, so each problem here can be fixed in the record it names.
        """
        others = [other for other, spec in self.sets.items() if spec.get("schema") != "verification-result"]
        same_kind = [other for other in self.sets if other not in others]
        for index, record in self.readable(name):
            check, specifications = record.data.get("check"), strings(record.data.get("specifications"))
            if isinstance(check, str):
                identifier = self.check_tested(name, index, record, "check", check, others)
                if identifier:
                    self.check_is_a_check(record, identifier)
            for specification in specifications:
                self.check_tested(name, index, record, "specifications", specification, others)
            ran, until = record.data.get("ran_at"), record.data.get("valid_until")
            if day_of(ran) and day_of(until) and until[:10] < ran[:10]:  # as written, because it is about the day where it ran
                self.error(record.where, "bad-date", f"'valid_until' is {until}, before it ran on {ran[:10]}")
            earlier, own = record.data.get("corrects"), record.data.get("id")
            if not isinstance(earlier, str) or not REFERENCE.fullmatch(earlier) or RESERVED.search(earlier):
                continue
            if self.check_reference(record.where, "corrects", earlier, same_kind) is None:
                continue
            if earlier == own:
                self.error(record.where, "self-link", "'corrects' names the result itself")
                continue
            self.corrected.add(earlier)
            if isinstance(own, str):
                self.links["corrects"].setdefault(own, []).append(earlier)
            was = self.ids[self.set_of(earlier)][earlier].data.get("check")
            if isinstance(was, str) and isinstance(check, str) and was.partition("@")[0] != check.partition("@")[0]:
                self.error(record.where, "bad-target", f"'corrects' names {earlier}, a result of another check, {was}")

    def check_tested(self, name: str, index: int, record: Record, field_name: str, value: str, targets: list[str]) -> str | None:
        """Check a record that a result names, and return its ID if it is defined.

        An earlier version makes the result out of date, but it is not a problem: the result is still
        true of what it tested.
        """
        parsed, not_known = REFERENCE.fullmatch(value), self.not_known
        if not parsed or not parsed["version"]:
            not_known[name, index] = f"'{field_name}' is malformed"
            return None  # the schema reports it
        if parsed["project"]:
            self.warn(f"sets.{name}", "unchecked", f"'{field_name}' names records in {parsed['project'][:-1]}, which were not checked")
            not_known[name, index] = f"{parsed['project']}{parsed['id']} was not checked"
            return None
        home = self.set_of(parsed["id"])
        if home not in targets:
            not_known[name, index] = f"{parsed['id']} was not found"
            hint = "" if home else "; if it was deleted, restore it and mark it withdrawn"
            self.check_reference(record.where, field_name, value, targets, hint=hint)
            return None
        found = self.ids[home][parsed["id"]]
        version = found.data.get("version")
        if not found.readable:
            not_known[name, index] = f"{parsed['id']} was not checked"
        elif version is None:
            not_known[name, index] = f"{parsed['id']} has no version"
            self.check_version(record.where, parsed["id"], parsed["version"])
        elif str(version) != parsed["version"][1:]:
            self.outdated[name, index] = f"{parsed['id']} is now version {version}"
        elif parsed["criterion"] and self.sets[home].get("schema") not in SCHEMAS:
            not_known[name, index] = f"the criterion in {parsed['id']} was not checked"
            self.warn(
                f"sets.{name}", "unchecked",
                f"'{field_name}' names criteria of records in {home}, which has its own format, so they were not checked",
            )
        elif parsed["criterion"]:
            if parsed["criterion"] not in criteria_of(found):
                not_known[name, index] = f"{parsed['id']} has no criterion {parsed['criterion']}"
            self.check_criterion(record.where, parsed["id"], parsed["criterion"])
        return parsed["id"]

    def check_is_a_check(self, record: Record, identifier: str) -> None:
        home = self.set_of(identifier)
        found = self.ids[home][identifier]
        if self.sets[home].get("schema") != "document-envelope":
            self.error(record.where, "bad-target", f"'check' names {identifier}, which is not a check record")
        elif found.readable and isinstance(found.data.get("kind"), str) and found.data["kind"] != "check":
            self.error(record.where, "bad-target", f"'check' names {identifier}, a {found.data['kind']}, but needs a check")

    # --- out-of-date results -----------------------------------------------

    def check_affected_by(self, name: str) -> None:
        """Report files that a check lists but that do not exist: a change to them would never be noticed."""
        for _, record in self.readable(name):
            if record.data.get("kind") != "check" or record.data.get("lifecycle") in RETIRED:
                continue
            for entry in self.affected_by(record):
                pattern = os.path.normpath(entry)
                try:
                    outside = os.path.isabs(pattern) or self.inside(pattern) is None
                    missing = not outside and not (self.root / pattern).exists() and not any(self.root.glob(pattern))
                except (OSError, ValueError):  # not usable as a name or a pattern
                    outside, missing = False, True
                if outside:
                    self.error(record.where, "outside-project", f"'affected_by' names '{entry}', which is not a relative path inside the project")
                elif missing:
                    self.error(record.where, "missing-file", f"'affected_by' names '{entry}', which matches no file")

    @staticmethod
    def affected_by(record: Record) -> list[str]:
        payload = record.data.get("payload")
        listed = payload.get("affected_by") if isinstance(payload, dict) else None
        return [entry for entry in (listed if isinstance(listed, list) else []) if isinstance(entry, str) and entry.strip()]

    def compare_files(self, commit: str, identifier: str) -> tuple[str, str]:
        """Say why the files that affect a check differ from this commit, or cannot be compared; blank if neither."""
        entries = self.affected_by(self.ids[self.set_of(identifier)][identifier])
        payload = self.check_payload(identifier)
        if payload.get("affected_by") == [] and "valid_for_days" in payload:
            return "", ""  # no project file can change the outcome; its time limit is judged separately (ADR-028)
        if not entries:
            return "", f"{identifier} has no 'affected_by'"
        patterns, not_known = [], ""
        try:
            for entry in entries:
                path = os.path.normpath(entry)
                exists = (self.root / path).exists()  # then it is a name, even if it has characters such as '['
                patterns.append(f":({'literal' if exists else 'glob'}){path}")
            changed = changed_files(self.root, commit, patterns)
            files: dict[str, bool] = {}
            for entry, pattern in zip(entries, patterns):
                matching = tracked_files(self.root, pattern)
                files.update(matching)
                if not matching:
                    not_known = not_known or f"'{entry}' is not in Git"
            for name in sorted(name for name, is_link in files.items() if is_link):
                if not self.leads_to(name, files):
                    not_known = not_known or f"'{name}' is a link to something that is not listed"
        except HistoryError as exc:
            return "", str(exc)
        except (OSError, ValueError):
            return "", f"the 'affected_by' of {identifier} could not be used"
        more = len(changed) - 1
        others = f" and {more} more file{'' if more == 1 else 's'}" if more > 0 else ""
        return f"{changed[0]}{others} changed" if changed else "", not_known

    def leads_to(self, link: str, files: dict[str, bool]) -> bool:
        """Say whether everything a link points to is among these files. If that is a link too, it has its own turn."""
        try:
            target = os.path.normpath(os.path.join(os.path.dirname(link), os.readlink(self.root / link)))
        except OSError:  # changed since the last commit
            return False
        if os.path.isabs(target) or target.split(os.sep)[0] == "..":
            return False
        targets = tracked_files(self.root, f":(literal){target}")
        return bool(targets) and targets.keys() <= files.keys()

    def check_payload(self, identifier: str) -> dict:
        home = self.set_of(identifier)
        payload = self.ids[home][identifier].data.get("payload") if home else None
        return payload if isinstance(payload, dict) else {}

    def last_day(self, data: dict) -> tuple[date | None, str]:
        """The last day that a result counts, if it can expire, and why that cannot be told, if so (ADR-028)."""
        check, ran = data.get("check"), day_of(data.get("ran_at"))
        identifier = check.partition("@")[0] if isinstance(check, str) else ""
        payload, days = self.check_payload(identifier), []
        if "valid_for_days" not in payload and "valid_until" not in data:
            return None, ""
        if ran is None:
            return None, "its 'ran_at' could not be used"
        if "valid_for_days" in payload:
            limit = payload["valid_for_days"]
            whole = type(limit) is int or isinstance(limit, float) and limit.is_integer()  # as in JSON Schema, 30.0 is one
            if not whole or not 1 <= limit <= LONGEST_LIMIT:
                return None, f"the 'valid_for_days' of {identifier} could not be used"
            days.append(ran + timedelta(min(int(limit), (date.max - ran).days)))
        if "valid_until" in data:
            until = data["valid_until"]
            if not isinstance(until, str) or len(until) != 10 or day_of(until) is None:
                return None, "its 'valid_until' could not be used"
            days.append(day_of(until))
        if (ran - self.today).days > 1:  # it can already be tomorrow elsewhere
            return None, f"its date, {ran}, is after {self.today}"
        return min(days), ""

    def judge_result(self, name: str, index: int, data: dict) -> str:
        """Apply ADR-023 and ADR-028: say whether a result still applies, and keep the reason if not."""
        key, check, commit = (name, index), data.get("check"), data.get("commit")
        identifier = check.partition("@")[0] if isinstance(check, str) else ""
        if key not in self.outdated and self.set_of(identifier) and isinstance(commit, str) and COMMIT.fullmatch(commit):
            if (commit, identifier) not in self.comparisons:
                self.comparisons[commit, identifier] = self.compare_files(commit, identifier)
            changed, unknown = self.comparisons[commit, identifier]
            if changed:
                self.outdated[key] = changed
            elif unknown:
                self.not_known.setdefault(key, unknown)
        elif key not in self.outdated:
            self.not_known.setdefault(key, "what it tested could not be read")
        last, unknown = self.last_day(data)
        if last and last < self.today:
            self.outdated.setdefault(key, f"it counted through {last}")
        elif unknown:
            self.not_known.setdefault(key, unknown)
        if "uncommitted" in data:
            self.not_known.setdefault(key, "it had uncommitted changes")
        return "out of date" if key in self.outdated else "not known" if key in self.not_known else "current"

    def why_not_current(self, key: tuple[str, int]) -> str:
        """Why a judged result does not count as current, or nothing if it does."""
        if key in self.outdated:
            return f"is out of date, because {self.outdated[key]}"
        return f"is not known to be current, because {self.not_known[key]}" if key in self.not_known else ""

    def explain_outdated(self) -> None:
        """Name each check that has results but no current one, with the reason from its latest result."""
        latest: dict[str, tuple[tuple[str, float], str]] = {}
        current = set()
        for name in self.sets_with("verification-result"):
            for index, record in self.readable(name):
                identifier, check = record.data.get("id"), record.data.get("check")
                if not isinstance(identifier, str) or identifier in self.corrected or not isinstance(check, str):
                    continue
                check, key = check.partition("@")[0], (name, index)
                home = self.set_of(check)
                if home is None or self.ids[home][check].data.get("lifecycle") in RETIRED:
                    continue
                reason = self.why_not_current(key)
                if not reason:
                    current.add(check)
                    continue
                text = f"{identifier} {reason}"
                latest[check] = max(latest.get(check, (("", -1.0), "")), (instant(record.data.get("ran_at")), text), key=lambda item: item[0])
        self.report.summary += [
            f"{check} has no current result: {text}" for check, (_, text) in sorted(latest.items()) if check not in current
        ]

    def summarize_results(self, name: str) -> None:
        """Count results by state, once the corrections in every set are known."""
        results = self.readable(name)
        counted = [
            (index, record.data) for index, record in results
            if not (isinstance(record.data.get("id"), str) and record.data["id"] in self.corrected)
        ]
        parts = []
        for state in STATES:
            found = [data for _, data in counted if data.get("state") == state]
            unclean = sum("uncommitted" in data for data in found)
            if found:
                parts.append(f"{len(found)} {state}" + (f" ({unclean} with uncommitted changes)" if unclean else ""))
        text = f"{name}: {len(counted)} result{'' if len(counted) == 1 else 's'}: {', '.join(parts) or 'none'}"
        answers = Counter(self.judge_result(name, index, data) for index, data in counted)
        if answers:
            text += "; " + ", ".join(f"{answers[answer]} {answer}" for answer in ANSWERS if answers[answer])
        if len(counted) < len(results):
            text += f"; {len(results) - len(counted)} corrected and not counted"
        self.report.summary.append(text)

    # --- coverage report ---------------------------------------------------

    def report_coverage(self) -> None:
        """Apply ADR-024: give each criterion a status, and say which rules have none. Nothing here is a problem."""
        sets = self.sets_with("document-envelope")
        if not sets:
            self.report.coverage = ["No set uses the document-envelope schema, so there are no criteria or rules to report"]
            return
        results = self.results_by_record()
        everything: list[str] = []
        lines: list[str] = []
        rules: dict[str, list[str]] = {kind: [] for kind in ("rule", "requirement", "security-requirement")}
        covering: dict[str, dict[tuple[str, str], tuple[str, list[str]]]] = {}  # rule ID -> its criteria, judged
        not_covering: dict[str, list[str]] = {}
        for name in sets:
            statuses: list[str] = []
            for _, record in self.readable(name):
                own, lifecycle = record.data.get("id"), record.data.get("lifecycle")
                if not isinstance(own, str) or lifecycle in RETIRED:
                    continue
                tested = results.get(own, [])
                found = {
                    criterion: self.judge_criterion(record, criterion, [item for item in tested if item[0] == criterion])
                    for criterion in dict.fromkeys(criteria_of(record))
                }
                statuses += [status for status, _ in found.values()]
                notes = [target for target, criteria, _ in links_of(record, "verified_by", "implemented_by") if not criteria]
                notes += [str(data["id"]) for criterion, _, data in tested if criterion is None]
                note = f"not counted, because they name no criterion: {', '.join(notes)}" if notes else ""
                if found or note and record.data.get("kind") not in list(rules):  # rules have their own section
                    lines.append(f"  {own}" + (f" ({lifecycle})" if isinstance(lifecycle, str) else ""))
                    width = max(map(len, found), default=0)
                    status_width = max([11, *(len(status) for status, _ in found.values())])
                    for criterion, (status, details) in found.items():
                        first, *others = details or [""]
                        lines.append(f"    {criterion:{width}}  {status:{status_width}}  {first}".rstrip())
                        lines += [" " * (width + status_width + 8) + other for other in others]
                    lines += [f"    {note}"] if note else []
                if record.data.get("kind") in list(rules):
                    rules[record.data["kind"]].append(own)
                    covering.setdefault(own, {}).update({(own, criterion): judged for criterion, judged in found.items()})
                    self.judged[own] = covering[own]  # criteria of other records may still be added
                    if not found:
                        not_covering.setdefault(own, []).extend(f"{target} (names no criterion)" for target in notes)
                elif record.data.get("kind") != "check":
                    self.judged[own] = {(own, criterion): judged for criterion, judged in found.items()}
                for target, criteria, doubt in links_of(record, "constrained_by", "satisfies"):
                    parsed = REFERENCE.fullmatch(target)
                    if not parsed or parsed["project"]:
                        continue
                    if doubt or not criteria:
                        named = ", ".join(f"{own}#{criterion}" for criterion in criteria) or own
                        not_covering.setdefault(parsed["id"], []).append(f"{named} ({doubt or 'names no criterion'})")
                    else:
                        covering.setdefault(parsed["id"], {}).update(
                            {(own, criterion): found[criterion] for criterion in criteria if criterion in found})
            if statuses:
                self.report.summary.append(f"{name}: {len(statuses)} criteria: {count_statuses(statuses)}")
            everything += statuses
        self.report.coverage = [f"Criteria: {count_statuses(everything) or 'none'}", *lines]
        for kind, identifiers in rules.items():
            if not identifiers:
                continue
            without = sum(not covering[identifier] for identifier in identifiers)
            self.report.coverage.append(f"{kind.replace('-', ' ').capitalize()}s: {without} of {len(identifiers)} have no criterion")
            width = max(map(len, identifiers))
            for identifier in identifiers:
                count = len(covering[identifier])
                text = f"{count} criteri{'on' if count == 1 else 'a'}: {count_statuses(status for status, _ in covering[identifier].values())}"
                self.report.coverage.append(f"  {identifier:{width}}  {text if count else 'no criterion'}")
                if not_covering.get(identifier):
                    self.report.coverage.append(" " * (width + 4) + f"not counted: {', '.join(not_covering[identifier])}")

    def results_by_record(self) -> dict[str, list[tuple[str | None, tuple[str, int], dict]]]:
        """Record ID -> the results that name it, each with the criterion it names, if any."""
        found: dict[str, list[tuple[str | None, tuple[str, int], dict]]] = {}
        for name in self.sets_with("verification-result"):
            for index, record in self.readable(name):
                identifier = record.data.get("id")
                if not isinstance(identifier, str) or identifier in self.corrected or not isinstance(record.data.get("check"), str):
                    continue
                for value in dict.fromkeys(strings(record.data.get("specifications"))):
                    parsed = REFERENCE.fullmatch(value)
                    if parsed and not parsed["project"]:
                        found.setdefault(parsed["id"], []).append((parsed["criterion"], (name, index), record.data))
        return found

    def judge_criterion(self, record: Record, criterion: str, tested: list) -> tuple[str, list[str]]:
        """The status of one criterion, and a line for each thing that explains it."""
        by_check: dict[str, list[tuple[tuple[str, int], dict]]] = {}
        for _, key, data in tested:
            by_check.setdefault(data["check"].partition("@")[0], []).append((key, data))
        statuses, details, files, ignored, named = [], [], [], [], set()
        kept = self.kept_checks(record.data["id"], criterion, by_check)
        for target, criteria, doubt in links_of(record, "verified_by"):
            if criterion not in criteria:
                continue
            parsed = None if "/" in target else REFERENCE.fullmatch(target)
            identifier = parsed["id"] if parsed and not parsed["project"] else target
            named.add(identifier)
            doubt = doubt or ("" if "/" in target else self.why_no_check(identifier))
            if doubt:
                ignored += [] if identifier in kept else [f"{target} ({doubt})"]
            elif "/" in target:
                files.append(target)
            else:
                status, text = self.judge_check(identifier, by_check.get(identifier, []))
                statuses.append(status)
                details.append(f"{identifier}: {text}")
        for check, results in by_check.items():
            if check not in named and check not in kept:
                ignored.append(f"{self.judge_check(check, results)[1]} ({check} is not linked)")
        details += files
        details += [f"{check}: {text} (this change removes the link)" for check, (_, text) in kept.items()]
        if ignored:
            details.append(f"not counted: {', '.join(ignored)}")
        code = [(target, doubt) for target, criteria, doubt in links_of(record, "implemented_by") if criterion in criteria]
        if all(doubt for _, doubt in code):
            details.append(NO_CODE)
        doubtful = [f"{target} ({doubt})" for target, doubt in code if doubt]
        if doubtful:
            details.append(f"not counted: {', '.join(doubtful)}")
        status = min(statuses, key=CRITERION_STATUSES.index) if statuses else "file only" if files else "not linked"
        worst = min([status, *(found for found, _ in kept.values())], key=CRITERION_STATUSES.index)
        if worst != status:
            self.without_removed[record.data["id"], criterion] = status
        return worst, details

    def kept_checks(self, own: str, criterion: str, by_check: dict[str, list]) -> dict[str, tuple[str, str]]:
        """The checks that still count although the change removes the link to them, with what their results say.

        A passing one is left out, so that a removed link never improves the status.
        """
        found = {}
        for source, about, kind, check in self.removed:
            same = (source, about, kind) == (own, criterion, "verified_by")
            if same and check in by_check and not self.why_no_check(check):
                judged = self.judge_check(check, by_check[check])
                if judged[0] != "passing":
                    found[check] = judged
        return found

    def why_no_check(self, identifier: str) -> str:
        """Why a link to this record cannot count as a check, or nothing if it can."""
        home = self.set_of(identifier)
        found = self.ids[home][identifier] if home else None
        if not found or not found.readable or self.sets[home].get("schema") != "document-envelope" or found.data.get("kind") != "check":
            return "not a check in these records"
        lifecycle = found.data.get("lifecycle")
        return lifecycle if lifecycle in RETIRED else ""

    def is_review(self, identifier: str) -> bool:
        return self.check_payload(identifier).get("method") == "review"

    def judge_check(self, identifier: str, results: list[tuple[tuple[str, int], dict]]) -> tuple[str, str]:
        """What the results of one check say about one criterion. The latest current one that counts decides."""
        if not results:
            return "not run", "no result"
        current = [data for key, data in results if not self.why_not_current(key)]
        if not current:
            key, data = max(results, key=lambda item: instant(item[1].get("ran_at")))
            return "out of date", f"{data['id']} {data.get('state')}, but {self.why_not_current(key)}"
        # A passing review by someone who is not independent never decides, so it cannot clear a failure (ADR-026).
        review = self.is_review(identifier)
        judged = [(data, why_not_independent(data) if review and data.get("state") == "passed" else "") for data in current]
        ignored = [(data, f"{data['id']} passed, but {doubt}") for data, doubt in judged if doubt]
        current = [data for data, doubt in judged if not doubt]
        if not current:
            return "not independent", max(ignored, key=lambda item: instant(item[0].get("ran_at")))[1]
        # A result recorded with only a date may have run at any time that day. Of those that may be the latest, take the worst.
        start = max(instant(data.get("ran_at")) for data in current)
        last = [data for data in current if latest_instant(data.get("ran_at")) >= start]
        order = ("failed", "inconclusive", "errored", "blocked", "skipped", "passed")
        decides = min(last, key=lambda data: order.index(data["state"]) if data.get("state") in order else 1)
        state = decides.get("state")
        text = f"{decides['id']} {state}"
        last_day = self.last_day(decides)[0] if state == "passed" else None
        if last_day:
            text += f", and counts through {last_day}"
        later = [reason for data, reason in ignored if latest_instant(data.get("ran_at")) > instant(decides.get("ran_at"))]
        not_counted = f"; not counted: {', '.join(later)}" if later else ""
        if state == "failed":
            return "failing", text + not_counted
        failed = sorted((data for data in current if data.get("state") == "failed"), key=lambda data: instant(data.get("ran_at")))
        if failed:
            text += f"; {failed[-1]['id']}{f' and {len(failed) - 1} more' if len(failed) > 1 else ''} failed earlier"
        return "passing" if state == "passed" else "unsettled", text + not_counted

    def report_code(self) -> None:
        """Apply ADR-025: list the files of code that no record in use names. Only a pattern without files is a problem."""
        if "code" not in self.config:
            return
        links: dict[Path, list[tuple[str, str | None]]] = {}
        for label, target, doubt in self.code_links():
            links.setdefault(target, []).append((label, doubt))

        def naming(path: Path) -> dict[str, str | None]:
            """The records that name a file or a folder above it, each with the reason if it does not count."""
            found: dict[str, str | None] = {}
            for label, doubt in (link for target in (path, *path.parents) for link in links.get(target, [])):
                found[label] = doubt and found.get(label, doubt)
            return found

        files = {path: naming(path) for path in self.files(self.config["code"], "code")}
        unlinked = [path for path, records in files.items() if all(records.values())]
        self.report.summary.append(f"code: {len(files)} files, {len(unlinked)} not linked")
        title, linked = "Code", Counter()
        if self.compared:
            try:
                # Like files(), this takes a link as the file it points to. Unlike resolve(), realpath() accepts a loop.
                changed = {Path(os.path.realpath(self.root / name)) for name in changed_files(self.root, self.compared, [])}
            except HistoryError as exc:
                raise ConfigError(f"cannot list the changed files: {exc}") from exc
            title, files = "Changed code", {path: records for path, records in files.items() if path in changed}
            unlinked = [path for path in unlinked if path in changed]
            linked = Counter(label for records in files.values() for label, doubt in records.items() if not doubt)
            self.report.summary.append(f"code: {len(files)} files changed, {len(unlinked)} not linked")
        nothing = self.compared and not files
        lines = [f"{title}: " + ("none" if nothing else f"{len(unlinked)} of {len(files)} files not linked")]
        for path in unlinked:
            doubts = ", ".join(f"{label} ({doubt})" for label, doubt in files[path].items())
            lines.append(f"  {self.name(path)}" + (f"  not counted: {doubts}" if doubts else ""))
        lines += [f"  {label}  {count} changed file{'' if count == 1 else 's'}" for label, count in sorted(linked.items())]
        self.report.coverage += lines

    # --- removed links -----------------------------------------------------

    def stated_links(self) -> Iterator[tuple[StatedLink, str | None, Record]]:
        """Each link that says what covers what, why it does not count, and the record it is in."""
        for name in self.sets_with("document-envelope"):
            for _, record in self.readable(name):
                own = record.data.get("id")
                for kind in COVERAGE if isinstance(own, str) else ():
                    for target, criteria, doubt in links_of(record, kind):
                        for criterion in criteria or [None]:
                            written = plain_path(target) if "/" in target else plain_id(target)
                            yield StatedLink(own, criterion, kind, written), doubt, record
        for item in self.config.get("code", {}).get("linked_by", []):
            spec = next(spec for spec in self.sets[item["in"]]["paths"] if spec["field"] == item["field"])
            for _, record, value, _ in self.items(item["in"], spec, "paths"):
                if isinstance(value, str) and value:
                    target = plain_path(value, spec.get("base", "."))
                    for label in self.names_of(record, self.sets[item["in"]], item.get("name")) or [record.path]:
                        yield StatedLink(label, None, item["field"], target), self.doubt_of(record, item), record

    def doubt_of(self, record: Record, item: dict) -> str | None:
        """The word with which a record in the project's own format says that its links are in doubt, if it does."""
        if "doubt" not in item:
            return None
        found = select(record.data, item["doubt"]["field"].split("."))
        return next((str(value) for values in found for value in leaves(values) if str(value) in item["doubt"]["values"]), None)

    def find_removed(self, earlier: Checker, unreadable: set[str]) -> None:
        """Apply ADR-029: find the links that counted at the earlier commit and do not now."""
        now: dict[tuple[str, str], list[tuple[StatedLink, str | None]]] = {}
        for link, doubt, _ in self.stated_links():
            now.setdefault((link.source, link.kind), []).append((link, doubt))
        # A record that is retired or cannot be read now is reported elsewhere, and its links are not removed.
        skipped = {
            record.data.get("id") for name in self.sets_with("document-envelope") for record in self.records[name]
            if isinstance(record.data.get("id"), str) and (not record.readable or record.data.get("lifecycle") in RETIRED)
        }
        for link, doubt, record in earlier.stated_links():
            if doubt or link.source in skipped or record.path in unreadable or record.data.get("lifecycle") in RETIRED:
                continue
            same_link = [
                doubt for other, doubt in now.get((link.source, link.kind), [])
                if link.criterion in (None, other.criterion) and names_it(other.target, link.target)
            ]
            if None not in same_link:
                self.removed[link] = same_link[0] if same_link else None
        self.report.summary.append(f"history: {len(self.removed)} link{'' if len(self.removed) == 1 else 's'} removed")

    def report_removed(self) -> None:
        """List the links that the change removes. Nothing here is a problem."""
        if not self.compared:
            return
        self.report.coverage.append(f"Removed links: {len(self.removed) or 'none'}")
        for link, doubt in self.removed.items():
            source = f"{link.source}#{link.criterion}" if link.criterion else link.source
            relation = link.kind if link.kind in COVERAGE else f"{link.kind}:"
            self.report.coverage.append(f"  {source}  {relation} {link.target}" + (f" (now {doubt})" if doubt else ""))

    def names_of(self, record: Record, spec: dict, name: str | None) -> list[str]:
        """The IDs in the field that names a record, or else the record's own ID."""
        field_spec = next(item for item in spec["references"] if item["field"] == name) if name else spec.get("id")
        if not field_spec:
            return []
        values = [value for found in select(record.data, field_spec["field"].split(".")) for value in leaves(found)]
        parts = [part for value in values for part in split(value, field_spec) if part not in field_spec.get("none", [])]
        parsed = [(part, REFERENCE.fullmatch(part)) for part in strings(parts)]
        return [match["id"] if match and not match["project"] else part for part, match in parsed]

    def code_links(self) -> list[tuple[str, Path, str | None]]:
        """Each file or folder that a record names as code or tests, with the record, and why it does not count."""
        found: list[tuple[str, Path, str | None]] = []
        for item in self.config["code"].get("linked_by", []):
            field_name = item["doubt"]["field"] if "doubt" in item else None
            records = [record for _, record in self.readable(item["in"])]
            if field_name and records and not any(list(select(record.data, field_name.split("."))) for record in records):
                self.unused("code.linked_by", field_name)
            found += [
                (label, path, self.doubt_of(record, item)) for record, path in self.cited_by.get((item["in"], item["field"]), [])
                for label in self.names_of(record, self.sets[item["in"]], item.get("name")) or [record.where]
            ]
        for name in self.sets_with("document-envelope"):
            for _, record in self.readable(name):
                own = record.data.get("id")
                if not isinstance(own, str) or record.data.get("lifecycle") in RETIRED:
                    continue
                for target, _, doubt in links_of(record, "implemented_by", "verified_by"):
                    path = self.inside(target.partition("#")[0]) if "/" in target and target[0] != "#" else None
                    if path:
                        found.append((own, path, doubt))
        return found

    def check_loops(self) -> None:
        """Report loops, visiting each record once and without recursion, so long chains are safe."""
        for kind, links in self.links.items():
            done: set[str] = set()
            for start in sorted(links):
                chain = {} if start in done else {start: iter(links[start])}  # keeps insertion order
                while chain:
                    identifier, targets = next(reversed(chain.items()))
                    target = next(targets, None)
                    if target is None:
                        done.add(identifier)
                        del chain[identifier]
                    elif target in chain:
                        loop = list(chain)[list(chain).index(target):]
                        first = loop.index(min(loop))
                        loop = loop[first:] + loop[:first]
                        where = self.ids[self.set_of(loop[0])][loop[0]].where
                        self.error(where, "link-loop", f"'{kind}' forms a loop: {' -> '.join([*loop, loop[0]])}")
                    elif target not in done:
                        chain[target] = iter(links.get(target, []))

    # --- evidence ----------------------------------------------------------

    def check_target(
        self, where: str, base: Path, target: str, code: str, gone: Callable[[str, str, str], None] | None = None
    ) -> Path | None:
        """Check a path with an optional #heading; return the file if it exists.

        'gone' reports a missing file or heading, as an error unless given.
        """
        path_text, _, fragment = target.partition("#")
        return self.check_file(where, base, path_text, fragment, code, gone or self.error)

    def check_file(
        self, where: str, base: Path, path_text: str, fragment: str, code: str, gone: Callable[[str, str, str], None]
    ) -> Path | None:
        target = f"{path_text}#{fragment}" if fragment else path_text
        try:
            path = (base / path_text).resolve() if path_text else base
            path.stat()  # not exists(), which hides other errors in some versions of Python
            exists = True
        except (FileNotFoundError, NotADirectoryError):
            exists = False
        except (OSError, ValueError):  # such as a name that is too long
            gone(where, code, f"'{path_text[:100]}' cannot be a file name")
            return None
        if path != self.root and self.root not in path.parents:
            self.error(where, code, f"'{target}' is outside the project")
            return None
        if not exists:
            gone(where, code, f"'{path_text}' does not exist")
            return None
        if fragment and path.suffix.lower() == ".md" and path.is_file():
            if path not in self.anchors:
                text = self.text(path)
                if text is None:
                    return None
                self.anchors[path] = heading_anchors(text)
            if fragment not in self.anchors[path]:
                gone(where, "missing-heading", f"'{path_text or self.name(path)}' has no heading '#{fragment}'")
        elif fragment:
            self.warn(where, "unchecked", f"'#{fragment}' in {path_text} was not checked; only Markdown headings are")
        return path

    def check_paths(self, name: str, spec: dict) -> int:
        count = 0
        for item in spec.get("paths", []):
            files = self.cited_files.setdefault((name, item["field"]), set())
            base = self.root / item.get("base", ".")
            for _, record, value, _ in self.items(name, item, "paths"):
                count += 1
                path = self.check_path(record.where, item["field"], base, value)
                if path:
                    files.add(path)
                    self.cited_by.setdefault((name, item["field"]), []).append((record, path))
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
                named: set[Path] = set()  # each file once, even if several of its headings are named
                for value in select(record.data, item["field"].split(".")):
                    for locator in (part for written in self.locators(value) for part in split(written, spec)):
                        path = self.inside(f"{spec.get('base', '.')}/{str(locator).partition('#')[0]}")
                        if path and path.is_file() and locator not in spec.get("none", []):
                            named.add(path)
                for path in named:
                    for _, line in prose_lines(self.text(path) or ""):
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
            pattern = re.compile("|".join(f"(?:{self.sets[name]['id']['pattern']})" for name in item["sets"]))
            total = 0
            for path in self.files(item, "mentions"):
                for number, line in enumerate((self.text(path) or "").splitlines(), 1):
                    after = 0
                    try:
                        found = list(ids_in(line, pattern))
                    except ValueError as exc:
                        self.warn(f"{self.name(path)}:{number}", "unchecked", str(exc))
                        continue
                    for start, end, identifier, version in found:
                        if start < after:
                            continue  # part of the ID before it, or its criterion
                        total += 1
                        where = f"{self.name(path)}:{number}"
                        criterion = self.mentioned_criterion(identifier, line[end:])
                        after = end + len(criterion)
                        if ":" in identifier:
                            self.warn(where, "unchecked", f"{identifier}{version or ''} is in another project and was not checked")
                        elif identifier not in defined:
                            self.error(where, "unknown-id", f"{identifier} is not defined")
                        elif self.check_version(where, identifier, version):
                            if criterion:
                                self.check_criterion(where, identifier, criterion[1:])
            self.report.summary.append(f"mentions: {total} IDs in text")

    def mentioned_criterion(self, identifier: str, rest: str) -> str:
        """Return the '#criterion' written after an ID in text, without the punctuation that may follow it."""
        written = re.match(r"#([^\s/#@:]+)", rest)
        home = self.set_of(identifier)
        if not written or home and self.sets[home].get("schema") != "document-envelope":
            return ""
        for criterion in criteria_of(self.ids[home][identifier]) if home else []:
            if re.match(re.escape(criterion) + r"(?![.+-]?\w)", written[1]):
                return f"#{criterion}"
        name = re.match(r"\w+(?:[.+-]\w+)*", written[1])
        return f"#{name[0]}" if name else ""

    def check_links(self) -> None:
        if "links" not in self.config:
            return
        total = 0
        for path in self.files(self.config["links"], "links"):
            for number, line in prose_lines(self.text(path) or ""):
                line = CODE_SPAN.sub("", line)
                for target in link_targets(line):
                    if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("//"):
                        continue
                    total += 1
                    written, _, fragment = target.partition("#")
                    written = unquote(written.partition("?")[0])  # only now, because %23 and %3F are part of a name
                    base = path.parent if written else path
                    self.check_file(f"{self.name(path)}:{number}", base, written, unquote(fragment), "broken-link", self.error)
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

    def check_gates(self, names: Iterable[str]) -> None:
        """Apply ADR-027: what a gate blocks is a problem. The statuses are those of the coverage report."""
        gates = self.config.get("gates", {})
        for gate in dict.fromkeys(names):
            if gate not in gates:
                raise ConfigError(f"no gate '{gate}'; there are: {', '.join(gates) or 'none'}")
            judged: set[tuple[str, str]] = set()
            blocked: set[tuple[str, str]] = set()
            for entry in gates[gate]:
                condition, empty = entry.get("where"), True
                for _, record in (item for name in entry["in"] for item in self.readable(name)):
                    own = record.data.get("id")
                    if not isinstance(own, str) or own not in self.judged:
                        continue
                    if condition:
                        found = select(record.data, condition["field"].split("."))
                        if not {str(value) for values in found for value in leaves(values)} & set(condition["values"]):
                            continue
                    empty = False
                    for (source, criterion), (status, details) in (self.judged[own] or {(own, ""): (NO_CRITERION, [])}).items():
                        judged.add((source, criterion))
                        # A link that the change removes may not hide what the status is without it (ADR-029).
                        possible = [status, self.without_removed.get((source, criterion), status)]
                        stopped = [name for name in possible if name != "passing" and name in entry.get("blocks", possible)]
                        if not stopped:
                            continue
                        status = stopped[0]
                        blocked.add((source, criterion))
                        reason = "; ".join(detail for detail in details if detail != NO_CODE)
                        subject = f"{source}#{criterion} is {status}" if criterion else f"{own} has {NO_CRITERION}"
                        self.error(record.where, "gate", f"{subject}, which the gate '{gate}' blocks" + (f": {reason}" if reason else ""))
                if empty:
                    self.error(f"gates.{gate}", "empty-gate", f"found nothing to judge in {', '.join(entry['in'])}, so it cannot be passed")
            self.report.summary.append(f"gate '{gate}': {len(judged)} criteria judged, {len(blocked)} blocked")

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

    # --- history -----------------------------------------------------------

    def check_history(self, since: str, config_path: Path | None) -> None:
        """Compare with an earlier commit: approved records follow ADR-020, and results ADR-022."""
        with tempfile.TemporaryDirectory() as folder:
            try:
                snapshot = Snapshot(self.root, since, Path(folder))
                earlier = self.earlier(snapshot, config_path)
            except HistoryError as exc:
                raise ConfigError(f"cannot compare with '{since}': {exc}") from exc
        self.compared, commit = snapshot.commit, f"{snapshot.commit[:7]}"
        for finding in earlier.report.errors:
            if finding.code in ("unreadable", "merge-conflict", "outside-project"):
                self.warn(finding.where, "not-compared", f"could not be read at {commit}: {finding.message}")
        current: dict[str, dict[str, Record]] = {}  # schema -> ID -> record
        for schema in COMPARED:
            found = current[schema] = {}
            for record in (record for name in self.sets_with(schema) for record in self.records[name]):
                if isinstance(record.data.get("id"), str):
                    found.setdefault(record.data["id"], record)
        unreadable = {finding.where for finding in self.report.errors if finding.code == "unreadable"}
        unreadable |= {finding.where.rpartition(":")[0] for finding in self.report.errors if finding.code == "merge-conflict"}
        counts = dict.fromkeys(COMPARED, 0)
        for schema, old in (
            (schema, record) for schema in COMPARED for name in earlier.sets_with(schema) for record in earlier.records[name]
        ):
            identifier, is_result = old.data.get("id"), schema == "verification-result"
            if not isinstance(identifier, str) or not (is_result or old.data.get("approval")):
                continue
            if not old.readable:
                self.warn(old.where, "not-compared", f"was written for an unsupported format at {commit}")
                continue
            counts[schema] += 1
            new = current[schema].get(identifier)
            if new:
                if new.readable:
                    (self.check_result_edit if is_result else self.check_edit)(old.data, new, commit)
            elif old.path in unreadable:
                continue
            elif is_result:
                self.error(old.where, "result-missing", f"{identifier} was recorded at {commit} and is gone; results are never deleted")
            else:
                self.error(
                    old.where, "approved-record-missing",
                    f"{identifier} was approved at {commit} and is gone; keep it and mark it withdrawn or superseded",
                )
        approved, results = counts["document-envelope"], counts["verification-result"]
        text = f"{approved} approved record{'' if approved == 1 else 's'}"
        if results:
            text += f" and {results} result{'' if results == 1 else 's'}"
        self.report.summary.append(f"history: {text} compared with {commit}, from '{since}'")
        self.find_removed(earlier, unreadable)

    def earlier(self, snapshot: Snapshot, config_path: Path | None) -> Checker:
        """Load the records of an earlier commit that are compared, using the configuration of that time."""
        found = self.earlier_config(snapshot, config_path)
        config = self.config
        if found:
            try:
                config = load_config(found)
            except ConfigError as exc:
                raise HistoryError(str(exc).replace(f"{snapshot.folder}/", "the earlier ")) from exc
        else:
            self.report.summary.append("history: no earlier configuration was found, so the current configuration was used")
        needed = ("files", "exclude", "table", "records", "id", "schema", "paths")
        linked_by = config.get("code", {}).get("linked_by", [])
        sets = {
            name: {
                **{key: spec[key] for key in needed if key in spec},
                "references": [{**item, "to": []} for item in spec.get("references", [])],  # their sets may not be loaded
            }
            for name, spec in config["sets"].items()
            if spec.get("schema") in COMPARED or name in [item["in"] for item in linked_by]
        }
        checker = Checker(snapshot.folder, {"version": config["version"], "sets": sets, "code": {"linked_by": linked_by}})
        for name, spec in sets.items():
            snapshot.fill(checker.files(spec, name))
            checker.records[name] = checker.load_set(name, spec)
            if spec.get("schema") in SCHEMAS:  # which says whether its records can be read; a project's own schema does not
                checker.check_schema(name, spec)
        return checker

    def earlier_config(self, snapshot: Snapshot, config_path: Path | None) -> Path | None:
        """Find the configuration of an earlier commit, which may have had another name."""
        folder, relative = snapshot.folder, None
        if config_path:
            # Follow links as they were then, not as they are now, so compare the paths as written.
            entry = Path(os.path.abspath(config_path))
            roots = [root for root in (self.given, self.root) if root in entry.parents]
            relative = entry.relative_to(roots[0]) if roots else None
        if relative and os.path.lexists(folder / relative):
            found = (folder / relative).resolve()
            if folder not in found.parents or not found.is_file():
                raise HistoryError(f"the earlier {relative} links to a file outside the project's history")
            snapshot.fill([found])
            return found
        if not relative:
            return None  # the configuration is kept outside the project
        # It may have been renamed: look at files that are gone, and at the default place.
        default = folder / ".ai-spec/checker.yaml"
        possible = [
            path for path in snapshot.objects
            if path == default.resolve()
            or path.suffix.lower() in (".yaml", ".yml", ".json")
            and not os.path.lexists(self.root / path.relative_to(folder))
        ]
        snapshot.fill(possible)
        candidates = []
        for path in possible:
            try:
                text = path.read_text(encoding="utf-8")
                content = parse_json(text) if path.suffix.lower() == ".json" else parse_yaml(text)
            except (OSError, ValueError, RecursionError):
                continue
            if isinstance(content, dict) and {"version", "sets"} <= content.keys():
                candidates.append(path)
        if len(candidates) > 1:
            names = ", ".join(sorted(path.relative_to(folder).as_posix() for path in candidates))
            raise HistoryError(f"{relative} did not exist then, and it is unclear which configuration it replaces: {names}")
        return candidates[0] if candidates else None

    def sets_with(self, schema: str) -> list[str]:
        return [name for name, spec in self.sets.items() if spec.get("schema") == schema]

    def check_edit(self, old: dict, record: Record, commit: str) -> None:
        new = record.data
        edited = [key for key in sorted({*old, *new} - NOT_TEXT) if not same(old.get(key), new.get(key))]
        before, now = old["approval"], new.get("approval")
        if isinstance(now, dict):
            fine = not isinstance(before, dict) or not same(before.get("approved_at"), now.get("approved_at"))
            fix = "if the approver confirms the new text, update approved_at; otherwise make it a new draft version"
        else:
            fine = not same(old.get("version"), new.get("version"))
            fix = "give the draft a new version"
        if edited and not fine:
            self.error(
                record.where, "edited-after-approval",
                f"{', '.join(edited)} changed since it was approved at {commit}; {fix}",
            )

    def check_result_edit(self, old: dict, record: Record, commit: str) -> None:
        new = record.data
        edited = {key for key in {*old, *new} if not same(old.get(key), new.get(key))}
        redacted = "redacted" in edited and "redacted" in new and edited <= REDACTABLE
        if edited and not redacted:
            self.error(
                record.where, "result-edited",
                f"{', '.join(sorted(edited))} changed since it was recorded at {commit}; restore it, and add a new result "
                "that corrects this one, or say in 'redacted' which secret or personal data was removed",
            )

    # --- run ---------------------------------------------------------------

    def run(self, since: str | None = None, config_path: Path | None = None, gates: Iterable[str] = ()) -> Report:
        for name, spec in self.sets.items():
            self.records[name] = self.load_set(name, spec)
            if "id" in spec:
                self.register(name, spec["id"])
        for name, spec in self.sets.items():  # before any links, which must know what is readable
            if "schema" in spec:
                self.check_schema(name, spec)
        for name, spec in self.sets.items():
            self.check_fields(name, spec)
            references, paths = self.check_references(name, spec), self.check_paths(name, spec)
            self.report.summary.append(f"{name}: {len(self.records[name])} records, {references} references, {paths} paths")
            if spec.get("schema") == "document-envelope":
                self.check_approvals(name)
                self.report.summary.append(f"{name}: {self.check_relationships(name, spec)} relationships")
                self.check_criteria(name)
                self.check_affected_by(name)
            if spec.get("schema") == "knowledge-record":
                self.check_knowledge(name, spec)
            if spec.get("schema") == "verification-result":
                self.check_results(name)
            if not self.records[name]:
                self.warn(f"sets.{name}", "empty-set", "has no records")
        for name in self.sets_with("verification-result"):
            self.summarize_results(name)
        self.explain_outdated()
        if since is not None:  # before the report, which needs the links that the change removes
            self.check_history(since, config_path)
        self.report_coverage()
        self.report_removed()
        self.check_loops()
        self.check_superseded()
        self.explain_older_formats()
        self.check_registered_files()
        self.check_numbered_sections()
        self.check_mentions()
        self.check_links()
        self.check_coverage()
        self.report_code()
        self.list_unread(config_path)
        self.check_gates(gates)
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


def check(
    root: Path, config: dict, since: str | None = None, config_path: Path | None = None, gates: Iterable[str] = (),
    as_of: date | None = None,
) -> Report:
    """Check a project. 'since' also compares approved records with an earlier commit. 'gates' are the ones to apply.

    'as_of' is the day that decides which results have expired, if not today.
    """
    try:
        return Checker(root, config, as_of).run(since, config_path, gates)
    except re.error as exc:
        raise ConfigError(f"invalid regular expression {exc.pattern!r}: {exc}") from exc
