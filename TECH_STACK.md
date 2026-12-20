# ASDLC Meta-Specs — Technology Stack & Implementation Contract

Design-System: asdlc-meta-designsystem@latest

This document lives **outside** the epistemic specification corpus (`records/`) so that all assumptions (`ASM`), facts (`FCT`), questions (`QST`), requirements (`REQ`), and specifications (`SPC`) remain 100% technology-stack-agnostic (`python3 tools/spec.py check --strict`).

Together with the rendered specifications (`SPC-0001`, `SPC-0002`, `SPC-0003`), this file provides the complete technical binding needed to build and verify the entire repository from scratch.

---

## 1. Runtime & Tooling Stack

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **CLI & Checker (`tools/spec.py`)** | **Python 3.10+** + **`PyYAML`** (`requirements.txt`) | Single-file CLI (~510 LOC) implementing `check`, `impact`, `render`, and `index`. Uses only the Python standard library (`argparse`, `datetime.date`, `json`, `os`, `pathlib`, `re`, `subprocess`, `sys`) plus `yaml.safe_load`. |
| **Automated Test Suite (`tests/test_spec.py`)** | **Python `unittest`** | Unit and acceptance test suite executed via `python3 -m unittest discover -s tests -v`. |
| **Static Web Workspace (`site/`)** | **HTML5 (`site/index.html`)**, **Vanilla ES Module (`site/app.js`)**, **CSS3 (`site/styles.css`)** | Zero-build single-page application served statically (GitHub Pages or `python3 -m http.server -d site 8000`), reading `site/data/index.json`. |
| **CI / CD (`.github/workflows/`)** | **GitHub Actions** | Runs `python tools/spec.py check --strict --verify tests` and `python -m unittest discover -s tests -v` on every push/PR, and deploys `site/` to GitHub Pages on `main`. |

---

## 2. File & Record Conventions (`records/`)

1. **Path & Filename:** Every record is a UTF-8 Markdown file in `records/` named `<ID>-<slug>.md`, where `<ID>` matches `^(ASM|FCT|QST|REQ|SPC)-\d{4}$`.
2. **YAML Front Matter:** Bounded by `---\n...\n---\n` at the top of the file.
   - Common keys: `id` (string), `title` (string), `status` (string).
   - `ASM` keys: `status` in `{"open", "validated", "invalidated"}`, optional `confidence` (float `0..1`), `promoted_to` (`FCT-xxxx`, required when `validated`). Markdown sections: `## Statement`, `## How we validate it`.
   - `FCT` keys: `status` in `{"active", "deprecated"}`, `evidence` (non-empty string, required), optional `promoted_from` (`ASM-xxxx`), optional `review_after` (`YYYY-MM-DD`). Markdown section: `## Statement`.
   - `QST` keys: `status` in `{"open", "answered"}`, `blocks` (non-empty list of `REQ-xxxx` / `SPC-xxxx`), optional `answered_by` (`FCT-xxxx` or `ASM-xxxx`, required when `answered`, forbidden when `open`). Markdown section: `## Question`.
   - `REQ` keys: `status` in `{"provisional", "active", "broken"}`, `because` (non-empty list of `FCT-xxxx` / `ASM-xxxx`). Markdown sections: `## Statement`, `## Acceptance` (one or more scenario blocks separated by blank lines, each line prefixed with `- Given ...`, `- When ...`, `- Then ...`).
   - `SPC` keys: `status` in `{"draft", "active"}`, `tier` in `{"skeleton", "feature"}`, `requirements` (list of `REQ-xxxx`), optional `depends_on` (list of `SPC-xxxx`). Markdown sections: `## Purpose`, optional `## Non-goals`.
3. **Stack-Term Guardrail (`STACK_TERMS`):** Whole-word case-insensitive regex `(?<![\w-])(...)(?![\w-])` scanned across `r.title + "\n" + r.body` (not front-matter `evidence`):
   `postgres`, `postgresql`, `mysql`, `sqlite`, `mongodb`, `redis`, `kafka`, `rabbitmq`, `react`, `vue`, `angular`, `svelte`, `django`, `flask`, `fastapi`, `spring`, `rails`, `node.js`, `nodejs`, `typescript`, `javascript`, `python`, `java`, `golang`, `docker`, `kubernetes`, `aws`, `azure`, `gcp`, `graphql`, `grpc`, `json schema`.

---

## 3. Module API & CLI Contract (`tools/spec.py`)

### Python Module API (`tools/spec.py`)

