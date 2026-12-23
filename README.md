<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/brand/banner-light.svg">
  <img alt="Adminwright — agents build the admin console; the gate decides if it is real." src="assets/brand/banner-light.svg">
</picture>

# Adminwright

**An Agent Skill that makes any coding agent build a real admin console — not a mock one.**

[![CI](https://github.com/TarikAI/adminwright/actions/workflows/ci.yml/badge.svg)](https://github.com/TarikAI/adminwright/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-SKILL.md-8A2BE2)](SKILL.md)

Ask an AI agent for an admin dashboard and you reliably get the same thing: a sidebar, four
KPI cards, one generic table, and buttons wired to `useState`. It looks finished. Nothing
behind it is real.

Adminwright replaces that with a process an agent can't fake its way through. It models the
platform's control plane in a manifest, then a validator refuses to call the work done until
every screen traces to a real server operation, a server-side policy, an authoritative data
source, an audit event, a test, and evidence that resolves on disk.

```
$ python scripts/admin_console_manifest.py validate --manifest .admin-console/manifest.json --phase release

ERROR: [placeholder-scan]  entities[user].sourceOfTruth: placeholder token 'mock' in 'mock database'
ERROR: [lifecycle-reachable] state 'closed' is the target of no command capability
ERROR: [evidence-not-resolvable] tests: no entry resolves to a non-empty local path
ERROR: [gate-evidence-path] evidence path does not exist: nonexistent/path.txt
```

## Why a manifest

Agents forget. Context gets compacted, sessions end, a second agent picks up work with no
memory of the first. `.admin-console/manifest.json` is the durable record of what this console
is supposed to be — every role, entity, lifecycle, capability, screen, integration, and quality
gate — and it is machine-checkable.

That turns "is the admin panel done?" from a judgement call into a command with an exit code.

## Quick start

Point your agent at [`SKILL.md`](SKILL.md). That's the whole integration — it routes to
everything else. Then, in your project:

```bash
python /path/to/adminwright/scripts/admin_console_manifest.py init \
  --project-root . --name "Your Platform" --archetype b2b-saas --profile standard
```

Use `py -3` or `python3` if `python` isn't on your PATH. Python 3.9+, standard library only —
no pip install, no dependencies, ever.

## Profiles: honest tiering

A gate nobody can pass gets faked. Three profiles scale strictness so a team can pass
**truthfully** at their tier instead of lying at the top one.

| Profile | For | Effect |
|---|---|---|
| `internal` | A small internal tool with named operators | Quality rules warn; accessibility and performance gates may be deferred with a recorded rationale |
| `standard` | Anything real users depend on | Evidence must resolve; all gates must pass |
| `regulated` | Money, health, minors, audited data | Adds test-token matching, separation of duties, privileged-read audit; forbids unresolved assumptions |

What never changes with profile: mock data, hardcoded values, and disconnected controls are
release-blocking at every tier.

## What it actually checks

Structural completeness, not vibes:

- Every role is used by at least one screen and one capability
- Every entity is observable by at least one query
- Every non-initial lifecycle state is reachable by a command
- Every capability links to a screen whose route it actually declares
- Every high-risk command has safeguards, recovery, and idempotency
- Every evidence path exists and is non-empty; at `regulated` the capability's test files must mention it
- A cited test is a file a test runner would run, and it asserts something other than a constant
- A passed gate's own log does not record a failed run
- No capability is marked reviewed by its implementer, or while a critical or high finding against it is open
- No placeholder anywhere in the release path

The placeholder scanner is deliberately hard to slip past. It strips invisible characters,
folds look-alike letters using Unicode's own confusables data (a Cyrillic о, an Armenian օ, a
Greek κ, small capitals), splits camelCase and snake_case, catches tokens with no case
boundary (`gmockRepositoryImpl`), recurses into nested arrays, and reads the *contents* of
evidence files — an evidence file reading "TODO: replace with real results" is a defect, not
proof. The one sanctioned exception is `declaredStatic[]`, where a genuinely static value is
registered with a reason and an approver.

## Multi-agent by design

Several agents can build one console concurrently. Coordination happens through the manifest
and lock files on disk — never through shared chat memory — so it works across harnesses, or
across machines on a shared checkout.

```bash
# take exclusive ownership; exit 3 means another agent holds it
... claim --agent impl-1 --role implementer --capability user.suspend
```

Five roles with defined boundaries, in pass order: `architect`, `implementer`, `ux-reviewer`,
`security`, `qa`. One rule matters most — **the agent that implements a capability never marks
it reviewed.** The validator enforces the review states, and `review-scope` checks from git
that a review pass changed only what a reviewer may, in every harness; in Claude Code the
plugin's hooks also refuse a reviewer's file write outside that surface as it happens. A single agent runs
the roles in sequence, re-reading the code rather than recalling it.

The roles ship as ready-to-dispatch agents in [`agents/`](agents/) — the five above plus
`adminwright-harvester`, the learning pass that runs last on every mode. The harvester is a
pass, not a claimable role: it never registers in `agents[]` or claims capabilities. Claude Code loads
them from the plugin automatically; one command installs them into any other harness:

```bash
python scripts/install_agents.py --harness antigravity --project-root /path/to/project --append-pointer
```

Supported: `claude-code`, `opencode`, `codex`, `antigravity`, `gemini`, `cursor`, `pi`,
`generic`. The installer writes the files where that harness discovers agents, keeps this
machine's paths out of every file a project commits, and adds harness-specific dispatch
guidance — for Antigravity, for
example, that a user-supplied plan is the plan of record and must not be replaced by a
freshly generated one. See [agents/README.md](agents/README.md) for the dispatch order.

## It learns across your projects

Most skills are static. This one accumulates.

```
build project A ─┐
build project B ─┼─→ harvest ─→ ~/.adminwright/observations.jsonl ─→ promote ─→ lesson ─→ PR
build project C ─┘
```

`harvest` pulls a project's `feedback[]` into a store in your home directory, shared by every
project you work on. `promote` groups observations that say the same thing in different words
and surfaces only those that clear the bar: **seen on two or more distinct projects**, or a
correction of guidance that was factually wrong.

That bar is the point. One project's quirk belongs in that project's `AGENTS.md`. Only a
pattern that recurs across different platforms earns a place in the skill — which is what
stops it degrading into a pile of anecdotes.

```bash
... harvest --manifest .admin-console/manifest.json --date 2026-08-07
... promote                 # what has earned promotion, and why
```

**Across your devices.** `store init --remote <private-git-url>` makes the store a git
repository and `store sync` keeps every machine current. Observations merge by id union, not
by git's line merge, so two laptops that both appended never lose each other's work.

**Across people, opt-in.** `promote --export` writes a *sanitised* bundle — emails, URLs,
paths, hostnames, tokens replaced by markers; project names replaced by one-way fingerprints;
evidence references dropped. Contributing is a pull request, so review is the trust gate, and
contributed records can only ever *corroborate* — they never adopt guidance on their own.
Nothing leaves your machine unless you export it and choose to share it. See
[PRIVACY.md](PRIVACY.md).

Adoption is a judgement call and should be made by a capable model, not a cheap one — see
[references/skill-evolution.md](references/skill-evolution.md) for the promotion bar,
the never-promote list, and the "was it the skill or was it me?" test.

The `adminwright-harvester` agent automates the whole loop as the final pass of every run:
it sweeps the manifest, the worklogs, *and the session's conversation* for observations,
banks them, and — when the bar clears — opens a lesson with a proposed edit to the skill's
references **or the agent prompts themselves**, for someone other than the harvester to
adopt or reject. The agents are part of the write surface on purpose: a pass that
keeps skipping a step or a harness that fights the workflow is a defect in the role prompt,
and fixing it there is how the agents get better with every project instead of repeating
the same friction.

## Commands

```
init      scaffold .admin-console/manifest.json at a chosen profile
migrate   upgrade a v1 manifest to v2
validate  structure, evidence, placeholders, coverage        (0 clean / 1 findings / 2 usage)
report    coverage summary: counts by status, kind, risk, review, gates; declared static values
coverage  structural gap audit on its own
emit      authz-matrix | test-plan | nav-map | seed-plan | operator-handbook | gap-report | rule-matrix
add/set   safe partial writes under a lock (never rewrite the whole file); set --append for lists
remove/rename  delete an item, or change an id and every reference to it
claim     multi-agent capability ownership                    (3 = conflict)
release-claim  give a claim back when you stop or hand off    (3 = not yours to release)
review-scope   check from git what a reviewer pass changed    (1 = outside its write surface)
harvest   move this project's feedback into the cross-project store
promote   list what clears the promotion bar; --export to share, --include-community to weigh
store     init | sync | status for the cross-device observation store
lesson    record, adopt, reject and list durable lessons
```

`emit` is the quiet workhorse: the manifest already holds role × capability × scope, so the
permission matrix and the test plan are *generated*, not written by hand.

## Optional integrations

Two external tools plug in without ever becoming prerequisites:
[DesignArchitect](https://github.com/TarikAI/DesignArchitect) proves the UI complete at
Phase 4 (closure fixpoint, `holes_remaining: 0` as evidence), and
[Open Code Review](https://github.com/alibaba/open-code-review) adds a line-anchored
review pass whose findings persist as `gaps[]` — delegate mode needs no API key. Absent,
both change nothing. Full setup and usage: [INTEGRATIONS.md](INTEGRATIONS.md).

## What's in the box

```
SKILL.md                    the spine — phase-gated, routes to everything
INTEGRATIONS.md             optional DesignArchitect + Open Code Review wiring
agents/                     six dispatchable role agents (architect, implementer,
                            ux-reviewer, qa, security, harvester) + cross-harness docs
hooks/                      Claude Code plugin hooks: the reviewer write surface and
                            each role's exit check, enforced as the agents work
references/                 16 files: discovery, archetypes, architecture, security,
                            experience, verification, build order, stack adapters,
                            buy-vs-build, data model, multi-agent, manifest CLI, test
                            data, evolution, resource index, rule matrix
assets/admin-core-schema/   audit log, RBAC with scopes, impersonation, approvals,
                            jobs, exports, DSARs — Postgres + Prisma, Drizzle, Django,
                            Laravel, Rails
assets/adminwright-ocr-rules.json   admin-console review rules for the OCR pass
assets/agent-contract.template.md   drop into your repo as AGENTS.md / CLAUDE.md
scripts/                    the validator, the agent installer, and the optional
                            OCR bridge (stdlib only); maintainer/ regenerates data
tests/                      regression tests, every one from a real defect
evals/                      golden fixtures pinning validator behaviour in CI, and
                            behavioural evals for `claude plugin eval` (evals/behavior)
lessons/                    durable lessons, version-controlled and shared
```

`references/stack-adapters.md` is the one to read first if you're wiring this into an existing
codebase — it maps the abstract control plane onto the seven seams of Next.js, Laravel,
Django, Rails, NestJS, Supabase, Go, .NET, and commerce/CMS backends, and names the traps that
break admin consoles in each.

## Install

### Claude Code (recommended)

This repository is also a Claude Code plugin marketplace. Installing it this way makes the
skill available in every project on the machine. Install once, then pick up new commits
deliberately: Claude Code leaves auto-update **off** for third-party marketplaces by default
([docs](https://code.claude.com/docs/en/discover-plugins#keep-plugins-updated)).

```bash
claude plugin marketplace add TarikAI/adminwright
```

```bash
claude plugin install adminwright@tarikai
```

Then invoke it with `/adminwright:adminwright`, or just describe the admin work and let the
model reach for it. To pick up new commits later, run
`claude plugin marketplace update tarikai` followed by `claude plugin update adminwright@tarikai`,
or turn auto-update on for the `tarikai` marketplace: in the CLI, `/plugin`, **Marketplaces**,
`tarikai`, **Enable auto-update**; anywhere, by adding `"autoUpdate": true` to the entry that
`marketplace add` wrote to `~/.claude/settings.json`:

```json
"extraKnownMarketplaces": {
  "tarikai": {
    "source": { "source": "github", "repo": "TarikAI/adminwright" },
    "autoUpdate": true
  }
}
```

The Claude desktop app starts its Code sessions with `DISABLE_AUTOUPDATER=1`, which switches
the plugin auto-update pass off and hides that menu item, so there the setting alone does
nothing. Add `"env": { "FORCE_AUTOUPDATE_PLUGINS": "1" }` to the same file to keep plugin
updates on ([docs](https://code.claude.com/docs/en/plugins/loading)). The pass runs within ten
minutes of the first message of an interactive session and updates the files on disk; the
next session loads the new commit. `python scripts/admin_console_manifest.py --version` prints the
commit you are running (a plugin install reports the commit its cache folder is named after;
a copied or vendored skill reports `unknown`), and every `validate` summary line carries it
together with the
rule-set hash, so a stale copy is visible in any transcript.

The plugin also registers hooks ([hooks/hooks.json](hooks/hooks.json)). In a session that is
not running one of adminwright's role agents they do nothing but a quick check of each Write,
Edit, NotebookEdit and Agent call, about 60 ms on Windows with Git Bash, and they need a POSIX
shell (Git Bash on Windows) and Python 3 to do anything at all. For the role agents they refuse a
hand edit of the manifest and a reviewer's file write outside its write surface, and run
each role's exit check when it stops; see
[agents/README.md](agents/README.md#plugin-hooks-claude-code). Set `ADMINWRIGHT_HOOKS=off` in
the environment to turn them off.

### Every other harness

Copy or clone this repository anywhere, then install the agents into your project:

```bash
python /path/to/adminwright/scripts/install_agents.py --harness <name> --project-root . --append-pointer
```

| Harness | Skill entry point | Agents land in |
|---|---|---|
| Claude Code / claude.ai (manual copy) | `~/.claude/skills/adminwright/` or the project's `.claude/skills/` | `.claude/agents/` |
| opencode | the project's `.agents/skills/adminwright/` (or `.opencode/skills/`) | `.opencode/agents/` (as subagents) |
| OpenAI Codex | the project's `.agents/skills/adminwright/` | `.codex/agents/*.toml` + `.adminwright/agents/` + `AGENTS.md` block |
| Google Antigravity | the project's `.agents/skills/adminwright/` | `.agents/agents/<name>/agent.md` + `.adminwright/agents/` + `AGENTS.md` block |
| Gemini CLI (replaced by Antigravity CLI for unpaid-tier and Google One users since 18 June 2026: use `--harness antigravity` there) | the project's `.agents/skills/adminwright/` (or `.gemini/skills/`) | `.gemini/agents/` + `.adminwright/agents/` + `GEMINI.md` block |
| Cursor | the project's `.agents/skills/adminwright/` (or `.cursor/skills/`) | `.cursor/agents/` + `.adminwright/agents/` + `.cursor/rules/adminwright.mdc` |
| Pi, anything else | Pi: the project's `.agents/skills/adminwright/`; otherwise point the agent at `SKILL.md` | `.adminwright/agents/` (harness `pi` adds the `AGENTS.md` block; `generic` prints it) |

Rerun the installer after each update of the skill. If you edited an
installed file since it last wrote it, the rerun names the file and writes nothing
(`--force` overwrites), and `--dry-run`
shows what it would write without writing. In Codex, the agents in `.codex/agents/` load
only once you trust the project.

In Claude Code a copy in `~/.claude/skills/adminwright/` loads as the plugin
`adminwright@skills-dir`. It never updates itself, and once the marketplace plugin is installed
it stops loading, because `adminwright@tarikai` takes the name. Use one or the other.

Nothing here is vendor-specific. See [agents/README.md](agents/README.md).

## Contributing

Lessons from real builds are the most valuable contribution — see
[CONTRIBUTING.md](CONTRIBUTING.md). The bar for changing guidance is deliberately high, and
it's documented rather than a matter of taste.

```bash
python -m unittest discover -s tests -v   # regression tests
python evals/run.py                       # golden fixtures
```

The evals are the regression floor for guidance changes: one truthful platform that must pass
at every profile, one with deliberate defects that must each be caught. If a change flips a
fixture, either the change is wrong or the expectation was — decide which, and say so in the
commit.

## License

[Apache 2.0](LICENSE). Chosen over MIT for two reasons that matter to a project
agents will run inside other people's systems: it grants patent rights explicitly, and it
does not grant trademark rights — the code is yours to use, the name stays ours.
