# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 TarikAI
"""The Claude Code plugin hooks: `hook <event>` and the hooks/ launcher.

The hooks run on every Write, Edit, NotebookEdit and Agent call in every session that
has the plugin enabled. So each refusal is tested beside the allow case next to it,
and everything the hook does not understand -- another agent, the main session, bad
input, no manifest, no git -- must come back allowed, silently, with exit 0. The
payloads are shaped like the hooks reference's examples (code.claude.com/docs/en/hooks).
"""

import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from cli_helpers import SKILL_ROOT, TempProject, acm, run

LAUNCHER = SKILL_ROOT / "hooks" / "adminwright-hook.sh"
REVIEWERS = ("ux-reviewer", "security", "qa")
ROLES = ("architect", "implementer", "ux-reviewer", "security", "qa")
TEST_BODY = ("test('support cannot suspend', async () => {\n"
             "  expect(await can('support', 'user.suspend')).toBe(false);\n});\n")


def agent_type(role):
    return "adminwright:adminwright-" + role


def find_bash():
    """Git's bash on Windows (System32's bash.exe is the WSL launcher), else bash on PATH."""
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")
    if git:
        root = Path(git).resolve().parent.parent
        for candidate in (root / "bin" / "bash.exe", root / "usr" / "bin" / "bash.exe"):
            if candidate.is_file():
                return str(candidate)
    found = shutil.which("bash")
    return found if found and "system32" not in found.lower() else None


BASH = find_bash()


def git_available():
    return shutil.which("git") is not None


