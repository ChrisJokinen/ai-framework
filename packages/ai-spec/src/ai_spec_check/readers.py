"""Read YAML, JSON, and Markdown without silently dropping anything.

Every reader raises ValueError when a file cannot be read faithfully, so the
checker can report it instead of treating missing records as a clean result.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any, Iterator

import yaml


class _Loader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate keys and leaves dates as text."""


_Loader.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _mapping(loader: _Loader, node: yaml.MappingNode) -> dict:
    seen = set()
    for key_node, _ in node.value:
        if key_node.tag == "tag:yaml.org,2002:merge":
            continue
        key = loader.construct_object(key_node, deep=True)
        if not isinstance(key, (str, int, float, bool, type(None))):
            raise ValueError(f"line {key_node.start_mark.line + 1}: key is not a plain value")
        if key in seen:
            raise ValueError(f"line {key_node.start_mark.line + 1}: duplicate key {key!r}")
        seen.add(key)
    loader.flatten_mapping(node)
    return loader.construct_mapping(node, deep=True)


_Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def parse_yaml(text: str) -> Any:
    try:
        return yaml.load(text, Loader=_Loader)  # a SafeLoader subclass
    except yaml.YAMLError as exc:
        raise ValueError(" ".join(str(exc).split())) from exc


def _unique(pairs: list[tuple[str, Any]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        duplicates = [key for key, count in Counter(key for key, _ in pairs).items() if count > 1]
        raise ValueError(f"duplicate key {duplicates[0]!r}")
    return result


def parse_json(text: str) -> Any:
    return json.loads(text, object_pairs_hook=_unique)


_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def prose_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield (line number, line) for lines outside fenced code blocks."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        match = _FENCE.match(line)
        if fence is None and match:
            fence = match.group(1)
        elif fence is None:
            yield number, line
        elif match and match.group(1).startswith(fence) and not match.group(2).strip():
            fence = None


def leftover_conflict(text: str, markdown: bool) -> int | None:
    """Return the first line with a conflict marker that Git left, outside code blocks in Markdown.

    A '=======' line counts only directly after a table row, because it can underline a heading. A '|||||||' line
    counts only with a label, which Git adds, and not in a table of seven columns, where it is a valid row.
    """
    row, columns = 0, 0  # the last line that looks like a table row, and the size of the first row of its table
    for number, line in prose_lines(text) if markdown else enumerate(text.splitlines(), 1):
        in_table = markdown and row and row == number - 1
        if re.match(r"(<{7}|>{7})( |$)", line) or in_table and line.rstrip() == "=======":
            return number
        label = line[8:] if line.startswith("||||||| ") else ""
        if label.strip() and "|" not in label and not (in_table and columns == 7):
            return number
        if line.lstrip().startswith("|"):
            row, columns = number, columns if in_table else len(_cells(line))
    return None


def heading_anchors(text: str) -> set[str]:
    """Return GitHub-style anchors, including explicit HTML ids."""
    anchors: set[str] = set()
    seen: Counter[str] = Counter()
    for _, line in prose_lines(text):
        anchors.update(re.findall(r"<[^>]+\b(?:id|name)=[\"']([^\"']+)[\"']", line))
        match = re.match(r"^ {0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$", line)
        if match:
            title = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", match.group(1))
            slug = re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")
            anchors.add(f"{slug}-{seen[slug]}" if seen[slug] else slug)
            seen[slug] += 1
    return anchors


def _cells(line: str) -> list[str]:
    body = re.sub(r"(?<!\\)\|\s*$", "", line.strip()[1:])
    cells = [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", body)]
    return [cell[1:-1] if re.fullmatch(r"`[^`]+`", cell) else cell for cell in cells]


def parse_tables(text: str, columns: list[str]) -> list[tuple[int, dict[str, str]]]:
    """Return (line number, row) for every table whose header has all the columns."""
    rows: list[tuple[int, dict[str, str]]] = []
    header: list[str] | None = None
    previous: tuple[int, str] | None = None
    found = in_table = False
    for number, line in prose_lines(text):
        if not line.lstrip().startswith("|"):
            in_table, previous = False, None
            continue
        if not in_table:
            if previous and previous[0] == number - 1 and re.fullmatch(r"\s*\|[\s:|-]*-[\s:|-]*", line):
                names = _cells(previous[1])
                in_table = True
                header = names if set(columns) <= set(names) else None
                found = found or header is not None
                if header and len(set(header)) != len(header):
                    raise ValueError(f"line {previous[0]}: table has a repeated column name")
            previous = (number, line)
            continue
        if header is None:
            continue
        cells = _cells(line)
        if len(cells) != len(header):
            raise ValueError(f"line {number}: row has {len(cells)} cells, expected {len(header)}")
        rows.append((number, dict(zip(header, cells))))
    if not found:
        raise ValueError(f"no table has the columns {', '.join(columns)}")
    return rows
