"""Each test mirrors an acceptance scenario in records/."""
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import spec  # noqa: E402

FACT = """---
id: FCT-0001
title: A fact
status: active
evidence: Measured.
---
"""
SCENARIO = "\n## Acceptance\n- Given a\n- When b\n- Then c\n"


def req(status="active", because="[FCT-0001]", body="\n## Statement\nThe system MUST behave.\n" + SCENARIO, rid="REQ-0001"):
    return f"---\nid: {rid}\ntitle: A requirement\nstatus: {status}\nbecause: {because}\n---\n{body}"


def asm(status, rid="ASM-0001", extra="", body="\n## How we validate it\nRun the check.\n"):
    return f"---\nid: {rid}\ntitle: An assumption\nstatus: {status}\n{extra}---\n{body}"


def qst(status="open", blocks="[REQ-0001]", extra="", rid="QST-0001"):
    return f"---\nid: {rid}\ntitle: A question?\nstatus: {status}\nblocks: {blocks}\n{extra}---\n"


def spc(rid, tier, reqs, deps="[]", status="draft"):
    return f"---\nid: {rid}\ntitle: {rid}\nstatus: {status}\ntier: {tier}\ndepends_on: {deps}\nrequirements: {reqs}\n---\n"


class Graph:
    def __init__(self, **files):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in files.items():
                (Path(tmp) / f"{name.replace('_', '-')}-x.md").write_text(textwrap.dedent(text))
            self.records = spec.load(Path(tmp))

    def check(self):
        return spec.check(self.records)


