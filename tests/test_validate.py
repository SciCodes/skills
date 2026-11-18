"""Score boundary, coverage, and fixture tests. Run: python -m unittest discover tests"""

import contextlib
import copy
import io
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validate as v  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "fictional-assessment.json"
RUBRIC = v.load_rubric()
RULES = RUBRIC["decision_rules"]


class RubricLoading(unittest.TestCase):
    def test_guided_checklist_loads_without_scoring_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rubric.yaml"
            path.write_text(v.RUBRIC_PATH.read_text())
            checklist = v.load_rubric(path, scored=False)
        self.assertEqual(len(checklist["practices"]), 9)
        self.assertNotIn("decision_rules", checklist)
        self.assertNotIn("results", checklist)
        self.assertIn("decision_rules", v.load_rubric())

    def test_default_source_status_requires_anchors(self):
        rubric = copy.deepcopy(RUBRIC)
        criterion = rubric["practices"][0]["criteria"][0]
        self.assertNotIn("source_status", criterion)
        del criterion["source_anchor"]
        self.assertTrue(
            any("needs a source_anchor" in e for e in v.check_rubric(rubric))
        )

    def test_item_can_override_source_default(self):
        rubric = copy.deepcopy(RUBRIC)
        criterion = rubric["practices"][0]["criteria"][0]
        criterion["source_status"] = "unresolved"
        assessment = json.loads(FIXTURE.read_text())
        finding = next(
            f for f in assessment["findings"] if f["criterion_id"] == criterion["id"]
        )
        self.assertTrue(
            any(
                "unresolved criterion" in e
                for e in v.validate_assessment(assessment, rubric)
            )
        )
        finding["reason"] = "baseline_unresolved"
        self.assertEqual(v.validate_assessment(assessment, rubric), [])

    def test_named_applicability_groups_are_validated(self):
        rubric = copy.deepcopy(RUBRIC)
        criterion = rubric["practices"][0]["criteria"][0]
        criterion["applies_to"] = "contribution_workflow"
        self.assertEqual(v.check_rubric(rubric), [])
        for group in ("misspelled_group", []):
            criterion["applies_to"] = group
            with self.subTest(group=group):
                self.assertTrue(
                    any("applicability group" in e for e in v.check_rubric(rubric))
                )


def test_rubric(n):
    """Full rubric with n fictional verified criteria for BP1."""
    crits = [
        {
            "id": f"BP1.{i}",
            "kind": "expectation",
            "source_status": "verified",
            "source_anchor": "test",
        }
        for i in range(1, n + 1)
    ]
    rubric = copy.deepcopy(RUBRIC)
    next(p for p in rubric["practices"] if p["id"] == "BP1")["criteria"] = crits
    return rubric


def make(outcomes):
    """Fictional assessment for BP1 with the given outcomes and correct derived values."""
    rubric = test_rubric(len(outcomes))
    findings = []
    for i, o in enumerate(outcomes, 1):
        f = {"criterion_id": f"BP1.{i}", "outcome": o}
        if o in ("met", "unmet"):
            f["evidence_ids"] = ["E1"]
        elif o == "unknown":
            f.update(reason="evidence_inaccessible")
        else:
            f["exclusion"] = {
                "basis": "fictional",
                "confirmed_by": "Fictional Person",
                "confirmed_at": "2026-01-01",
            }
        findings.append(f)
    counts = v.count_outcomes(outcomes)
    a = copy.deepcopy(json.loads(FIXTURE.read_text()))
    a.update(
        findings=findings
        + [f for f in a["findings"] if not f["criterion_id"].startswith("BP1.")],
        actions=[],
        verification=[],
        practice_results=[
            {
                "practice_id": "BP1",
                "result": v.derive_result(counts, RULES),
                "counts": counts,
                "evidence_complete": counts["unknown"] == 0,
            }
        ]
        + [r for r in a["practice_results"] if r["practice_id"] != "BP1"],
    )
    return a, rubric


