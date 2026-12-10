"""install.sh must not change file modes that git is already tracking.

`install.sh` chmods every execution/*.sh, execution/*.py and execution/sb to 755.
When the index recorded them as 644, a fresh install left 20 files modified
(mode change 100644 => 100755) and ci-validate's clean-tree step failed
immediately after install. The fix is that the modes install applies are the
modes the repo records, so this test pins the two together.
"""

import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def tracked_modes():
    p = subprocess.run(["git", "-C", str(REPO_ROOT), "ls-files", "-s", "execution"],
                       text=True, capture_output=True)
    if p.returncode != 0:
        raise unittest.SkipTest("git is not available for this checkout")
    modes = {}
    for line in p.stdout.splitlines():
        parts = line.split(maxsplit=3)
        if len(parts) == 4:
            modes[parts[3]] = parts[0]
    return modes


class InstallModeTests(unittest.TestCase):
    def test_every_file_install_chmods_is_already_executable_in_the_index(self):
        install = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn('chmod +x "${ROOT_DIR}/execution/"*.sh "${ROOT_DIR}/execution/"*.py', install)
        modes = tracked_modes()
        covered = [p for p in modes if p.endswith((".sh", ".py")) or p == "execution/sb"]
        self.assertTrue(covered, "no execution scripts found in the index")
        wrong = {p: modes[p] for p in covered if modes[p] != "100755"}
        self.assertEqual(wrong, {}, f"install would change the mode of {len(wrong)} tracked file(s)")

    def test_install_sh_does_not_touch_modes_it_cannot_keep_clean(self):
        # The chmod is only safe because of the index modes above; this guards
        # against the line growing a new glob that nothing records.
        install = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        chmod_lines = [ln for ln in install.splitlines()
                       if ln.strip().startswith("chmod +x") and "execution" in ln]
        self.assertEqual(len(chmod_lines), 1, chmod_lines)
        for token in ("*.sh", "*.py", "execution/sb"):
            self.assertIn(token, chmod_lines[0])


if __name__ == "__main__":
    unittest.main()
