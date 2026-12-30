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


_FENCE = re.compile(r"(`{3,}|~{3,})(.*)$")
_BREAK = re.compile(r"[ \t]*([-*_])[ \t]*(\1[ \t]*){2,}$")
_LIST_ITEM = re.compile(r"[ \t]*([-+*]|[0-9]{1,9}[.)])([ \t]+|$)")


def _indent(line: str) -> int:
    line = line.expandtabs(4)
    return len(line) - len(line.lstrip(" "))


def _opens_fence(text: str) -> str | None:
    match = _FENCE.match(text)
    return match[1] if match and not (match[1][0] == "`" and "`" in match[2]) else None


def _lines(text: str) -> Iterator[tuple[int, str, int, int]]:
    """Yield (line number, line, base, comment) for lines outside fenced code blocks.

    'base' is the indent of what the open list item contains, or 0. Four more columns than that is code. 'comment' is
    the line where the HTML comment that the line is in starts, or 0.
    """
    items: list[int] = []  # the base of each open list item
    fence, comment = None, 0
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip():
            while items and _indent(line) < items[-1]:
                items.pop()
                fence, comment = None, 0  # both end with the list item that they are in
        base = items[-1] if items else 0
        code, body = _indent(line) >= base + 4, line.lstrip(" \t")
        if fence:
            if not code and body.startswith(fence) and not body.lstrip(fence[0]).strip():
                fence = None
            continue
        if comment or body.startswith("<!--") and not code:
            comment = comment or number
            yield number, line, base, comment
            comment = 0 if "-->" in line else comment
            continue
        if not code and (fence := _opens_fence(body)):
            continue
        yield number, line, base, 0
        start = 0
        for _ in range(9):  # items can start on one line, as in '- - text', but a long line must not take long
            item = None if code or _BREAK.match(line, start) else _LIST_ITEM.match(line, start)
            if not item:
                break
            marker, start = len(line[:item.end(1)].expandtabs(4)), item.end()
            space = len(line[:start].expandtabs(4)) - marker
            code = space > 4
            items.append(marker + (space if line[start:] and not code else 1))
            fence = None if code else _opens_fence(line[start:])