class ScoreBoundaries(unittest.TestCase):
    CASES = [
        (["met"] + ["unmet"] * 4, "score_1", True),  # below one quarter
        (["met"] + ["unmet"] * 3, "score_1", True),  # exactly one quarter
        (["met"] + ["unmet"] * 2, "score_2", True),  # above one quarter
        (["met", "met", "unmet"], "score_3", True),  # above one half
        (["met"] * 4, "score_4", True),
        (["not_applicable", "met"] + ["unmet"] * 3, "score_1", True),
        (["not_applicable", "unknown"], "undetermined", False),
        (["met", "met", "unmet", "unknown"], "undetermined", False),
        (["met", "met", "unknown"], "undetermined", False),
        (["unmet", "unmet", "unknown"], "undetermined", False),
        (["not_applicable", "met", "met"], "score_4", True),
        (["unmet", "unmet", "unmet"], "score_0", True),
        (["not_applicable", "not_applicable"], "not_applicable", True),
        (
            ["unknown", "met", "met"],
            "undetermined",
            False,
        ),  # unconfirmed applicability blocks Score 4
        (["unknown", "unmet", "unmet"], "undetermined", False),  # ... and Score 0
        (["met", "unmet"], "score_2", True),
    ]

    def test_derivation_and_validation(self):
        for outcomes, expected, complete in self.CASES:
            with self.subTest(outcomes=outcomes):
                a, rubric = make(outcomes)
                self.assertEqual(a["practice_results"][0]["result"], expected)
                self.assertEqual(
                    a["practice_results"][0]["evidence_complete"], complete
                )
                self.assertEqual(v.validate_assessment(a, rubric), [])

    def test_no_matching_rule_is_invalid(self):
        self.assertEqual(v.derive_result(v.count_outcomes([]), RULES), "invalid")
        self.assertEqual(
            v.derive_result(v.count_outcomes(["met"]), RULES, structure_valid=False),
            "invalid",
        )

    def test_fraction_condition_cannot_match_without_applicable_evidence(self):
        rules = [
            {"id": "fraction", "result": "score_1", "when": {"max_met_fraction": 0.25}},
            {"id": "fallback", "result": "invalid", "when": {"otherwise": True}},
        ]
        for outcomes in ([], ["not_applicable"], ["unknown"]):
            with self.subTest(outcomes=outcomes):
                self.assertEqual(
                    v.derive_result(v.count_outcomes(outcomes), rules), "invalid"
                )

    def test_wrong_results_are_rejected(self):
        a, rubric = make(["met", "unmet"])
        a["practice_results"][0]["result"] = "score_4"
        self.assertTrue(
            any("derived score_2" in e for e in v.validate_assessment(a, rubric))
        )
        a, rubric = make(["met", "unmet", "unknown"])
        a["practice_results"][0]["counts"]["unknown"] = 0
        self.assertTrue(
            any("reported counts" in e for e in v.validate_assessment(a, rubric))
        )
        a, rubric = make(["met", "unknown"])
        a["practice_results"][0]["evidence_complete"] = True
        self.assertTrue(
            any("evidence_complete" in e for e in v.validate_assessment(a, rubric))
        )


