# Brief: asdlc-meta-specs

Reference repository of the ASDLC spec method: five atomic record types (ASM, FCT, QST, REQ, SPC) and the single
`tools/spec.py` checker and renderer that every spec-driven repository in the workspace runs. Publishes `/latest/` on Pages.

## Map
```text
asdlc-meta-specs/
├── records/          the method's own records, one Markdown file each with YAML front matter
├── tools/spec.py     CLI: check, impact, render, index (Python stdlib + PyYAML)
├── specs/            rendered SPC files
├── tests/test_spec.py  tests for spec.py
├── site/             static web workspace published to Pages
├── docs/concepts/    the six concept pictures in the README
├── TECH_STACK.md     stack binding, kept outside the records
└── ROADMAP.md        planned work
```

## Check
`python3 tools/spec.py check --strict && uv run -q --with-requirements requirements.txt --with pytest pytest -q`

## Do not edit
1. `specs/`: rendered with `python3 tools/spec.py render --stack TECH_STACK.md`.

## Rules
1. Every REQ cites its grounds in `because`; never mark one `active` while an open ASM or QST holds it.
2. Records stay stack-agnostic: no languages, frameworks, databases or vendors.
3. Keep it small: five record types, one folder, one script. Add a renderer, not a record type.
4. Other repositories depend on `tools/spec.py` by path; keep its CLI backward compatible.
