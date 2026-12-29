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
    body = re.sub(r"(?<!\\)\|\s*$", "", line.strip().removeprefix("|"))
    cells = [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", body)]
    return [cell[1:-1] if re.fullmatch(r"`[^`]+`", cell) else cell for cell in cells]


_PIPE = re.compile(r"(?<!\\)\|")
_HEADING = re.compile(r"[ \t]*#{1,6}([ \t]|$)")
_BLOCK_TAGS = (  # from the GitHub Flavored Markdown specification, section 4.6
    "address article aside base basefont blockquote body caption center col colgroup dd details dialog dir div dl dt "
    "fieldset figcaption figure footer form frame frameset h1 h2 h3 h4 h5 h6 head header hr html iframe legend li link "
    "main menu menuitem nav noframes ol optgroup option p param pre script search section source style summary table "
    "tbody td textarea tfoot th thead title tr track ul"
)
_OTHER_BLOCK = re.compile(  # heading, quote, list item, thematic break, comment, block tag, any tag on its own
    r"[ \t]*(#{1,6}([ \t]|$)|>|([-+*]|[0-9]{1,9}[.)])([ \t]|$)|([-*_])[ \t]*(\5[ \t]*){2,}$|<[!?]|"
    rf"</?({_BLOCK_TAGS.replace(' ', '|')})([ \t]|/?>|$)|</?[a-z][^<>]*>[ \t]*$)", re.IGNORECASE | re.ASCII
)


def _indent(line: str) -> int:
    line = line.expandtabs(4)
    return len(line) - len(line.lstrip())


def _ends_table(line: str, indent: int) -> bool:
    """Say whether a line directly after a table row starts something else, as GitHub shows it."""
    if line.lstrip().startswith("|"):
        return False
    if not line.strip() or _OTHER_BLOCK.match(line) or _indent(line) >= indent + 4:
        return True
    return _indent(line) < indent and not _PIPE.search(line)  # text outside the list item that has the table


def _is_header(line: str, below: str) -> bool:
    separator = "|" in below and "-" in below and not below.strip(" \t:|-")
    return separator and bool(line.strip()) and not _OTHER_BLOCK.match(line)


def parse_tables(text: str, columns: list[str]) -> list[tuple[int, dict[str, str]]]:
    """Return (line number, row) for every table whose header has all the columns.

    A line that looks like a row of such a table but is not in it raises ValueError, because a record may be missing.
    """
    rows: list[tuple[int, dict[str, str]]] = []
    lines = list(prose_lines(text))
    header: list[str] | None = None
    indent, last = 0, 0  # the indent of the latest table, and the previous line
    found = in_table = False
    comment = 0  # the line where an open comment starts
    ended = False  # a table that is read has ended, and no heading or other table came since
    rule = 0  # the line below a header
    for (number, line), (after, below) in zip(lines, [*lines[1:], (0, "")]):
        if in_table and (number != last + 1 or _ends_table(line, indent)):  # a code block leaves a gap
            in_table, ended = False, header is not None
        last = number
        nested = _indent(line) >= indent + 4  # a code block, or inside a list item below the table
        if comment or line.lstrip().startswith("<!--") and not nested:
            comment = 0 if "-->" in line else comment or number
            continue
        names = _cells(line) if after == number + 1 and _is_header(line, below) else []
        wanted = bool(names) and set(columns) <= set(names)
        if in_table and wanted:
            raise ValueError(f"line {number}: a table starts directly after another one; add a blank line between them")
        if wanted and [bool(re.fullmatch(":?-+:?", cell)) for cell in _cells(below)] != [True] * len(names):
            raise ValueError(f"line {after}: separator must have {len(names)} cells of dashes, like the header")
        if names and not in_table:
            in_table, ended, indent, rule = True, False, _indent(line), after
            header = names if wanted else None
            found = found or wanted
            if header and len(set(header)) != len(header):
                raise ValueError(f"line {number}: table has a repeated column name")
        elif in_table and header and number != rule:
            cells = _cells(line)
            if len(header) > 1 and not _PIPE.search(line):
                raise ValueError(f"line {number}: text directly after a table is part of it; add a blank line between them")
            if len(cells) != len(header):
                raise ValueError(f"line {number}: row has {len(cells)} cells, expected {len(header)}")
            rows.append((number, dict(zip(header, cells))))
        elif _HEADING.match(line) and not nested:
            ended = False
        elif ended and line.lstrip().startswith("|") and not nested:
            raise ValueError(f"line {number}: row is not part of a table, because something ended the table above it")
    if comment:
        raise ValueError(f"line {comment}: comment never ends, so what follows cannot be read")
    if not found:
        raise ValueError(f"no table has the columns {', '.join(columns)}")
    return rows