class Coverage(unittest.TestCase):
    def check(self, mutate, expected):
        a, rubric = make(["met", "unmet"])
        mutate(a)
        errors = v.validate_assessment(a, rubric)
        self.assertTrue(any(expected in e for e in errors), errors)

    def test_missing(self):
        self.check(lambda a: a["findings"].pop(), "missing criterion")

    def test_duplicate(self):
        self.check(
            lambda a: a["findings"].append(copy.deepcopy(a["findings"][0])),
            "duplicate criterion",
        )

    def test_unrecognized(self):
        self.check(
            lambda a: a["findings"][0].update(criterion_id="BP1.99"),
            "unrecognized criterion",
        )

    def test_empty(self):
        self.check(lambda a: a.update(findings=[]), "empty criterion set")

    def test_unrecognized_outcome(self):
        self.check(lambda a: a["findings"][0].update(outcome="partial"), "schema")

    def test_definitive_findings_require_evidence(self):
        for outcome in ("met", "unmet"):
            with self.subTest(outcome=outcome):
                a, rubric = make([outcome])
                a["findings"][0]["evidence_ids"] = []
                a["evidence"] = []
                self.assertTrue(
                    any("evidence_ids" in e for e in v.validate_assessment(a, rubric))
                )

    def test_not_found_needs_member_confirmation(self):
        a, rubric = make(["met", "unknown"])
        a["findings"][1]["reason"] = "not_found_after_search"
        self.assertTrue(
            any("member_confirmation" in e for e in v.validate_assessment(a, rubric))
        )
        a["findings"][1]["member_confirmation_requested"] = True
        self.assertEqual(v.validate_assessment(a, rubric), [])

    def test_restricted_only_basis_flagged(self):
        a, rubric = make(["met", "unmet"])
        a["evidence"][0]["visibility"] = "restricted"
        self.assertTrue(
            any("restricted-only" in e for e in v.validate_assessment(a, rubric))
        )

    def test_exclusion_requires_confirmation(self):
        a, rubric = make(["met", "not_applicable"])
        del a["findings"][1]["exclusion"]
        self.assertTrue(any("schema" in e for e in v.validate_assessment(a, rubric)))

    def test_action_links(self):
        a, rubric = make(["met", "unmet"])
        a["actions"] = [
            {
                "id": "A1",
                "type": "baseline_improvement",
                "practice_id": "BP1",
                "criterion_ids": ["BP9.1"],
                "change": "x",
                "responsible_role": "x",
                "completion_check": "x",
            }
        ]
        self.assertTrue(
            any("not in BP1" in e for e in v.validate_assessment(a, rubric))
        )


class RunIntegrity(unittest.TestCase):
    def test_optional_actions_respect_type_and_practice(self):
        a, rubric = make(["unknown"])
        action = {
            "id": "A1",
            "type": "optional_enhancement",
            "practice_id": "BP5",
            "criterion_ids": ["OPT1"],
            "change": "Fictional crosswalk",
            "responsible_role": "Maintainer",
            "completion_check": "Example published",
        }
        a["actions"] = [action]
        self.assertEqual(v.validate_assessment(a, rubric), [])
        for changes in ({"type": "baseline_improvement"}, {"practice_id": "BP6"}):
            changed = copy.deepcopy(a)
            changed["actions"][0].update(changes)
            self.assertTrue(
                any(
                    "criterion OPT1" in e
                    for e in v.validate_assessment(changed, rubric)
                )
            )
        a["findings"][0]["criterion_id"] = "OPT1"
        self.assertTrue(
            any(
                "unrecognized criterion OPT1" in e
                for e in v.validate_assessment(a, rubric)
            )
        )

    def test_numeric_sample_excludes_prior_checks(self):
        a, rubric = make(["unknown"])
        template = a["evidence"][0]
        a["evidence"] = [dict(template, id=f"E{i}") for i in range(1, 18)]
        a["verification"] = [
            {
                "evidence_ids": ["E1", "E6", "E7", "E9", "E15"],
                "selection": "consequential",
                "checked": "Fictional check",
                "same_agent": True,
            }
        ]
        self.assertEqual(v.verification_sample(a), ["E2", "E5", "E11", "E14"])
        a["verification"].append(
            {
                "evidence_ids": ["E2", "E5", "E11", "E14"],
                "selection": "sample",
                "checked": "Fictional check",
                "same_agent": True,
            }
        )
        self.assertEqual(v.validate_assessment(a, rubric), [])
        for ids in (
            ["E2", "E5", "E8", "E13", "E17"],
            ["E2"],
            ["E2", "E5", "E11", "E14", "E14"],
        ):
            a["verification"][-1]["evidence_ids"] = ids
            self.assertTrue(
                any(
                    "sample must contain" in e for e in v.validate_assessment(a, rubric)
                )
            )
        a["verification"] = [
            {
                "evidence_ids": [e["id"] for e in a["evidence"]],
                "selection": "consequential",
                "checked": "Fictional check",
                "same_agent": True,
            }
        ]
        self.assertEqual(v.verification_sample(a), [])
        self.assertEqual(v.validate_assessment(a, rubric), [])

    def test_provenance_and_legacy_compatibility(self):
        a, rubric = make(["unknown"])
        self.assertEqual(v.validate_assessment(a, rubric), [])
        a["run_provenance"] = [
            {
                "role": "generation",
                "agent": "Fictional agent",
                "agent_version": "unknown",
                "model": "unknown",
                "skill_revision": "unknown",
                "run_reference": "unknown",
                "attribution_basis": "user_report",
                "attribution_note": "Fictional recollection; unverified",
            }
        ]
        self.assertEqual(v.validate_assessment(a, rubric), [])
        del a["run_provenance"][0]["attribution_basis"]
        self.assertTrue(any("schema" in e for e in v.validate_assessment(a, rubric)))