class CheckTest(unittest.TestCase):
    def test_repository_records_pass_strict(self):
        errors, warnings = spec.check(spec.load())
        self.assertEqual(errors + warnings, [])

    def test_broken_link_fails(self):  # REQ-0001
        errors, _ = Graph(FCT_0001=FACT, REQ_0001=req(because="[FCT-0099]")).check()
        self.assertTrue(any("FCT-0099" in e for e in errors))

    def test_active_on_open_assumption_fails(self):  # REQ-0002
        errors, _ = Graph(ASM_0001=asm("open"), REQ_0001=req(because="[ASM-0001]")).check()
        self.assertTrue(any("provisional" in e for e in errors))

    def test_provisional_on_open_assumption_passes(self):  # REQ-0002
        errors, _ = Graph(ASM_0001=asm("open"), REQ_0001=req("provisional", "[ASM-0001]")).check()
        self.assertEqual(errors, [])

    def test_invalidated_assumption_requires_broken(self):  # REQ-0002
        g = Graph(ASM_0001=asm("invalidated"), REQ_0001=req("provisional", "[ASM-0001]"))
        self.assertTrue(any("broken" in e for e in g.check()[0]))
        g = Graph(ASM_0001=asm("invalidated"), REQ_0001=req("broken", "[ASM-0001]"))
        self.assertEqual(g.check()[0], [])

    def test_promotion_must_be_mutual(self):
        g = Graph(ASM_0001=asm("validated", extra="promoted_to: FCT-0001\n"), FCT_0001=FACT)
        self.assertTrue(any("promoted_from" in e for e in g.check()[0]))

    def test_citing_promoted_assumption_warns(self):
        fact = FACT.replace("status: active", "status: active\npromoted_from: ASM-0001")
        g = Graph(ASM_0001=asm("validated", extra="promoted_to: FCT-0001\n"), FCT_0001=fact,
                  REQ_0001=req(because="[ASM-0001]"))
        errors, warnings = g.check()
        self.assertEqual(errors, [])
        self.assertTrue(any("cite FCT-0001" in w for w in warnings))

    def test_active_requirement_needs_scenario(self):  # REQ-0004#1
        errors, _ = Graph(FCT_0001=FACT, REQ_0001=req(body="\n## Statement\nMUST.\n")).check()
        self.assertTrue(any("Given/When/Then" in e for e in errors))

    def test_malformed_scenario_fails(self):  # REQ-0004#2
        errors, _ = Graph(FCT_0001=FACT, REQ_0001=req(body="\n## Acceptance\n- TBD\n")).check()
        self.assertTrue(any("malformed acceptance scenario" in e for e in errors))

    def test_tech_stack_term_warns(self):  # REQ-0006
        body = "\n## Statement\nData MUST be stored in PostgreSQL.\n" + SCENARIO
        _, warnings = Graph(FCT_0001=FACT, REQ_0001=req(body=body)).check()
        self.assertTrue(any("postgresql" in w for w in warnings))

    def test_skeleton_cannot_depend_on_feature(self):
        g = Graph(FCT_0001=FACT, REQ_0001=req(),
                  SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]", "[SPC-0002]"),
                  SPC_0002=spc("SPC-0002", "feature", "[REQ-0001]"))
        self.assertTrue(any("skeleton spec cannot depend" in e for e in g.check()[0]))

    def test_spec_depends_on_must_target_spec(self):  # REQ-0003
        g = Graph(FCT_0001=FACT, REQ_0001=req(),
                  SPC_0001=spc("SPC-0001", "feature", "[REQ-0001]", "[REQ-0001]"))
        self.assertTrue(any("'depends_on' lists non-spec REQ-0001" in e for e in g.check()[0]))

    def test_active_spec_requires_all_requirements_active_not_rounded(self):  # REQ-0003
        files = {"FCT_0001": FACT, "ASM_0001": asm("open")}
        req_ids = []
        for idx in range(1, 200):
            rid = f"REQ-{idx:04d}"
            req_ids.append(rid)
            files[f"REQ_{idx:04d}"] = req(rid=rid)
        last_rid = "REQ-" + "0200"
        req_ids.append(last_rid)
        files["REQ_0200"] = req(status="provisional", because="[ASM-0001]", rid=last_rid)
        files["SPC_0001"] = spc("SPC-0001", "skeleton", "[" + ", ".join(req_ids) + "]", status="active")
        g = Graph(**files)
        self.assertEqual(spec.readiness(g.records["SPC-0001"], g.records), 100)
        self.assertTrue(any("spec can only be active when all its requirements are active" in e for e in g.check()[0]))

    def test_confidence_and_promotion_type_guards(self):  # REQ-0001, REQ-0002
        g = Graph(ASM_0001=asm("open", extra="confidence: 1.5\n"))
        self.assertTrue(any("confidence" in e for e in g.check()[0]))
        g2 = Graph(ASM_0001=asm("validated", extra="promoted_to: REQ-0001\n"), FCT_0001=FACT, REQ_0001=req())
        self.assertTrue(any("'promoted_to' must be a fact" in e for e in g2.check()[0]))

    def test_spec_cycle_fails(self):
        g = Graph(FCT_0001=FACT, REQ_0001=req(),
                  SPC_0001=spc("SPC-0001", "feature", "[REQ-0001]", "[SPC-0002]"),
                  SPC_0002=spc("SPC-0002", "feature", "[REQ-0001]", "[SPC-0001]"))
        self.assertTrue(any("cycle" in e for e in g.check()[0]))

    def test_fact_freshness_warns_when_stale(self):  # REQ-0008
        stale_fact = FACT.replace("status: active", "status: active\nreview_after: 2020-01-01")
        errors, warnings = Graph(FCT_0001=stale_fact, REQ_0001=req()).check()
        self.assertEqual(errors, [])
        self.assertTrue(any("past review date" in w for w in warnings))

    def test_fact_freshness_invalid_date_fails(self):  # REQ-0008
        for bad in ("not-a-date", "20300101"):
            bad_fact = FACT.replace("status: active", f"status: active\nreview_after: {bad}")
            errors, _ = Graph(FCT_0001=bad_fact, REQ_0001=req()).check()
            self.assertTrue(any("invalid review_after date" in e for e in errors))

    def test_missing_statement_and_validation_plan_fail(self):  # REQ-0001
        g = Graph(FCT_0001=FACT, REQ_0001=req(body=SCENARIO), ASM_0001=asm("open", body=""))
        errors, _ = g.check()
        self.assertTrue(any("non-empty '## Statement'" in e for e in errors))
        self.assertTrue(any("non-empty '## How we validate it'" in e for e in errors))


