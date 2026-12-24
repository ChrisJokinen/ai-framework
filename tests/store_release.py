"""Store the current schemas and valid samples as a released format (ADR-018).

Run from the repository root in the pull request that sets a new version:

    python3 tests/store_release.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    "document-envelope": "schemas/ai-spec/document-envelope.schema.json",
    "knowledge-record": "schemas/domain/knowledge-record.schema.json",
    "change-contract": "schemas/semantic/change-contract.schema.json",
    "verification-result": "schemas/ai-spec/verification-result.schema.json",
    "checker-config": "schemas/ai-spec/checker-config.schema.json",
}


def snapshot(read):
    """Collect the release content; 'read' returns the text of a repository file."""
    schemas = {name: json.loads(read(path)) for name, path in SCHEMAS.items()}
    return {
        "format_version": re.search(r"version (\d+\.\d+)", schemas["document-envelope"]["$comment"])[1],
        "schemas": schemas,
        "samples": {name: json.loads(read(f"tests/fixtures/{name}.cases.json"))["valid"] for name in SCHEMAS},
    }


def write(release, content):
    path = ROOT / f"tests/fixtures/released/{release}.json"
    path.parent.mkdir(exist_ok=True)
    with path.open("x", encoding="utf-8") as file:  # a released format never changes
        file.write(json.dumps(content, indent=2, ensure_ascii=False) + "\n")
    return path


if __name__ == "__main__":
    version = re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
    print("stored", write(f"v{version}", snapshot(lambda path: (ROOT / path).read_text(encoding="utf-8"))))