class Repository(unittest.TestCase):
    def test_repository_checks_pass(self):
        self.assertEqual(v.check_repository(), [])

    def test_unresolved_criteria_cannot_be_met(self):
        rubric = copy.deepcopy(RUBRIC)
        next(p for p in rubric["practices"] if p["id"] == "BP1")["criteria"][0][
            "source_status"
        ] = "unresolved"
        a = json.loads(FIXTURE.read_text())
        a["findings"][0].update(outcome="met", evidence_ids=["E1"])
        a["findings"][0].pop("reason")
        self.assertTrue(
            any("unresolved criterion" in e for e in v.validate_assessment(a, rubric))
        )

    def test_published_rubric_supports_evidenced_assessments(self):
        for outcome, score in (("met", "score_4"), ("unmet", "score_0")):
            assessment = json.loads(FIXTURE.read_text())
            for finding in assessment["findings"]:
                finding.update(outcome=outcome, evidence_ids=["E1"])
                finding.pop("reason")
            for result in assessment["practice_results"]:
                total = result["counts"]["unknown"]
                result["counts"] = v.count_outcomes([outcome] * total)
                result.update(result=score, evidence_complete=True)
            with self.subTest(outcome=outcome):
                self.assertEqual(v.validate_assessment(assessment, RUBRIC), [])


