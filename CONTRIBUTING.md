# Contributing to nodus-showcase-crewai

This is a demo, not a package: nothing is released, so there is no version and no
changelog.

## Setup

Python 3.11 or newer.

```bash
git clone https://github.com/Masterplanner25/nodus-showcase-crewai.git
cd nodus-showcase-crewai
pip install -r requirements.txt pytest ruff==0.17.6
```

## Testing

```bash
pytest -q
ruff check --select E4,E7,E9,F .
```

`test_showcase.py` runs `host.py` for real, with both child processes and the mock
model, and checks the output the README shows. It needs no API key.

## Rules worth knowing first

- **`crew_flow.nd` does not change.** It is the point of the demo: the orchestration is
  complete in Nodus, and only the host wiring around it deepens. Do not run `nodus fmt`
  on it either; that strips the blank lines that make it readable.
- **Import companions from PyPI**, through `requirements.txt`. Never put a local checkout
  on `sys.path`: the demo once did, and it ran on one machine only. A test checks this.
- **Do not cap a dependency.** `requirements.txt` has floors only, so CI finds a companion
  release that breaks the demo.
- **If you change what the demo prints, change the README too**, then the test.

## Submitting changes

`master` is protected: every change, the maintainer's included, goes through a pull
request, and nothing merges until the `test` check passes on a branch up to date with
`master`.

1. Create a branch from `master` (or from a fork).
2. Add a test for any new behaviour.
3. Run the tests and ruff.
4. Open a pull request saying what changes and why.

## Security

Report vulnerabilities privately; see [SECURITY.md](SECURITY.md).
