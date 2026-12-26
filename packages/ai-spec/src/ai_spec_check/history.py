"""Read a project's earlier files from its local Git history, without changing the project."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path, PurePosixPath

LINK = b"120000"
FILES = (b"100644", b"100755", LINK)


class HistoryError(Exception):
    """The earlier files cannot be read."""


def git(root: Path, *arguments: str, data: bytes | None = None) -> bytes:
    # A Git hook sets variables that would point these commands at something other than 'root'.
    ignored = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR")
    ignored += ("GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS")
    environment = {key: value for key, value in os.environ.items() if key not in ignored}
    # In a partial clone, Git would download missing objects. This list of allowed protocols overrides
    # any configuration, and names none that exists. Newer versions of Git also have a direct switch.
    environment.update(GIT_ALLOW_PROTOCOL="none", GIT_NO_LAZY_FETCH="1")
    try:
        done = subprocess.run(["git", *arguments], cwd=root, env=environment, input=data, capture_output=True)
    except OSError as exc:
        raise HistoryError(f"git could not be started: {exc}") from exc
    if done.returncode:
        reason = done.stderr.decode(errors="replace").strip().splitlines()
        raise HistoryError(reason[-1] if reason else f"'git {arguments[0]}' found nothing")
    return done.stdout


def succeeds(root: Path, *arguments: str) -> bool:
    try:
        git(root, *arguments)
    except HistoryError:
        return False
    return True


def names(output: bytes) -> list[str]:
    return [os.fsdecode(name) for name in output.split(b"\0") if name]


def tracked_files(root: Path, pattern: str) -> dict[str, bool]:
    """The files under 'root' that Git tracks and that match a Git path pattern, and whether each is a link."""
    found = (entry.partition("\t") for entry in names(git(root, "ls-files", "-s", "-z", "--", pattern)))
    return {name: details.startswith(LINK.decode()) for details, _, name in found}


def changed_files(root: Path, commit: str, patterns: list[str]) -> list[str]:
    """The matching files under 'root' whose content differs between a commit and the current one."""
    if not succeeds(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}"):
        raise HistoryError("there is no local Git history")
    if not succeeds(root, "cat-file", "-e", f"{commit}^{{commit}}"):
        raise HistoryError(f"commit {commit[:7]} is not in the local Git history")
    options = ("-r", "-z", "--name-only", "--relative")
    return names(git(root, "diff-tree", *options, commit, "HEAD", "--", *patterns))


class Snapshot:
    """The project's files at the point where the current branch split off from a revision."""

    def __init__(self, root: Path, revision: str, folder: Path) -> None:
        self.root, self.folder = root, folder.resolve()
        help_text = "make sure its history is available locally (in GitHub Actions, check out with fetch-depth: 0)"
        git(root, "rev-parse", "--git-dir")  # fails clearly outside a repository
        try:
            if not revision or revision.startswith("-"):
                raise HistoryError("not a commit")
            named = git(root, "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}").decode().strip()
        except HistoryError as exc:
            raise HistoryError(f"'{revision}' is not a known commit, branch, or tag; {help_text}") from exc
        try:
            self.commit = git(root, "merge-base", named, "HEAD").decode().split()[0]
        except HistoryError as exc:
            raise HistoryError(f"'{revision}' shares no history with the current branch; {help_text}") from exc
        self.objects: dict[Path, bytes] = {}
        links = []
        for entry in git(root, "ls-tree", "-r", "-z", self.commit).split(b"\0"):
            details, _, name = entry.partition(b"\t")
            relative = PurePosixPath(os.fsdecode(name))
            if not name or details.split()[0] not in FILES:
                continue
            if relative.is_absolute() or ".." in relative.parts:
                raise HistoryError(f"unsafe file name in the earlier commit: {relative}")
            mode, _, identifier = details.split()
            path = self.folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if mode == LINK:
                links.append((path, identifier))
            else:
                path.touch()  # empty until it is needed, so that patterns can be matched
                self.objects[path] = identifier
        for path, target in zip([path for path, _ in links], self.read([identifier for _, identifier in links])):
            path.symlink_to(os.fsdecode(target))

    def read(self, identifiers: list[bytes]) -> list[bytes]:
        if not identifiers:
            return []
        output = git(self.root, "cat-file", "--batch", data=b"\n".join(identifiers) + b"\n")
        contents, position = [], 0
        for identifier in identifiers:
            end = output.index(b"\n", position)
            parts = output[position:end].split()
            if len(parts) != 3:
                raise HistoryError(f"an earlier file is missing from the local Git history ({identifier.decode()})")
            start, size = end + 1, int(parts[2])
            contents.append(output[start:start + size])
            position = start + size + 1  # a line break follows each file
        return contents

    def fill(self, paths: list[Path]) -> None:
        """Write the real content of these files."""
        wanted = [path for path in paths if path in self.objects]
        for path, content in zip(wanted, self.read([self.objects[path] for path in wanted])):
            path.write_bytes(content)