class Configuration(unittest.TestCase):
    def test_vocabularies_must_agree(self):
        for name, collection, field in (
            ("outcomes", "findings", "outcome"),
            ("unknown_reasons", "findings", "reason"),
            ("results", "practice_results", "result"),
        ):
            rubric = copy.deepcopy(RUBRIC)
            schema = v.load_schema()
            allowed = schema["properties"][collection]["items"]["properties"][field][
                "enum"
            ]
            allowed.append("extra_value")
            with self.subTest(name=name):
                self.assertTrue(
                    any(name in e for e in v.check_configuration(rubric, schema))
                )

    def test_unrecognized_interpreter_outcome_is_rejected_even_if_schema_agrees(self):
        rubric = copy.deepcopy(RUBRIC)
        schema = v.load_schema()
        rubric["outcomes"].append("partial")
        schema["properties"]["findings"]["items"]["properties"]["outcome"][
            "enum"
        ].append("partial")
        self.assertTrue(
            any("interpreter" in e for e in v.check_configuration(rubric, schema))
        )

    def test_new_rule_result_must_be_supported_by_schema(self):
        rubric = copy.deepcopy(RUBRIC)
        rubric["results"]["new_result"] = "Fictional result"
        rubric["decision_rules"][2]["result"] = "new_result"
        self.assertTrue(
            any("results" in e for e in v.check_configuration(rubric, v.load_schema()))
        )

    def test_missing_or_malformed_vocabulary_is_rejected(self):
        for value in (None, [], ["met", "met"], [{}]):
            rubric = copy.deepcopy(RUBRIC)
            rubric["outcomes"] = value
            with self.subTest(value=value):
                self.assertTrue(v.check_configuration(rubric, v.load_schema()))
        self.assertTrue(v.check_configuration(RUBRIC, True))

    def test_fixture_builder_is_independent_of_order(self):
        fixture = json.loads(FIXTURE.read_text())
        rubric = copy.deepcopy(RUBRIC)
        rubric["practices"].reverse()
        fixture["findings"].reverse()
        fixture["practice_results"].reverse()
        with (
            patch.dict(RUBRIC, rubric),
            patch.object(Path, "read_text", return_value=json.dumps(fixture)),
        ):
            assessment, modified_rubric = make(["met", "unmet"])
        self.assertEqual(v.validate_assessment(assessment, modified_rubric), [])

    def test_malformed_rubric_shapes(self):
        cases = [None, [], "rubric"]
        for key in ("practices", "decision_rules", "results"):
            for value in (None, [], "bad", 1):
                cases.append({**RUBRIC, key: value})
        cases += [
            {**RUBRIC, "practices": [None]},
            {**RUBRIC, "practices": [{"id": []}]},
            {**RUBRIC, "decision_rules": [None]},
        ]
        for rubric in cases:
            with self.subTest(rubric=rubric):
                self.assertTrue(v.check_rubric(rubric))

    def test_exact_practice_coverage(self):
        for mode in ("missing", "duplicate"):
            rubric = copy.deepcopy(RUBRIC)
            if mode == "missing":
                rubric["practices"].pop()
            else:
                duplicate = copy.deepcopy(rubric["practices"][0])
                duplicate["criteria"][0]["id"] = "BP1.99"
                rubric["practices"].append(duplicate)
            with self.subTest(mode=mode):
                self.assertTrue(
                    any("exactly BP1-BP9" in e for e in v.check_rubric(rubric))
                )

    def test_invalid_conditions(self):
        conditions = [
            None,
            [],
            {},
            {"unsupported": True},
            {"otherwise": False},
            {"otherwise": True},
            {"otherwise": 1},
            {"otherwise": True, "min": {"met": 1}},
            {"structure_valid": 0},
            {"structure_valid": "false"},
        ]
        for key in ("exact", "min"):
            conditions += [
                {key: value}
                for value in (
                    None,
                    [],
                    {},
                    1,
                    {"met": True},
                    {"met": -1},
                    {"met": 1.5},
                    {"other": 1},
                )
            ]
        conditions += [
            {"equals_total": value}
            for value in (None, "met", {}, [], ["met", "met"], ["other"], [[]])
        ]
        conditions += [
            {"max_met_fraction": value}
            for value in (None, True, "0.25", -0.1, 1.1, {}, float("nan"), float("inf"))
        ]
        for condition in conditions:
            rubric = copy.deepcopy(RUBRIC)
            rubric["decision_rules"][1]["when"] = condition
            with self.subTest(condition=condition):
                self.assertTrue(v.check_rubric(rubric))

    def test_final_fallback_is_required(self):
        for condition in (
            {},
            {"otherwise": False},
            {"otherwise": 1},
            {"min": {"met": 1}},
            {"otherwise": True, "exact": {"met": 0}},
        ):
            rubric = copy.deepcopy(RUBRIC)
            rubric["decision_rules"][-1]["when"] = condition
            with self.subTest(condition=condition):
                self.assertTrue(v.check_rubric(rubric))

    def test_final_fallback_is_executed(self):
        rubric = copy.deepcopy(RUBRIC)
        rubric["decision_rules"] = [
            {"id": "match", "result": "score_4", "when": {"min": {"met": 2}}},
            {"id": "fallback", "result": "undetermined", "when": {"otherwise": True}},
        ]
        self.assertEqual(v.check_rubric(rubric), [])
        self.assertEqual(
            v.derive_result(v.count_outcomes(["met"]), rubric["decision_rules"]),
            "undetermined",
        )

    def test_invalid_configuration_stops_both_cli_modes(self):
        bad_rubric = copy.deepcopy(RUBRIC)
        bad_rubric["decision_rules"][0]["when"] = {"min": []}
        for rubric, schema in ((bad_rubric, v.load_schema()), (RUBRIC, {"type": 123})):
            for argv in (["validate.py"], ["validate.py", str(FIXTURE)]):
                with (
                    self.subTest(argv=argv, schema=schema),
                    patch.object(v, "load_rubric", return_value=rubric),
                    patch.object(v, "load_schema", return_value=schema),
                    patch.object(
                        v,
                        "derive_result",
                        side_effect=AssertionError("must not derive"),
                    ),
                    contextlib.redirect_stdout(io.StringIO()) as output,
                ):
                    self.assertEqual(v.main(argv), 1)
                    self.assertIn("FAILED", output.getvalue())

    def test_repository_stops_before_assessment_on_invalid_rubric(self):
        with (
            patch.object(v, "load_rubric", return_value={}),
            patch.object(
                v,
                "validate_assessment",
                side_effect=AssertionError("must not validate"),
            ),
        ):
            self.assertTrue(v.check_repository())

    def test_date_formats(self):
        for field in ("audit_date", "accessed"):
            assessment = json.loads(FIXTURE.read_text())
            target = assessment if field == "audit_date" else assessment["evidence"][0]
            target[field] = "2026-02-30"
            with self.subTest(field=field):
                self.assertTrue(
                    any(field in e for e in v.validate_assessment(assessment, RUBRIC))
                )