class QuestionTest(unittest.TestCase):
    def test_open_question_keeps_requirement_provisional(self):  # REQ-0007
        errors, _ = Graph(FCT_0001=FACT, REQ_0001=req(), QST_0001=qst()).check()
        self.assertTrue(any("open question" in e and "provisional" in e for e in errors))
        errors, _ = Graph(FCT_0001=FACT, REQ_0001=req("provisional"), QST_0001=qst()).check()
        self.assertEqual(errors, [])

    def test_open_question_keeps_spec_from_active(self):  # REQ-0007
        errors, _ = Graph(FCT_0001=FACT, REQ_0001=req(), QST_0001=qst(blocks="[SPC-0001]"),
                          SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]", status="active")).check()
        self.assertTrue(any("SPC-0001" in e and "open question" in e for e in errors))

    def test_answered_question_names_its_answer(self):  # REQ-0007
        errors, _ = Graph(FCT_0001=FACT, REQ_0001=req(), QST_0001=qst("answered")).check()
        self.assertTrue(any("answered_by" in e for e in errors))
        errors, warnings = Graph(FCT_0001=FACT, REQ_0001=req(),
                                 QST_0001=qst("answered", extra="answered_by: FCT-0001\n")).check()
        self.assertEqual(errors + warnings, [])

    def test_answer_not_cited_by_blocked_requirement_warns(self):
        fact2 = FACT.replace("FCT-0001", "FCT-0002")
        _, warnings = Graph(FCT_0001=FACT, FCT_0002=fact2, REQ_0001=req(),
                            QST_0001=qst("answered", extra="answered_by: FCT-0002\n")).check()
        self.assertTrue(any("does not cite" in w for w in warnings))

    def test_spec_question_answered_by_open_assumption_warns(self):  # REQ-0007
        _, warnings = Graph(FCT_0001=FACT, ASM_0001=asm("open"), REQ_0001=req(),
                            SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]", status="active"),
                            QST_0001=qst("answered", blocks="[SPC-0001]", extra="answered_by: ASM-0001\n")).check()
        self.assertTrue(any("open assumption ASM-0001" in w for w in warnings))

    def test_question_must_block_something(self):
        errors, _ = Graph(QST_0001=qst(blocks="[]")).check()
        self.assertTrue(any("blocks" in e for e in errors))

    def test_open_question_is_rendered_where_it_blocks(self):  # REQ-0005
        g = Graph(FCT_0001=FACT, REQ_0001=req("provisional"), QST_0001=qst(),
                  QST_0002=qst(blocks="[SPC-0001]", rid="QST-0002"),
                  SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]"))
        s = g.records["SPC-0001"]
        self.assertIn("QST-0001: A question?", spec.render_markdown(s, g.records))
        gherkin = spec.render_gherkin(s, g.records)
        self.assertIn("@QST-0001", gherkin)
        self.assertIn("@QST-0002\nFeature:", gherkin)

    def test_gherkin_preserves_scenarioless_blocked_requirement(self):  # REQ-0005
        g = Graph(FCT_0001=FACT, REQ_0001=req("provisional", body="\n## Statement\nBlocked.\n"),
                  QST_0001=qst(), SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]"))
        gherkin = spec.render_gherkin(g.records["SPC-0001"], g.records)
        self.assertIn("# @provisional @QST-0001: REQ-0001", gherkin)

    def test_question_impact_flows_to_what_it_blocks(self):
        g = Graph(FCT_0001=FACT, REQ_0001=req("provisional"), QST_0001=qst(),
                  SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]"))
        touched, specs = spec.impact("QST-0001", g.records)
        self.assertEqual(touched, ["REQ-0001"])
        self.assertEqual([s.id for s in specs], ["SPC-0001"])


