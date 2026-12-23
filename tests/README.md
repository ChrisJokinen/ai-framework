# Tests

- `contract/`: checks the schemas, the getting-started examples, this repository's rules,
  and relative links between documents.
- `fixtures/`: sample records; see [its README](fixtures/README.md).
- `unit/` and `integration/`: reserved. There is no runtime to test yet.

Run from the repository root:

```bash
python3 -m pip install -r tests/requirements.txt
python3 -m unittest discover -s tests/contract -v
```

CI runs the same commands. Passing means the schemas behave as the fixtures describe. It
does not mean AI Framework has a working runtime.
