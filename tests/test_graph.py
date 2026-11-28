"""Regression tests for Second Brain graph integrity."""

import importlib.util
import shutil
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXECUTION_DIR = REPO_ROOT / "execution"


def load_script_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GraphIntegrityTests(unittest.TestCase):
    def make_vault(self, root: Path) -> None:
        (root / "brain" / "notes").mkdir(parents=True)
        (root / "brain" / "lessons").mkdir(parents=True)
        (root / "context").mkdir()
        (root / "INDEX.md").write_text("# Index\n")
        (root / "BOOT_INDEX.md").write_text("# Boot Index\n")
        (root / "brain" / "notes" / "target.md").write_text(
            """---
type: Concept
title: "Target"
wiki_key: target
truth_state: current
---
# Target
"""
        )
        (root / "brain" / "notes" / "source.md").write_text(
            """---
type: Concept
title: "Source"
wiki_key: source
truth_state: current
links:
  - target: brain/notes/target.md
    rel: references
---
# Source
[[target]] [[wikilink]] [[brain/notes/...]]
"""
        )
        (root / "brain" / "notes" / "orphan.md").write_text(
            """---
type: Concept
title: "Orphan"
wiki_key: orphan
truth_state: current
---
# Orphan
"""
        )
        (root / "brain" / "lessons" / "README.md").write_text(
            """# Lessons template

Use `[[real-note]]` for a real relationship; `[[...]]` is a placeholder.
"""
        )
        (root / "context" / "procedural.md").write_text(
            """---
title: "Procedural"
---
# Procedural
"""
        )

    def rebuild(self, vault: Path) -> sqlite3.Connection:
        env = os.environ.copy()
        env["SECOND_BRAIN_DIR"] = str(vault)
        result = subprocess.run(
            [
                sys.executable,
                str(EXECUTION_DIR / "indexer.py"),
                "--rebuild",
                str(vault),
            ],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return sqlite3.connect(vault / ".secondbrain" / "vault.fts5.db")

    def test_indexer_drops_template_and_non_markdown_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            conn = self.rebuild(vault)
            rows = conn.execute(
                "SELECT target_path, rel, source_id FROM edges WHERE source_path = ? ORDER BY rel, target_path",
                ("brain/notes/source.md",),
            ).fetchall()
            self.assertEqual(
                rows,
                [
                    ("brain/notes/target.md", "references", None),
                    ("brain/notes/target.md", "wikilink", None),
                ],
            )
            conn.close()

    def test_add_edge_accepts_relative_note_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    "source",
                    "references",
                    "target",
                    "source",
                    "1.0",
                ],
                cwd=vault,
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(
                'target: "brain/notes/target.md"',
                (vault / "brain" / "notes" / "source.md").read_text(encoding="utf-8"),
            )

    def test_add_edge_rejects_note_outside_vault_without_modifying_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            vault = parent / "vault"
            vault.mkdir()
            self.make_vault(vault)
            outside = parent / "outside.md"
            outside.write_text(
                "---\ntype: Concept\ntitle: Outside\nwiki_key: outside\ntruth_state: current\nlinks: []\n---\n# Outside\n",
                encoding="utf-8",
            )
            before = outside.read_text(encoding="utf-8")
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(outside),
                    "references",
                    "target",
                    "source",
                    "1.0",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(outside.read_text(encoding="utf-8"), before)

    def test_indexer_ignores_markdown_symlink_outside_vault(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            vault = parent / "vault"
            vault.mkdir()
            self.make_vault(vault)
            outside = parent / "outside.md"
            outside.write_text(
                "---\ntype: Concept\ntitle: Outside\nwiki_key: outside\ntruth_state: current\n---\n# Outside\n",
                encoding="utf-8",
            )
            (vault / "brain" / "notes" / "linked-outside.md").symlink_to(outside)
            conn = self.rebuild(vault)
            paths = {row[0] for row in conn.execute("SELECT path FROM nodes")}
            self.assertNotIn("brain/notes/linked-outside.md", paths)
            self.assertNotIn(str(outside), paths)
            conn.close()

    def test_indexer_incremental_upsert_rejects_markdown_symlink_outside_vault(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            vault = parent / "vault"
            vault.mkdir()
            self.make_vault(vault)
            outside = parent / "outside.md"
            outside.write_text(
                "---\ntype: Concept\ntitle: Outside\nwiki_key: outside\ntruth_state: current\n---\n# Outside\n",
                encoding="utf-8",
            )
            linked = vault / "brain" / "notes" / "linked-outside.md"
            linked.symlink_to(outside)
            self.rebuild(vault).close()
            result = subprocess.run(
                [
                    sys.executable,
                    str(EXECUTION_DIR / "indexer.py"),
                    "--upsert",
                    str(linked),
                    str(vault),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with sqlite3.connect(vault / ".secondbrain" / "vault.fts5.db") as conn:
                self.assertEqual(
                    conn.execute(
                        "SELECT count(*) FROM nodes WHERE path = ?",
                        ("brain/notes/linked-outside.md",),
                    ).fetchone()[0],
                    0,
                )

    def test_indexer_drops_edges_to_excluded_sources_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "sources").mkdir()
            (vault / "sources" / "imported.md").write_text("# Imported source\n")
            (vault / "brain" / "notes" / "source-link.md").write_text(
                """---
type: Concept
title: "Source link"
wiki_key: source-link
truth_state: current
links:
  - target: sources/imported.md
    rel: references
---
# Source link
"""
            )
            conn = self.rebuild(vault)
            rows = conn.execute(
                "SELECT target_path FROM edges WHERE source_path = ?",
                ("brain/notes/source-link.md",),
            ).fetchall()
            self.assertEqual(rows, [])
            self.assertNotIn(
                "sources/imported.md",
                {row[0] for row in conn.execute("SELECT path FROM nodes")},
            )
            conn.close()

    def test_resolver_does_not_use_broad_substring_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "unrelated-needle.md").write_text(
                "# Unrelated needle\n"
            )
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "resolve-wikilink.sh"),
                    "needle",
                    str(vault / "brain"),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), "")

    def test_resolver_honors_explicit_vault_argument(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "resolve-wikilink.sh"),
                    "target",
                    str(vault / "brain"),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                Path(result.stdout.strip()).resolve(),
                (vault / "brain" / "notes" / "target.md").resolve(),
            )

    def test_resolver_resolves_vault_relative_directory_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "resolve-wikilink.sh"),
                    "brain/notes/target.md",
                    str(vault / "brain"),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                Path(result.stdout.strip()).resolve(),
                (vault / "brain" / "notes" / "target.md").resolve(),
            )

    def test_resolver_rejects_paths_outside_the_vault(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            vault = parent / "vault"
            vault.mkdir()
            self.make_vault(vault)
            (vault / "brain" / "outside.md").write_text("# Outside\n")
            (parent / "outside.md").write_text("# Outside vault\n")
            (vault / "brain" / "linked-outside.md").symlink_to(parent / "outside.md")
            for target in ("../outside.md", str(parent / "outside.md"), "brain/linked-outside"):
                with self.subTest(target=target):
                    result = subprocess.run(
                        [
                            "bash",
                            str(EXECUTION_DIR / "resolve-wikilink.sh"),
                            target,
                            str(vault / "brain"),
                        ],
                        text=True,
                        capture_output=True,
                        check=False,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout.strip(), "")

    def test_resolver_keeps_directory_qualified_links_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "unrelated").mkdir(parents=True)
            (vault / "brain" / "notes" / "unrelated" / "missing-target.md").write_text(
                "# Wrong target\n"
            )
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "resolve-wikilink.sh"),
                    "brain/notes/missing-target.md",
                    str(vault / "brain"),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), "")

    def test_ci_rejects_unresolved_graph_edges_and_institutional_islands(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "bad-link.md").write_text(
                """---
type: Concept
title: "Bad Link"
wiki_key: bad-link
truth_state: current
---
# Bad Link
"""
            )
            conn = self.rebuild(vault)
            conn.execute(
                "INSERT INTO edges(source_path, target_path, rel, source_id, confidence) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    "brain/notes/bad-link.md",
                    "brain/notes/missing-target.md",
                    "references",
                    "test",
                    1.0,
                ),
            )
            conn.execute(
                "INSERT INTO edges(source_path, target_path, rel, source_id, confidence) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    "brain/notes/missing-source.md",
                    "brain/notes/target.md",
                    "references",
                    "test",
                    1.0,
                ),
            )
            conn.commit()
            conn.close()
            # Remove fixture-only body links so the CI test isolates the
            # indexed-edge gate from the ordinary broken-link validator.
            (vault / "brain" / "notes" / "source.md").write_text(
                """---
type: Concept
title: "Source"
wiki_key: source
truth_state: current
links:
  - target: brain/notes/target.md
    rel: references
---
# Source
"""
            )
            env = os.environ.copy()
            env["SECOND_BRAIN_DIR"] = str(vault)
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "ci-validate.sh")],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertIn("Graph Integrity", result.stdout)
            self.assertIn("unresolved graph edge", result.stdout)
            self.assertIn("missing-source.md", result.stdout)
            self.assertIn("institutional island", result.stdout)

    def test_indexer_schema_has_edge_foreign_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            conn = self.rebuild(vault)
            self.assertEqual(
                conn.execute("PRAGMA foreign_key_list(edges)").fetchall(),
                [
                    (0, 0, "nodes", "target_path", "path", "NO ACTION", "NO ACTION", "NONE"),
                    (1, 0, "nodes", "source_path", "path", "NO ACTION", "NO ACTION", "NONE"),
                ],
            )
            conn.close()

    def test_indexer_migrates_existing_edge_table_to_foreign_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            db = vault / ".secondbrain" / "vault.fts5.db"
            db.parent.mkdir()
            with sqlite3.connect(db) as conn:
                conn.executescript(
                    """
                    CREATE TABLE nodes (
                        path TEXT PRIMARY KEY, title TEXT, type TEXT,
                        truth_state TEXT, stale_after TEXT, plane TEXT, mtime REAL
                    );
                    CREATE TABLE edges (
                        source_path TEXT, target_path TEXT, rel TEXT,
                        source_id TEXT, confidence REAL,
                        PRIMARY KEY (source_path, target_path, rel)
                    );
                    INSERT INTO nodes(path, title) VALUES
                        ('brain/notes/target.md', 'Target'),
                        ('brain/notes/other.md', 'Other');
                    INSERT INTO edges VALUES
                        ('brain/notes/other.md', 'brain/notes/target.md', 'references', 'legacy', 1.0);
                    """
                )
            result = subprocess.run(
                [
                    sys.executable,
                    str(EXECUTION_DIR / "indexer.py"),
                    "--upsert",
                    str(vault / "brain" / "notes" / "target.md"),
                    str(vault),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with sqlite3.connect(db) as conn:
                self.assertEqual(len(conn.execute("PRAGMA foreign_key_list(edges)").fetchall()), 2)
                self.assertEqual(
                    conn.execute("SELECT valid_from FROM edges WHERE rel = 'references'").fetchone()[0],
                    None,
                )
                self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertEqual(
                    conn.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'edges__fk_migration'"
                    ).fetchone(),
                    None,
                )

    def test_indexer_delete_removes_edges_before_parent_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            self.rebuild(vault).close()
            result = subprocess.run(
                [
                    sys.executable,
                    str(EXECUTION_DIR / "indexer.py"),
                    "--delete",
                    "brain/notes/target.md",
                    str(vault),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with sqlite3.connect(vault / ".secondbrain" / "vault.fts5.db") as conn:
                self.assertEqual(
                    conn.execute(
                        "SELECT count(*) FROM edges WHERE target_path = ?",
                        ("brain/notes/target.md",),
                    ).fetchone()[0],
                    0,
                )

    def test_indexer_upsert_preserves_incoming_edges_when_node_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            self.rebuild(vault).close()
            target = vault / "brain" / "notes" / "target.md"
            target.write_text(target.read_text(encoding="utf-8") + "\nUpdated title context.\n")
            result = subprocess.run(
                [
                    sys.executable,
                    str(EXECUTION_DIR / "indexer.py"),
                    "--upsert",
                    str(target),
                    str(vault),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with sqlite3.connect(vault / ".secondbrain" / "vault.fts5.db") as conn:
                self.assertEqual(
                    conn.execute(
                        "SELECT count(*) FROM edges WHERE target_path = ?",
                        ("brain/notes/target.md",),
                    ).fetchone()[0],
                    2,
                )

    def test_add_edge_persists_documented_source_id_and_validates_confidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            subprocess.run(["git", "init", "-q", str(vault)], check=True)
            source = vault / "brain" / "notes" / "source.md"
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "target",
                    "test-source",
                    "0.75",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            content = source.read_text(encoding="utf-8")
            self.assertIn("source_id: \"test-source\"", content)
            self.assertIn('valid_from: "', content)
            self.assertIn('target: "brain/notes/target.md"', content)
            self.assertIn("confidence: 0.75", content)

            invalid = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "target",
                    "test-source",
                    "1.5",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn("confidence", invalid.stderr.lower())

    def test_add_edge_writes_target_in_canonical_form(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            subprocess.run(["git", "init", "-q", str(vault)], check=True)
            source = vault / "brain" / "notes" / "source.md"
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "target.md",
                    "id",
                    "1.0",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            content = source.read_text(encoding="utf-8")
            self.assertIn("target: \"brain/notes/target.md\"", content)
            self.assertNotIn("target: target.md", content)

    def test_add_edge_rejects_empty_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(vault / "brain" / "notes" / "source.md"),
                    "references",
                    "[[]]",
                    "source",
                    "1.0",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)

    def test_add_edge_rejects_missing_target_without_modifying_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            subprocess.run(["git", "init", "-q", str(vault)], check=True)
            source = vault / "brain" / "notes" / "source.md"
            before = source.read_text(encoding="utf-8")
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "missing-target",
                    "source",
                    "1.0",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(source.read_text(encoding="utf-8"), before)

    def test_add_edge_rejects_target_that_is_not_a_single_wikilink_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            source = vault / "brain" / "notes" / "source.md"
            before = source.read_text(encoding="utf-8")
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "target: value",
                    "source",
                    "1.0",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(source.read_text(encoding="utf-8"), before)

    def test_add_edge_rejects_yaml_injection_without_modifying_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            subprocess.run(["git", "init", "-q", str(vault)], check=True)
            source = vault / "brain" / "notes" / "source.md"
            before = source.read_text(encoding="utf-8")
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "bad\n    rel: supersedes",
                    "id\n  type: evil",
                    "0.5",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(source.read_text(encoding="utf-8"), before)

    def test_add_edge_escapes_backslashes_in_yaml_scalars(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            subprocess.run(["git", "init", "-q", str(vault)], check=True)
            source = vault / "brain" / "notes" / "source.md"
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "target",
                    r"raw\2026",
                    "0.5",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(r'source_id: "raw\\2026"', source.read_text(encoding="utf-8"))

    def test_add_edge_reports_failed_automatic_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            subprocess.run(["git", "init", "-q", str(vault)], check=True)
            subprocess.run(
                ["git", "-C", str(vault), "config", "user.name", "Test User"],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(vault), "config", "user.email", "test@example.invalid"],
                check=True,
            )
            hook = vault / ".git" / "hooks" / "pre-commit"
            hook.write_text("#!/bin/sh\nexit 42\n", encoding="utf-8")
            hook.chmod(0o755)
            source = vault / "brain" / "notes" / "source.md"
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "target",
                    "test-source",
                    "0.75",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("Automatically committed", result.stdout)
            staged = subprocess.run(
                ["git", "-C", str(vault), "diff", "--cached", "--name-only"],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(staged.stdout.splitlines(), ["brain/notes/source.md"])

    def test_add_edge_preserves_preexisting_staging_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            subprocess.run(["git", "init", "-q", str(vault)], check=True)
            subprocess.run(
                ["git", "-C", str(vault), "config", "user.name", "Test User"], check=True
            )
            subprocess.run(
                ["git", "-C", str(vault), "config", "user.email", "test@example.invalid"],
                check=True,
            )
            protected = vault / "protected.txt"
            protected.write_text("must remain staged\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(vault), "add", protected.name], check=True)
            source = vault / "brain" / "notes" / "source.md"
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "add-edge.sh"),
                    str(source),
                    "references",
                    "target",
                    "test-source",
                    "0.75",
                ],
                env={**os.environ, "SECOND_BRAIN_DIR": str(vault)},
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            staged = subprocess.run(
                ["git", "-C", str(vault), "diff", "--cached", "--name-only"],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertIn("protected.txt", staged.stdout.splitlines())
            self.assertIn("deferred", result.stdout.lower() + result.stderr.lower())
            log = subprocess.run(
                ["git", "-C", str(vault), "log", "--oneline"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(log.returncode, 128, log.stderr)
            self.assertEqual(log.stdout.strip(), "")

    def test_indexer_preserves_edge_provenance_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            source = vault / "brain" / "notes" / "source.md"
            source.write_text(
                source.read_text(encoding="utf-8").replace(
                    "    rel: references\n",
                    "    rel: references\n    source_id: typed-source\n    valid_from: 2026-09-25\n    confidence: 0.65\n",
                ),
                encoding="utf-8",
            )
            conn = self.rebuild(vault)
            row = conn.execute(
                "SELECT source_id, valid_from, confidence FROM edges WHERE source_path = ? AND target_path = ? AND rel = ?",
                ("brain/notes/source.md", "brain/notes/target.md", "references"),
            ).fetchone()
            self.assertEqual(row, ("typed-source", "2026-09-25", 0.65))
            conn.close()

    def test_audit_edges_rejects_null_and_anchor_source_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "source.md").unlink()
            (vault / "brain" / "notes" / "orphan.md").unlink()
            policy = vault / "brain" / "notes" / "policy.md"
            policy.write_text(
                """---
type: Concept
title: "Policy"
wiki_key: policy
truth_state: current
links:
  - target: target
    rel: references
    source_id: null
    valid_from: 2026-09-25
    confidence: 0.5
  - target: target
    rel: references
    source_id: &anchor id
    valid_from: 2026-09-25
    confidence: 0.5
---
# Policy
""",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "audit-edges.sh"), str(vault / "brain")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("source_id", result.stdout)
            self.assertIn("null", result.stdout)
            self.assertIn("anchor", result.stdout)

    def test_audit_edges_rejects_duplicate_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "source.md").unlink()
            (vault / "brain" / "notes" / "orphan.md").unlink()
            policy = vault / "brain" / "notes" / "policy.md"
            policy.write_text(
                """---
type: Concept
title: "Policy"
wiki_key: policy
truth_state: current
links:
  - target: target
    rel: references
    source_id: real
    valid_from: 2026-09-25
    confidence: 0.5
  - target: target
    rel: references
    source_id: real
    valid_from: 2026-09-25
    confidence: 0.5
---
# Policy
""",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "audit-edges.sh"), str(vault / "brain")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("duplicate edge", result.stdout)

    def test_audit_edges_rejects_invalid_or_expired_valid_until(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "source.md").unlink()
            (vault / "brain" / "notes" / "orphan.md").unlink()
            policy = vault / "brain" / "notes" / "policy.md"
            policy.write_text(
                """---
type: Concept
title: "Policy"
wiki_key: policy
truth_state: current
links:
  - target: target
    rel: references
    source_id: real
    valid_from: 2020-01-01
    valid_until: 2020-01-02
    confidence: 0.5
---
# Policy
""",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "audit-edges.sh"), str(vault / "brain")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("valid_until", result.stdout)

    def test_audit_edges_accepts_context_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "source.md").unlink()
            (vault / "brain" / "notes" / "orphan.md").unlink()
            policy = vault / "brain" / "notes" / "policy.md"
            policy.write_text(
                """---
type: Concept
title: "Policy"
wiki_key: policy
truth_state: current
links:
  - target: context/procedural.md
    rel: references
    source_id: real
    valid_from: 2026-09-25
    confidence: 0.5
---
# Policy
""",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "audit-edges.sh"), str(vault / "brain")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_audit_edges_rejects_qualified_target_with_wrong_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "source.md").unlink()
            (vault / "brain" / "notes" / "orphan.md").unlink()
            (vault / "brain" / "notes" / "decoy.md").write_text(
                "---\ntype: Concept\ntitle: Decoy\nwiki_key: decoy\ntruth_state: current\n---\n",
                encoding="utf-8",
            )
            policy = vault / "brain" / "notes" / "policy.md"
            policy.write_text(
                """---
type: Concept
title: "Policy"
wiki_key: policy
truth_state: current
links:
  - target: context/decoy.md
    rel: references
    source_id: real
    valid_from: 2026-09-25
    confidence: 0.5
---
# Policy
""",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "audit-edges.sh"), str(vault / "brain")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("target not found", result.stdout)

    def test_audit_edges_rejects_expired_valid_until(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "source.md").unlink()
            (vault / "brain" / "notes" / "orphan.md").unlink()
            policy = vault / "brain" / "notes" / "policy.md"
            policy.write_text(
                """---
type: Concept
title: "Policy"
wiki_key: policy
truth_state: current
links:
  - target: target
    rel: references
    source_id: real
    valid_from: 2020-01-01
    valid_until: 2020-01-02
    confidence: 0.5
---
# Policy
""",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "audit-edges.sh"), str(vault / "brain")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("expired", result.stdout)

    def test_audit_edges_rejects_unresolved_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "source.md").unlink()
            (vault / "brain" / "notes" / "orphan.md").unlink()
            policy = vault / "brain" / "notes" / "policy.md"
            policy.write_text(
                """---
type: Concept
title: "Policy"
wiki_key: policy
truth_state: current
links:
  - target: missing-target
    rel: references
    source_id: real
    valid_from: 2026-09-25
    confidence: 0.5
---
# Policy
""",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "audit-edges.sh"), str(vault / "brain")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("target not found", result.stdout)

    def test_audit_edges_reports_non_core_predicates_and_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            note = vault / "brain" / "notes" / "policy.md"
            note.write_text(
                """---
type: Concept
title: "Policy"
wiki_key: policy
truth_state: current
links:
  - target: target
    rel: not_a_real_predicate
---
# Policy
""",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "audit-edges.sh"), str(vault / "brain")],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            # `informs` is now a documented predicate (see execution/
            # edge-vocab.txt); this asserts the auditor still rejects a
            # predicate that is genuinely outside the vocabulary.
            self.assertIn("not_a_real_predicate", result.stdout)
            self.assertIn("source_id", result.stdout)

    def test_add_edge_uses_documented_predicate_vocabulary(self):
        source = (EXECUTION_DIR / "add-edge.sh").read_text(encoding="utf-8")
        self.assertIn(
            'VALID_PREDS="implements derived_from supersedes contradicts references related_to"',
            source,
        )
        for legacy in ("informs", "mitigates", "extends", "documents", "synthesizes", "used_by"):
            self.assertNotRegex(source, rf"VALID_PREDS=.*\b{legacy}\b")

    def test_ci_uses_option_form_for_wikilink_format(self):
        source = (EXECUTION_DIR / "ci-validate.sh").read_text(encoding="utf-8")
        self.assertIn('validate-wikilinks.sh" "$VAULT_PATH" --summary', source)
        self.assertNotIn('validate-wikilinks.sh" "$VAULT_PATH" summary', source)

    def test_extract_wikilinks_requires_matching_fence_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "fence.md"
            note.write_text(
                "````text\n[[inside]]\n``` not a close\n````\n[[outside]]\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "extract-wikilinks.sh"), str(note), "simple"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ["outside"])

    def test_extract_wikilinks_does_not_close_backticks_with_tildes(self):
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "fence.md"
            note.write_text(
                "```text\n[[inside]]\n~~~\n[[still-inside]]\n```\n[[outside]]\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "extract-wikilinks.sh"), str(note), "simple"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ["outside"])

    def test_validator_file_mode_checks_tables_and_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            note = vault / "brain" / "notes" / "source.md"
            note.write_text(
                "---\n"
                "type: Concept\n"
                "title: Source\n"
                "wiki_key: source\n"
                "truth_state: current\n"
                "---\n"
                "# Source\n"
                "| [[target|Target]] |\n"
                "[[target|wrong]]\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "validate-wikilinks.sh"),
                    str(note),
                    "--summary",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("Table-embedded:    1", result.stdout)
            self.assertIn("Alias mismatches:  1", result.stdout)

    def test_wikilink_validator_honors_explicit_scan_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            scan_dir = vault / "outside-brain"
            scan_dir.mkdir()
            (scan_dir / "bad.md").write_text("[[missing-explicit-target]]\n")
            result = subprocess.run(
                [
                    "bash",
                    str(EXECUTION_DIR / "validate-wikilinks.sh"),
                    str(scan_dir),
                    "--summary",
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("missing-explicit-target", result.stdout)

    def test_migration_schema_check_rejects_wrong_foreign_key_shape(self):
        module = load_script_module("indexer", EXECUTION_DIR / "indexer.py")
        with sqlite3.connect(":memory:") as conn:
            conn.executescript(
                """
                CREATE TABLE nodes (
                    path TEXT PRIMARY KEY, title TEXT, type TEXT,
                    truth_state TEXT, stale_after TEXT, plane TEXT, mtime REAL
                );
                CREATE TABLE other_nodes (path TEXT PRIMARY KEY);
                CREATE TABLE edges (
                    source_path TEXT REFERENCES other_nodes(path),
                    target_path TEXT REFERENCES other_nodes(path),
                    rel TEXT NOT NULL,
                    source_id TEXT,
                    valid_from TEXT,
                    confidence REAL,
                    PRIMARY KEY (source_path, target_path, rel)
                );
                """
            )
            module.init_db(conn)
            self.assertEqual(
                {
                    (row[2], row[3], row[4])
                    for row in conn.execute("PRAGMA foreign_key_list(edges)")
                },
                {("nodes", "source_path", "path"), ("nodes", "target_path", "path")},
            )
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_indexer_rebuilds_edges_with_wrong_foreign_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            db = vault / ".secondbrain" / "vault.fts5.db"
            db.parent.mkdir()
            with sqlite3.connect(db) as conn:
                conn.executescript(
                    """
                    CREATE TABLE nodes (
                        path TEXT PRIMARY KEY, title TEXT, type TEXT,
                        truth_state TEXT, stale_after TEXT, plane TEXT, mtime REAL
                    );
                    CREATE TABLE other_nodes (path TEXT PRIMARY KEY);
                    INSERT INTO nodes(path, title) VALUES
                        ('brain/notes/target.md', 'Target'),
                        ('brain/notes/source.md', 'Source');
                    INSERT INTO other_nodes(path) VALUES
                        ('brain/notes/target.md'),
                        ('brain/notes/source.md');
                    CREATE TABLE edges (
                        source_path TEXT REFERENCES other_nodes(path),
                        target_path TEXT REFERENCES other_nodes(path),
                        rel TEXT NOT NULL,
                        source_id TEXT,
                        valid_from TEXT,
                        confidence REAL,
                        PRIMARY KEY (source_path, target_path, rel)
                    );
                    INSERT INTO edges VALUES
                        ('brain/notes/source.md', 'brain/notes/target.md', 'references', 'legacy', NULL, 1.0);
                    """
                )
            result = subprocess.run(
                [
                    sys.executable,
                    str(EXECUTION_DIR / "indexer.py"),
                    "--upsert",
                    str(vault / "brain" / "notes" / "target.md"),
                    str(vault),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with sqlite3.connect(db) as conn:
                actual = {
                    (row[2], row[3], row[4])
                    for row in conn.execute("PRAGMA foreign_key_list(edges)")
                }
                self.assertEqual(
                    actual,
                    {("nodes", "source_path", "path"), ("nodes", "target_path", "path")},
                )
                self.assertEqual(
                    conn.execute("SELECT source_path, target_path, rel FROM edges").fetchall(),
                    [("brain/notes/source.md", "brain/notes/target.md", "references"),
                     ("brain/notes/source.md", "brain/notes/target.md", "wikilink")],
                )

    def test_indexer_migration_rolls_back_unresolved_edge_and_temp_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            db = vault / ".secondbrain" / "vault.fts5.db"
            db.parent.mkdir()
            with sqlite3.connect(db) as conn:
                conn.executescript(
                    """
                    CREATE TABLE nodes (
                        path TEXT PRIMARY KEY, title TEXT, type TEXT,
                        truth_state TEXT, stale_after TEXT, plane TEXT, mtime REAL
                    );
                    INSERT INTO nodes(path, title) VALUES ('brain/notes/target.md', 'Target');
                    CREATE TABLE edges (
                        source_path TEXT, target_path TEXT, rel TEXT,
                        source_id TEXT, valid_from TEXT, confidence REAL,
                        PRIMARY KEY (source_path, target_path, rel)
                    );
                    INSERT INTO edges VALUES
                        ('brain/notes/source.md', 'brain/notes/missing.md', 'references', 'legacy', NULL, 1.0);
                    """
                )
            result = subprocess.run(
                [
                    sys.executable,
                    str(EXECUTION_DIR / "indexer.py"),
                    "--upsert",
                    str(vault / "brain" / "notes" / "target.md"),
                    str(vault),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            with sqlite3.connect(db) as conn:
                self.assertEqual(
                    conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='edges__fk_migration'"
                    ).fetchone(),
                    None,
                )
                self.assertEqual(
                    conn.execute("SELECT source_path, target_path FROM edges").fetchall(),
                    [("brain/notes/source.md", "brain/notes/missing.md")],
                )
                self.assertIn("valid_from", {row[1] for row in conn.execute("PRAGMA table_info(edges)")})

    def test_suggest_links_only_emits_controlled_predicates(self):
        module = load_script_module("suggest_links", EXECUTION_DIR / "suggest-links.py")
        controlled = {
            "implements",
            "derived_from",
            "supersedes",
            "contradicts",
            "references",
            "related_to",
        }
        cases = (
            ("LessonRecord", "brain/lessons/2026-01-01-a.md", "DecisionRecord", "brain/decisions/2026-01-01-b.md"),
            ("DecisionRecord", "brain/decisions/2026-01-02-b.md", "DecisionRecord", "brain/decisions/2026-01-01-a.md"),
            ("DecisionRecord", "brain/decisions/2026-01-02-b.md", "DecisionRecord", "brain/decisions/2026-01-03-c.md"),
        )
        for source_type, source_path, target_type, target_path in cases:
            with self.subTest(source_type=source_type, target_type=target_type):
                self.assertIn(module.infer_predicate(source_type, source_path, target_type, target_path, set()), controlled)

    def test_distill_emits_controlled_derived_from_predicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "raw.txt"
            source.write_text("# Input\nUseful source text.\n", encoding="utf-8")
            module = load_script_module("distill", EXECUTION_DIR / "distill.py")
            _, content = module.distill_content(str(source), "lesson")
            self.assertIn("rel: derived_from", content)
            self.assertNotIn("rel: originates_from", content)

    def test_indexer_ignores_wikilinks_inside_fenced_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            (vault / "brain" / "notes" / "missing-fenced-target.md").write_text(
                """---
type: Concept
title: "Fenced target"
wiki_key: missing-fenced-target
truth_state: current
---
# Fenced target
""",
                encoding="utf-8",
            )
            note = vault / "brain" / "notes" / "fenced.md"
            note.write_text(
                """---
type: Concept
title: "Fenced graph example"
wiki_key: fenced-graph-example
truth_state: current
---
# Fenced graph example
```text
[[missing-fenced-target]]
```
[[target]]
""",
                encoding="utf-8",
            )
            conn = self.rebuild(vault)
            rows = conn.execute(
                "SELECT target_path FROM edges WHERE source_path = ? ORDER BY target_path",
                ("brain/notes/fenced.md",),
            ).fetchall()
            self.assertEqual(rows, [("brain/notes/target.md",)])
            conn.close()

    def test_wikilink_extractor_ignores_fenced_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            note = vault / "brain" / "notes" / "fenced.md"
            note.write_text(
                """---
type: Concept
title: "Fenced"
wiki_key: fenced
truth_state: current
---
# Fenced
```text
[[missing-fenced-target]]
```
[[target]]
"""
            )
            result = subprocess.run(
                ["bash", str(EXECUTION_DIR / "extract-wikilinks.sh"), str(note), "simple"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("target", result.stdout.splitlines())
            self.assertNotIn("missing-fenced-target", result.stdout.splitlines())

    def test_graph_stats_treats_brain_readme_as_a_meta_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            self.make_vault(vault)
            conn = self.rebuild(vault)
            conn.close()
            env = os.environ.copy()
            env["SECOND_BRAIN_DIR"] = str(vault)
            result = subprocess.run(
                [sys.executable, str(EXECUTION_DIR / "graph-stats.py"), "--json"],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertNotIn("brain/lessons/README.md", data["institutional_islands"])
            self.assertIn("brain/lessons/README.md", data["meta_islands"])
            self.assertEqual(data["institutional_islands"], ["brain/notes/orphan.md"])
            self.assertEqual(data["procedural_islands"], ["context/procedural.md"])


_BASH = shutil.which("bash") or "/bin/bash"


class MergeDriverTests(unittest.TestCase):
    """Regression tests for execution/merge-driver-frontmatter.sh.

    Two silent data-loss bugs were found in this driver on 2026-09-30:

    1. extract_frontmatter() kept the leading `---` fence in its output.
       PyYAML reads that as a document start marker, so the parsed ancestor
       was `{}`. With an empty ancestor, every key that differed between
       ours and theirs looked like a conflicting edit and the driver refused
       to merge ANY two branches that touched frontmatter.

    2. The script fell back to a hand-rolled YAML parser when PyYAML was
       unavailable. That parser handles indent 0 and 2 only, while OKF v0.2
       `links:` nests two levels. Merging two one-edge notes produced
           links:
             - target: OURS.md
             - target: THEIRS.md
       with every rel: and confidence: gone, and git reported a CLEAN merge.
       With 523 typed edges in this vault that is silent data loss.

    The driver now resolves a PyYAML-capable interpreter and refuses to run
    without one. These tests pin the observable behaviour: a conflicting merge
    must never lose an edge field.
    """

    DRIVER = EXECUTION_DIR / "merge-driver-frontmatter.sh"

    def _run_driver(self, ancestor, ours, theirs):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name, text in (("anc", ancestor), ("ours", ours), ("theirs", theirs)):
                (d / name).write_text(text, encoding="utf-8")
            out = d / "out.md"
            result = subprocess.run(
                ["bash", str(self.DRIVER), str(d / "anc"), str(d / "ours"),
                 str(d / "theirs"), str(out)],
                text=True,
                capture_output=True,
                check=False,
                env={**os.environ, "SB_MERGE_PYTHON": sys.executable},
            )
            return result, (out.read_text(encoding="utf-8") if out.is_file() else "")

    def test_conflicting_okf_edges_never_lose_edge_fields(self):
        """The core anti-data-loss guarantee.

        Two notes with different single edges. Whatever the driver decides,
        the merged `links:` must still contain BOTH targets with their rel,
        source_id, valid_from and confidence intact.

        The original driver, running on a Python without PyYAML, fell back to
        a hand-rolled parser that only handles indent 0 and 2. OKF v0.2
        `links:` nests two levels, so the parse yielded
        {links: {target: OURS.md, target: THEIRS.md}} -- every rel: and
        confidence: gone -- and the driver exited 0, i.e. git recorded a
        CLEAN merge over destroyed data.

        Compare semantically rather than textually: PyYAML normalises 0.50 to
        0.5 and may reindent, so the assertion parses the YAML.
        """
        result, output = self._run_driver(
            "---\ntype: Concept\ntitle: Base\n---\n\nBODY\n",
            "---\ntype: Concept\ntitle: Base\nlinks:\n  - target: B.md\n"
            "    rel: related_to\n    source_id: unrecorded\n"
            "    valid_from: 2026-09-30\n    confidence: 0.50\n---\n\nBODY\n",
            "---\ntype: Concept\ntitle: Base\nlinks:\n  - target: A.md\n"
            "    rel: informs\n    source_id: unrecorded\n"
            "    valid_from: 2026-09-30\n    confidence: 0.90\n---\n\nBODY\n",
        )
        import yaml
        end = output.find("\n---", 3)
        self.assertNotEqual(end, -1, f"no closing frontmatter fence in:\n{output}")
        fm_text = output[3:end]
        if "<<<<<<<" in fm_text:
            # A conflict is an acceptable outcome; the fields must still be
            # present on BOTH sides so a human can resolve them.
            self.assertNotIn("rel:", fm_text.split("=======")[0] + fm_text.split("=======")[1].replace(">>>>>>>", ""))
            for token in ("rel:", "confidence:", "source_id:", "valid_from:"):
                self.assertGreaterEqual(
                    fm_text.count(token), 2,
                    f"conflict output lost {token}; silent data loss.\n{output}",
                )
            return
        data = yaml.safe_load(fm_text)
        links = data.get("links")
        self.assertIsInstance(links, list, f"links did not parse as a list: {links!r}")
        self.assertEqual(len(links), 2, f"expected 2 edges, got {links!r}")
        by_target = {e.get("target"): e for e in links}
        self.assertIn("A.md", by_target, f"edge A lost: {links!r}")
        self.assertIn("B.md", by_target, f"edge B lost: {links!r}")
        for target, rel in (("A.md", "informs"), ("B.md", "related_to")):
            edge = by_target[target]
            self.assertEqual(edge.get("rel"), rel, f"{target} lost rel: {edge!r}")
            self.assertEqual(edge.get("source_id"), "unrecorded", f"{target} lost source_id")
            # PyYAML resolves an unquoted 2026-09-30 to datetime.date, which
            # is what the vault's own loaders see too. Compare by ISO string.
            vf = edge.get("valid_from")
            self.assertEqual(
                vf.isoformat() if hasattr(vf, "isoformat") else str(vf),
                "2026-09-30",
                f"{target} lost valid_from",
            )
            self.assertAlmostEqual(float(edge.get("confidence")), 0.5 if target == "B.md" else 0.9)

    def test_disjoint_frontmatter_keys_merge_cleanly(self):
        result, output = self._run_driver(
            "---\ntype: Concept\ntitle: Base\n---\n\nBODY\n",
            "---\ntype: Concept\ntitle: Base\nwiki_key: beta\n---\n\nBODY\n",
            "---\ntype: Concept\ntitle: Base\ntags:\n  - alpha\n---\n\nBODY\n",
        )
        self.assertEqual(result.returncode, 0, f"driver refused a safe merge:\n{result.stderr}")
        self.assertNotIn("<<<<<<<", output)
        self.assertIn("wiki_key: beta", output)
        self.assertIn("alpha", output)

    def test_frontmatter_added_on_one_side_survives(self):
        """A fence decided from OURS alone discarded frontmatter added by THEIRS.

        If one branch adds frontmatter to a note that had none while the other
        touches only the body, testing OURS alone took the else branch and
        threw the merged frontmatter away, exiting 0. Verified 2026-09-30.
        """
        result, output = self._run_driver(
            "plain body only, no frontmatter\n",
            "plain body only, no frontmatter\n",
            "---\ntype: Concept\ntitle: Added\nwiki_key: newkey\n---\n\nplain body only\n",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("wiki_key: newkey", output)
        self.assertTrue(output.startswith("---"), f"fence lost:\n{output}")

    def test_key_deleted_on_one_side_is_not_silently_resurrected(self):
        """A deletion vs an untouched value is a 3-way conflict, not a guess.

        OURS deletes `tags`, THEIRS leaves it unchanged, the ancestor had it.
        Keeping it silently ignores a deliberate removal; dropping it silently
        discards an unchanged value. The driver must report a conflict.
        """
        result, output = self._run_driver(
            "---\ntype: Concept\ntitle: Base\ntags:\n  - keepme\n---\n\nBODY\n",
            "---\ntype: Concept\ntitle: Base\n---\n\nBODY\n",
            "---\ntype: Concept\ntitle: Base\ntags:\n  - keepme\n"
            "wiki_key: theirs\n---\n\nBODY\n",
        )
        self.assertNotEqual(result.returncode, 0, "deletion-vs-unchanged merged silently")
        self.assertIn("CONFLICT", result.stderr)

    def test_driver_prefers_pyyaml_capable_interpreter(self):
        """The driver must not fall back to a parser that loses edge fields.

        Point it at an interpreter with no PyYAML and a PATH with none either,
        so no PyYAML-capable candidate exists anywhere. It must then REFUSE
        (non-zero + an explanatory message) rather than merge with the
        hand-rolled fallback parser, which silently drops OKF edge fields.
        """
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            # Copy the driver somewhere with no .venv above it, so the
            # walk-up cannot rescue it either.
            driver = d / "driver.sh"
            driver.write_text(
                self.DRIVER.read_text(encoding="utf-8"), encoding="utf-8"
            )
            # No PyYAML-capable interpreter on PATH: a stub `python3` in a
            # temp bin dir that exits non-zero, prepended to the real PATH so
            # coreutils still resolve. The driver's own walk-up cannot help
            # because the copy lives under a temp dir with no .venv above it.
            binstub = d / "binstub"
            binstub.mkdir()
            for fake in ("python3", "python"):
                (binstub / fake).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
                (binstub / fake).chmod(0o755)
            env_path = f"{binstub}:{os.environ.get('PATH', '/usr/bin:/bin')}"
            for name in ("anc", "ours", "theirs"):
                (d / name).write_text("---\ntype: Concept\n---\n\nBODY\n", encoding="utf-8")
            out = d / "out.md"
            result = subprocess.run(
                [_BASH, str(driver), str(d / "anc"), str(d / "ours"),
                 str(d / "theirs"), str(out)],
                text=True, capture_output=True, check=False,
                # A PATH containing only a fake `python3`/`python`: no
                # PyYAML-capable interpreter can be found anywhere.
                env={"PATH": env_path, "SB_MERGE_PYTHON": "nope"},
            )
            self.assertNotEqual(result.returncode, 0, result.stderr)
            self.assertIn("PyYAML", result.stderr)
            self.assertFalse(out.is_file() and "rel:" in out.read_text())


if __name__ == "__main__":
    unittest.main()