class ImpactTest(unittest.TestCase):
    def test_skeleton_rebuilt_before_features(self):  # REQ-0003
        g = Graph(FCT_0001=FACT, REQ_0001=req(),
                  SPC_0002=spc("SPC-0002", "feature", "[]", "[SPC-0001]"),
                  SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]"))
        touched, specs = spec.impact("FCT-0001", g.records)
        self.assertEqual(touched, ["REQ-0001"])
        self.assertEqual([s.id for s in specs], ["SPC-0001", "SPC-0002"])

    def test_assumption_impact_flows_through_its_fact(self):
        fact = FACT.replace("status: active", "status: active\npromoted_from: ASM-0001")
        g = Graph(ASM_0001=asm("validated", extra="promoted_to: FCT-0001\n"), FCT_0001=fact, REQ_0001=req())
        touched, _ = spec.impact("ASM-0001", g.records)
        self.assertEqual(touched, ["FCT-0001", "REQ-0001"])


class RenderTest(unittest.TestCase):
    def test_both_formats_render_every_scenario(self):  # REQ-0005
        records = spec.load()
        s = records["SPC-0001"]
        md = spec.render_markdown(s, records)
        feature = spec.render_gherkin(s, records)
        for rid in s.meta["requirements"]:
            self.assertIn(rid, md)
            self.assertIn(rid, feature)
        self.assertEqual(feature.count("Scenario:"), md.count("```gherkin"))

    def test_render_binds_optional_tech_stack(self):  # REQ-0005
        records = spec.load()
        s = records["SPC-0001"]
        md = spec.render_markdown(s, records, stack="Runtime: Python 3.10+")
        self.assertIn("## Technology Stack\n\nRuntime: Python 3.10+", md)
        with tempfile.TemporaryDirectory() as tmp:
            stack_file = Path(tmp) / "TECH_STACK.md"
            stack_file.write_text("Runtime: Python 3.10+\n", encoding="utf-8")
            out_dir = Path(tmp) / "dist"
            rc = spec.main(["render", "--tier", "skeleton", "--stack", str(stack_file), "--out", str(out_dir)])
            self.assertEqual(rc, 0)
            rendered = (out_dir / "SPC-0001.md").read_text(encoding="utf-8")
            self.assertIn("## Technology Stack\n\nRuntime: Python 3.10+", rendered)
            self.assertEqual(spec.main(["render", "--stack", str(Path(tmp) / "missing.md"), "--out", str(out_dir)]), 1)

    def test_render_includes_optional_non_goals(self):  # REQ-0005
        records = spec.load()
        md = spec.render_markdown(records["SPC-0001"], records)
        self.assertIn("## Non-goals\n\n- Do not require external databases", md)
        self.assertLess(md.index("## Non-goals"), md.index("## Requirements"))
        self.assertNotIn("## Non-goals", spec.render_markdown(records["SPC-0003"], records))

    def test_openspec_and_speckit_renderers(self):  # REQ-0005
        records = spec.load()
        s = records["SPC-0001"]
        os_md = spec.render_openspec(s, records)
        self.assertIn("### Requirement: REQ-0001", os_md)
        self.assertIn("*Status: active · Grounds: FCT-0001, FCT-0002*", os_md)
        self.assertIn("#### Scenario: REQ-0001#1", os_md)
        self.assertIn("- **GIVEN**", os_md)
        sk_md = spec.render_speckit(s, records)
        self.assertIn("# Feature Specification: Record graph and epistemic check", sk_md)
        self.assertIn("## User Scenarios & Testing", sk_md)
        self.assertIn("- **REQ-0001**:", sk_md)

    def test_hidden_specs_records_discovery_and_readme_generation(self):  # REQ-0001, REQ-0005
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rec_dir = root / ".specs" / "records"
            rec_dir.mkdir(parents=True)
            (rec_dir / "FCT-0001-fact.md").write_text(FACT, encoding="utf-8")
            (rec_dir / "REQ-0001-req.md").write_text(req(), encoding="utf-8")
            (rec_dir / "SPC-0001-core.md").write_text(
                spc("SPC-0001", "skeleton", "[REQ-0001]", status="active"),
                encoding="utf-8",
            )
            self.assertEqual(spec.main(["--root", str(root), "check", "--strict"]), 0)
            self.assertEqual(spec.main(["--root", str(root), "render"]), 0)
            self.assertTrue((root / "specs" / "SPC-0001.md").is_file())
            readme = (root / "specs" / "README.md").read_text(encoding="utf-8")
            self.assertIn("Auto-generated from `.specs/records/`", readme)
            self.assertIn("[`SPC-0001`](SPC-0001.md)", readme)
            idx = spec.to_index(spec.load(root), root)
            self.assertEqual(idx["records_dir"], ".specs/records")
            self.assertTrue(idx["records"][0]["path"].startswith(".specs/records/"))