class Provenance(unittest.TestCase):
    def test_unrelated_rubric_version_is_rejected(self):
        assessment = json.loads(FIXTURE.read_text())
        assessment["rubric_version"] = "unrelated"
        self.assertTrue(
            any(
                "rubric_version" in e for e in v.validate_assessment(assessment, RUBRIC)
            )
        )

    def test_unresolved_baseline_cannot_claim_a_pin_or_another_version(self):
        rubric = copy.deepcopy(RUBRIC)
        rubric["baseline"].update(selected=None, version="unresolved")
        for change in ({"status": "pinned"}, {"version": "999"}):
            assessment = json.loads(FIXTURE.read_text())
            assessment["baseline"].update(status="unresolved", version="unresolved")
            assessment["baseline"].update(change)
            with self.subTest(change=change):
                self.assertTrue(
                    any(
                        "baseline" in e
                        for e in v.validate_assessment(assessment, rubric)
                    )
                )

    def test_pinned_baseline_identity_and_version_must_match(self):
        rubric = copy.deepcopy(RUBRIC)
        rubric["baseline"].update(selected="fictional-guide", version="fictional-v1")
        assessment = json.loads(FIXTURE.read_text())
        assessment["baseline"].update(
            id="fictional-guide", version="fictional-v1", status="pinned"
        )
        self.assertEqual(v.validate_assessment(assessment, rubric), [])
        for change in (
            {"id": "other-guide"},
            {"version": "v2"},
            {"status": "unresolved"},
        ):
            changed = copy.deepcopy(assessment)
            changed["baseline"].update(change)
            with self.subTest(change=change):
                self.assertTrue(
                    any("baseline" in e for e in v.validate_assessment(changed, rubric))
                )

    def test_mismatch_requires_note_and_deferred_findings(self):
        assessment = json.loads(FIXTURE.read_text())
        assessment["baseline"].update(
            status="mismatch_deferred", id="requested-guide", version="v2"
        )
        self.assertTrue(
            any("note" in e for e in v.validate_assessment(assessment, RUBRIC))
        )
        assessment["baseline"]["note"] = (
            "Requested fictional guide differs from the installed baseline."
        )
        self.assertEqual(v.validate_assessment(assessment, RUBRIC), [])
        assessment, rubric = make(["met"])
        assessment["baseline"].update(
            status="mismatch_deferred", note="Different guide requested."
        )
        self.assertTrue(
            any(
                "requires unknown findings" in e
                for e in v.validate_assessment(assessment, rubric)
            )
        )


if __name__ == "__main__":
    unittest.main()
