#!/usr/bin/env python3
"""Regression tests for Second Brain retrieval and context assembly."""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
EXECUTION_DIR = REPO_ROOT / "execution"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


context_module = load_module("secondbrain_context", EXECUTION_DIR / "context.py")


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.execution = self.vault / "execution"
        self.execution.mkdir()
        for name in ("indexer.py", "search-fts.sh"):
            (self.execution / name).write_bytes((EXECUTION_DIR / name).read_bytes())

        files = {
            "brain/lessons/exact-gpu-hang.md": """---
type: LessonRecord
title: "Exact GPU Hang"
truth_state: current
wiki_key: exact-gpu-hang
stale_after: 2027-01-01T00:00:00Z
tags: [gpu, i915, electron, freeze]
---
# Exact GPU Hang
A specific i915 Electron freeze diagnosis.
""",
            "brain/lessons/weak-but-real.md": """---
type: LessonRecord
title: "Weak But Real"
truth_state: current
wiki_key: weak-but-real
stale_after: 2027-01-01T00:00:00Z
tags: [gpu]
---
# Weak But Real
A weaker i915 result with only one query term.
""",
            "brain/references/README.md": """# References
Use [[exact-gpu-hang]] when debugging a freeze.
""",
            "INDEX.md": """# Index
- [[exact-gpu-hang]]
- [[weak-but-real]]
""",
            "BOOT_INDEX.md": """# Boot Index
- [[exact-gpu-hang]]
- [[weak-but-real]]
""",
            "AGENTS.md": "Search memory with sb search.\n",
            "relay/HISTORY.md": "Historical exact GPU freeze event.\n",
        }
        for rel, content in files.items():
            path = self.vault / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

        env = os.environ.copy()
        env["SECOND_BRAIN_DIR"] = str(self.vault)
        result = subprocess.run(
            [sys.executable, str(self.execution / "indexer.py"), "--rebuild", str(self.vault)],
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def tearDown(self):
        self.tmp.cleanup()

    def search(self, *args):
        env = os.environ.copy()
        env["SECOND_BRAIN_DIR"] = str(self.vault)
        return subprocess.run(
            ["bash", str(self.execution / "search-fts.sh"), *args],
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )

    def test_default_search_excludes_generated_catalogs_and_readmes(self):
        result = self.search("exact", "gpu", "freeze", "--limit", "8", "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        paths = [row["path"] for row in json.loads(result.stdout)]
        self.assertEqual(paths[0], "brain/lessons/exact-gpu-hang.md")
        self.assertNotIn("INDEX.md", paths)
        self.assertNotIn("BOOT_INDEX.md", paths)
        self.assertNotIn("brain/references/README.md", paths)
        self.assertNotIn("relay/HISTORY.md", paths)

        explicit = self.search("index", "--limit", "8", "--format", "json", "--plane", "all", "--include-generated")
        self.assertEqual(explicit.returncode, 0, explicit.stderr)
        explicit_paths = [row["path"] for row in json.loads(explicit.stdout)]
        self.assertIn("INDEX.md", explicit_paths)
        self.assertIn("BOOT_INDEX.md", explicit_paths)
        explicit_readme = self.search("freeze", "--limit", "8", "--format", "json", "--plane", "all", "--include-readmes")
        self.assertIn("brain/references/README.md", [row["path"] for row in json.loads(explicit_readme.stdout)])

    def test_graph_hops_respect_curated_and_type_filters(self):
        (self.vault / "brain" / "decisions").mkdir()
        (self.vault / "brain" / "decisions" / "exact-neighbor.md").write_text(
            "# Exact Neighbor\nRelated to [[exact-gpu-hang]].\n"
        )
        subprocess.run(
            [sys.executable, str(self.execution / "indexer.py"), "--rebuild", self.vault],
            text=True,
            capture_output=True,
            env={**os.environ, "SECOND_BRAIN_DIR": str(self.vault)},
            check=True,
        )

        result = self.search(
            "exact",
            "gpu",
            "--hops",
            "1",
            "--type",
            "lesson",
            "--limit",
            "8",
            "--format",
            "json",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        paths = [row["path"] for row in json.loads(result.stdout)]
        self.assertEqual(paths, ["brain/lessons/exact-gpu-hang.md"])

    def test_relaxed_matches_are_globally_reranked_and_filler_is_dropped(self):
        result = self.search("fix", "electron", "freeze", "i915", "--limit", "8", "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)
        self.assertEqual(rows[0]["path"], "brain/lessons/exact-gpu-hang.md")
        self.assertEqual([row["path"] for row in rows].count("brain/lessons/weak-but-real.md"), 1)
        self.assertFalse(any(abs(float(row["score"])) < 1e-3 for row in rows))

    def test_explicit_strict_disables_relaxation_without_changing_default(self):
        default = self.search('UnknownSubject gpu', '--format', 'json')
        strict = self.search('UnknownSubject gpu', '--strict', '--format', 'json')
        self.assertTrue(json.loads(default.stdout))
        self.assertEqual(strict.returncode, 0, strict.stderr)
        self.assertEqual(json.loads(strict.stdout), [])
        known = self.search('exact gpu', '--strict', '--status', 'active', '--format', 'json')
        self.assertEqual([r['path'] for r in json.loads(known.stdout)],
                         ['brain/lessons/exact-gpu-hang.md'])
        plain = self.search('gpu', '--format', 'json')
        single = self.search('gpu', '--strict', '--format', 'json')
        self.assertEqual(json.loads(single.stdout), json.loads(plain.stdout))
        # Operators are literal data, never query syntax that can broaden strict.
        literal = self.search('gpu OR UnknownSubject', '--strict', '--format', 'json')
        self.assertEqual(json.loads(literal.stdout), [])

    def test_strict_graph_neighbors_must_match_all_terms_too(self):
        neighbor = self.vault / 'brain/lessons/neighbor.md'
        neighbor.write_text('# Neighbor\nRelated to [[exact-gpu-hang]].\nOnly gpu evidence.\n')
        subprocess.run([sys.executable, str(self.execution / 'indexer.py'), '--rebuild', str(self.vault)],
                       env={**os.environ, 'SECOND_BRAIN_DIR': str(self.vault)},
                       check=True, capture_output=True)
        proc = self.search('exact i915', '--strict', '--hops', '1', '--format', 'json')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([r['path'] for r in json.loads(proc.stdout)],
                         ['brain/lessons/exact-gpu-hang.md'])

    def test_search_preserves_status_and_type_filters(self):
        result = self.search("exact", "gpu", "--limit", "8", "--format", "json", "--status", "active")
        self.assertIn("brain/lessons/exact-gpu-hang.md", [row["path"] for row in json.loads(result.stdout)])


class ContextTests(unittest.TestCase):
    def test_context_pack_never_exceeds_requested_budget(self):
        original = context_module.get_project_capsule
        with mock.patch.object(
            context_module,
            "get_project_capsule",
            return_value="\n".join(f"line {i}" for i in range(5000)),
        ):
            output = context_module.assemble_context("psense", "hermes", max_tokens=100)
            self.addCleanup(setattr, context_module, "get_project_capsule", original)
            self.assertLessEqual(context_module.estimate_tokens(output), 100)

    def test_context_pack_hard_caps_extremely_small_budgets(self):
        original = context_module.get_project_capsule
        with mock.patch.object(
            context_module,
            "get_project_capsule",
            return_value="capsule content that cannot fit",
        ):
            self.addCleanup(setattr, context_module, "get_project_capsule", original)
            for budget in (0, 1, 10):
                output = context_module.assemble_context("psense", "hermes", max_tokens=budget)
                self.assertLessEqual(len(output), budget * 4)

    def test_future_dated_baton_is_not_fresh(self):
        future = datetime.now(timezone.utc) + timedelta(days=365)
        baton = (
            "# Baton: hermes\n"
            "- **Active Project**: psense\n"
            f"- **Last Updated**: {future.isoformat()}\n"
        )
        self.assertFalse(context_module.baton_is_usable(baton, "psense"))

    def test_context_pack_omits_mismatched_or_stale_baton(self):
        original = context_module.get_agent_baton
        with mock.patch.object(context_module, "get_agent_baton", return_value="""# Baton: hermes
- **Active Project**: secondbrain
- **Last Updated**: 2026-09-16T18:08:10Z
"""):
            with mock.patch.object(context_module, "get_scoped_knowledge", return_value=([], [])):
                with mock.patch.object(context_module, "get_project_capsule", return_value="# Project\n"):
                    self.addCleanup(setattr, context_module, "get_agent_baton", original)
                    output = context_module.assemble_context("psense", "hermes", max_tokens=200)
                    self.assertNotIn("Active Project", output)
                    self.assertIn("[STALE BATON OMITTED]", output)

    def test_context_pack_keeps_current_decision_and_flags_superseded_migration(self):
        with mock.patch.object(context_module, "get_agent_baton", return_value=""), \
             mock.patch.object(context_module, "get_project_capsule", return_value="# Project\n"):
            with mock.patch.object(
                context_module,
                "get_scoped_knowledge",
                return_value=(
                    [
                        {
                            "file": "brain/decisions/revert.md",
                            "title": "Revert to stable fan control",
                            "truth_state": "active",
                            "excerpt": "Use Predator Sense until sysfs fan writes work.",
                        }
                    ],
                    [
                        {
                            "file": "brain/decisions/migration.md",
                            "title": "Migrate to psense",
                            "truth_state": "superseded",
                            "excerpt": "Historical migration.",
                        }
                    ],
                ),
            ):
                output = context_module.assemble_context("psense", "hermes", max_tokens=300)
                self.assertIn("Revert to stable fan control", output)
                self.assertIn("Migrate to psense", output)
                self.assertIn("SUPERSEDED", output)


class CommitSafetyTests(unittest.TestCase):
    @staticmethod
    def make_empty_repo(vault: Path) -> None:
        shutil.copytree(EXECUTION_DIR, vault / "execution")
        (vault / "brain" / "lessons").mkdir(parents=True)
        (vault / "INDEX.md").write_text("# Index\n")
        (vault / "BOOT_INDEX.md").write_text("# Boot Index\n")
        subprocess.run(["git", "init", "-q"], cwd=vault, check=True)
        subprocess.run(
            ["git", "config", "user.name", "Second Brain Test"],
            cwd=vault,
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "secondbrain@example.invalid"],
            cwd=vault,
            check=True,
        )
        seed = vault / "seed.md"
        seed.write_text("seed\n")
        subprocess.run(["git", "add", str(seed)], cwd=vault, check=True)
        subprocess.run(["git", "commit", "-qm", "seed"], cwd=vault, check=True)
        seed.unlink()

    @classmethod
    def make_repo_with_staged_work(cls, vault: Path) -> Path:
        cls.make_empty_repo(vault)
        staged = vault / "brain" / "lessons" / "user-staged.md"
        staged.write_text("user-owned staged content\n")
        subprocess.run(["git", "add", str(staged)], cwd=vault, check=True)
        return staged

    def test_new_note_does_not_commit_preexisting_staged_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            staged = self.make_repo_with_staged_work(vault)
            staged_index = vault / "INDEX.md"
            staged_index.write_text(
                "# Index\n"
                "| Date | Lesson | Scope | Prevention |\n"
                "| --- | --- | --- | --- |\n"
                "| 2026-09-24 | [[user-staged-index]] | User | preserve staged index |\n"
            )
            subprocess.run(["git", "add", str(staged_index)], cwd=vault, check=True)
            staged_index_blob = subprocess.run(
                ["git", "show", ":INDEX.md"],
                cwd=vault,
                text=True,
                capture_output=True,
                check=True,
            ).stdout
            head_subject = subprocess.run(
                ["git", "log", "-1", "--format=%s"],
                cwd=vault,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()
            env = os.environ.copy()
            env["SECOND_BRAIN_DIR"] = str(vault)
            result = subprocess.run(
                [
                    "bash",
                    str(vault / "execution" / "new-note.sh"),
                    "lesson",
                    "isolated-note",
                    "--body",
                    "A concrete finding.",
                ],
                cwd=vault,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            committed_subject = subprocess.run(
                ["git", "log", "-1", "--format=%s"],
                cwd=vault,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()
            self.assertEqual(committed_subject, head_subject)
            committed_paths = subprocess.run(
                ["git", "show", "--name-only", "--format=", "HEAD"],
                cwd=vault,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.splitlines()
            self.assertNotIn(str(staged.relative_to(vault)), committed_paths)
            self.assertEqual(
                set(subprocess.run(
                    ["git", "diff", "--cached", "--name-only"],
                    cwd=vault,
                    text=True,
                    capture_output=True,
                    check=True,
                ).stdout.splitlines()),
                {"INDEX.md", str(staged.relative_to(vault))},
            )
            self.assertIn("deferred", result.stderr)
            self.assertTrue(
                (vault / "BOOT_INDEX.md")
                .read_text()
                .count(f"{date.today():%Y-%m-%d}-isolated-note")
            )
            self.assertEqual(
                subprocess.run(
                    ["git", "show", ":INDEX.md"],
                    cwd=vault,
                    text=True,
                    capture_output=True,
                    check=True,
                ).stdout,
                staged_index_blob,
            )
            created = (
                vault
                / "brain"
                / "lessons"
                / f"{date.today():%Y-%m-%d}-isolated-note.md"
            ).read_text()
            self.assertIn("verified: []", created)

    def test_new_note_ends_with_exactly_one_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_empty_repo(vault)
            env = os.environ.copy()
            env["SECOND_BRAIN_DIR"] = str(vault)
            result = subprocess.run(
                [
                    "bash",
                    str(vault / "execution" / "new-note.sh"),
                    "lesson",
                    "single-newline",
                    "--body",
                    "A concrete finding.",
                ],
                cwd=vault,
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            created = (
                vault
                / "brain"
                / "lessons"
                / f"{date.today():%Y-%m-%d}-single-newline.md"
            ).read_text()
            self.assertTrue(created.endswith("\n"))
            self.assertFalse(created.endswith("\n\n"))

    def test_auto_sync_does_not_commit_preexisting_staged_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            staged = self.make_repo_with_staged_work(vault)
            (vault / "execution" / "clean-vault.sh").write_text(
                "#!/usr/bin/env bash\nexit 0\n"
            )
            (vault / "execution" / "ci-validate.sh").write_text(
                "#!/usr/bin/env bash\nexit 0\n"
            )
            head_before = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=vault,
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip()
            result = subprocess.run(
                ["bash", str(vault / "execution" / "auto-sync.sh")],
                cwd=vault,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("staged work", result.stdout)
            self.assertEqual(
                subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=vault,
                    text=True,
                    capture_output=True,
                    check=True,
                ).stdout.strip(),
                head_before,
            )
            self.assertIn(
                str(staged.relative_to(vault)),
                subprocess.run(
                    ["git", "diff", "--cached", "--name-only"],
                    cwd=vault,
                    text=True,
                    capture_output=True,
                    check=True,
                ).stdout.splitlines(),
            )

    def test_auto_sync_does_not_commit_when_validation_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_empty_repo(vault)
            (vault / "execution" / "ci-validate.sh").write_text(
                "#!/usr/bin/env bash\n"
                "printf 'validation failed\\n' >&2\n"
                "exit 2\n"
            )
            result = subprocess.run(
                ["bash", str(vault / "execution" / "auto-sync.sh")],
                cwd=vault,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("validation failed", result.stderr)
            self.assertTrue(
                subprocess.run(
                    ["git", "status", "--porcelain"],
                    cwd=vault,
                    text=True,
                    capture_output=True,
                    check=True,
                ).stdout.strip()
            )

    def test_auto_sync_commits_when_validation_only_warns(self):
        """A WARN (exit 1) must NOT block the auto-commit.

        Regression test for the 2026-09-24 -> 2026-09-30 outage: auto-sync
        used bare `if ! ci-validate.sh`, which is true for both WARN(1) and
        FAIL(2). 997 advisory edge-schema warnings therefore wedged the
        10-minute safety net for 6 days and 172 consecutive runs. Only a
        genuine FAIL(2) may block the commit.
        """
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_empty_repo(vault)
            (vault / "execution" / "ci-validate.sh").write_text(
                "#!/usr/bin/env bash\n"
                "printf 'advisory warning: something is noisy\\n' >&2\n"
                "exit 1\n"
            )
            (vault / "note.md").write_text("something worth keeping\n")
            result = subprocess.run(
                ["bash", str(vault / "execution" / "auto-sync.sh")],
                cwd=vault,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(
                "note.md",
                subprocess.run(
                    ["git", "show", "--name-only", "--format=", "HEAD"],
                    cwd=vault,
                    text=True,
                    capture_output=True,
                    check=True,
                ).stdout,
            )


class OrphanDetectionRegexTests(unittest.TestCase):
    """A regex metacharacter in a filename must not fail orphan detection.

    ci-validate.sh interpolated each note's bare filename into an rg REGEX.
    A name like `c++-notes.md` made the pattern invalid; rg exited non-zero,
    2>/dev/null hid the error, `! rg` then evaluated true and the note was
    reported as an orphan. Orphan detection is a FAIL-level check, so one such
    filename would block every commit and the 10-minute auto-commit timer,
    permanently.

    Latent for months: no note in brain/ currently has a metacharacter in its
    name, which is exactly why nothing caught it.
    """

    VAULT = Path(__file__).resolve().parent.parent
    CI = VAULT / "execution" / "ci-validate.sh"

    def _orphan_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(self.VAULT / "execution", root / "execution",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            for d in ("context", "directives", "skills", "areas"):
                (root / d).mkdir()
            notes = root / "brain" / "notes"
            notes.mkdir(parents=True)
            # The awkward name, WITH a real inbound link written literally.
            (notes / "c++-notes.md").write_text(
                "---\ntype: Concept\nwiki_key: cx\ntruth_state: current\n---\n\n# note\n",
                encoding="utf-8")
            (notes / "plain.md").write_text(
                "---\ntype: Concept\nwiki_key: plain\ntruth_state: current\n"
                "---\n\nsee [[c++-notes]] here\n", encoding="utf-8")
            result = subprocess.run(
                ["bash", str(root / "execution" / "ci-validate.sh")],
                cwd=root, text=True, capture_output=True, check=False,
                env={**os.environ, "SECOND_BRAIN_DIR": str(root)},
            )
            return result

    def test_metachar_filename_with_inbound_link_is_not_an_orphan(self):
        result = self._orphan_report()
        out = result.stdout + result.stderr
        # Scope to the orphan section: the same filename legitimately appears
        # in the island and stub checks, which are unrelated to this bug.
        m = re.search(r"2\. Orphan Detection\.\.\.(.*?)\n3\.", out, re.DOTALL)
        self.assertIsNotNone(m, f"no orphan section in output:\n{out}")
        section = m.group(1)
        self.assertNotIn("c++-notes.md", section,
                         "a note linked via [[c++-notes]] was reported as an "
                         "orphan; the filename is being treated as a regex.\n" + section)


class NewNoteSlugGuardTests(unittest.TestCase):
    """`sb note` must not be able to write outside its category directory.

    The guard has now failed twice:
      1. 2026-09-27 - unparsed note prose became a 4-level empty directory tree
         named after the note's H1, with prose slashes as path separators.
      2. 2026-09-30 - a character blacklist was bypassed by `sb note a/b`,
         creating brain/notes/a/b.md.

    The durable lesson is that a character blacklist is not the invariant. The
    invariant is that the resolved destination stays inside the vault, so the
    tests here assert the OUTCOME (nothing created outside, nothing created
    with a nested path) rather than the exact rejection message.
    """

    VAULT = Path(__file__).resolve().parent.parent
    NEW_NOTE = VAULT / "execution" / "new-note.sh"

    def _try(self, slug, tmp):
        env = {**os.environ, "SECOND_BRAIN_DIR": str(tmp)}
        return subprocess.run(
            ["bash", str(self.NEW_NOTE), "note", slug],
            cwd=tmp, text=True, capture_output=True, check=False, env=env,
        )

    def test_traversal_and_nested_slugs_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "brain" / "notes").mkdir(parents=True)
            for slug in ("../../../../tmp/pwned", "a/b", "./x", "..", "a..b",
                         "x[y]", "foo;rm", "with space", "# heading"):
                result = self._try(slug, root)
                self.assertNotEqual(
                    result.returncode, 0,
                    f"slug {slug!r} was accepted:\n{result.stdout}{result.stderr}",
                )
            # Nothing may have been created anywhere under the vault.
            created = [p for p in root.rglob("*.md")]
            self.assertEqual(created, [],
                             f"refused slugs still created files: {created}")
            # And crucially, no nested subdirectory under a category dir.
            nested = [p for p in (root / "brain").rglob("*") if p.is_dir()
                      and p.name != "notes"]
            self.assertEqual(nested, [],
                             f"refused slugs still created directories: {nested}")

    def test_legitimate_slug_still_works(self):
        """Guard the opposite failure: the fix must not neuter note creation."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "brain" / "lessons").mkdir(parents=True)
            subprocess.run(["git", "init", "-q"], cwd=root, check=False,
                           capture_output=True)
            # new-note.sh writes a [[INDEX]] link and auto-commits, so the
            # fixture needs the files it references.
            (root / "INDEX.md").write_text("# Index\n", encoding="utf-8")
            (root / "BOOT_INDEX.md").write_text("# Boot\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=root, check=False,
                           capture_output=True)
            subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                            "commit", "-qm", "base"], cwd=root, check=False,
                           capture_output=True)
            result = subprocess.run(
                ["bash", str(self.NEW_NOTE), "lesson", "a-perfectly-fine-slug"],
                cwd=root, text=True, capture_output=True, check=False,
                env={**os.environ, "SECOND_BRAIN_DIR": str(root)},
            )
            self.assertEqual(result.returncode, 0,
                             f"valid slug rejected:\n{result.stdout}{result.stderr}")
            made = list((root / "brain" / "lessons").glob("*a-perfectly-fine-slug*"))
            self.assertTrue(made, "no note was created for a valid slug")


class CleanVaultDryRunTests(unittest.TestCase):
    """`clean-vault.sh --dry-run` must not touch the working tree.

    Found 2026-09-30 by an audit that could only read code: the shell passed
    the literal string "true" but the Python compared against "True", so the
    flag never took effect. `--dry-run` deleted 0-byte ghost files and
    rewrote duplicate project capsules into symlinks, while printing the same
    "[CLEAN] Removing ..." lines a real run prints. `--dry-run` is the only
    preview this tool offers for a step that deletes files, so a silently
    destructive preview is worse than none.

    Regression test: a dry run must leave a tree containing a duplicate pair
    and a 0-byte file byte-for-byte unchanged, and must announce what it
    WOULD do.
    """

    VAULT = Path(__file__).resolve().parent.parent

    def _fixture(self):
        tmp = tempfile.mkdtemp()
        root = Path(tmp)
        (root / "execution").mkdir()
        (root / "context" / "projects").mkdir(parents=True)
        (root / "brain" / "lessons").mkdir(parents=True)
        for name in ("clean-vault.sh", "clean-vault-body.sh", "vault-locked.py", "indexer.py", "frontmatter.py"):
            src = self.VAULT / "execution" / name
            if src.is_file():
                (root / "execution" / name).write_text(
                    src.read_text(encoding="utf-8"), encoding="utf-8"
                )
        (root / "context" / "projects" / "dup-a.md").write_text("same content\n")
        (root / "context" / "projects" / "dup-b.md").write_text("same content\n")
        (root / "brain" / "lessons" / "ghost.md").write_text("")
        return tmp, root

    def test_dry_run_leaves_tree_untouched(self):
        tmp, root = self._fixture()
        self.addCleanup(shutil.rmtree, tmp, True)
        dup_b = root / "context" / "projects" / "dup-b.md"
        ghost = root / "brain" / "lessons" / "ghost.md"
        before = {p: (p.is_symlink(), p.read_bytes() if p.is_file() else None)
                  for p in (dup_b, ghost)}

        result = subprocess.run(
            ["bash", str(root / "execution" / "clean-vault.sh"), "--dry-run"],
            cwd=root, text=True, capture_output=True, check=False,
            env={**os.environ, "SECOND_BRAIN_DIR": str(root)},
        )
        for path, (was_link, was_bytes) in before.items():
            self.assertTrue(path.exists(), f"--dry-run deleted {path.name}")
            self.assertEqual(path.is_symlink(), was_link,
                             f"--dry-run rewrote {path.name} as a symlink")
            if not was_link:
                self.assertEqual(path.read_bytes(), was_bytes,
                                 f"--dry-run modified {path.name}")
        self.assertIn("[DRY-RUN]", result.stdout)
        self.assertNotIn("[CLEAN] Removing", result.stdout,
                         "dry run reported a real deletion as [CLEAN]")

    def test_real_run_still_deduplicates_and_purges(self):
        """Guard the opposite failure: fixing the flag must not neuter it."""
        tmp, root = self._fixture()
        self.addCleanup(shutil.rmtree, tmp, True)
        subprocess.run(
            ["bash", str(root / "execution" / "clean-vault.sh")],
            cwd=root, text=True, capture_output=True, check=False,
            env={**os.environ, "SECOND_BRAIN_DIR": str(root)},
        )
        self.assertTrue((root / "brain" / "lessons" / "ghost.md").exists() is False)
        self.assertTrue((root / "context" / "projects" / "dup-b.md").is_symlink())


class GraphGateTests(unittest.TestCase):
    """ci-validate.sh check 9b must actually be able to FAIL.

    graph-health.py was written and left ungated (zero references from
    ci-validate.sh), then wired in. The first wiring was itself a no-op:
    `GH_OUT=$(... graph-health.py ...)` under `set -e` aborts the whole
    script the moment the command exits non-zero, so GH_RC was never
    assigned and a FAIL-level structural finding still produced exit 0.
    Caught by mutation testing: the gate printed nothing and passed anyway.

    These tests pin the wiring so that class of bug cannot come back.
    """

    VAULT = Path(__file__).resolve().parent.parent
    CI = VAULT / "execution" / "ci-validate.sh"

    def _run_with_graph_health(self, replacement_body, graph_runtime=None):
        """Copy the vault scripts to a temp dir, swap graph-health.py, run ci-validate."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Copy the whole execution/ dir: ci-validate delegates to several
            # sibling scripts, so a partial copy aborts long before check 9b.
            shutil.copytree(self.VAULT / "execution", root / "execution",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            # Stub only graph-health.py: its exit code is what the gate keys on.
            stub = root / "execution" / "graph-health.py"
            stub.write_text(replacement_body, encoding="utf-8")
            # Minimal brain dir so the earlier checks do not abort first.
            (root / "brain" / "lessons").mkdir(parents=True)
            result = subprocess.run(
                ["bash", str(root / "execution" / "ci-validate.sh")],
                cwd=root, text=True, capture_output=True, check=False,
                # ci-validate resolves its vault from SECOND_BRAIN_DIR, so the
                # temp copy (with the stubbed graph-health.py) is what runs.
                env={**os.environ, "SECOND_BRAIN_DIR": str(root),
                     # The temp vault has no .venv, so point the networkx
                     # probe at the real interpreter; otherwise check 9b
                     # reports "networkx unavailable" and skips the gate.
                     "SB_GRAPH_HEALTH_PY": graph_runtime or sys.executable},
            )
            return result

    def test_graph_gate_blocks_on_fail_level_finding(self):
        result = self._run_with_graph_health(
            "import sys\n"
            "print('FINDINGS')\n"
            "print('  [FAIL] simulated stranded notes')\n"
            "print('         detail')\n"
            "sys.exit(1)\n"
        )
        self.assertEqual(
            result.returncode, 2,
            "ci-validate must exit 2 when graph-health reports a FAIL finding.\n"
            f"stdout:\n{result.stdout[-2000:]}\nstderr:\n{result.stderr[-1000:]}",
        )
        self.assertIn("graph-health", (result.stdout + result.stderr).lower())

    def test_graph_gate_blocks_missing_runtime_without_fallback(self):
        result = self._run_with_graph_health(
            "print('  [OK] must not run')\n", '/nonexistent/sb-python')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('graph structure NOT checked', result.stdout)
        self.assertIn('=== Summary ===', result.stdout)
        self.assertNotIn('must not run', result.stdout)

    def test_graph_gate_blocks_missing_networkx_without_fallback(self):
        # A fresh no-site-packages environment gives a real ImportError even
        # when the host interpreter has networkx. No host installs removed.
        import venv
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / 'isolated'
            venv.EnvBuilder(with_pip=False).create(runtime)
            result = self._run_with_graph_health(
                "print('  [OK] must not run')\n", str(runtime / 'bin/python'))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('graph structure NOT checked', result.stdout)
        self.assertIn('=== Summary ===', result.stdout)
        self.assertNotIn('must not run', result.stdout)

    def test_graph_gate_crash_without_markers_still_reaches_error_summary(self):
        result = self._run_with_graph_health(
            "raise RuntimeError('simulated audit crash')\n")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('graph-health did not complete successfully', result.stdout)
        self.assertIn('simulated audit crash', result.stdout)
        self.assertIn('=== Summary ===', result.stdout)

    def test_graph_gate_long_output_does_not_abort_pipeline(self):
        result = self._run_with_graph_health(
            "for i in range(3000): print('  [OK] simulated clean output', i)\n")
        self.assertIn(result.returncode, (0, 1), result.stdout + result.stderr)
        self.assertEqual(result.stdout.count('simulated clean output'), 8)
        self.assertIn('=== Summary ===', result.stdout)

    def test_graph_gate_passes_when_no_fail_finding(self):
        result = self._run_with_graph_health(
            "import sys\n"
            "print('FINDINGS')\n"
            "print('  [OK] no FAIL-level structural findings')\n"
            "sys.exit(0)\n"
        )
        # Exit may be 0 (clean) or 1 (advisory warnings from other checks on a
        # stub vault), but never 2 -- a stub that reports no FAIL must not block.
        self.assertNotEqual(
            result.returncode, 2,
            f"ci-validate blocked on a graph-health run that reported no FAIL.\n{result.stdout[-2000:]}",
        )


class CompilerTests(unittest.TestCase):
    def test_boot_index_reports_curated_and_superseded_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            (vault / "brain" / "decisions").mkdir(parents=True)
            (vault / "brain" / "lessons").mkdir()
            note = vault / "brain" / "decisions" / "current.md"
            note.write_text("""---
type: DecisionRecord
title: "Current"
truth_state: current
tags: [general]
---
# Current
""")
            (vault / "brain" / "decisions" / "old.md").write_text("""---
type: DecisionRecord
title: "Old"
truth_state: superseded
tags: [general]
---
# Old
""")
            result = subprocess.run(
                [sys.executable, str(EXECUTION_DIR / "compile-index.py"), "--vault", str(vault)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            output = (vault / "BOOT_INDEX.md").read_text()
            self.assertIn("Total Records**: 2", output)
            self.assertIn("Current**: 1 | **Superseded**: 1", output)


if __name__ == "__main__":
    unittest.main()
