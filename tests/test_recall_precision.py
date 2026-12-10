"""Recall precision on a fixed question set.

One shared word is not relevance. Before the coverage gate, "what is the build
box name" injected three notes: the build box itself plus two generic build
directives, and "which python version does the vault need" injected two
unrelated notes. Every extra note is tokens on every prompt and a direct
answer-accuracy cost.

This set is the measurement: each prompt must inject only the note that answers
it. Totals: 11 injected notes before the gate, 5 after.
"""

import subprocess
import unittest
from pathlib import Path

import test_harness as fixture


class RecallPrecisionTests(fixture.VaultCase):
    PROMPTS = {
        "what is the build box name": ["brain/notes/build-box.md"],
        "how do I copy the sqlite database file safely": ["brain/lessons/sqlite-wal.md"],
        "what does the merge driver do with frontmatter conflicts": ["brain/notes/merge-driver.md"],
        "which python version does the vault need": ["brain/references/python-version.md"],
        "what should I check first when a build failure happens": ["directives/debugging.md"],
        "rename the function": [],
    }

    def setUp(self):
        super().setUp()
        (self.vault / "directives").mkdir(exist_ok=True)
        (self.vault / "directives" / "debugging.md").write_text(
            "---\ntitle: Debugging\nstatus: active\n---\n"
            "When debugging a build failure, check the compiler version and the linker flags first.\n",
            encoding="utf-8")
        (self.vault / "directives" / "project_onboarding.md").write_text(
            "---\ntitle: Project onboarding\nstatus: active\n---\n"
            "Onboarding: read INDEX.md, then the project capsule. The build must pass before you commit.\n",
            encoding="utf-8")
        self.store.create_note(str(self.vault), "note", "build-box", title="Build box",
                               body="The build box is called forge-01. It runs Debian 12.",
                               actor="t", source="t")
        self.store.create_note(str(self.vault), "lesson", "sqlite-wal", title="SQLite WAL",
                               body="Always checkpoint the sqlite wal before copying the database file.",
                               actor="t", source="t")
        self.store.create_note(str(self.vault), "note", "merge-driver", title="Merge driver",
                               body="The merge driver refuses to guess on ambiguous frontmatter conflicts.",
                               actor="t", source="t")
        self.store.create_note(str(self.vault), "reference", "python-version", title="Python version",
                               body="The vault requires python 3.10 or newer.", actor="t", source="t")
        if not (self.vault / "execution").exists():
            (self.vault / "execution").symlink_to(Path(fixture.EXEC))
        subprocess.run(["bash", str(fixture.EXEC / "build-fts.sh")], env=self.env,
                       capture_output=True, text=True)

    def injected_paths(self, prompt):
        text = self.h.recall(str(self.vault), prompt)
        paths = []
        for line in text.splitlines():
            if line.startswith("- ") and "[" in line and "]" in line:
                paths.append(line.split("[", 1)[1].split("]", 1)[0])
        return paths

    def test_each_prompt_injects_only_its_answer(self):
        for prompt, expected in self.PROMPTS.items():
            with self.subTest(prompt=prompt):
                got = self.injected_paths(prompt)
                self.assertEqual(len(got), len(expected), f"{prompt!r} injected {got}")
                for want, path in zip(expected, got):
                    # lesson notes carry a date prefix, so compare the tail
                    self.assertTrue(path.endswith(want.split("/")[-1]),
                                    f"{prompt!r} injected {got}")

    def test_total_injected_notes_on_the_fixed_set(self):
        total = sum(len(self.injected_paths(p)) for p in self.PROMPTS)
        self.assertEqual(total, 5, "11 before the coverage gate, 5 after")

    def test_a_single_shared_word_is_not_enough(self):
        h = self.h
        self.assertEqual(h._hit_term_coverage(["build", "box", "name"],
                                              {"title": "Debugging", "path": "directives/debugging.md",
                                               "snippet": "check the build first"}), 1)
        # The note answers the question without repeating the word "name".
        self.assertEqual(h._hit_term_coverage(["build", "box", "name"],
                                              {"title": "Build box", "path": "brain/notes/build-box.md",
                                               "snippet": "called forge-01"}), 2)
        self.assertEqual(h._recall_required_coverage(["copy", "sqlite"]), 1)
        self.assertEqual(h._recall_required_coverage(["build", "box", "name"]), 2)

    def test_a_short_query_needs_its_identifying_word(self):
        h = self.h
        generic = {"title": "Preferences", "path": "brain/notes/hindi-preference.md",
                   "snippet": "I prefer Hindi for notes"}
        self.assertTrue(h._hit_is_relevant(["velarium", "query"],
                                           {"title": "Velarium", "path": "brain/note.md",
                                            "snippet": "Velarium is the project"}))
        # "query" and "prefer" are generic; neither identifies the subject.
        self.assertFalse(h._hit_is_relevant(["velariumhypernova", "prefer"], generic))
    def test_a_failed_search_is_logged_not_silently_empty(self):
        from unittest import mock
        with mock.patch.object(self.h, "_run", side_effect=OSError("boom")):
            out = self.h.recall(str(self.vault), "what is the build box name")
        self.assertEqual(out, "")
        log = (self.vault / ".secondbrain" / "hook.log").read_text(encoding="utf-8")
        self.assertIn("recall: search failed", log)
        self.assertIn("no notes injected", log)


if __name__ == "__main__":
    unittest.main()
