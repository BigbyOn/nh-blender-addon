"""Verify the model branch lookup against real Git worktrees without Blender."""

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


MODULE = Path(__file__).resolve().parents[1] / "NH_Blender" / "nh_model_branch.py"
spec = importlib.util.spec_from_file_location("nh_model_branch_test_target", MODULE)
model_branch = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = model_branch
spec.loader.exec_module(model_branch)


def git(folder, *args):
    # A test run from a Git hook must never operate on its parent repository.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    subprocess.run(
        ["git", "-c", "user.name=NH Test", "-c", "user.email=nh@example.invalid", *args],
        cwd=folder, env=env, check=True, stdout=subprocess.DEVNULL,
    )


@unittest.skipUnless(shutil.which("git"), "requires Git")
class ModelBranchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.repo = self.folder / "Map Objects"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "Initial")

    def assert_status(self, path, state, root, branch=""):
        status = model_branch.branch_status(path)
        self.assertEqual(status["state"], state)
        self.assertEqual(status["branch"], branch)
        self.assertIs(status["is_main"], branch == "main")
        if root is None:
            self.assertEqual(status["root"], "")
        else:
            self.assertTrue(Path(status["root"]).is_absolute())
            self.assertEqual(Path(status["root"]).resolve(), root)

    def test_existing_model_and_pending_export(self):
        folder = self.repo / "NH_Objects" / "Корпус Б"
        folder.mkdir(parents=True)
        model = folder / "test model.p3d"
        model.touch()
        for path in (folder, model, str(folder / "future.p3d"), str(folder / "future.blend")):
            with self.subTest(path=path):
                self.assert_status(path, "branch", self.repo, "main")

    def test_switch_and_detached_head(self):
        model = self.repo / "asset.blend"
        model.touch()
        self.assert_status(model, "branch", self.repo, "main")
        git(self.repo, "switch", "-q", "-c", "feature/main")
        self.assert_status(model, "branch", self.repo, "feature/main")
        git(self.repo, "switch", "-q", "--detach")
        self.assert_status(model, "detached", self.repo)
        git(self.repo, "switch", "-q", "main")
        self.assert_status(model, "branch", self.repo, "main")

    def test_linked_worktree_uses_its_own_head(self):
        other = self.folder / "Linked models"
        git(self.repo, "worktree", "add", "-q", "-b", "feature/M3D-255", str(other))
        self.assertTrue((other / ".git").is_file())
        self.assert_status(other / "model.p3d", "branch", other, "feature/M3D-255")
        self.assert_status(self.repo / "model.p3d", "branch", self.repo, "main")
        git(other, "switch", "-q", "--detach")
        self.assert_status(other, "detached", other)
        self.assert_status(self.repo, "branch", self.repo, "main")

    def test_asset_directory_linked_from_outside_checkout(self):
        # The DayZ work drive exposes only the subdirectory beneath the Git root.
        assets = self.repo / "NH_Objects"
        assets.mkdir()
        (assets / "house.p3d").touch()
        alias = self.folder / "NH_Objects"
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(assets), str(alias))
        else:
            alias.symlink_to(assets, target_is_directory=True)
        self.assert_status(alias / "house.p3d", "branch", self.repo, "main")

    def test_no_fallback_to_addon_or_working_directory(self):
        for path in ("", self.folder, self.folder / "untracked.blend"):
            with self.subTest(path=path):
                self.assert_status(path, "unknown", None)


if __name__ == "__main__":
    unittest.main()