- `TYPES = {"ASM": "assumption", "FCT": "fact", "QST": "question", "REQ": "requirement", "SPC": "spec"}`
- `valid_scenario(sc: list[str]) -> bool`: verifies that each scenario step starts with `Given`, `When`, `Then`, `And`, or `But` and includes at least one `Given`, `When`, and `Then` step.
- `class Record(path: Path, meta: dict, body: str)`:
  - Attributes: `self.path`, `self.meta`, `self.body`, `self.id = str(meta.get("id", ""))`, `self.prefix = self.id[:3]`, `self.status = meta.get("status")`, `self.title = meta.get("title", "")`.
  - Methods: `links() -> list[str]`, `section(heading: str) -> str`, `scenarios() -> list[list[str]]` (splits `## Acceptance` on blank lines and strips leading `-`).
- `load(root: Path = RECORDS) -> dict[str, Record]`: loads sorted `*.md` files into a dict keyed by `rec.id` (raising `SystemExit` on missing front matter or duplicate `id`).
- `check(records: dict[str, Record]) -> tuple[list[str], list[str]]`: returns `(errors, warnings)` where each entry is formatted as `"<r.path.name>: <message>"` (or `"spec dependency cycle: a -> b -> a"`).
- `open_questions(r: Record, records: dict[str, Record]) -> list[str]`: returns sorted `QST` IDs with `status == "open"` that list `r.id` in `blocks`.
- `readiness(spec: Record, records: dict[str, Record]) -> int`: returns `round(100 * len(active_reqs) / len(reqs))` or `0` if empty.
- `topo(specs: list[Record], records: dict[str, Record]) -> list[Record]`: orders specs with `skeleton` before `feature` and dependencies before dependents, raising `ValueError("spec dependency cycle: ...")` on cycles.
- `impact(changed: str, records: dict[str, Record]) -> tuple[list[str], list[Record]]`: returns `(sorted_non_spec_ids, ordered_spec_records)` downstream of `changed`.
- `render_markdown(...)`, `render_gherkin(...)`, `render_openspec(...)`, `render_speckit(spec: Record, records: dict[str, Record], stack: str = "") -> str`: all Markdown-family renderers (`markdown`, `openspec`, `speckit`) accept optional `stack` text and append `## Technology Stack` when provided, and all four renderers surface spec-level and requirement-level open questions.
- `to_index(records: dict[str, Record]) -> dict`: dates parsed from front-matter (such as `review_after` parsed by PyYAML as `datetime.date`) are formatted as ISO `YYYY-MM-DD` strings before JSON serialization, and global diagnostics not tied to a single record ID are preserved in top-level `"issues"`.
- `verify_traceability(records: dict[str, Record], code_root: Path) -> tuple[list[str], list[str]]`, and `main(argv: list[str] | None = None) -> int`.

### CLI Subcommands

1. `python tools/spec.py check [--strict] [--verify DIR]`
   - Prints `WARN  <filename>: <message>` for each warning and `ERROR <filename>: <message>` for each error.
   - When `--verify DIR` is passed, scans `DIR` for `REQ-xxxx` / `REQ-xxxx#n` citations, errors on unknown requirement IDs or out-of-range scenario IDs, and warns on uncited active requirements or scenarios.
   - Prints summary line: `<N> records · <E> errors · <W> warnings`.
   - If `errors == 0`, prints each spec in topological order (`skeleton` before `feature`, breaking ties by ID):
     `  <SPC-ID> [<tier:<8>] <readiness:>3}% ready  <title>`
   - Exits with code `1` if `errors > 0` or (`--strict` and `warnings > 0`), else `0`.
2. `python tools/spec.py impact <ID>`
   - Exits with `1` and prints `unknown record <ID>` if `<ID>` is not in `records/`.
   - Otherwise prints:
     ```text
     Changing <ID> affects: <comma-separated sorted non-SPC IDs or 'nothing'>
     Rebuild specs in order: <SPC-ID -> SPC-ID ... or 'none'>
     ```
3. `python tools/spec.py render [--tier skeleton|feature] [--format markdown|gherkin|openspec|speckit] [--stack FILE] [--out DIR]`
   - Default `--format` is `markdown` (`.md`); `gherkin` writes `.feature`, `openspec` writes `.openspec.md`, and `speckit` writes `.speckit.md`. Default `--out` is `specs`; use `--out dist` for scratch renders.
   - When `--stack FILE` is provided, reads `FILE` (exiting `1` with `unknown stack file <FILE>` if missing) and appends a `## Technology Stack` section to rendered Markdown specs.
   - Writes `<out>/<SPC-ID><ext>` for each matching spec in topological order and prints `wrote <out>/<SPC-ID><ext>`.