class IndexTest(unittest.TestCase):
    def test_index_has_everything_the_site_reads(self):  # REQ-0009
        index = spec.to_index(spec.load())
        self.assertIn("generated_at", index)
        self.assertIn("revision", index)
        self.assertEqual(index["summary"]["errors"], 0)
        self.assertEqual(index["issues"], [])
        self.assertGreaterEqual(len(index["spec_order"]), 1)
        rows = {r["id"]: r for r in index["records"]}
        for rid, row in rows.items():
            for key in ("id", "type", "status", "path", "downstream", "issues"):
                self.assertIn(key, row, f"{rid} missing {key}")
            if row["type"] in ("requirement", "spec"):
                self.assertIn("open_questions", row, f"{rid} missing open_questions")
            self.assertTrue(row["path"].startswith(f"records/{rid}-"))
        for sid in index["spec_order"]:
            self.assertIn("readiness", rows[sid])
            self.assertEqual(rows[sid]["type"], "spec")

    def test_index_fixture_readiness_and_mixed_state(self):  # REQ-0009
        g_green = Graph(
            FCT_0001=FACT.replace("status: active", "status: active\npromoted_from: ASM-0001"),
            ASM_0001=asm("validated", extra="promoted_to: FCT-0001\n"),
            QST_0001=qst("answered", extra="answered_by: FCT-0001\n"),
            REQ_0001=req(),
            SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]", status="active"),
        )
        idx_green = spec.to_index(g_green.records)
        self.assertEqual(idx_green["summary"]["errors"], 0)
        rows_g = {r["id"]: r for r in idx_green["records"]}
        self.assertEqual(rows_g["SPC-0001"]["readiness"], 100)
        self.assertEqual(rows_g["QST-0001"]["type"], "question")
        self.assertEqual(rows_g["QST-0001"]["status"], "answered")
        self.assertIn("SPC-0001", rows_g["FCT-0001"]["downstream"])

        g_mixed = Graph(
            FCT_0001=FACT,
            REQ_0001=req("provisional"),
            QST_0001=qst("open", blocks="[REQ-0001]"),
            SPC_0001=spc("SPC-0001", "skeleton", "[REQ-0001]", status="draft"),
        )
        idx_mixed = spec.to_index(g_mixed.records)
        self.assertEqual(idx_mixed["summary"]["errors"], 0)
        rows_m = {r["id"]: r for r in idx_mixed["records"]}
        self.assertEqual(rows_m["SPC-0001"]["readiness"], 0)
        self.assertEqual(rows_m["REQ-0001"]["open_questions"], ["QST-0001"])

    def test_issues_are_attached_to_their_record(self):  # REQ-0009
        index = spec.to_index(Graph(ASM_0001=asm("open"), REQ_0001=req(because="[ASM-0001]")).records)
        rows = {r["id"]: r for r in index["records"]}
        self.assertTrue(any("provisional" in i for i in rows["REQ-0001"]["issues"]))

    def test_unquoted_review_after_date_serializes_to_json(self):  # REQ-0009
        import json
        unquoted = FACT.replace("status: active", "status: active\nreview_after: 2030-01-01")
        index = spec.to_index(Graph(FCT_0001=unquoted, REQ_0001=req()).records)
        payload = json.loads(json.dumps(index))
        rows = {r["id"]: r for r in payload["records"]}
        self.assertEqual(rows["FCT-0001"]["review_after"], "2030-01-01")

    def test_global_cycle_error_is_preserved_in_index_issues(self):  # REQ-0009
        g = Graph(FCT_0001=FACT, REQ_0001=req(),
                  SPC_0001=spc("SPC-0001", "feature", "[REQ-0001]", "[SPC-0002]"),
                  SPC_0002=spc("SPC-0002", "feature", "[REQ-0001]", "[SPC-0001]"))
        index = spec.to_index(g.records)
        self.assertEqual(index["summary"]["errors"], 1)
        self.assertTrue(any("spec dependency cycle" in i for i in index["issues"]))


class WorkspaceContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        site = Path(__file__).resolve().parent.parent / "site"
        cls.html = (site / "index.html").read_text(encoding="utf-8")
        cls.app = (site / "app.js").read_text(encoding="utf-8")

    def test_dashboard_and_five_task_levels_present(self):  # REQ-0010
        for level in ("Fix now", "Answer questions", "Test assumptions", "Quick wins", "Tidy up"):
            self.assertIn(level, self.app)
        self.assertIn("review_after", self.app)
        self.assertIn("data.issues", self.app)

    def test_interactive_graph_lineage_stops_at_spec_boundary(self):  # REQ-0011
        self.assertIn('const PREFIXES = ["ASM", "FCT", "QST", "REQ", "SPC"]', self.app)
        self.assertIn("!(dir === \"up\" && builtOn(e))", self.app)
        self.assertIn("edges-base", self.app)
        self.assertIn("edges-live", self.app)
        self.assertIn('wrap.classList.toggle("focus", !!(lin || matches))', self.app)

    def test_record_browser_guided_capture_and_theme_toggle(self):  # REQ-0012
        for kind in ("requirement:", "assumption:", "fact:", "question:", "spec:"):
            self.assertIn(kind, self.app)
        self.assertIn('field("Review after", r.review_after)', self.app)
        self.assertIn("ui-navbar", self.html)
        self.assertIn("ui-theme-change", self.app)


class TraceabilityTest(unittest.TestCase):
    def test_scenario_ids_and_verify_traceability(self):  # REQ-0013
        records = spec.load()
        md = spec.render_markdown(records["SPC-0001"], records)
        self.assertIn("**REQ-0001#1**", md)
        with tempfile.TemporaryDirectory() as tmp:
            tfile = Path(tmp) / "test_sample.py"
            tfile.write_text("# REQ-0001#1\n", encoding="utf-8")
            g = Graph(FCT_0001=FACT, REQ_0001=req())
            errors, warnings = spec.verify_traceability(g.records, Path(tmp))
            self.assertEqual(errors + warnings, [])

            tfile.write_text("# uncited\n", encoding="utf-8")
            errors, warnings = spec.verify_traceability(g.records, Path(tmp))
            self.assertEqual(errors, [])
            self.assertTrue(any("REQ-0001" in w for w in warnings))

            bad_cite = "REQ-0001" + "#99"
            tfile.write_text(f"# {bad_cite}\n", encoding="utf-8")
            errors, warnings = spec.verify_traceability(g.records, Path(tmp))
            self.assertTrue(any(bad_cite in e for e in errors))

            unknown_req = "REQ-" + "9999"
            tfile.write_text(f"# {unknown_req}\n", encoding="utf-8")
            errors, warnings = spec.verify_traceability(g.records, Path(tmp))
            self.assertTrue(any(f"cites unknown requirement {unknown_req}" in e for e in errors))