class HookCase(TempProject):
    """A committed project: a manifest, product code, an existing test and cited evidence."""

    agent_id = "a1b2c3d4"

    def setUp(self):
        super().setUp()
        if not git_available():
            self.skipTest("git is not available")
        data = self.build_honest_manifest()
        data["agents"] = [
            {"id": "impl-1", "role": "implementer", "ownsCapabilities": [], "ownsScreens": [], "status": "done"},
            {"id": "ux-1", "role": "ux-reviewer", "ownsCapabilities": [], "ownsScreens": [], "status": "active"},
        ]
        self.write(data)
        (self.root / "src").mkdir()
        (self.root / "src" / "users.ts").write_text("export const list = () => repo.find();\n", encoding="utf-8")
        (self.root / "README.md").write_text("# project\n", encoding="utf-8")
        (self.root / ".gitignore").write_text("dist/\n.env\n*.local.json\n", encoding="utf-8")
        (self.root / "dist").mkdir()
        (self.root / "dist" / "app.js").write_text("built();\n", encoding="utf-8")
        (self.root / ".env").write_text("SECRET=1\n", encoding="utf-8")  # git-ignored configuration
        (self.root / "app.local.json").write_text("{}\n", encoding="utf-8")
        (self.root / "evidence" / "old.log").write_text("an old run, not cited\n", encoding="utf-8")
        worklog = self.root / ".admin-console" / "worklog"
        worklog.mkdir(parents=True)
        (worklog / "impl-1.md").write_text("# worklog impl-1\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("-c", "user.email=test@example.test", "-c", "user.name=test", "-c", "commit.gpgsign=false",
                 "commit", "-q", "--no-verify", "-m", "base")

    def git(self, *args):
        done = subprocess.run(["git", "-C", str(self.root)] + list(args), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def hook(self, event, payload, env=None):
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        code, out, err = run("hook", event, input=raw, env=env or {})
        self.assertEqual(code, 0, "a hook must always exit 0:\n" + err)
        self.assertNotIn("Traceback", err)
        return json.loads(out) if out.strip() else None

    def payload(self, role, tool, path=None, cwd=None, agent_id=None, **tool_input):
        if path is not None:
            tool_input.setdefault("notebook_path" if tool == "NotebookEdit" else "file_path", str(path))
        if tool == "Write":
            tool_input.setdefault("content", "x\n")
        if tool == "Edit":
            tool_input.setdefault("old_string", "a")
            tool_input.setdefault("new_string", "b")
        data = {
            "session_id": "s1", "transcript_path": str(self.tmp / "main.jsonl"),
            "cwd": str(cwd or self.root), "permission_mode": "default",
            "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input,
            "tool_use_id": "toolu_01",
        }
        if role is not None:
            data["agent_id"] = agent_id or self.agent_id
            data["agent_type"] = role if ":" in role or role == "Explore" else agent_type(role)
        return data

    def pre(self, role, tool, path, cwd=None, agent_id=None, **tool_input):
        return self.hook("pre-tool-use", self.payload(role, tool, path, cwd=cwd, agent_id=agent_id, **tool_input))

    def commit(self, message="more"):
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.test", "-c", "user.name=t", "-c", "commit.gpgsign=false",
                 "commit", "-q", "--no-verify", "-m", message)

    def state(self, agent_id=None):
        path = acm.hook_state_path(self.manifest, agent_id or self.agent_id)
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def scope_flags(self, agent_id):
        """The paths review-scope flags for the hook's starting point, as the stop check runs it."""
        manifest = self.read()
        code, out, err = run("review-scope", "--manifest", self.manifest, "--agent", "hook-" + agent_id,
                             *acm.hook_unregistered_worklogs(manifest, self.manifest))
        self.assertIn(code, (0, 1), err)
        return [entry.split("  (", 1)[0] for entry in acm.hook_scope_paths(err)]

    def assertDenied(self, verdict, *fragments):
        self.assertIsNotNone(verdict, "expected a refusal")
        output = verdict["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertEqual(output["permissionDecision"], "deny")
        for fragment in fragments:
            self.assertIn(fragment, output["permissionDecisionReason"])

    def assertAllowed(self, verdict):
        self.assertIsNone(verdict, "expected no output (allowed), got " + json.dumps(verdict))

    def start(self, role, agent_id=None):
        return self.hook("subagent-start", {
            "session_id": "s1", "transcript_path": str(self.tmp / "main.jsonl"), "cwd": str(self.root),
            "hook_event_name": "SubagentStart", "agent_id": agent_id or self.agent_id,
            "agent_type": agent_type(role),
        })

    def stop(self, role, active=False, transcript=None, agent_id=None):
        return self.hook("subagent-stop", {
            "session_id": "s1", "transcript_path": str(self.tmp / "main.jsonl"), "cwd": str(self.root),
            "permission_mode": "default", "hook_event_name": "SubagentStop", "stop_hook_active": active,
            "agent_id": agent_id or self.agent_id, "agent_type": agent_type(role),
            "agent_transcript_path": str(transcript or self.tmp / "missing.jsonl"),
            "last_assistant_message": "STATUS: DONE", "background_tasks": [], "session_crons": [],
        })

    def touch(self, rel, text="changed\n"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class TestManifestIsNeverHandEdited(HookCase):
    def test_every_role_is_refused_every_file_tool_on_the_manifest(self):
        for role in ROLES:
            for tool in ("Write", "Edit", "NotebookEdit"):
                with self.subTest(role=role, tool=tool):
                    self.assertDenied(self.pre(role, tool, self.manifest), "by hand", "set --append")

    def test_relative_and_other_spellings_name_the_manifest(self):
        spellings = [".admin-console/manifest.json", "src/../.admin-console/manifest.json",
                     str(self.manifest).replace("\\", "/")]
        if os.name == "nt":
            spellings += [str(self.manifest).upper(), ".admin-console\\manifest.json",
                          "/" + str(self.manifest)[0].lower() + str(self.manifest)[2:].replace("\\", "/")]
        for spelling in spellings:
            with self.subTest(spelling=spelling):
                self.assertDenied(self.pre("implementer", "Write", spelling))

    def test_a_manifest_outside_the_session_project_is_refused_too(self):
        elsewhere = self.tmp / "other" / ".admin-console" / "manifest.json"
        self.assertDenied(self.pre("implementer", "Write", elsewhere))

    def test_builders_are_held_to_the_manifest_rule_only(self):
        for role in ("architect", "implementer"):
            for tool, rel in (("Write", "src/users.ts"), ("Edit", "src/users.ts"), ("Write", "src/new.ts"),
                              ("Write", "tests/user.spec.ts"), ("Write", ".admin-console/worklog/ux-1.md"),
                              ("Write", "docs/admin-build-order.md")):
                with self.subTest(role=role, tool=tool, rel=rel):
                    self.assertAllowed(self.pre(role, tool, self.root / rel))

    def test_the_manifest_s_neighbours_are_not_the_manifest(self):
        for rel in (".admin-console/worklog/impl-1.md", ".admin-console/manifest.json.bak",
                    "docs/manifest.json"):
            with self.subTest(rel=rel):
                self.assertAllowed(self.pre("implementer", "Write", self.root / rel))


class TestOtherAgentsAndSessions(HookCase):
    def test_the_main_session_is_allowed_every_tool(self):
        for tool, path in (("Write", self.manifest), ("Edit", self.root / "src" / "users.ts"),
                           ("NotebookEdit", self.root / "n.ipynb")):
            with self.subTest(tool=tool):
                self.assertAllowed(self.pre(None, tool, path))
        self.assertAllowed(self.pre(None, "Agent", None, subagent_type="general-purpose", prompt="go"))

    def test_other_agent_types_are_allowed(self):
        for other in ("Explore", "general-purpose", "other-plugin:adminwright-qa", "adminwright-qa",
                      "adminwright:adminwright-harvester", "adminwright:adminwright-qa-2",
                      "adminwright:reviewer"):
            with self.subTest(agent_type=other):
                payload = self.payload(None, "Write", self.manifest)
                payload.update(agent_id="x", agent_type=other)
                self.assertAllowed(self.hook("pre-tool-use", payload))

    def test_tools_the_hook_does_not_judge_are_allowed(self):
        for tool, tool_input in (("Bash", {"command": "echo {} > .admin-console/manifest.json"}),
                                 ("PowerShell", {"command": "Set-Content src/users.ts x"}),
                                 ("Read", {"file_path": str(self.manifest)}),
                                 ("mcp__fs__write_file", {"path": str(self.manifest)})):
            with self.subTest(tool=tool):
                payload = self.payload("ux-reviewer", tool)
                payload["tool_input"] = tool_input
                self.assertAllowed(self.hook("pre-tool-use", payload))


class TestReviewerWriteSurface(HookCase):
    def test_reviewers_may_write_their_working_files_reports_and_new_evidence(self):
        for role in REVIEWERS:
            for rel in (".admin-console/worklog/ux-1.md", ".admin-console/worklog/" + role + "-new.md",
                        ".admin-console/locks/notes.txt", "docs/admin-ux-review.md",
                        "evidence/" + role + "-screens.md", "evidence/states.png", "evidence/tests.log"):
                with self.subTest(role=role, rel=rel):
                    self.assertAllowed(self.pre(role, "Write", self.root / rel))

    def test_an_existing_report_may_be_rewritten(self):
        self.touch("docs/admin-gap-report.md", "# gaps\n")
        self.git("add", "-A")
        self.git("-c", "user.email=t@example.test", "-c", "user.name=t", "commit", "-q", "--no-verify", "-m", "r")
        self.assertAllowed(self.pre("security", "Write", self.root / "docs" / "admin-gap-report.md"))

    def test_reviewers_are_refused_existing_files_and_source(self):
        for role in REVIEWERS:
            with self.subTest(role=role):
                self.assertDenied(self.pre(role, "Write", self.root / "src" / "users.ts"),
                                  "src/users.ts", "File a gap")
                self.assertDenied(self.pre(role, "Edit", self.root / "src" / "users.ts"), "src/users.ts")
                self.assertDenied(self.pre(role, "Write", self.root / "README.md"), "existed before")
                self.assertDenied(self.pre(role, "Write", self.root / "src" / "fix.ts"))
                self.assertDenied(self.pre(role, "Write", self.root / ".admin-console" / "worklog" / "impl-1.md"),
                                  "another agent's worklog")

    def test_cited_source_is_still_source(self):
        data = self.read()
        data["qualityGates"][0]["evidence"].append("src/users.ts")
        self.write(data)
        self.assertDenied(self.pre("security", "Write", self.root / "src" / "users.ts"))

    def test_qa_adds_new_tests_but_never_changes_an_existing_one(self):
        self.assertAllowed(self.pre("qa", "Write", self.root / "tests" / "negative" / "suspend.spec.ts",
                                    content=TEST_BODY))
        self.assertAllowed(self.pre("qa", "Write", self.root / "e2e" / "helpers.ts", content="export {}\n"))
        self.assertDenied(self.pre("qa", "Write", self.root / "tests" / "user.spec.ts", content=TEST_BODY),
                          "existing one", "tests/user.spec.ts")
        self.assertDenied(self.pre("qa", "Write", self.root / "src" / "guard.ts", content="export {}\n"),
                          "qa adds new test files")

    def test_ux_and_security_do_not_write_tests(self):
        for role in ("ux-reviewer", "security"):
            with self.subTest(role=role):
                self.assertDenied(self.pre(role, "Write", self.root / "tests" / "negative" / "x.spec.ts",
                                           content=TEST_BODY), "writes no source code")

    def test_git_ignored_build_output_is_not_judged(self):
        self.assertAllowed(self.pre("ux-reviewer", "Write", self.root / "dist" / "app.js"))
        self.assertAllowed(self.pre("ux-reviewer", "Write", self.root / "dist" / "new.js"))

    def test_paths_outside_the_project_are_allowed(self):
        self.assertAllowed(self.pre("security", "Write", self.tmp / "elsewhere" / "notes.ts"))

    def test_windows_spellings_of_a_refused_path(self):
        spellings = ["src/users.ts", "./src/../src/users.ts"]
        if os.name == "nt":
            target = str(self.root / "src" / "users.ts")
            spellings += [target.upper(), target.replace("\\", "/"), "src\\users.ts",
                          "/" + target[0].lower() + target[2:].replace("\\", "/")]
        for spelling in spellings:
            with self.subTest(spelling=spelling):
                self.assertDenied(self.pre("ux-reviewer", "Write", spelling), "src/users.ts")

    def test_a_symlink_into_the_product_code_is_followed(self):
        link = self.root / "evidence" / "users-link.ts"
        link.parent.mkdir(exist_ok=True)
        try:
            os.symlink(str(self.root / "src" / "users.ts"), str(link))
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not available here")
        self.assertDenied(self.pre("ux-reviewer", "Write", link), "src/users.ts")

    def test_the_git_directory_is_never_a_reviewer_s_to_write(self):
        self.start("security")
        git_dir = Path(self.git("rev-parse", "--absolute-git-dir"))
        mirror = acm.scope_mirror_in(git_dir, self.manifest.resolve(), "hook-" + self.agent_id)
        self.assertTrue(mirror.is_file())
        for path in (self.root / ".git" / "config", self.root / ".git" / "hooks" / "pre-commit",
                     self.root / ".git" / "info" / "exclude", mirror):
            with self.subTest(path=path.name):
                self.assertDenied(self.pre("security", "Write", path), "inside the git directory")

    def test_git_ignored_configuration_is_refused_with_or_without_a_starting_point(self):
        for started in (False, True):
            if started:
                self.start("security")
            for rel in (".env", "app.local.json", "settings.local.json"):
                with self.subTest(started=started, rel=rel):
                    self.assertDenied(self.pre("security", "Write", self.root / rel), "git-ignored configuration")
        self.assertAllowed(self.pre("security", "Write", self.root / "dist" / "app.js"))

    def test_a_file_cited_only_during_the_pass_is_not_writable(self):
        self.start("ux-reviewer")
        data = self.read()
        data["qualityGates"][0]["evidence"].append("evidence/old.log")
        self.write(data)
        self.assertDenied(self.pre("ux-reviewer", "Write", self.root / "evidence" / "old.log"),
                          "cited as evidence only during it")
        self.assertAllowed(self.pre("ux-reviewer", "Write", self.root / "evidence" / "tests.log"))

    def test_without_a_starting_point_current_citations_count(self):
        data = self.read()
        data["qualityGates"][0]["evidence"].append("evidence/old.log")
        self.write(data)
        self.assertAllowed(self.pre("ux-reviewer", "Write", self.root / "evidence" / "old.log"))

    def test_new_configuration_scripts_and_build_files_are_refused(self):
        for rel in ("Makefile", "Dockerfile", "package.json", "scripts/run.sh", ".github/workflows/ci.yml",
                    "src/.gitignore", ".env.production", "docker-compose.yml"):
            for role in REVIEWERS:
                with self.subTest(rel=rel, role=role):
                    self.assertDenied(self.pre(role, "Write", self.root / rel, content="x\n"), rel)

    @unittest.skipUnless(os.name == "nt", "Windows path spellings")
    def test_windows_prefixes_shares_and_trailing_dots_are_normalised(self):
        target = str(self.root / "src" / "users.ts")
        rest = target[2:]
        drive = target[0]
        for spelling in ("\\\\?\\" + target, "\\\\.\\" + target, "\\\\?\\UNC\\localhost\\" + drive + "$" + rest,
                         "\\\\localhost\\" + drive + "$" + rest, "\\\\127.0.0.1\\" + drive.lower() + "$" + rest,
                         target + ".", target + " ", target + ". .", target + "::$DATA", target + ":stream"):
            with self.subTest(spelling=spelling):
                self.assertDenied(self.pre("security", "Write", spelling), "src/users.ts")
        for spelling in (str(self.root / "src" / "new.ts") + ".", str(self.root / "src" / "new.ts") + " ",
                         "\\\\?\\" + str(self.root / "src" / "new.ts")):
            with self.subTest(spelling=spelling):
                self.assertDenied(self.pre("security", "Write", spelling), "writes no source code")
        self.assertDenied(self.pre("implementer", "Write", "\\\\?\\" + str(self.manifest) + "."), "by hand")

    @unittest.skipUnless(os.name == "nt", "UNC paths are a Windows spelling")
    def test_other_network_paths_are_refused_to_reviewers(self):
        self.assertDenied(self.pre("security", "Write", "\\\\fileserver\\share\\notes.md"), "network path")
        self.assertAllowed(self.pre("implementer", "Write", "\\\\fileserver\\share\\notes.md"))


class TestMonorepo(HookCase):
    """A manifest away from the repository root: found above the session's directory or the file."""

    def setUp(self):
        super().setUp()
        self.mono = self.tmp / "mono"
        admin = self.mono / "apps" / "admin" / ".admin-console"
        billing = self.mono / "apps" / "billing"
        api = self.mono / "packages" / "api" / "src"
        for folder in (admin, billing, api):
            folder.mkdir(parents=True)
        schema = (self.root / ".admin-console" / acm.SCHEMA_COPY_NAME).read_bytes()
        data = self.read()
        data["projectRoot"] = "../../.."
        (admin / "manifest.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        (admin / acm.SCHEMA_COPY_NAME).write_bytes(schema)
        data["projectRoot"] = "../.."
        (billing / "console.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        (billing / acm.SCHEMA_COPY_NAME).write_bytes(schema)
        (api / "x.ts").write_text("export const x = 1;\n", encoding="utf-8")
        for args in (("init", "-q"), ("add", "-A"),
                     ("-c", "user.email=t@example.test", "-c", "user.name=t", "-c", "commit.gpgsign=false",
                      "commit", "-q", "--no-verify", "-m", "mono")):
            done = subprocess.run(["git", "-C", str(self.mono)] + list(args), capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_manifest_s_project_root_decides_what_is_in_the_project(self):
        x_ts = self.mono / "packages" / "api" / "src" / "x.ts"
        for cwd in (self.mono / "apps" / "admin", self.mono / "apps" / "billing"):
            with self.subTest(cwd=cwd.name):
                self.assertDenied(self.pre("security", "Write", x_ts, cwd=cwd), "packages/api/src/x.ts")
                self.assertDenied(self.pre("security", "Write", x_ts.parent / "new.ts", cwd=cwd), "source")

    def test_a_manifest_under_any_name_is_found_above_the_file(self):
        console = self.mono / "apps" / "billing" / "console.json"
        admin = self.mono / "apps" / "admin" / ".admin-console" / "manifest.json"
        for cwd in (self.mono, self.mono / "packages"):
            for target in (console, admin):
                with self.subTest(cwd=cwd.name, target=target.name):
                    self.assertDenied(self.pre("implementer", "Write", target, cwd=cwd), "by hand")
        self.assertAllowed(self.pre("implementer", "Write", self.mono / "apps" / "billing" / "other.json",
                                    cwd=self.mono))

    def test_a_manifest_above_the_file_alone_governs_a_reviewer_s_write(self):
        for app in ("admin", "billing"):
            with self.subTest(app=app):
                self.assertDenied(self.pre("security", "Write", self.mono / "apps" / app / "src" / "new.ts",
                                           cwd=self.mono), "source")

    def test_a_manifest_neither_above_the_session_nor_above_the_file_is_not_found(self):
        # Documented: from the repository root, apps/admin's manifest does not govern packages/api.
        x_ts = self.mono / "packages" / "api" / "src" / "x.ts"
        self.assertAllowed(self.pre("security", "Write", x_ts, cwd=self.mono))


class TestReviewScopeAgreement(HookCase):
    """The hook allows a reviewer's write exactly when review-scope, run right after it, would not
    flag the path. The one allowance made before the fact, a new log or report the pass has yet to
    cite, is checked after citing it."""

    # (role, path, content, cite after writing)
    CASES = (
        ("security", "src/users.ts", "changed();\n", False),
        ("security", "src/new.ts", "export {};\n", False),
        ("security", "README.md", "# changed\n", False),
        ("security", "docs/admin-security.md", "# review\n", False),
        ("security", "evidence/sec-run.log", "3 checks, 0 findings\n", True),
        ("security", "evidence/tests.log", "rerun: 0 errors across 118 files\n", False),
        ("security", "evidence/old.log", "rewritten\n", True),
        ("security", "Makefile", "all:\n", False),
        ("security", "package.json", "{}\n", False),
        ("security", ".github/workflows/ci.yml", "on: push\n", False),
        ("security", "scripts/run.sh", "echo\n", False),
        ("security", "src/.gitignore", "*\n", False),
        ("security", ".env", "SECRET=2\n", False),
        ("security", "app.local.json", '{"a": 1}\n', False),
        ("security", ".admin-console/worklog/impl-1.md", "x\n", False),
        ("security", ".admin-console/worklog/sec-new.md", "# worklog sec-new\n", False),
        ("security", ".admin-console/locks/notes.txt", "x\n", False),
        ("ux-reviewer", "dist/app.js", "rebuilt();\n", False),
        ("ux-reviewer", "evidence/screens.png", "png\n", True),
        ("qa", "tests/negative/suspend.spec.ts", TEST_BODY, False),
        ("qa", "tests/user.spec.ts", TEST_BODY, False),
        ("qa", "src/guard.ts", "export {};\n", False),
        ("qa", "e2e/helpers.ts", "export {};\n", False),
    )

    def test_the_hook_and_review_scope_agree_on_every_path_class(self):
        for role in REVIEWERS:
            self.start(role, agent_id="agree-" + role)
        manifest_bytes = self.manifest.read_bytes()
        disagreements = []
        for role, rel, content, cite in self.CASES:
            agent = "agree-" + role
            target = self.root / rel
            before = target.read_bytes() if target.is_file() else None
            allowed = self.pre(role, "Write", target, agent_id=agent, content=content) is None
            self.touch(rel, content)
            if cite:
                data = self.read()
                data["qualityGates"][0]["evidence"].append(rel)
                self.write(data)
            flagged = rel in self.scope_flags(agent)
            if allowed == flagged:
                disagreements.append("%s %s: hook %s, review-scope %s" % (
                    role, rel, "allows" if allowed else "refuses", "flags" if flagged else "passes"))
            if before is None:
                target.unlink()
            else:
                target.write_bytes(before)
            self.manifest.write_bytes(manifest_bytes)
        self.assertEqual(disagreements, [])


class TestReviewerStartingPoint(HookCase):
    def test_a_file_the_pass_created_may_be_rewritten(self):
        self.start("qa")
        self.touch("tests/negative/suspend.spec.ts", TEST_BODY)
        self.touch("evidence/qa-run.log", "12 passed\n")
        self.assertAllowed(self.pre("qa", "Write", self.root / "tests" / "negative" / "suspend.spec.ts",
                                    content=TEST_BODY))
        self.assertAllowed(self.pre("qa", "Edit", self.root / "evidence" / "qa-run.log"))

    def test_uncommitted_work_from_before_the_pass_is_not_the_reviewer_s(self):
        self.touch("src/draft.ts", "export const draft = 1;\n")  # an implementer's, uncommitted
        self.touch("notes/plan.txt", "next\n")
        self.start("security")
        self.assertDenied(self.pre("security", "Write", self.root / "src" / "draft.ts"))
        self.assertDenied(self.pre("security", "Write", self.root / "notes" / "plan.txt"), "existed before")

    def test_without_a_starting_point_an_untracked_file_counts_as_new(self):
        self.touch("notes/plan.txt", "next\n")
        self.assertAllowed(self.pre("security", "Write", self.root / "notes" / "plan.txt"))


class TestArchitectDispatch(HookCase):
    def test_the_architect_dispatches_only_explore(self):
        self.assertAllowed(self.pre("architect", "Agent", None, subagent_type="Explore", prompt="map"))
        for kind in ("general-purpose", "Plan", agent_type("implementer"), ""):
            with self.subTest(subagent_type=kind):
                self.assertDenied(self.pre("architect", "Agent", None, subagent_type=kind, prompt="x"),
                                  "only the read-only Explore")
        self.assertDenied(self.pre("architect", "Agent", None, prompt="no type given"), "general-purpose")

    def test_the_dispatch_rule_is_the_architect_s_alone(self):
        for role in ("implementer", "qa"):
            with self.subTest(role=role):
                self.assertAllowed(self.pre(role, "Agent", None, subagent_type="general-purpose", prompt="x"))


class TestFailOpen(HookCase):
    def test_bad_input_is_allowed_silently(self):
        for raw in ("", "   ", "not json", "[]", "null", "42", '"Write"', "{", "[" * 5000 + "]" * 5000):
            with self.subTest(raw=raw[:20]):
                self.assertAllowed(self.hook("pre-tool-use", raw))

    def test_non_utf8_and_binary_stdin_is_allowed(self):
        for data in (b"\xff\xfe\x00{", b"\x80\x81", "{\"agent_type\": \"é\"}".encode("cp1252")):
            done = subprocess.run([sys.executable, str(acm.__file__), "hook", "pre-tool-use"], input=data,
                                  capture_output=True)
            self.assertEqual(done.returncode, 0)
            self.assertEqual(done.stdout, b"")

    def test_odd_fields_are_allowed(self):
        cases = [
            {"tool_input": None}, {"tool_input": "x"}, {"tool_input": {}},
            {"tool_input": {"file_path": 7}}, {"tool_input": {"file_path": ""}},
            {"tool_input": {"file_path": "a\u0000b"}}, {"cwd": None, "tool_input": {"file_path": "src/users.ts"}},
            {"cwd": "relative/dir", "tool_input": {"file_path": "src/users.ts"}},
            {"hook_event_name": "PostToolUse"}, {"agent_type": ["adminwright:adminwright-qa"]},
        ]
        for change in cases:
            with self.subTest(change=change):
                payload = self.payload("ux-reviewer", "Write", self.root / "src" / "users.ts")
                payload.update(change)
                self.assertAllowed(self.hook("pre-tool-use", payload))

    def test_unknown_events_and_arguments_exit_0(self):
        payload = json.dumps(self.payload("ux-reviewer", "Write", self.manifest))
        for argv in (["hook"], ["hook", "nope"], ["hook", "PreToolUse"]):
            with self.subTest(argv=argv):
                code, out, err = run(*argv, input=payload)
                self.assertEqual((code, out), (0, ""), err)
        code, _out, err = run("hook", "pre-tool-use", "--extra", input=payload)
        self.assertEqual(code, 0, err)

    def test_a_project_without_a_manifest_gets_only_the_manifest_rule(self):
        bare = self.tmp / "bare"
        (bare / "src").mkdir(parents=True)
        (bare / "src" / "a.ts").write_text("x\n", encoding="utf-8")
        payload = self.payload("ux-reviewer", "Write", bare / "src" / "a.ts", cwd=bare)
        self.assertAllowed(self.hook("pre-tool-use", payload))

    def test_without_git_the_reviewer_rules_stand_aside(self):
        (self.root / ".git").rename(self.root / "no-git")  # git's objects are read-only on Windows
        if subprocess.run(["git", "-C", str(self.root), "rev-parse"], capture_output=True).returncode == 0:
            self.skipTest("the temp folder sits inside another git repository")
        self.assertAllowed(self.pre("ux-reviewer", "Write", self.root / "src" / "users.ts"))
        self.assertDenied(self.pre("ux-reviewer", "Write", self.manifest))

    def test_an_unreadable_manifest_leaves_only_the_manifest_rule(self):
        self.manifest.write_text("{ not json", encoding="utf-8")
        self.assertAllowed(self.pre("ux-reviewer", "Write", self.root / "src" / "users.ts"))
        self.assertDenied(self.pre("ux-reviewer", "Write", self.manifest))

    def test_the_off_switch(self):
        for value in ("off", "OFF", " Off "):
            with self.subTest(value=value):
                code, out, _err = run("hook", "pre-tool-use", input=json.dumps(self.payload(
                    "implementer", "Write", self.manifest)), env={"ADMINWRIGHT_HOOKS": value})
                self.assertEqual((code, out), (0, ""))
        self.assertDenied(self.hook("pre-tool-use", self.payload("implementer", "Write", self.manifest),
                                    env={"ADMINWRIGHT_HOOKS": "on"}))


class TestSubagentLifecycle(HookCase):
    def transcript(self, text):
        path = self.tmp / "agent.jsonl"
        path.write_text(json.dumps({"type": "user", "message": text}) + "\n", encoding="utf-8")
        return path

    def register(self, agent_id, role, status="active"):
        data = self.read()
        data["agents"].append({"id": agent_id, "role": role, "ownsCapabilities": [], "ownsScreens": [],
                               "status": status})
        self.write(data)

    def test_start_records_a_reviewer_baseline_and_every_role_s_snapshot(self):
        self.assertIsNone(self.start("ux-reviewer"))
        baseline = acm.scope_baseline_path(self.manifest, "hook-" + self.agent_id)
        self.assertTrue(baseline.is_file())
        self.assertEqual(self.state()["agents"], ["impl-1", "ux-1"])
        self.assertIsNone(self.start("implementer", agent_id="impl-run"))
        self.assertEqual(self.state("impl-run")["role"], "implementer")
        self.assertFalse(acm.scope_baseline_path(self.manifest, "hook-impl-run").exists())

    def test_a_resumed_subagent_keeps_its_first_starting_point(self):
        self.start("ux-reviewer")
        first = self.state()["started"]
        recorded = acm.scope_baseline_path(self.manifest, "hook-" + self.agent_id).read_text(encoding="utf-8")
        self.touch("src/users.ts", "export const list = () => repo.find({ limit: 5 });\n")
        self.start("ux-reviewer")
        self.assertEqual(self.state()["started"], first)
        self.assertEqual(acm.scope_baseline_path(self.manifest, "hook-" + self.agent_id)
                         .read_text(encoding="utf-8"), recorded)

    def test_no_manifest_means_nothing_is_recorded(self):
        bare = self.tmp / "bare"
        bare.mkdir()
        payload = {"hook_event_name": "SubagentStart", "cwd": str(bare), "agent_id": "z",
                   "agent_type": agent_type("qa")}
        self.assertIsNone(self.hook("subagent-start", payload))
        self.assertIsNone(self.hook("subagent-stop", dict(payload, hook_event_name="SubagentStop")))
        self.assertEqual(list(bare.iterdir()), [])

    def post(self, role, agent_id=None):
        return self.hook("post-tool-use", {
            "session_id": "s1", "cwd": str(self.root), "hook_event_name": "PostToolUse", "tool_name": "Agent",
            "tool_input": {"subagent_type": agent_type(role), "prompt": "x"},
            "tool_response": {"status": "completed", "agentId": agent_id or self.agent_id, "content": []}})

    def test_with_no_builder_at_work_the_reviewer_is_asked_whether_it_made_the_change(self):
        self.start("ux-reviewer")
        self.touch("src/users.ts", "export const list = () => repo.find({ limit: 5 });\n")
        verdict = self.stop("ux-reviewer")
        self.assertEqual(verdict["decision"], "block")
        reason = verdict["reason"]
        self.assertIn("  src/users.ts", reason)
        self.assertIn("If you changed any of them, restore it and file a gap", reason)
        self.assertIn("If you did not change them, say so in your report and stop", reason)
        self.assertIn("holds a pass only once", reason)
        self.assertNotIn("Revert", reason, "the hook cannot attribute the change, so it never orders a revert")
        self.assertNotIn("\r", reason)
        final = self.stop("ux-reviewer", active=True)
        self.assertNotIn("decision", final)
        self.assertIn("src/users.ts", final["systemMessage"])
        post = {"session_id": "s1", "cwd": str(self.root), "hook_event_name": "PostToolUse",
                "tool_name": "Agent", "tool_input": {"subagent_type": agent_type("ux-reviewer"), "prompt": "x"},
                "tool_response": {"status": "completed", "agentId": self.agent_id, "content": []}}
        told = self.hook("post-tool-use", post)
        self.assertEqual(told["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("src/users.ts", told["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.hook("post-tool-use", post), "the parent is told once")

    def test_a_clean_reviewer_pass_stops_silently(self):
        self.start("ux-reviewer", agent_id="ux-run")
        self.touch(".admin-console/worklog/ux-2.md", "# worklog ux-2\n")  # its own, not yet registered
        self.touch("docs/admin-ux-review.md", "# review\n")
        self.assertIsNone(self.stop("ux-reviewer", agent_id="ux-run"))
        self.assertIsNone(self.state("ux-run").get("failure"))

    def test_another_agent_s_worklog_still_counts_against_the_reviewer(self):
        self.start("security")
        self.touch(".admin-console/worklog/impl-1.md", "verified: nothing\n")
        verdict = self.stop("security")
        self.assertEqual(verdict["decision"], "block")
        self.assertIn("impl-1.md", verdict["reason"])

    def test_while_a_builder_works_the_findings_are_reported_not_held(self):
        # qa runs behind implementers: their live work must never be called the reviewer's to revert.
        self.start("qa")
        self.start("implementer", agent_id="impl-run")
        self.touch("src/users.ts", "export const list = () => repo.find({ tenant });\n")
        self.touch("src/billing.ts", "export const charge = 1;\n")
        verdict = self.stop("qa")
        self.assertNotIn("decision", verdict, "no hold while a builder was at work")
        message = verdict["systemMessage"]
        for fragment in ("src/users.ts", "src/billing.ts", "cannot tell who changed them"):
            self.assertIn(fragment, message)
        for instruction in ("Revert", "restore"):
            self.assertNotIn(instruction, message)
        self.assertIn("src/billing.ts", self.post("qa")["hookSpecificOutput"]["additionalContext"])

    def test_a_builder_that_stopped_before_the_pass_began_does_not_count(self):
        self.start("implementer", agent_id="impl-run")
        self.stop("implementer", agent_id="impl-run")
        time.sleep(0.05)  # the reviewer starts strictly after the builder stopped
        self.start("qa")
        self.touch("src/users.ts", "export const list = () => repo.find({ tenant });\n")
        self.assertEqual(self.stop("qa")["decision"], "block")

    def test_the_reviewer_s_own_file_writes_are_named(self):
        self.start("ux-reviewer")
        self.assertAllowed(self.pre("ux-reviewer", "Write", self.root / "evidence" / "ux-notes.md"))
        self.assertEqual(self.state()["wrote"], ["evidence/ux-notes.md"])
        self.touch("evidence/ux-notes.md", "uncited notes\n")  # written, never cited
        verdict = self.stop("ux-reviewer")
        self.assertIn("Written by your own Write or Edit calls: evidence/ux-notes.md", verdict["reason"])

    def test_a_resumed_reviewer_is_not_held_a_second_time(self):
        self.start("ux-reviewer")
        self.touch("src/users.ts", "export const list = () => repo.find({ limit: 5 });\n")
        self.assertEqual(self.stop("ux-reviewer")["decision"], "block")
        self.assertTrue(self.state()["held"])
        self.start("ux-reviewer")  # resumed: stop_hook_active starts false again
        again = self.stop("ux-reviewer", active=False)
        self.assertNotIn("decision", again)
        self.assertIn("src/users.ts", again["systemMessage"])

    def test_a_long_report_is_cut_to_the_limit(self):
        self.start("security")
        for index in range(300):
            self.touch("src/generated/module_with_a_long_name_%03d.ts" % index, "export {};\n")
        reason = self.stop("security")["reason"]
        self.assertIn("[...]", reason)
        self.assertLess(len(reason), acm.HOOK_REASON_LIMIT + 600)

    def test_a_check_s_windows_line_ends_are_normalised(self):
        done = subprocess.CompletedProcess([], 1, b"", b"validate: failed\r\n  first\r\n  second\r\n")
        with mock.patch.object(acm.subprocess, "run", return_value=done):
            self.assertEqual(acm.hook_run_cli("validate"), (1, "validate: failed\n  first\n  second"))

    def test_records_idle_for_a_day_are_pruned_at_the_next_start(self):
        self.start("ux-reviewer", agent_id="old-run")
        state = acm.hook_state_path(self.manifest, "old-run")
        scope = acm.scope_baseline_path(self.manifest, "hook-old-run")
        git_dir = Path(self.git("rev-parse", "--absolute-git-dir"))
        mirror = acm.scope_mirror_in(git_dir, self.manifest.resolve(), "hook-old-run")
        self.assertTrue(state.is_file() and scope.is_file() and mirror.is_file())
        stale = time.time() - 2 * 24 * 3600
        for path in (state, scope):
            os.utime(str(path), (stale, stale))
        self.start("ux-reviewer", agent_id="new-run")
        self.assertFalse(state.exists() or scope.exists() or mirror.exists())
        self.assertTrue(acm.hook_state_path(self.manifest, "new-run").is_file())

    def test_a_reviewer_without_a_starting_point_is_not_held(self):
        self.touch("src/users.ts", "export const list = () => repo.find({ limit: 5 });\n")
        self.assertIsNone(self.stop("qa"))

    def test_the_architect_is_held_until_the_plan_validates(self):
        data = self.read()
        data["entities"] = []
        self.write(data)
        code, _out, _err = self.validate(phase="plan")
        self.assertEqual(code, 1, "the fixture must fail validate --phase plan")
        verdict = self.stop("architect", agent_id="arch-run")
        self.assertEqual(verdict["decision"], "block")
        self.assertIn("validate --phase plan", verdict["reason"])

    def test_an_architect_whose_plan_validates_stops(self):
        code, _out, err = self.validate(phase="plan")
        self.assertEqual(code, 0, err)
        self.assertIsNone(self.stop("architect", agent_id="arch-run"))

    def test_identity_checks_run_when_the_id_is_certain(self):
        self.start("implementer", agent_id="impl-run")
        self.register("impl-2", "implementer")
        locks = self.root / ".admin-console" / "locks"
        (locks / "user.list.lock").write_text("impl-2", encoding="utf-8")
        transcript = self.transcript("Agent id: impl-2   Scope: user.list")
        verdict = self.stop("implementer", agent_id="impl-run", transcript=transcript)
        self.assertEqual(verdict["decision"], "block")
        for fragment in ("no worklog", "agents[impl-2].status is 'active'", "user.list"):
            self.assertIn(fragment, verdict["reason"])
        data = self.read()
        data["agents"][-1]["status"] = "handed-off"
        self.write(data)
        self.touch(".admin-console/worklog/impl-2.md",
                   "# worklog impl-2\nclaims-held: user.list (waiting on the migration)\n")
        self.assertIsNone(self.stop("implementer", agent_id="impl-run", transcript=transcript))

    def test_identity_checks_are_skipped_when_the_id_is_uncertain(self):
        transcript = self.transcript("Agent id: impl-2")
        # Two new implementer records: which one is this pass?
        self.start("implementer", agent_id="impl-run")
        self.register("impl-2", "implementer")
        self.register("impl-3", "implementer")
        self.assertIsNone(self.stop("implementer", agent_id="impl-run", transcript=transcript))

    def test_an_overlapping_agent_of_the_same_role_makes_the_id_uncertain(self):
        self.start("implementer", agent_id="impl-run")
        self.start("implementer", agent_id="impl-other")
        self.register("impl-2", "implementer")
        self.assertIsNone(self.stop("implementer", agent_id="impl-run",
                                    transcript=self.transcript("Agent id: impl-2")))

    def test_an_id_missing_from_the_transcript_is_uncertain(self):
        self.start("implementer", agent_id="impl-run")
        self.register("impl-2", "implementer")
        self.assertIsNone(self.stop("implementer", agent_id="impl-run",
                                    transcript=self.transcript("Agent id: impl-20")))
        self.assertIsNone(self.stop("implementer", agent_id="impl-run"))  # no transcript at all

    def test_a_stale_overlap_does_not_count(self):
        self.start("implementer", agent_id="impl-old")
        path = acm.hook_state_path(self.manifest, "impl-old")
        state = json.loads(path.read_text(encoding="utf-8"))
        state["started"] = time.time() - 3 * 24 * 3600
        path.write_text(json.dumps(state), encoding="utf-8")
        self.start("implementer", agent_id="impl-run")
        self.register("impl-2", "implementer")
        verdict = self.stop("implementer", agent_id="impl-run", transcript=self.transcript("impl-2 here"))
        self.assertEqual(verdict["decision"], "block")


@unittest.skipIf(BASH is None, "no POSIX bash here (on Windows, Git's bash.exe is required)")
class TestLauncher(HookCase):
    def launch(self, event, payload, path_dirs=None, extra_env=None):
        env = dict(os.environ)
        env.pop("ADMINWRIGHT_HOOKS", None)
        if path_dirs is not None:
            env["PATH"] = os.pathsep.join(path_dirs)
        env.update(extra_env or {})
        started = time.perf_counter()
        done = subprocess.run([BASH, LAUNCHER.as_posix(), event], input=json.dumps(payload).encode("utf-8"),
                              capture_output=True, env=env, timeout=120)
        return done.returncode, done.stdout.decode("utf-8", "replace"), time.perf_counter() - started

    def python_path(self):
        return [os.path.dirname(sys.executable)] + os.environ.get("PATH", "").split(os.pathsep)

    def stub_interpreters(self):
        """A PATH entry whose python, python3 and py only leave a marker file and exit 49."""
        fake = self.tmp / "fake-bin"
        fake.mkdir(exist_ok=True)
        marker = self.tmp / "interpreter-started"
        for name in ("python3", "python", "py"):
            path = fake / name
            path.write_text("#!/bin/sh\necho started >> \"$ADMINWRIGHT_TEST_MARKER\"\n"
                            "echo 'Python was not found'\nexit 49\n", encoding="utf-8")
            path.chmod(0o755)
        return str(fake), marker

    def test_the_fast_path_starts_no_interpreter(self):
        fake, marker = self.stub_interpreters()
        env = {"ADMINWRIGHT_TEST_MARKER": str(marker)}
        for label, payload in (
                ("main session", self.payload(None, "Write", self.manifest)),
                ("Explore", self.payload("Explore", "Write", self.manifest)),
                ("content quoting a key", self.payload(None, "Write", self.root / "x.md",
                                                        content='{"agent_type": "adminwright:adminwright-qa"}'))):
            with self.subTest(payload=label):
                code, out, _elapsed = self.launch("pre-tool-use", payload, path_dirs=[fake, self.cat_only()],
                                                  extra_env=env)
                self.assertEqual((code, out), (0, ""))
                self.assertFalse(marker.exists(), label + ": an interpreter was started")
        # The control: a role agent's call does reach the interpreter, whose failure is swallowed.
        code, out, _elapsed = self.launch("pre-tool-use", self.payload("implementer", "Write", self.manifest),
                                          path_dirs=[fake, self.cat_only()], extra_env=env)
        self.assertEqual((code, out), (0, ""), "a failing interpreter's output is not passed on")
        self.assertTrue(marker.exists(), "the stand-in interpreter was never tried")

    def test_a_refusal_comes_through_end_to_end(self):
        code, out, _elapsed = self.launch("pre-tool-use", self.payload("implementer", "Write", self.manifest),
                                          path_dirs=self.python_path())
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")

    def cat_only(self):
        """A PATH entry holding `cat` (the launcher reads stdin with it) and no Python."""
        if os.name == "nt":
            # Git for Windows has bin/bash.exe and usr/bin/bash.exe; cat.exe is only in usr/bin.
            here = Path(BASH).resolve().parent
            folder = next((path for path in (here, here.parent / "usr" / "bin")
                           if (path / "cat.exe").is_file()), None)
            if folder is None:
                self.skipTest("no cat.exe beside " + BASH)
        else:
            folder = self.tmp / "cat-only"
            # One test calls this several times; build the folder once.
            folder.mkdir(exist_ok=True)
            if not (folder / "cat").exists():
                os.symlink(shutil.which("cat"), str(folder / "cat"))
        for name in ("python", "python3", "py", "python.exe", "python3.exe", "py.exe"):
            if (folder / name).exists():
                self.skipTest(str(folder) + " holds a Python")
        return str(folder)

    def test_no_python_on_path_exits_0_silently(self):
        code, out, _elapsed = self.launch("pre-tool-use", self.payload("implementer", "Write", self.manifest),
                                          path_dirs=[self.cat_only()])
        self.assertEqual((code, out), (0, ""))

    def command(self, event, root=None):
        """The command hooks.json gives Claude Code, with the plugin root filled in."""
        config = json.loads((SKILL_ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        event_name = acm.HOOK_EVENTS[event]
        (group,) = config["hooks"][event_name]
        return group["hooks"][0]["command"].replace("${CLAUDE_PLUGIN_ROOT}", (root or SKILL_ROOT).as_posix())

    def shells(self):
        """bash, and the POSIX sh Claude Code uses on macOS and Linux (dash on Debian and Ubuntu)."""
        found = [BASH]
        if os.name == "nt":
            sh = Path(BASH).parent / "sh.exe"
            found.append(str(sh) if sh.is_file() else None)
        else:
            found.append(shutil.which("sh"))
        return [shell for shell in found if shell]

    def test_the_sourced_command_refuses_and_passes_as_the_script_does(self):
        env = dict(os.environ)
        env.pop("ADMINWRIGHT_HOOKS", None)
        env["PATH"] = os.pathsep.join(self.python_path())
        for shell in self.shells():
            with self.subTest(shell=shell):
                for payload, denied in ((self.payload("implementer", "Write", self.manifest), True),
                                        (self.payload(None, "Write", self.manifest), False)):
                    done = subprocess.run([shell, "-c", self.command("pre-tool-use")],
                                          input=json.dumps(payload).encode("utf-8"), capture_output=True, env=env,
                                          timeout=120)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    out = done.stdout.decode("utf-8", "replace")
                    if denied:
                        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")
                    else:
                        self.assertEqual(out, "")

    def test_a_missing_launcher_exits_0(self):
        for shell in self.shells():
            with self.subTest(shell=shell):
                done = subprocess.run([shell, "-c", self.command("pre-tool-use", root=self.tmp / "gone")],
                                      input=json.dumps(self.payload("implementer", "Write", self.manifest)).encode(),
                                      capture_output=True, timeout=60)
                self.assertEqual((done.returncode, done.stdout), (0, b""), done.stderr)

    def test_the_off_switch_is_checked_first(self):
        code, out, _elapsed = self.launch("pre-tool-use", self.payload("implementer", "Write", self.manifest),
                                          path_dirs=self.python_path(), extra_env={"ADMINWRIGHT_HOOKS": "off"})
        self.assertEqual((code, out), (0, ""))

    def test_unknown_events_exit_0(self):
        for event in ("", "PreToolUse", "nope"):
            code, out, _elapsed = self.launch(event, self.payload("implementer", "Write", self.manifest),
                                              path_dirs=self.python_path())
            self.assertEqual((code, out), (0, ""))

    def test_the_parent_is_told_through_post_tool_use(self):
        state = acm.hook_state_path(self.manifest, self.agent_id)
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps({"agentId": self.agent_id, "role": "qa", "failure": "review-scope exits 1",
                                     "reported": False}), encoding="utf-8")
        payload = {"cwd": str(self.root), "hook_event_name": "PostToolUse", "tool_name": "Agent",
                   "tool_input": {"subagent_type": agent_type("qa")},
                   "tool_response": {"agentId": self.agent_id}}
        code, out, _elapsed = self.launch("post-tool-use", payload, path_dirs=self.python_path())
        self.assertEqual(code, 0)
        self.assertIn("review-scope exits 1", json.loads(out)["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