def prose_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield (line number, line) for lines outside fenced code blocks."""
    for number, line, _, _ in _lines(text):
        yield number, line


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


_LINK = re.compile(r"\]\(\s*|^ {0,3}\[[^\]]+\]:\s*")
_ESCAPED = re.compile(r"\\([!-/:-@\[-`{-~])")
_IN_ANGLES = re.compile(r"<((?:\\.|[^<>\\])*)>")
_NESTING = 32  # brackets in brackets, the limit that GitHub has


def link_targets(line: str) -> list[str]:
    """Return the target of each Markdown link in a line, as written but without the backslashes that escape."""
    found, end = [], 0
    for match in _LINK.finditer(line):
        start = match.end()
        if start < end:
            continue  # inside the target before it
        angles = _IN_ANGLES.match(line, start)
        if angles:
            target, end = angles[1], angles.end()
        else:
            end = _end_of_target(line, start) if match[0].startswith("]") else re.compile(r"\S*").match(line, start).end()
            target = line[start:end]
        if target:
            found.append(_ESCAPED.sub(r"\1", target))
    return found


def _end_of_target(line: str, start: int) -> int:
    """Find where the target of a link ends. If nothing closes the link, that is at its first closing bracket."""
    depth, first, position = 0, None, start
    while position < len(line) and not line[position].isspace():
        if line[position] == "\\":
            position += 1
        elif line[position] == "(":
            depth += 1
            if depth > _NESTING:
                break
        elif line[position] == ")":
            if not depth:
                return position
            depth, first = depth - 1, position if first is None else first
        position += 1
    has_title = re.compile(r"\s+[\"'()]").match(line, position)
    return min(position, len(line)) if has_title or first is None else first


def heading_anchors(text: str) -> set[str]:
    """Return GitHub-style anchors, including explicit HTML ids."""
    anchors: set[str] = set()
    seen: Counter[str] = Counter()
    for line, title in _titles(text):
        anchors.update(re.findall(r"<[^<>]+\b(?:id|name)=[\"']([^\"']+)[\"']", line))
        if title is None:
            continue
        title = re.sub(r"!?\[([^\[\]]*)\]\((?:\\.|[^()\\]|\((?:\\.|[^()\\])*\))*\)", r"\1", title)
        slug = anchor = re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")
        while anchor in seen:  # also if another heading is written like that, such as 'Part 1' after two of 'Part'
            seen[slug] += 1
            anchor = f"{slug}-{seen[slug]}"
        seen[anchor] = 0
        anchors.add(anchor)
    return anchors


_BLANK = re.compile(r"\s*$")


def _end_of_html(words: str, in_text: bool) -> re.Pattern | None:
    """If a line starts an HTML block, return what the last line of the block matches (GitHub's specification, 4.6)."""
    words = words.lstrip()
    if re.match(r"<(pre|script|style|textarea)(\s|>|$)", words, re.IGNORECASE):
        return re.compile(r".*</(pre|script|style|textarea)>", re.IGNORECASE)
    for start, end in ((r"<\?", r".*\?>"), (r"<!\[CDATA\[", r".*\]\]>"), (r"<![a-zA-Z]", r".*>")):
        if re.match(start, words):
            return re.compile(end)
    if not words.startswith("<") or not _OTHER_BLOCK.match(words):
        return None
    interrupts = _BLOCK_TAG.match(words) and not re.match(r"</(pre|script|style|textarea)\b", words, re.IGNORECASE)
    return _BLANK if interrupts or not in_text else None


def _without_front_matter(text: str) -> str:
    """Leave out the YAML settings that a document can start with. GitHub shows them as a table."""
    match = re.match(r"---[ \t]*\n(.*?)^---[ \t]*$", text, re.DOTALL | re.MULTILINE)
    try:
        settings = bool(match) and isinstance(parse_yaml(match[1]), dict)
    except (ValueError, RecursionError):  # GitHub shows an error in their place
        settings = True
    return text[match.end():] if settings else text


def _titles(text: str) -> Iterator[tuple[str, str | None]]:
    """Yield each line outside fenced code blocks, with its text if it is a heading.

    A heading that is underlined and has more than one line is not found.
    """
    lines = list(_lines(_without_front_matter(text)))
    before = "blank"  # what the previous line was
    last = underline = 0
    html, html_base = None, 0  # what the last line of the open HTML block matches, and the indent of its list item
    for (number, line, base, comment), (after, below, *_) in zip(lines, [*lines[1:], (0, "")]):
        before, last = before if number == last + 1 else "blank", number
        item = _LIST_ITEM.match(line)
        words = line[item.end():] if item else line
        code = not item and _indent(line) >= base + 4
        if html and base < html_base:
            html = None
        if not (html or comment or code):
            html = _end_of_html(words, before == "text" and not item)
            html_base = len(line[:item.end()].expandtabs(4)) if item else base
        if html or comment:
            yield line, None
            html = None if html and html.match(line) else html
            before = "blank"
            continue
        match = re.match(r"^ {0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$", line)
        if match or number == underline:
            yield line, match[1] if match else None
            before = "blank"
            continue
        start = len(line[:item.end()].expandtabs(4)) if item else base  # of what the line below must line up with
        if not words.strip():
            before = "blank"
        elif (before == "text" or not code) and after == number + 1 and _is_underlined(words, below, start):
            yield line, words if item or before == "blank" else None
            underline = after
            continue
        else:
            before = "blank" if (before == "blank" if code else _BREAK.match(line)) else "text"
        yield line, None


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
_BLOCK_TAG = re.compile(rf"</?({_BLOCK_TAGS.replace(' ', '|')})([ \t]|/?>|$)", re.IGNORECASE)
_ATTRIBUTE = r"""[ \t]+[a-z_:][\w.:-]*([ \t]*=[ \t]*([^ \t"'=<>`]+|'[^']*'|"[^"]*"))?"""
_OTHER_BLOCK = re.compile(  # heading, quote, list item, thematic break, comment, block tag, any tag on its own
    r"[ \t]*(#{1,6}([ \t]|$)|>|([-+*]|[0-9]{1,9}[.)])([ \t]|$)|([-*_])[ \t]*(\5[ \t]*){2,}$|<[!?]|"
    rf"</?({_BLOCK_TAGS.replace(' ', '|')})([ \t]|/?>|$)|"
    rf"(<[a-z][a-z0-9-]*({_ATTRIBUTE})*[ \t]*/?>|</[a-z][a-z0-9-]*[ \t]*>)[ \t]*$)", re.IGNORECASE | re.ASCII
)


def _ends_table(line: str, inside: int) -> bool:
    """Say whether a line directly after a table row starts something else, as GitHub shows it.

    'inside' is the indent of what the list item with the table contains, or 0.
    """
    if line.lstrip().startswith("|"):
        return False
    if not line.strip() or _OTHER_BLOCK.match(line) or _indent(line) >= inside + 4:
        return True
    return _indent(line) < inside and not _PIPE.search(line)  # a row there is likely meant for the table


def _is_header(line: str, below: str) -> bool:
    separator = "|" in below and "-" in below and not below.strip(" \t:|-") and not _LIST_ITEM.match(below)
    return separator and bool(line.strip()) and not _OTHER_BLOCK.match(line)


def _is_underlined(line: str, below: str, base: int) -> bool:
    text = line.strip() and not line.lstrip().startswith("|") and not _OTHER_BLOCK.match(line)
    return bool(text and base <= _indent(below) < base + 4 and re.fullmatch(r"[ \t]*(=+|-+)[ \t]*", below))


def parse_tables(text: str, columns: list[str]) -> list[tuple[int, dict[str, str]]]:
    """Return (line number, row) for every table whose header has all the columns.

    A line that looks like a row of such a table but is not in it raises ValueError, because a record may be missing.
    """
    rows: list[tuple[int, dict[str, str]]] = []
    lines = list(_lines(text))
    header: list[str] | None = None
    last = 0  # the previous line
    inside = 0  # the indent of what the list item with the latest table contains, or 0
    found = in_table = False
    ended = False  # a table that is read has ended, and no heading or other table came since
    rule = 0  # the line below a header
    for (number, line, base, comment), (after, below, *_) in zip(lines, [*lines[1:], (0, "")]):
        if in_table and (number != last + 1 or _ends_table(line, inside)):  # a code block leaves a gap
            in_table, ended = False, header is not None
        last = number
        if comment:
            continue
        code = _indent(line) >= base + 4
        names = _cells(line) if after == number + 1 and not code and _is_header(line, below) else []
        wanted = bool(names) and set(columns) <= set(names)
        if in_table and wanted:
            raise ValueError(f"line {number}: a table starts directly after another one; add a blank line between them")
        if wanted and [bool(re.fullmatch(":?-+:?", cell)) for cell in _cells(below)] != [True] * len(names):
            raise ValueError(f"line {after}: separator must have {len(names)} cells of dashes, like the header")
        if names and not in_table:
            in_table, inside, rule = True, base, after
            header = names if wanted else None
            found = found or wanted
            if header and len(set(header)) != len(header):
                raise ValueError(f"line {number}: table has a repeated column name")
        elif in_table:
            if header is None or number == rule:
                continue
            cells = _cells(line)
            if len(header) > 1 and not _PIPE.search(line):
                raise ValueError(f"line {number}: text directly after a table is part of it; add a blank line between them")
            if len(cells) != len(header):
                raise ValueError(f"line {number}: row has {len(cells)} cells, expected {len(header)}")
            rows.append((number, dict(zip(header, cells))))
        elif code:
            continue
        elif _HEADING.match(line) or after == number + 1 and _is_underlined(line, below, base):
            ended = False
        elif ended and line.lstrip().startswith("|"):
            raise ValueError(f"line {number}: row is not part of a table, because something ended the table above it")
    if lines and lines[-1][3] and "-->" not in lines[-1][1]:
        raise ValueError(f"line {lines[-1][3]}: comment never ends, so what follows cannot be read")
    if not found:
        raise ValueError(f"no table has the columns {', '.join(columns)}")
    return rows