4. `python tools/spec.py index [--out FILE]`
   - Default `--out` is `site/data/index.json`.
   - Serializes the JSON object returned by `to_index(records)` with `indent=1, ensure_ascii=False` and prints `wrote <out>`.

### `site/data/index.json` Schema

```json
{
  "repo": "owner/name",
  "summary": { "records": 31, "errors": 0, "warnings": 0 },
  "issues": [],
  "spec_order": ["SPC-0001", "SPC-0002", "SPC-0003"],
  "records": [
    {
      "id": "REQ-0001",
      "title": "...",
      "status": "active",
      "because": ["FCT-0001", "FCT-0002"],
      "type": "requirement",
      "path": "records/REQ-0001-atomic-records.md",
      "body": "## Statement\n...",
      "downstream": ["SPC-0001", "SPC-0002", "SPC-0003"],
      "issues": [],
      "open_questions": []
    }
  ]
}
```
- `repo` is resolved by `github_repo()` from `GITHUB_REPOSITORY` or `git remote get-url origin` (`owner/name`).
- `created_at` and `updated_at` front-matter keys are omitted from `records` entries; any `datetime.date` front-matter values (such as unquoted `review_after`) are converted to ISO `YYYY-MM-DD` strings.
- `REQ` and `SPC` entries carry `"open_questions": [...]`; `SPC` entries additionally carry `"readiness": <0..100>`.
- Any check errors/warnings for a record are attached to its `"issues"` list as `"error: <msg>"` or `"warning: <msg>"` (matching `name[:8]` against `r.id`), while global errors not tied to a single record ID are placed in top-level `"issues"`.

---

## 4. Web Workspace Architecture (`site/`)

- **`site/index.html`**: Links `https://jvanheerikhuize.github.io/asdlc-meta-designsystem/latest/src/tokens/tokens.css` and `.../latest/src/index.js`, renders `<ui-navbar id="navbar">` with brand link (`#/`), 5 primary navigation links (`Dashboard` `#/`, `Tasks` `#/tasks`, `Graph` `#/graph`, `Records` `#/records`, `Capture` `#/capture/requirement`), `<main id="main" tabindex="-1">`, and footer with `#repo-link`.
- **`site/app.js`**:
  - Fetches `data/index.json` (`cache: "no-cache"`), builds lookup maps (`byId`, `askedBy`, `usedBy`), attaches a badge with total task count to the `Tasks` nav link (`.top-nav a[data-route="tasks"]`), and routes on `location.hash`.
  - Listens to `ui-theme-change` on `#navbar` and persists `"theme"` (`"dark"` | `"light"`) and `"capture:<kind>"` in `localStorage`.
  - Uses `asdlc-meta-designsystem` Web Components (`<ui-stat-tile>`, `<ui-callout>`, `<ui-progress>`, `<ui-badge>`, `<ui-dot>`, `<ui-chip>`, `<ui-input>`, `<ui-textarea>`, `<ui-select>`, `<ui-checkbox>`, `<ui-code-block>`, `<ui-button>`, `<ui-surface>`, `<ui-divider>`, `<detail-layout>`) across the 5 views specified in `SPC-0003` (`dashboard`, `tasksView`, `graph`, `records`/`record`, `capture`).
- **`site/styles.css`**: Maps application aliases (`--bg`, `--surface`, `--text`, `--muted`, `--line`, `--soft`, `--accent`, `--fact`, `--assume`, `--req`, `--spec`, `--question`, `--bad`) directly to `asdlc-meta-designsystem` tokens without redeclaring `--font-*`, `--space-*`, `--radius-*`, or `--shadow-*` on `:root`.

---

## 5. Design System Binding (`Design-System: asdlc-meta-designsystem@latest`)

1. **Channel Policy:** Tracks the floating `@latest` channel (`https://jvanheerikhuize.github.io/asdlc-meta-designsystem/latest/src/index.js` and `.../latest/src/tokens/tokens.css`) by default so upstream token and component improvements propagate automatically on GitHub Pages deployment.
2. **Version Pinning:** To pin to a specific release tag, change the header at the top of this file to `Design-System: asdlc-meta-designsystem@v0.1.0` and run `python3 ~/.agents/skills/asdlc-design-system/scripts/sync_consumers.py --apply` to rewrite `site/index.html` to `/v0.1.0/src/...`.

