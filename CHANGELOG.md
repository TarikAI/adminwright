# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

A note on what "breaking" means here: a change is breaking if a manifest that validated
cleanly before now fails. Tightening a check is therefore breaking. This project does not tag
versions -- `main` is the release channel (see CONTRIBUTING.md) -- so every tightening is
recorded here under the rule id it changes, and `validate` prints, and `validate --json` and the
manifest's `validatedWith` carry, a `rulesetVersion` hash of the rule table. A transcript
therefore says which rule set judged it, even on an install that updated in between.

## [Unreleased]

### Plugin hooks for the reviewer write surface

- **`hooks/hooks.json`**: Claude Code plugin hooks that act on the five role agents
  (`adminwright:adminwright-<role>`) and on nothing else. hooks.json sources a POSIX
  launcher, `hooks/adminwright-hook.sh`, into the hook's own shell. It starts Python only
  when the hook input holds the `agent_type` key followed by the text
  `"adminwright:adminwright-` (always so for a role agent, rarely for another agent whose
  written content quotes it), costs about 60 ms a call on Windows with Git Bash, and exits 0
  silently when no Python 3 is found. The decisions are made by a new subcommand,
  `admin_console_manifest.py hook <event>`, which reads the hook input on stdin, prints a
  JSON verdict and always exits 0.
  - `PreToolUse` on Write, Edit and NotebookEdit: every role is refused a write to a
    manifest the hook can find, in or above the session's folder or the written file's
    folder (`.admin-console/manifest.json`, or a manifest of any name beside its schema
    copy; the other events look only in or above the session's folder). A reviewer's write is allowed exactly where `review-scope`, run right after it,
    would not flag the path: `review-scope` and the hook now judge a path with one function,
    `reviewer_change_verdict`. The one allowance made before the fact is a new log, report
    or image the pass has yet to cite. Reviewers are also refused the git directory and
    network paths. Windows spellings (`\\?\`, `\\?\UNC\`, the local `C$` share, trailing dots
    and spaces, alternate data streams) are normalised first, and the manifest's
    `projectRoot` decides what is inside the project.
  - `PreToolUse` on Agent: the architect is refused any agent type but `Explore`.
  - `SubagentStart`: records the `agents[]` ids, and a reviewer's `review-scope` starting
    point under `hook-<runtime agent id>`; a resumed subagent keeps its first one. Records
    of passes idle for a day are removed.
  - `SubagentStop`: the architect's `validate --phase plan`, a reviewer's `review-scope`, and,
    where the pass's agent id is certain, its worklog, its `done`/`handed-off` status and its
    claim locks. A failure holds the subagent once, across resumes, with the findings. A
    reviewer is never told to revert a file the hook cannot attribute: when an architect or
    implementer worked during its pass, its `review-scope` findings are only reported;
    otherwise it is asked to restore what it changed, or to say it changed nothing. What
    still fails is shown to the user, and `PostToolUse` on Agent adds it to the dispatching
    session's context for a foreground pass.
  - Fails open on everything it does not understand: other agents, the main session, bad or
    non-UTF-8 input, no manifest, an unreadable manifest, no git, a path outside the project,
    an exception. `ADMINWRIGHT_HOOKS=off` turns every hook into a no-op. Shell commands are
    not parsed, and an architect continuing an agent through `SendMessage` is not checked;
    `review-scope` stays the check for shell writes and for every other harness.
- `review-scope` newly fails: a git-ignored `.gitignore` a reviewer adds or changes. One
  holding `*` ignores itself and everything beside it, so it hid both from the check. Its
  per-path judgement moved into `reviewer_change_verdict`, which the hook shares, and is
  otherwise unchanged.
- No validator rule changed, so the `rulesetVersion` hash is unchanged. What newly fails is
  a tool call, not a manifest: in Claude Code a role agent's Write to the manifest, a
  reviewer's out-of-surface Write or Edit, and an architect's non-`Explore` dispatch are
  refused before they run.
- Docs: `references/multi-agent.md`, `references/manifest-cli.md`, `agents/README.md` (a new
  "Plugin hooks" section, and the reviewer-guard row for Claude Code), the three reviewer
  agents and the architect, `README.md`, `SECURITY.md` (the hooks are in scope) and
  `ROADMAP.md`.

### Audit of 2026-11-17

Six read-only audits (rules, commands, helper scripts, guidance, agents and evals, schema
pack and CI) produced 137 reproduced findings; seven work packages fixed them, each fix
pinned by a test that failed first. Tightened checks are breaking by this project's
definition and are listed by rule id.

#### Validator: newly fails (breaking)

- `gap-fix-unproven` (new, error at every profile): a critical or high gap set to `fixed`
  must cite evidence; an OCR gap's own review record does not count.
- `gap-acceptance-undecided` (new, error at every profile): a critical or high gap set to
  `accepted` needs a confirmed `risk-acceptance` decision naming it, with `confirmedBy`
  naming a person.
- `decision-self-confirmed` (new, off/warn/error by profile): a confirmed `not-applicable`
  or `risk-acceptance` decision records `confirmedBy`, never a registered agent or the
  owner, implementer or reviewer of a capability it covers. Without it the decision no
  longer satisfies `gate-not-applicable-undecided` or `not-applicable-undecided`.
- `not-applicable-undecided` also covers integrations and work queues; a not-applicable
  query no longer satisfies `entity-query-missing`.
- `evidence-records-failure` (new, error at every profile): capability, crossCutting or
  fixed-gap evidence whose last `# exit code:` is not 0.
- `evidence-not-output`: source code is refused as capability and fixed-gap evidence; files
  under `.git/`, `node_modules/` or a virtualenv are refused everywhere.
- `evidence-path-missing`: a file a decision cites must exist at release.
- `reviewer-identity`, `contest-self-cleared`, `declared-static-self-approved`: ids are
  compared after folding invisible and look-alike characters; once `agents[]` is non-empty,
  `reviewedBy` must be a registered qa, security or ux-reviewer agent.
- `project-root-outside`: the effective project root must contain the manifest.
- `placeholder-scan`: covers `workQueues[].source`, `integrations[].operations`, a
  capability's `idempotency`, `recovery` and `concurrency`, and digit look-alikes (`M0ck`).
- Every non-empty rule (`required-field-empty`, `high-risk-controls`, `audit-events-missing`,
  `separation-of-duties`): a list of blank strings counts as empty.
- `evidence-token-match`: only identifier-shaped server operations count; a route under four
  characters no longer names its screen.
- `gate-always-required` is an error at `internal` (was a warning).
- `crosscutting-flag`: `safety.highRiskApprovalOrStepUp` and
  `safety.bulkPreviewAndPartialFailure` are enforced where they apply.
- `profile-decision-mismatch`, `platform-id-missing`: stricter reading of the profile
  sentence and of the template's unfilled id.

#### Validator: false blocks removed, and additions

- Test-file paths are no longer placeholder-scanned; test-result lines in verbose runner
  output are not scanned, and one `declaredStatic` `#content` entry covers every citation.
- A test-named file under `support/` or `helpers/` is a test; `Deno.test` is recognised.
- `evidence/license-check.log` and `evidence/security.md` are accepted; a specific one-line
  evidence file is no longer `evidence-uninformative`.
- `crossCutting.<section>.notApplicable.<flag>` (rule `crosscutting-flag-waived`): at
  `internal`, MFA, tamper-protected audit and keyboard and responsive flows may be waived
  with a rationale; an error above `internal`. `references/verification.md` lists every flag
  the release gate requires.
- `decisions[].confirmedBy`; the template carries `dec.profile` and a `platform.id` to fill.

#### Commands

- `emit --out` and `promote --export` refuse (exit 2) a path that is the manifest, a tool
  file beside it or a file in the store; they could overwrite them.
- The store keeps what it cannot read: appends start on a new line, unreadable lines are
  kept and reported, `store sync` refuses while any exist, and a feedback entry is marked
  `promoted` only after its record is read back. Non-object lines and malformed community
  bundles no longer crash `harvest`, `promote` or `store status`.
- `promote --export` replaces the project's own name and `platform.id` with its fingerprint;
  `PRIVACY.md` lists what this cannot catch.
- `review-scope --start` takes `--role` and works before the reviewer registers. Newly
  fails: a second `--start` without `--restart`; a source or configuration file first cited
  as evidence during the pass and then edited; a changed git-ignored configuration file.
  Other registered reviewers' worklogs are named, not counted.
- Reviewer claim locks are `locks/<capability>@<role>.lock` (old-form locks are renamed on
  the next claim or release); `release-claim` releases by what is on disk; claiming under
  another reviewer role while holding a claim is refused.
- `lesson adopt --commit` refuses a commit older than the lesson and prints the change it
  counted; `lesson add` opens only `proposed` lessons.
- `set` refuses values nested too deeply and keeps a float a number; `remove --kind entity`
  lists references to its capabilities; the gap report shows gaps of unclassified severity;
  emitted documents list not-applicable capabilities separately; `store init` leaves an
  existing repository's git identity alone; clearer errors for a folder given as
  `--manifest` and a repository with no commits.

#### Code-review bridge and installer

- Security: file names reach `ocr` after `--`; `ocr`, `node` and `taskkill` are never
  resolved from the current directory or the project tree; review text is quoted, capped and
  labelled as not an instruction; the installer never writes through a link that leaves the
  project.
- Newly fails (exit 2): an endpoint reply that is not an object, has no status, or whose
  findings are not a list; a comment without a usable path, severity or content (the other
  findings are still recorded); a `record` finding without severity or content; a skip
  reason shorter than six characters.
- `install_agents.py --dry-run` and `--force`; a reinstall refuses to overwrite a file
  edited since the last install, recorded in `.adminwright/installed.json`.
- No traceback on a non-decimal line number, deeply nested reply, or non-UTF-8 agent file.

#### Admin core schema (breaking for installed copies)

- Every function pins `search_path = pg_catalog, pg_temp` and schema-qualifies what it
  calls, in all variants: an overload in a writable `public` could re-attribute an approval
  request, rewrite audit rows or blind `verify_audit_chain()`.
- New `approval_request_state` trigger enforces the approval state machine; decisions are
  refused on a closed or expired request; requests are cancelled, never deleted.
- `audit_event.actor_subject` is captured at insert and hashed; `recorded_at` is the
  database clock; an impersonation session must belong to the actor.
- New `admin_actor_role_guard` and `impersonation_session_immutable` triggers; every trigger
  is `ENABLE ALWAYS`; `scrub_audit_payload` requires an actor.
- `grants.sql` grants INSERT column by column (never `id`) and stops if the app role owns
  the objects or can CREATE in the schema.
- The parity test compares NOT NULL and defaults across variants; Prisma generator
  `prisma-client`; Rails `Migration[8.1]`.

#### Guidance, agents and evals

- `SKILL.md`: extend, audit and repair modes are completable (see `references/build-order.md`,
  "Repairing from an audit"); the first `add` example works on a fresh manifest; the
  description covers repair, admin APIs and support or moderation tooling; only a person
  confirms a decision or accepts a gap.
- References: walking-skeleton steps are capabilities; the build order is `dec.build-order`
  with `docs/admin-build-order.md`; dashboard metrics live in an `x-metric` object;
  `harvest` is the only step that closes a feedback entry; stack and standards content
  updated and cited in `resource-index.md`.
- Agents and `multi-agent.md` agree with the CLI: `review-scope --start --role`, shared
  lists written with `set --append`, qa proves red runs in a disposable copy, the
  implementer accepts the contested fix round, reviewer prompts no longer claim an edit
  guard that does not exist.
- Behavioural eval graders are anchored so that reading the documentation, rewriting
  scaffolded source or hand-editing the manifest no longer passes.

#### CI and repository

- The core-schema job sets `ADMINWRIGHT_REQUIRE_DB=1`, so a missing PostgreSQL client, npm
  or Django fails instead of skipping; superseded pull-request runs are cancelled; Dependabot
  groups Actions bumps; the weekly promotion review stays quiet when there is nothing to
  review; the Claude Code CLI is pinned in both workflows that install it.
- `SECURITY.md` counts flaws in the schema pack as in scope; a test keeps the fixture copies
  of the manifest schema identical to the shipped one.
- The full-build token ceiling in `tests/test_token_budget.py` is raised from 90,000 to
  92,000 for the text this audit added.

### Added

- **`lesson adopt` and `lesson reject`**: close a `proposed` lesson without hand-editing its
  frontmatter. `adopt <id> --by <reviewer> [--commit <sha>]` refuses unless `platforms` and
  `Proposed edit` are filled, `scope` exists (an area scope needs `Proposed edit` to name one
  file under it) and the edit has landed (the commit changed that file, or it has uncommitted
  changes); it writes `status: adopted` and a `Review notes` line. `reject <id> --reason <one
  of the eight>` writes `status: rejected`, `rejected-reason` and a `Review notes` line. Both
  work only in a git checkout of the skill, take the lessons lock, rebuild `lessons/index.md`,
  keep the file's line endings and every other byte, accept `--dry-run` and `--json`, and
  refuse (exit 2, one-line reason) a line break in `--by`, `--note` or `--date`. No format
  change: adoption is recorded in `Review notes` only. `lessons/README.md` section 7 and
  `references/skill-evolution.md` describe them.
- **Behavioural evals** (`evals/behavior/`, run with `claude plugin eval`), in two sets:
  - Six smoke cases need no tool grant and run anywhere. They check that the skill loads
    for a back-office or superadmin request and not for a marketing chart or a customer
    feature, that an audit of a decorative admin page names its hard-coded data,
    browser-only permission check and dead button, and that without a shell the reply
    calls nothing verified.
  - Five shell cases dispatch the role agents against a seeded Next.js/Prisma project. The
    architect models without writing code; the implementer claims, replaces hard-coded data
    and checks the session on the server; security files a blocking gap and fixes nothing;
    qa contests instead of signing over an open gap; the harvester asks for the digest it
    was not given.
  - `plugin.json` gains `experimental.evals` (`evals/` holds the validator fixtures).
  - `tests/test_behavior_evals.py` checks every case and grader against the runner's schema
    and runs every scaffold. It also fails on any grader that already passes on the
    untouched workspace.
  - `.github/workflows/behavior-evals.yml` runs the suite by hand on Linux.
- **Review state machine** (round 2). Tightening, so breaking by this project's definition:
  - `reviewed-with-blocking-gap`, an error at every profile: a capability cannot be `reviewed`
    while an open or blocked critical/high gap targets it.
  - `review-transition`: the write guard refuses `contested` -> `reviewed`; the implementer
    returns a contest to `unreviewed` after the fix.
  - `contested-needs-gap` is an error at every profile (it warned at `internal`), so "file the
    gap, then contest" is enforced when the status is written.
  - `contest-self-cleared` (new capability field `contestedBy`): the contester cannot clear its
    own contest.
  - A rule that judges one field against other entries refuses only the write that changed
    that field: filing a gap against a reviewed capability, including the OCR bridge's batch,
    and marking a contest's gap `fixed` warn instead of being refused.
- **`review-scope`**: checks from git what a reviewer pass changed. `--start` at dispatch
  records work already uncommitted, and the check lists every file a reviewer changed outside
  its write surface. That surface is the manifest and working files, its own worklog, cited
  non-source evidence, `docs/admin-*.md`, and new tests for qa. It exits 1 otherwise. Tool
  restrictions are advisory in Claude Code and absent elsewhere; this works in every harness.
- **`set --append`**: adds items to a list under the manifest lock, so agents adding evidence
  at the same time keep each other's entries. Also `set --value-file`, `--delete`, `--replace`
  (objects now merge by default), and `x-` extension keys.
- **`gate-evidence-failed`**, an error at every profile: a `passed` gate whose log ends with a
  non-zero `# exit code:` line. `references/verification.md` has a verified capture recipe for
  bash (`gate_run`) and Windows PowerShell 5.1 (`Invoke-Gate`), which records the command and
  its exit code. The old advice, `2>&1 | Out-File -Encoding utf8`, garbled non-ASCII output and
  added error records.
- **Round-2 rules**, each tightening:
  - `profile-decision-mismatch`, `profile-decision-missing` and `profile-below-regulated-data`;
    `set --path profile` updates the decision and warns when it lowers the profile;
  - `project-root-outside`;
  - `gate-always-required`: `tests` and `security` are never not-applicable;
  - `gate-not-applicable-undecided`: other required gates need a confirmed decision of kind
    `not-applicable`;
  - `evidence-not-output`: project, configuration and (for gates) source files are not evidence;
  - `domain-term-unbacked`, with the new `platform.domainTerms`;
  - `platform-id-missing`, a warning.
- `references/manifest-cli.md`: every command form, shell-safe JSON passing, the write guard,
  claims and locks, `review-scope`, what to commit, and monorepo layouts.
- `tests/test_agent_protocol.py`: every command the docs tell an agent to run must parse with
  the CLI's own parser; shorthand commands in prose may use only options that exist; and a
  walk of the documented role protocol asserts each step's exit code. It found three doc lines
  the CLI refused.
- `scripts/maintainer/gen_confusables.py` regenerates the confusables table from Unicode's data
  (`--check` reports whether the embedded block is current).
- The OCR bridge (from `round2/ocr`):
  - `record --findings-file`, safe in PowerShell;
  - `gaps[].fingerprint` for its dedupe key;
  - recorded replies from the real ocr 1.12.9, and a real-CLI smoke test driven by the bridge's
    own flag list;
  - CI smoke jobs against the pinned and the latest ocr.
- Two evidence-rigor rules, both `warn` at `internal` and `error` at `standard` and
  `regulated`. Tightening, so it is breaking by this project's definition — a manifest that
  passed on empty tests or hollow evidence now fails:
  - `test-asserts-nothing` — a test file listed under a capability, screen, work queue, or
    `policyTests` must contain an assertion. Field-tested against this repository's own
    `saas-clean` fixture, which passed release at the **regulated** profile with two
    `test('...', () => {})` bodies. An empty test compiles, runs, passes, and proves nothing.
  - `evidence-uninformative` — evidence whose entire content is a single short claim of
    success ("command completed, exit 0") is refused. A real run leaves counts, names, or
    routes behind. The same fixture's accessibility and browser logs were eleven words each.
- Both eval fixtures now carry evidence a reader can check and tests that actually assert,
  because a fixture named `saas-clean` defines what clean means and taught the opposite.
  Their expected findings are unchanged: the new rules add signal without altering what
  either fixture proves.
- Optional integrations with two external tools, both soft (absence changes nothing and
  blocks nothing), documented in `SKILL.md` and the new `INTEGRATIONS.md`:
  - **DesignArchitect** (UI closure): the architect agent detects it at Phase 4
    (`DESIGN_ARCHITECT_HOME` or a sibling checkout), feeds the manifest's screens,
    capabilities, and states to its spec miner, and accepts closure only when
    `.design-architect/holes.json` is empty and `handoff/coverage.md` reports
    `holes_remaining: 0`. The downstream contract is affordance coverage — every control
    resolves to a real destination, every state exists — never the prototype's visual
    design, which the project's design system overrides. Recorded in
    `agents/adminwright-architect.md` and `agents/adminwright-implementer.md`.
  - **Alibaba Open Code Review** (line-anchored review): `scripts/code_review.py` —
    three subcommands (`diff`, `scan`, `record`), delegate engine by default (no
    OCR-side API key: OCR selects files and resolves rules, the reviewing agent
    reviews, and findings persist as `gaps[]` through `add --kind gap` with mandatory
    file accounting), endpoint engine optional (`ocr review/scan --audience agent
    --format json`, needs `ocr config provider`). Exit codes follow the skill
    convention (0 clean, 1 findings, 2 usage/IO; 3 intentionally unused). Ships
    `assets/adminwright-ocr-rules.json` and 13 regression tests with a faked `ocr` —
    no network. The security and qa agents carry the pass in "The pass";
    `references/verification.md` gains "External review pass (optional)". Findings
    are judgments with guaranteed file coverage — evidence, never a gate replacement.
- `ocr-advisory.yml`: non-blocking advisory OCR review of pull requests via the official
  GitHub Action, skipped until `OCR_LLM_URL`/`OCR_LLM_TOKEN` secrets exist, never a
  required check; documented in `CONTRIBUTING.md` under "Advisory OCR review".
- `tests/test_plugin_packaging.py` locks the auto-update contract: the plugin and
  marketplace files must declare no `version`, because Claude Code resolves a git-sourced
  plugin's version from the commit SHA only while that field is absent. Adding one pins
  every install to a hand-bumped string, and a forgotten bump is invisible from this side.
  The same file checks that every agent the plugin advertises exists and carries
  frontmatter — a renamed agent installs cleanly and simply goes missing for the user.
- Six shipped subagents — one per coordination role (`adminwright-architect`,
  `adminwright-implementer`, `adminwright-ux-reviewer`, `adminwright-qa`,
  `adminwright-security`) plus `adminwright-harvester`, a learning pass that runs last on
  every mode, sweeps the manifest, worklogs, and a session-conversation digest for
  observations, and drives `harvest`/`promote`/`lesson add` so the skill improves from
  every run. Registered in the plugin manifest and documented in `agents/README.md`. Each
  agent file carries its role's entry and exit conditions, manifest protocol, boundaries,
  and handoff format, so a harness can dispatch a pass with no conversation history and the
  independence rule stays machine-checkable.
- `scripts/install_agents.py`: install the agents into any harness — Claude Code
  (non-plugin), opencode, Codex, Antigravity, Gemini CLI, Cursor, Pi, or generic. Resolves
  the skill path, replaces `${CLAUDE_PLUGIN_ROOT}` in the prompts, writes to the harness's
  agent directory, and emits (or idempotently appends) a pointer block for `AGENTS.md`-style
  instruction files. Stdlib only, with regression tests.
- `llm-gateway` archetype, in the catalog and the coverage checker, with aliases
  (`model-gateway`, `ai-gateway`, `llm-api`, `api-management`, `llmops`, `model-router`,
  `llm-proxy`). From the field: platforms whose product is managing LLM and third-party
  APIs kept receiving consoles with provider names but no way to add an API key, no base
  URL, no edit/delete, and no user management. The archetype's expected domains — provider
  registry, credential vault, model catalog, routing, platform-issued keys, usage and cost,
  user management — now make those absences a named coverage finding, and the catalog
  section spells out what "add a provider" must mean end to end.
- "User and member management" added to the catalog's common feature families: invite,
  create, edit, deactivate, delete, role assignment, credential reset, and session
  revocation through real server operations. A read-only user list is not user management.
- Harness-specific dispatch notes in the installer's pointer block, and a plan-of-record
  rule in the architect and implementer prompts. From the field: Antigravity drafted a
  fresh implementation plan even when the user supplied one — a supplied plan is now
  explicitly the plan of record, mirrored verbatim into any harness-required plan artifact
  rather than regenerated. Sequential harnesses (Codex, Gemini, Cursor, Pi) get pass-switch
  announcement rules.
- Packaged as a Claude Code plugin marketplace (`.claude-plugin/`): install once, and every
  push to `main` propagates automatically because the plugin is versioned by commit SHA
  rather than a hand-bumped version field.
- `init` warns when an archetype does not resolve to a known key and lists the known keys.
  Common money words (`financial`, `finance`, `trading`, `crypto`, `investing`) now alias to
  `fintech`. From the field: a trading platform typed `--archetype financial` and coverage
  checking silently never ran (lesson 0003).
- **Cross-device store sync**: `store init | sync | status` makes the observation store a git
  repository pointed at a remote you own. Observations merge by id union rather than git's
  line merge, and the file is normalised after each join so repeated syncs converge.
- **Opt-in community lane**: `promote --export` writes a sanitised bundle (emails, URLs,
  paths, addresses, hostnames, domains, tokens and hashes replaced; project names replaced by
  one-way fingerprints; stacks coarsened; evidence references dropped).
  `promote --include-community` lets contributed records corroborate across the promotion
  bar. Contributions arrive by pull request under `community/observations/`, so review is the
  trust gate, and their fingerprints are recomputed on load rather than trusted.
- **`PRIVACY.md`** stating what the store holds and what leaves the machine, which is nothing
  unless you export and choose to share it.
- A weekly workflow that surfaces promotion candidates in a standing issue. It never adopts.
- **Golden-fixture evals** (`evals/`) run in CI: one truthful platform that must pass at every
  profile, one with deliberate defects that must each be caught.
- `reviewedBy` on capabilities, checked against `owner` at `regulated`, so "reviewed by
  someone other than the implementer" is verifiable rather than asserted.
- Enforcement of `platform.researchSources[].appliedTo` and `declaredStatic[].value`.
- Evidence-token matching extended from capability tests to screen tests at `regulated`.
- **New validator rules from the 2026-09-23 audit.** Each is a tightening, so by this
  project's definition breaking: a manifest that passed before can now fail. Severities are
  `internal / standard / regulated`; the exact table is generated into
  [`references/rule-matrix.md`](references/rule-matrix.md).
  - `manifest-type` (error everywhere) now covers EVERY field the schema types, via a
    schema-driven walker: `"tests": "x.spec.ts"` and `"evidence": true` used to be non-empty
    and skipped every evidence check.
  - `unknown-field` (warn / error / error): a key the schema does not declare, so a typo is
    refused instead of silently persisted by `add` and `set`.
  - `evidence-inside-manifest-dir` (error everywhere): nothing under `.admin-console/` counts
    as a test or as evidence.
  - `test-file-shape` (warn / error / error): a cited test must look like one and assert.
  - `evidence-is-test-file` (warn / error / error): a test file is not gate evidence.
  - `evidence-shared` (off / warn / error): one file for more than two gates, or for a gate
    and a `crossCutting` section.
  - `gate-evidence-unrelated` (off / warn / error): a gate's evidence must mention the gate id
    or a word from its optional `command`.
  - `test-file-shared` (off / warn / error): one test for more than three capabilities, or
    for capabilities, screens and `policyTests` at once.
  - `declared-static-forbidden-path` (error everywhere): `declaredStatic` cannot exempt
    `dataBinding`, `sourceOfTruth`, `serverOperations`, `authorizationPolicies`,
    `auditEvents`, `tests`, `evidence`, `dataSources`, `policyTests` or `uiRoutes`.
  - `declared-static-self-approved` (off / warn / error): the approver is an agent, or the
    capability's own owner, implementer or reviewer.
  - `implementer-unrecorded` (warn / warn / error) and `contested-needs-gap` (warn / warn /
    error): an implemented capability must record who built it, and a `contested` review
    must be paired with a gap naming the capability.
  - `not-applicable-undecided` (off / warn / error): a `not-applicable` command, job or
    export must be named by a confirmed decision.
  - `screen-incomplete` (error at release, warn before): screens without `dataSources` or
    `states`, moved out of `required-field-empty` so the architect and the ux-reviewer can add
    them in turn.
  - `feedback-scope` (warn everywhere): an open feedback entry with no valid `scope`.
- New manifest fields: `capabilities[].implementedBy`, `.surface` (`ui`, `api`, `cli`, `job`,
  `chat`), `.entrypoints`, `.policyTests`; `agents[].previouslyOwned` and `.stolenFrom`;
  `qualityGates[].command`; `gaps[].source`, `.entity`, `.capability`;
  `feedback[].scope` and `.promotedHash`; `platform.id`; top-level `projectRoot` and
  `validatedWith`. A headless capability (`surface` without `ui`) needs `entrypoints` and
  `policyTests` instead of `uiRoutes` and a screen, and a console with no UI capability needs
  no screen.
- Commands and options: `--version`; `validate --allow-lower-profile`; `add --json-file`;
  `emit --format rule-matrix`; `lesson index`; `init --manifest`; `set --path` accepts a
  `manifest.` prefix, array indexes and `evidence[0]`, so a finding's path can be pasted.
  `init` records `projectRoot`, writes `.admin-console/.gitignore`, and records the profile as
  an ASSUMED decision (`dec.profile`) that `regulated` release rejects until it is confirmed.
- The `validate` summary line and `--json` carry the installed commit and a `rulesetVersion`
  hash of the rule table; every `add`, `set`, `claim`, `release-claim`, `harvest` and
  `migrate --write` stamps `validatedWith` in the manifest. Third `evals/` fixture,
  `gate-matrix`, fires every advertised rule; `tests/test_rule_coverage.py` fails if a rule
  is in `RULES` but in no expectation. New tests: `test_release_gates`, `test_honest_work`,
  `test_windows_console`, `test_learning_loop`, `test_cli_correctness`, `test_doc_examples`
  (every documented `add`/`set` example runs), `test_schema_conformance` (against
  `jsonschema`, skipped where absent), `test_malformed_manifests`.
- Core schema pack: `assets/admin-core-schema/grants.sql` (least-privilege grants shared by
  every stack), `django_triggers.sql` and `prisma_raw.sql` (the triggers, functions, CHECKs and
  partial or expression indexes those two variants cannot express), a database-owned audit hash
  chain (`audit_event_chain_link` trigger) with `verify_audit_chain()`, `scrub_audit_payload()`
  as the sanctioned payload update (a drop must name the row's `audit.scrub_payload` event),
  and `tests/test_core_schema*.py` plus a CI job that applies `postgres.sql` on PostgreSQL
  14, 16 and 18.
- `install_agents.py` writes native agent files where each harness discovers them today:
  `.codex/agents/*.toml`, `.gemini/agents/*.md`, `.cursor/agents/*.md`,
  `.agents/agents/<name>/agent.md`; `.adminwright/agents/` stays as the harness-neutral copy.
- CI: Python 3.14 in the matrix, a Windows job with a cp1252 console, PyYAML and jsonschema
  installed as test-time checkers, an allowed-to-fail job that runs the real `ocr` binary, and
  Dependabot for the first-party actions.

- `remove --kind <kind> --id <id>` and `rename --kind <kind> --id <old> --to <new>`: delete an
  entry, or change an id and every reference to it (screens, transitions, agents, decisions,
  gaps, declared-static paths), under the write guard, so a wrong entry no longer has to be
  fixed by hand-editing the manifest. `set` takes a whole object as JSON.
- `tests/test_token_budget.py`: a ceiling on what each entry point (full build, narrow
  extension, audit, repair) and each agent prompt costs to load.
### Changed

- **`placeholder-scan`: `sample` and `random` are vocabulary unless they name fabricated data**
  (lesson 0006). Manifest implementation fields no longer fail on the bare words: a real table
  `public.cry_samples` in `sourceOfTruth` was refused, and since a `sourceOfTruth` cannot be
  declared static there was no way through but renaming the domain. They still fail as a
  modifier of the next word (`sample data`, `SAMPLE_USERS`, `randomMetrics`) unless that word
  is a sampling term or a code noun (`sample_rate`, `random seed`, `CrySampleRepository`), and
  as a number-generator call (`Math.random()`, `random.randint`); `getRandomValues`,
  `randomUUID` and `randomBytes` are not stand-in data. The strict words, the substring pass,
  `declaredStatic[]` and the whole-word scan of evidence files are unchanged. A loosening, so
  not breaking. `references/test-data.md` states the new rule in place of the old one.
- **SKILL.md** is about 4,600 estimated tokens, down from 6,300. Claude Code re-attaches
  only the first 5,000 tokens of a skill after compaction, and the cut fell inside Phase 8, so
  long builds lost the agent roster and the completion report. A test now pins the ceiling.
  - The completion report and a copyable phase checklist moved up.
  - CLI mechanics moved to `references/manifest-cli.md`.
  - The description is 616 characters and adds `license` and `compatibility`.
- **The six agents**:
  - explicit inputs, entry and exit checks, and a `STATUS: DONE | DONE_WITH_CONCERNS |
    BLOCKED | NEEDS_CONTEXT` return line;
  - `disallowedTools: Agent` for every agent but the architect, because a self-spawned reviewer
    defeats independence; reviewers keep Write for worklogs and evidence;
  - `color` for each;
  - qa is the only writer of `reviewStatus`; ux-reviewer and security file blocking or
    advisory gaps;
  - security proposes risk acceptances as `assumed` decisions plus a `blocked` gap, because a
    dispatched agent cannot ask the human;
  - the architect runs `init` once, claims nothing on a first pass, and records file
    ownership;
  - the harvester needs a conversation digest and a real checkout.
- **`references/multi-agent.md`** is split into a protocol part that agents load by section
  and an orchestration part. New: the review state machine, severity calibration, the dispatch
  template, per-pass verification by the orchestrator, when a run stops, and a
  rationalizations table.
- **Confusables**: the fold table is generated from UTS #39 18.0.0 (685 entries and the
  default-ignorable ranges). Armenian, Greek-kappa, small-capital, Hangul-filler, Braille-blank,
  all-Cyrillic and Cherokee spellings of placeholder words are caught. A word wholly in one other
  script is folded only when it becomes exactly a placeholder word.
- **Prose `todo`**: in prose fields and evidence logs, `todo` counts only as a to-do marker
  (`TODO`, `todo:`, `// todo`, `@todo`). Spanish and Portuguese "todo" means "all".
- **Test files are what a runner would run**:
  - a log or a note is never a test, and helpers and configs (`conftest.py`,
    `*.config.ts`, `fixtures/`) never are;
  - a test name also needs a test call inside, so a production `ABTest.kt` or `test_mode.py`
    no longer passes;
  - folders are judged on the cited path, not the checkout's location;
  - Pester `*.Tests.ps1` is recognised;
  - `console.assert` and Rust's `.expect()` are not assertions.
- **The write lock** (`FileLock`) is an OS lock (`flock` / `msvcrt.locking`) on a file that is
  never deleted. It falls back to the soft lock only when the filesystem cannot lock, fails
  fast on a permission error, and uses a monotonic deadline with jittered polling.
- **The agent installer** (from `round2/installer`):
  - installed copies hold no machine path (the path lives in the git-ignored
    `.adminwright/skill-dir`);
  - harnesses that share `AGENTS.md` keep separate sections;
  - Codex, Gemini and Cursor dispatch to their native subagents;
  - Gemini gets `max_turns: 200` and `timeout_mins: 120`;
  - a skill in the versioned plugin cache is recorded as its marketplace clone.
- **The learning loop** (from `round2/learning`):
  - the skill counts as a checkout only when its work tree starts at the skill root;
  - projects are counted by `platform.id`;
  - clustering needs three specific shared words;
  - the scrubber knows more token shapes;
  - `store sync` commits only store files;
  - outbox lessons never overwrite each other.
- **Core schema pack** (from `round2/schema`). Breaking for existing installs: the new CHECK,
  the RESTRICT foreign key and the `approval_request` trigger refuse writes an older install
  accepted, so resolve violating rows before adopting them.
  - Security: a payload drop from `audit_event` must name the row's `audit.scrub_payload`
    event, which `scrub_audit_payload()` writes first. A payload is dropped once, and
    `verify_audit_chain()` reports a payload dropped without its event.
  - Security: every function that reads a table pins `search_path` with `pg_temp` last. In the
    Django, Prisma, Laravel and Rails copies, a session could shadow `approval_request` with a
    temporary table and approve its own request.
  - Security: `approval_request` is immutable except `state`, `executed_at` and
    `execution_result`.
  - Payload hashes are always derived on insert.
  - `data_subject_request` enforces the legal hold and links its export and job.
  - `admin_job_failure.job_id` is `ON DELETE RESTRICT`.
  - `grants.sql` exits 3 without `-v app_role`.
  - Django keeps caller-supplied business timestamps.
  - Drizzle inserts compile without the trigger-owned columns.
  - The README verification accepts PostgreSQL 18's SQLSTATE 23001.
  - CI runs Django 5.2 on PostgreSQL 14 and adds a PostgreSQL 18 leg, and the drift test
    compares index definitions, CHECK expressions and column types.
- The `ux-reviewer` agent now reviews what the validator provably cannot: that every control
  actually does something when pressed, that the screen renders without visual defects, and
  that the console is structurally coherent across a domain. It mentioned design, layout,
  or structure twice before, which is why broken components and incoherent organisation kept
  reaching users through a green gate. `references/verification.md` states the boundary in
  the same terms.
- Human-first final reports: every agent now leads its final message with one
  plain-language paragraph (what operators can now do, what was found, whether the console
  is safe), before the evidence lists; the pointer block closes every run with the skill's
  completion-report format and its exit codes.
- The agents are now part of the learning loop's write surface: the harvester scopes
  lessons to `agents/adminwright-<role>.md` when the defect is in a role prompt, edits the
  agent file, and flags installed copies as stale until `install_agents.py` is rerun — so
  the agents themselves improve across projects, not just the references.
- Every `emit` surfaces manifest health: a stderr warning when plan validation finds
  errors, a health line inside the gap-report document, and a nudge when `feedback[]` is
  empty. From the field: an audit shipped a gap report while 83 validation errors sat
  invisible, because `emit` was the only command the session ever ran (lesson 0004).
- Audit guidance: build the manifest through `add`/`set` rather than hand-written JSON, and
  end the report by naming repair mode as the next step, so the audit turns into a build
  plan.
- Audit mode must leave durable artifacts — initialize the manifest, model findings at
  `discovered`, record `gaps[]` and `feedback[]`, write the gap report to a file. From the
  field: two audit sessions produced thorough chat reports and nothing else, so the learning
  loop never started (lesson 0002).
- **Relicensed to Apache-2.0** from MIT, for the explicit patent grant and the explicit
  refusal to grant trademark rights. Adds `NOTICE` and SPDX headers.
- `gaps[]` now excuses an unreachable lifecycle state as well as an unobservable one. A state
  entered only by an external system — a payment webhook — can be explained rather than only
  suppressed.
- Exit-code semantics for a refused `add`/`set` documented in the script and `SKILL.md`.
- **Validator tightenings from the 2026-09-23 audit** (each breaking by this project's
  definition; severities in `references/rule-matrix.md`):
  - `evidence-token-match` no longer counts a capability's `uiRoutes`: every capability on a
    screen shares its route, so one route-smoke test matched all of them. At `regulated` a
    test file cited by N capabilities needs at least N assertions (`test-asserts-nothing`).
  - The assertion pattern is anchored and comment-stripped: `import { assert }`,
    `// add assertions later` and `jwt.verify(...)` no longer count.
  - `reviewer-identity` compares `reviewedBy` with `owner`, `implementedBy` and every
    implementer that ever held the capability, so the documented `release-claim` handoff can
    no longer launder a self-review. `claim` stamps `implementedBy`; a reviewer's claim no
    longer overwrites `owner`; an id that built capabilities cannot claim as a reviewer.
  - `validate --phase release --profile <lower than the manifest's>` is refused (exit 2)
    unless `--allow-lower-profile` is passed.
  - The lifecycle escape needs an open or accepted gap, not filed by the OCR bridge, that
    names the state and the entity (or carries an explicit `entity`/`capability` field);
    previously any gap mentioning a state name silenced the check for every entity.
  - Placeholder folding also strips zero-width and other format characters, NFKD-normalises
    fullwidth and mathematical letters, and maps Cyrillic `к` and more look-alikes.
  - The substring scan judges one whitespace-delimited token at a time (prose such as
    "Rotation of a key" is no longer `fake`); test files are never placeholder-scanned;
    evidence files are scanned by whole word, without `sample` and `random`, skipping
    framework idioms; `declaredStatic` path `<evidence path>#content` exempts one file.
  - `set` stores strings as written (`"true"` and `"null"` stay strings), takes strict JSON for
    lists and objects, and refuses malformed JSON instead of comma-splitting it. `add`
    normalises `\` to `/` in evidence paths. `claim` also refuses (exit 3) when the manifest
    shows another active holder; `release-claim` of a capability the agent never held exits 3.
  - The write guard validates with the project root, compares findings as a multiset, and
    prints newly introduced warnings; `add`/`set` refuse unknown keys at `standard` and above.
  - The gap report's health line is judged at release and drops its caveat when clean.
- `emit`, `report` and the emitters no longer crash on a role list that contains an object or
  a list-valued `kind`; any `OSError` is exit 2; `migrate` runs under the lock it writes with
  and reports a malformed 1.0 manifest as a usage error; it now adds every collection the 2.0
  schema requires.
- Learning loop: `lesson add` outside a git checkout (or under `plugins/cache`) writes to
  `$ADMINWRIGHT_HOME/outbox/lessons/`; `harvest` writes the store before marking feedback
  promoted and re-banks an entry edited afterwards; `store sync` takes the store lock, writes
  the canonical sorted union, merges with `-s ours` and commits only the store files; the
  promotion bar counts distinct projects by `platform.id`; clustering is average-link with a
  floor on the overlap score, and `promote` prints each cluster's members; `lesson add` emits
  exactly the documented lesson format (quoted id, five headings, vocabularies enforced),
  rebuilds `lessons/index.md` from the files, and refuses `--status adopted`; lessons 0002 to
  0005 were backfilled into that format with neutral project labels.
- Store fingerprints are salted per store; `scrub_text` covers relative paths, any dotted
  domain, and AWS, GitHub and JWT token shapes. `PRIVACY.md` lists the optional integrations,
  including that the `ocr` launcher contacts npm unless `OCR_NO_UPDATE=1`.
- Every CLI test now runs the script under a cp1252 console instead of forcing UTF-8.
- README and CONTRIBUTING no longer claim a Claude Code plugin install "stays up to date":
  third-party marketplaces have auto-update off by default, so the docs give the update
  commands and `--version` shows which commit is running.
- Review agents (`ux-reviewer`, `qa`, `security`) carry `disallowedTools: Edit, NotebookEdit`
  and the harvester pins `model: opus`; each agent lists the plugin-cache and marketplace
  install paths in its skill-location fallback; the ux-reviewer records evidence under
  `crossCutting.experience` (there is no `experience` gate); each `crossCutting` section has
  one owning agent; "release claim" (prose) is now "release declaration" so it cannot be
  confused with the `release-claim` command.
- Canonical core schema: `approval_decision` refuses DELETE and TRUNCATE and its `request_id`
  is `ON DELETE RESTRICT`; `config_setting` and `feature_flag` are unique per
  `(key, environment, tenant)`; `feature_flag` and `config_change` gain `tenant_id`;
  `impersonation_session` gains `read_only`, a maximum-duration CHECK and one live session per
  actor; `audit_event.effective_actor_id` is `text` with no FK; `postgres.sql` creates
  `citext` and names every CHECK `<table>_<column>_check`. Django: `condition=` (Django 5.1+),
  24 CHECKs, `db_column` names, `db_default`. Prisma: valid on Prisma 7, explicit `onDelete`,
  canonical enum strings, raw SQL written out.
- `code_review.py`: OCR bundles are per-run files closed by a successful `record` and ignored
  after 24 hours; `record` without a bundle reports `coverage: unknown`; findings already
  recorded as live gaps are not written twice; `--project-root` defaults to the manifest's
  project root; every `ocr` call is bounded by a timeout; OCR-recorded gaps carry
  `source: "ocr"`. The advisory workflow pins the npm package (`ocr_version: 1.9.6`).
- `install_agents.py` names the skill relative to the project when it lives inside it,
  otherwise as `${CLAUDE_PLUGIN_ROOT}` with the absolute path only in a comment, replaces the
  pointer block in place on reinstall, and writes LF-only files.
- Adopted and shipped lessons no longer name real projects; the GitHub links to features that
  are not enabled (private advisories, Discussions) were replaced with a working contact route.

- References were corrected against current upstream documentation: Next.js `proxy.ts`
  (the `middleware` convention was renamed in Next 16), Supabase publishable and secret keys and
  Cron, DRF `has_object_permission` versus Django `ModelAdmin` hooks, the WCAG 2.2 criteria that
  matter to dense consoles, the six Dashboard Design Patterns genres, and a dead ASVS link.
  `security-governance.md` gains SSRF, rate limiting and lockout, break-glass, CSRF per stack
  family and SCIM/SSO deprovisioning, and ties "tamper-evident" to the hash-chain columns;
  `capability-catalog.md` gains the llm-gateway logging-policy, spend-cap, request-log and
  SSRF controls (with matching `ARCHETYPE_DOMAINS` keywords); `verification.md` links to the
  generated rule matrix instead of keeping a hand-written one, and defines the four required
  screen states once; `multi-agent.md` separates the manifest-level claim from the two kinds of
  lock file, states that the harvester is a pass, and uses one pass order (security before qa).
### Fixed

- **Auto-update instructions that did nothing in the Claude desktop app.** The README sent
  users to `/plugin` to enable auto-update, but the desktop app starts its Code sessions with
  `DISABLE_AUTOUPDATER=1`, which switches the plugin auto-update pass off and hides that menu
  item. The install section now gives the settings route (`"autoUpdate": true` on the
  `extraKnownMarketplaces.tarikai` entry) and `FORCE_AUTOUPDATE_PLUGINS=1` for the desktop app,
  and says that a copy in `~/.claude/skills/adminwright/` loads as `adminwright@skills-dir`,
  never updates itself, and stops loading once `adminwright@tarikai` is installed.
- **CI on `main` was red** since `lesson adopt`/`reject` landed: `tests/test_lesson_close.py`
  called `Path.write_text(newline=)`, which Python 3.9 lacks, and compared the command's
  resolved paths with unresolved temp paths (`/private/var` on macOS, `RUNNER~1` on Windows).
  The same 3.9 call is gone from `tests/_core_schema_pg.py` and `assets/brand/build_brand.py`.
  The Linux Python 3.9 leg runs on `ubuntu-24.04`: `ubuntu-latest` became Ubuntu 26.04, which
  `setup-python` has no 3.9 build for, so that job failed before running a test.
- **The lesson tests broke whenever a real lesson was added**: `test_lesson_close` and
  `test_learning_loop` copied the real `lessons/` folder and wrote their own fixture as `0006`,
  the next free id when they were written. Adding lesson 0006 failed 59 tests. Their copy of
  the skill now carries lessons 0001-0005 only (`tests/cli_helpers.py`, `copy_skill_files`).
  And the check that every shipped review note is dated and signed rejected the line
  `lesson adopt` itself writes (`adopted by <reviewer>; edit in <commit>`), so the first real
  adoption failed the suite; it now accepts the documented `adopt` and `reject` lines.
- **Deeply nested JSON** was a usage error on most interpreters but, on Python 3.14 for Linux
  and macOS, parsed and validated (exit 1), because that parser no longer runs out of recursion.
  JSON nested past 100 levels is now refused (exit 2) on every version, for manifests and for
  `--json`, where it used to end in a traceback.
- `lessons/.lock`, which `lesson add`, `adopt` and `reject` leave in the skill checkout, is
  git-ignored.
- **The write lock**: waiters reading the lock file made the holder's delete fail on Windows,
  and 15 of 16 parallel writers timed out after 30 s. 24 parallel `add`s now all land in about
  2 s.
- **Monorepos**: `init --manifest apps/admin/console.json` no longer refuses every test and log
  of the app. `init` anchors and merges its `.gitignore`.
- **Headless consoles**: a console with no screens, or a role acting only through
  api/cli/job/chat, is no longer failed on UI checks.
- **Robustness**:
  - a reader that closes early (`| head -1`) no longer turns a finished command into exit 120;
  - a BOM followed by invalid bytes is exit 2, not a traceback;
  - UTF-16 gate logs are decoded.
- **`remove` and `rename`**:
  - `remove` lists every reference that blocks it;
  - `rename` moves locks and rewrites `separationOfDuties` and research sources;
  - `claim --force-steal` works on a fresh clone;
  - reviewers of different roles review one capability in parallel.
- **Two branches defined a top-level `git_paths`**, and the later one silently broke
  `review-scope`. A test now fails on any top-level name defined twice in `scripts/`.
- **The OCR bridge**:
  - every successful endpoint review used to exit 2 and record nothing;
  - partial reviews lost their findings;
  - `--timeout inf` crashed and left ocr running;
  - Windows messages named a nonexistent `ocr.exe`.
- `promote` grouped observations by an exact hash of their wording while its docstring
  promised it "groups observations that say the same thing in different words". It could
  only ever group a record with itself, so the "seen on two or more distinct projects"
  route — the main promotion route — was unreachable. Grouping is now content-word overlap
  within a matching scope and category, tunable with `--similarity`. Field-tested: the real
  store held one finding reported by two distinct projects in different words and reported
  "3 distinct ideas, nothing clears the bar"; it now reports one candidate, seen on two
  projects. That finding is adopted as lesson 0005 — roles and capabilities are modelled
  before any screen — and `SKILL.md` Phase 3 carries the rule.
- Concurrent writes to one manifest are now safe on Windows, which the multi-agent model
  has always assumed and never tested. Eight concurrent `add` calls lost roughly one in
  six to two distinct races, both pre-existing:
  - `write_text_file` staged through a shared `<name>.tmp` and called `os.replace` once.
    Windows refuses that rename with Access Denied while any other process holds the
    destination open — an unlocked reader is enough, and the write lock cannot prevent
    one. The staging file now carries the pid and the rename retries.
  - `FileLock` retried on `FileExistsError` but treated every other `OSError` as fatal,
    so a lock attempt landing while the previous holder's unlink was still pending died
    on `[Errno 13]` instead of waiting. `PermissionError` is now a contention state and
    retries to the deadline.
  `code_review.py` also re-reads taken gap ids and retries when a concurrent `record`
  claims one first, disambiguating retry candidates by pid so contenders cannot converge
  on the same next id, and says so rather than blaming the payload. Regression tests
  cover eight-way contention on both scripts; 40 stress trials now pass clean.
- `code_review.py` keeps the line anchor when a finding's `start_line` arrives as a
  digit string — the form LLM-authored JSON routinely emits. It was silently dropped,
  recording `path:?` and discarding the one thing this pass guarantees. Booleans are
  still not line numbers.
- Removed a dead `if False else None` expression in the lifecycle-transition loop.
- **OCR bridge: malformed payloads no longer crash with exit 1.** A finding missing its
  `path`, a findings list holding a bare string, `--findings @missing-file`, and a corrupt
  `ocr-bundle.json` all raised unhandled exceptions — Python exit 1 with a traceback, which
  the documented exit-code table defines as "findings recorded", so an automated caller
  would read the crash as success. All four now surface as `ERROR: …` with exit 2
  (`scripts/code_review.py`).
- **`ocr-advisory.yml` failed validation on every pull request.** The job-level `if` read
  the `secrets` context, which GitHub only allows at step level — every PR got
  "Unrecognized named-value: 'secrets'" instead of the documented skip. The secrets are now
  mapped into job `env` and the steps gate on that; the action is pinned to a release SHA
  (`v1.9.6`) instead of `@main`, matching the SHA-pinning the action applies to its own
  internals — `OCR_LLM_TOKEN` no longer follows whatever lands on the branch.
- **`coverage_rate` lied in both directions.** It divided by bundle *entries* while the
  gate counts unique *paths* — a workspace-mode duplicate (staged deletion + untracked
  recreation) legitimately satisfied the gate yet printed `coverage_rate=50%`. And nothing
  checked that a reported path was in the bundle at all — a finding for an invented path
  was persisted and pushed the rate to `100%`. Coverage now counts unique bundled paths,
  and findings/skips for paths outside the bundle are refused (exit 2, nothing persisted).
  The bundle instructions now tell the reviewing agent the same thing.
- **"Exit 2 leaves the manifest unmodified" is now actually true.** `record` wrote gaps one
  at a time and raised on the first refusal, so a multi-finding payload could exit 2 with
  earlier gaps already persisted. Findings are now written as one atomic batch:
  `admin_console_manifest.py add --json` accepts an array, validated in full before
  anything is appended (one bad id refuses the whole batch), and `code_review.py` picks
  collision-free ids up front — which also removes the five-attempt retry budget whose
  sixth failure ("the manifest refused the gap") explained neither cause nor remedy.
  A refused `record` can now never duplicate on retry.
- A `delegate preview` entry without a path is refused loudly instead of silently dropped
  — a dropped file left the coverage gate satisfied for a file nobody reviewed.
  `find_findings` prefers lists under known keys (`comments`/`findings`/`results`) so a
  document echoing rule groups or file lists cannot be mistaken for findings. `--repo` is
  now placed before the positional file list, where no parser can swallow it as a
  positional. An unknown severity is still refused (it maps 1:1 onto gap severities); an
  unknown category degrades to `other` with a visible notice — taxonomy drift in real OCR
  output should not discard a real finding.
- A `@unittest.skipUnless` smoke test validates the flags and subcommands the bridge and
  `INTEGRATIONS.md` rely on (`--audience`, `--format`, `--rule`, `config set`,
  `rules check`) against a real `ocr` install when one is present; every other test fakes
  the binary, so nothing else catches a renamed flag.
- **Release-gate bypasses (audit 2026-09-23).** Each was reproduced at
  `validate --phase release --profile regulated` with exit 0 and no findings: non-list
  `tests`/`evidence` values, a mock `dataBinding` covered by `declaredStatic`, a `package.json`
  and a README standing in for every gate, one route-smoke test matching every capability and
  screen, the manifest itself cited as a test, a self-review after the documented `release-claim`
  handoff, `--profile internal` on a regulated manifest, and a deferred capability relabelled
  `not-applicable`.
- False blocks: prose such as "Rotation of a key", "nothing left to do" and "test-ubuntu-latest"
  was a placeholder error; `jest.mock(` and `getByPlaceholderText` in test files, and "1200
  samples" in a log, were errors; a gate could never be `set` to `passed` with a relative
  evidence path because the write guard validated without a project root; four documented
  `add`/`set` examples were refused verbatim; a headless capability could not be marked
  implemented; recording a rejected catalog candidate as `not-applicable` blocked release.
- Windows: `validate`, `report`, `emit`, `coverage`, `harvest`, `promote` and `lesson list`
  crashed with a traceback on any character cp1252 cannot encode when stdout was a pipe (and
  `harvest` crashed after it had already written); PowerShell 5.1's BOM broke `--json @file`;
  `code_review.py record` crashed at about 60 findings (argv limit); a repository file named
  `x&y.py` executed a command through the npm `ocr.cmd` shim.
- The QA agent's frontmatter held an unquoted `: `, which every strict YAML parser rejects, so
  the agent was silently absent from a marketplace install; packaging tests now parse every
  agent's frontmatter strictly.
- `implementer-unrecorded` was found unreachable by `tests/test_rule_coverage.py` (it fired
  only for contested capabilities) and was fixed in the same change.
- `harvest` stamped feedback `promoted` before the store write; `store sync` could delete
  observations that two devices held in a different order; concurrent `lesson add` allocated
  duplicate ids; a multi-line `--rule` corrupted a lesson's frontmatter.
- A stale `FileLock` could be "taken" by two waiters and released by the wrong one; a timeout
  said only "held by another process".
- `django_models.py` raised `TypeError` at import on Django 6; the Django live-grant unique
  index accepted duplicate global grants; Prisma defaulted every optional relation to
  `ON DELETE SET NULL`, erasing `audit_event.actor_id` when an actor was deleted; the core
  schema's README verification SQL passed vacuously on an empty table.
- `code_review.py` no longer reports "0 finding(s) recorded" for a review in which every file
  failed, and gap ids are no longer refused when the 40-character slug ends in `-`.

## [2.0.0] - 2026-08-07

(This release was never tagged, so there is no compare link; the commit history is the record.)

First public release, under the name Adminwright.

### Added

- **Manifest v2** with `profile`, `platform.stack`, `platform.researchSources`,
  `platform.volumes`, `entities[].lifecycleTransitions`, `capability.entityStates`,
  `capability.dataBinding`, and the `declaredStatic`, `feedback`, and `agents` collections.
- **Three profiles** — `internal`, `standard`, `regulated` — scaling rule severity so a team
  can pass truthfully at its tier rather than falsify the top one.
- **Structural coverage checks**: unused roles, entities with no query, unreachable lifecycle
  states, dangling transitions, capabilities not linked from a declaring screen.
- **Cross-project learning**: `harvest` collects a project's `feedback[]` into a store in the
  user's home directory; `promote` surfaces observations seen on two or more distinct
  projects, or corrections of wrong guidance.
- **Archetype coverage check**: warns when a manifest declares an archetype but engages almost
  none of its expected domains.
- **New commands**: `migrate`, `coverage`, `emit` (six formats), `add`, `set`, `claim`,
  `release-claim`, `harvest`, `promote`, `lesson`.
- **Multi-agent coordination** through manifest locks, with a distinct exit code for claim
  conflicts and five defined agent roles.
- **Admin core schema** — audit log with hash chaining, scoped RBAC, impersonation, approvals
  with separation of duties, jobs, saved views, exports, data-subject requests — in PostgreSQL
  plus Prisma, Drizzle, Django, Laravel, and Rails.
- **Eight new references**: build order, buy-vs-build, stack adapters, resource index, admin
  data model, multi-agent, test data, skill evolution.
- **35 regression tests** and CI across Linux, macOS, and Windows.

### Changed

- Reference loading is phase-gated rather than loaded up front.
- `coverage` exits non-zero on errors only, matching `validate`. It previously failed on
  warnings alone, blocking `internal`-profile teams for findings that profile permits.
- Completeness rules warn before release and error at release, so a model can be built
  incrementally. Previously the first `add --kind role` was refused at the default profile.
- The placeholder scan runs at every phase and status, not only once a capability is marked
  implemented.

### Fixed

- Placeholder bypasses: Unicode homoglyphs, tokens with no case boundary
  (`gmockRepositoryImpl`), strings nested inside arrays, and camelCase or snake_case embedding.
- Evidence integrity: directories, whitespace-only files, paths resolving outside the project
  root, and evidence files whose contents were themselves placeholder text.
- `--allow-invalid` no longer writes silently; it reports everything it waved through.
- Clean exit code 2 instead of a traceback on non-UTF-8 and deeply nested JSON.
- Missing required-field enforcement on `workQueues` and `integrations`.
- `capability_tokens` returned an empty set for short ids, silently skipping the
  evidence-token check.