class KnowledgeFolderTest(unittest.TestCase):  # REQ-0014
    PAGE = {"id": "page-a", "title": "A", "type": "concept", "status": "draft", "confidence": 0.5, "sources": ["page-b"],
            "evidence_grade": "opinion", "created": "2026-01-01", "updated": "2026-01-01"}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.put("knowledge/FCT-0001-a.md", FACT.replace("Measured.", "'wiki:page-a: text'"))
        self.page(body="[[page-b]]")
        self.page("page-b", type="source", sources=["page-b"], origin="https://example.org", media_type="html", body="[[page-a]]")

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def page(self, name="page-a", body="", **change):
        meta = {**self.PAGE, "id": name, **change}
        self.put(f"knowledge/sources/{name}.md", "---\n" + spec.yaml.safe_dump({k: v for k, v in meta.items() if v is not None}) + f"---\n{body}\n")

    def errors(self):
        return spec.check_sources(spec.load(self.root), self.root / "knowledge/sources", spec.date(2026, 6, 1))

    def test_records_are_found_in_the_knowledge_folder(self):  # REQ-0014#1
        self.assertEqual(list(spec.load(self.root)), ["FCT-0001"])
        self.assertEqual(self.errors(), [])

    def test_a_knowledge_folder_without_records_is_left_alone(self):  # REQ-0014#2
        self.put("other/knowledge/index.md", "no record")
        self.put("other/.specs/records/FCT-0001-a.md", FACT)
        self.assertEqual(spec.resolve_records_dir(self.root / "other"), self.root / "other/.specs/records")

    def test_a_cited_page_must_exist_and_be_sound(self):  # REQ-0014#3
        for status in ("disputed", "stale"):
            self.page(status=status, body="[[page-b]]")
            self.assertEqual(self.errors(), [f"FCT-0001-a.md: cites wiki:page-a, which is {status}"])
        self.put("knowledge/FCT-0001-a.md", FACT.replace("Measured.", "'wiki:page-c: text'"))
        self.page(body="[[page-b]]")
        self.assertEqual(self.errors(), ["FCT-0001-a.md: cites wiki:page-c, which does not exist"])

    def test_each_fault_of_a_page_is_named(self):  # REQ-0014#4
        for change, said in (({"title": None}, "missing title"), ({"type": "note"}, "type 'note'"), ({"evidence_grade": "sure"}, "evidence_grade"),
                             ({"sources": []}, "names no source"), ({"sources": ["gone"]}, "unknown page gone"), ({"confidence": 2}, "confidence 2"),
                             ({"status": "verified"}, "not in the last"), ({"updated": "2024-01-01"}, "untouched"), ({"updated": "soon"}, "not a date"),
                             ({"type": "experiment"}, "missing verdict"), ({"body": "[[page-b]] [[gone]]"}, "links to unknown page gone")):
            with self.subTest(change):
                self.page(**{"body": "[[page-b]]", **change})
                self.assertIn(said, "\n".join(self.errors()))
        self.page(body="alone")
        self.assertEqual(self.errors(), ["page-b.md: no other page links to it"])

    def test_the_command_fails_on_a_bad_page(self):  # REQ-0014#3
        self.assertEqual(spec.main(["--root", str(self.root), "check", "--strict"]), 1 if self.errors() else 0)
        self.page(status="disputed", body="[[page-b]]")
        self.assertEqual(spec.main(["--root", str(self.root), "check", "--strict"]), 1)


class CommittedSpecsTest(unittest.TestCase):
    def test_specs_match_fresh_render(self):
        root = Path(spec.__file__).resolve().parent.parent
        records = spec.load(root)
        stack = (root / "TECH_STACK.md").read_text(encoding="utf-8").strip()
        ordered = spec.topo([r for r in records.values() if r.prefix == "SPC"], records)
        self.assertTrue(ordered)
        for s in ordered:
            committed = (root / "specs" / f"{s.id}.md").read_text(encoding="utf-8")
            self.assertEqual(committed, spec.render_markdown(s, records, stack), f"{s.id} is stale; run render --stack TECH_STACK.md")
        committed = (root / "specs" / "README.md").read_text(encoding="utf-8")
        self.assertEqual(committed, spec.render_specs_readme(ordered, records, "records"))


if __name__ == "__main__":
    unittest.main()
