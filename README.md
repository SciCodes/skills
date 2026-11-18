# SciCodes skills

Agent skills for SciCodes member support.

## assess-scicodes-practices (experimental)

Helps research software registries and repositories assess adoption of published SciCodes best practices and produce an evidence-based report, an adoption checklist, and a structured JSON assessment (all member-review drafts). It is not a certification or ranking system, and it does not implement changes.

**Status: experimental.** Rubric `0.2.0-draft` contains 52 source-backed recommendations across nine practices, paraphrased from Garijo et al. (2022), *Nine best practices for research software registries and repositories*, PeerJ Computer Science 8:e1023. Each criterion has an HTML/PDF section anchor and an assessor interpretation. Shared defaults and named groups supply applicability guidance, with item-specific exceptions. Four optional enhancements remain outside baseline counts. Criterion grouping and applicability remain assessment interpretations pending SciCodes review; this is not certification.

New assessments use the supplied tracking scorecard’s 0–4 scale plus N/A, with `undetermined` for missing evidence or unresolved criteria. The historical crosswalk verifies the headings and records comparison limits from the supplied ODS export. Qualitative guided audits load the compact checklist; scored runs additionally load `references/scoring.yaml` from the same revision.

### Invocation

A registry or repository URL is enough to begin, including a collection URL:

> Use the assess-scicodes-practices skill to assess <https://registry.example.org/codebases> against the SciCodes best practices.

The agent infers the resource name and scope, then follows relevant service-wide policy and documentation links. It assesses the repository service's practices; individual software records are only sampled evidence when needed. You can also supply a member name or clarify the scope.

Assumptions: the agent can browse public web pages (otherwise it assesses only evidence you supply and says current public evidence was not verified) and can write to a working directory (otherwise it returns the three outputs inline).

### Guided self-assessment without skill installation

Copy the [tutor prompt](prompts/scicodes-guided-audit.md)
into a chat to begin an interactive, systematic audit. It teaches one practice
at a time, tracks every criterion, and produces a portable checkpoint for
continuing in a later session. Paste the checkpoint with the prompt to resume.
Save checkpoints yourself; the prompt does not provide automatic persistence.

The prompt directly references Garijo et al. (2022),
[*Nine best practices for research software registries and repositories*](https://doi.org/10.7717/peerj-cs.1023).
It tries the DOI, publisher, and PMC copy before requesting supplied full text.
It also loads the versioned assessment rubric as its canonical checklist,
preserving stable IDs without requiring skill installation. It asks whether the
maintainer wants an addendum included, checking proposed documents when needed.
Restricted evidence may need to be supplied again through an authorized channel.

The tutor uses the experimental rubric's interpretations, consulting the paper
when something appears inconsistent. It records a commit if exposed, otherwise
the rubric version and access date with an unpinned-revision note; no digest is
required. Findings are qualitative; scoring levels and weights are ignored
unless a scored assessment is requested. Numerical scoring and formal artifacts
require the full skill workflow from the recorded rubric revision.
Addenda stay outside scored results until
the selected rubric covers them. Checkpoints are working records, not validated
assessment JSON.

The prompt also links to the latest assessment skill and the installation
instructions below. Installation is optional; new formal assessments record
the rubric version actually used. A checkpoint is offered at practice boundaries
and printed on pause, request, or completion; resumed audits preserve prior
findings and flag source changes.

The prompt has not yet been validated through an end-to-end guided audit or
cross-session resumption.

For a first trial, supply the URL up front and check that the first turn stays
short, each Record entry is one line of text, and resuming from a pasted
checkpoint reproduces the ledger without re-deriving decisions. Also try
blocked source access and pausing mid-practice. Confirm that uncertain evidence
stays unknown.

### Installation

[OMF Skill installation instructions](https://github.com/openmodelingfoundation/skills/blob/main/docs/install.md).

#### npx

```bash
npx skills add SciCodes/skills --list
npx skills add SciCodes/skills
```

#### gh cli

```bash
gh skill install SciCodes/skills --all
```

**Recommended: project-specific installation.** Copy the folder into a project's `.agents/skills/` and avoid global installation. Global skills are visible in every project and might steer unrelated tasks toward this assessment's way of organizing information. For multiple assessments, create a dedicated shell project that manages a locally versioned skill installation and tracks results and feedback.

### Development

```text
make setup      # create .venv and install development dependencies
make lint       # apply safe Python and Markdown fixes, format Python, then check
make lint-check # check lint and formatting without modifying files
make check      # lint-check + validate (default local and CI check)
make eval       # optional; needs a model (see scripts/eval.py), may incur cost
```

Make targets use `.venv` directly and run setup automatically when needed; activation is unnecessary. Python 3 with `venv` support is required. Set `PYTHON` to choose the interpreter or `VENV` to choose a different environment directory.

`make lint` applies the fixes supported by Ruff and PyMarkdown, then reports remaining issues. YAML linting and issues without an automatic fix require manual edits.

New runs record separate generation/review provenance: coding agent and version, model identifier, exact skill revision, a non-sensitive run reference, and the attribution source. Unknown values stay explicit; user recollections are not treated as runtime verification. The schema accepts legacy assessments without `run_provenance`.

The validator checks reported verification samples using numeric evidence-ID order and accepts rubric optional-enhancement references only for optional actions in the matching practice. It cannot establish whether a claimed source recheck actually occurred.

`make validate` checks skill frontmatter and reference paths, rubric and schema validity, fixture validation, and the score boundary tests. The fixture in `tests/fixtures/` is fictional and uses reserved domains.

`make eval` supplies the skill, rubric, scoring rules, method, schema, and fixed fictional evidence to a model wrapper over stdin. It checks JSON output only; it does not test live browsing or report and checklist generation. An end-to-end assessment with human review is still needed before claiming that URL-to-assessment behavior is validated.

## Sources and licensing

Original contributions are under the Apache License 2.0 (the existing `LICENSE`). The selected paper is CC-BY-4.0. The rubric attributes and paraphrases its recommendations; no paper PDF or member scorecard rows are bundled. Source materials retain their own licenses:

- SciCodes overview: <https://scicodes.net/best-practices-for-software-registries-and-repositories/>
- Selected published baseline: Garijo et al. (2022), <https://doi.org/10.7717/peerj-cs.1023>
- 2023 self-assessment: <https://docs.google.com/spreadsheets/d/1Ud2qsplv_17AjXKox7azES-L7LTqzj5rXaSpEaFAIjw/edit?gid=0#gid=0>

The published baseline is pinned by DOI and publication date. Its section, bullet, and paragraph anchors work in both HTML and PDF.

A user-supplied `2023-9 Best Practices Self Assessment.ods` export has been read; its provenance and historical comparison limits are recorded in `skills/assess-scicodes-practices/references/assessment-2023-crosswalk.md`.
