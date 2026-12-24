# Tests

- `contract/`: checks the schemas, the getting-started examples, this repository's rules,
  and relative links between documents.
- `fixtures/`: sample records; see [its README](fixtures/README.md).
- `unit/`: checks what `ai-spec-check` reports for a clean project and for each kind of defect.
- `integration/`: reserved.

Run from the repository root:

```bash
python3 -m pip install -r tests/requirements.txt
python3 -m unittest discover -s tests/contract -v
python3 -m unittest discover -s tests/unit -v
```

CI runs the same tests, and also runs the unit tests against the installed package. Passing
means the schemas and checker behave as the fixtures describe. It does not mean AI Framework
has a working runtime.
