"""Local, offline tests for release notes and publishing workflow contracts."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
VERSION = "2.3.2+mc26.3"
TAG = f"v{VERSION}"
LOADERS = {"fabric": "build/libs", "neoforge": "neoforge/build/libs"}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def workflow_steps(filename):
    # These workflows use named steps at a consistent indentation.
    parts = re.split(r"^      - name: (.+)\n", read(f".github/workflows/{filename}"), flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def bash_step(step):
    return textwrap.dedent(step.split("        run: |\n", 1)[1].rstrip())


class ReleaseNotesTests(unittest.TestCase):
    def render(self, version, *args, check=True):
        return subprocess.run(
            [sys.executable, ROOT / "scripts/release-notes.py", version, *args],
            check=check, capture_output=True, text=True, encoding="utf-8",
        )

    def test_repository_public_and_loader_notes(self):
        self.assertEqual(
            self.render(VERSION).stdout,
            "- Updated compatibility to Minecraft 26.3 for Fabric and NeoForge.\n",
        )
        for loader, label in (("fabric", "Fabric"), ("neoforge", "NeoForge")):
            with self.subTest(loader=loader):
                self.assertEqual(
                    self.render(VERSION, "--loader", loader).stdout,
                    f"- Updated compatibility to Minecraft 26.3 for {label}.\n",
                )
                older = "2.3.1+mc26.2"
                public = self.render(older).stdout
                self.assertIn("- Fixed anchor browser row clicks", public)
                self.assertEqual(self.render(older, "--loader", loader).stdout, public)

    def test_exact_heading_blank_override_and_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = "- Téléport\n\n  - Nested note\n\n### Details\n\nA paragraph.\n"
            changelog = f"""## Unreleased

- Future work

## {VERSION}.1

- Different Minecraft patch

## {VERSION} - 2026-09-21

{expected}
## 2.3.1+mc26.2

- Older release
"""
            (root / "CHANGELOG.md").write_bytes(changelog.replace("\n", "\r\n").encode("utf-8"))
            override = root / "override.md"
            override.write_text("  \n", encoding="utf-8")
            output = root / "notes.md"
            args = ("--root", root, "--loader", "fabric", "--override", "override.md")
            self.assertEqual(self.render(VERSION, *args).stdout, expected)
            override.write_text("\ufeff- Explicit notes\n\n", encoding="utf-8")
            self.assertEqual(self.render(VERSION, *args, "--output", output).stdout, "")
            self.assertEqual(output.read_bytes(), b"- Explicit notes\n")

    def test_missing_empty_and_invalid_versions_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "CHANGELOG.md").write_text(f"## {VERSION}\n\n", encoding="utf-8")
            for version in (VERSION, "99.0.0+mc26.3", TAG):
                with self.subTest(version=version):
                    result = self.render(version, "--root", directory, check=False)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")


class WorkflowTests(unittest.TestCase):
    release = workflow_steps("release.yml")
    retry = workflow_steps("retry-marketplace.yml")

    def run_step(self, step, **env):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            state = Path(directory) / "env"
            result = subprocess.run(
                ["bash", "-e", "-o", "pipefail", "-c", bash_step(step)],
                env={**os.environ, **env, "GITHUB_OUTPUT": str(output), "GITHUB_ENV": str(state)},
                capture_output=True, text=True, cwd=directory,
            )
            return result, output.read_text() if output.exists() else "", state.read_text() if state.exists() else ""

    @unittest.skipIf(os.name == "nt" and not shutil.which("bash"), "Git Bash is required on Windows")
    def test_main_ref_validation(self):
        step = self.release["validate release tag"]
        for event, dispatch_tag, ref_type, approved, target, valid in (
            ("workflow_dispatch", TAG, "branch", "true", "neoforge", True),
            ("workflow_dispatch", TAG, "branch", "true", "all", True),
            ("workflow_dispatch", "", "tag", "true", "all", False),
            ("workflow_dispatch", f"refs/heads/{TAG}", "branch", "true", "all", False),
            ("workflow_dispatch", TAG + "\nother=value", "branch", "true", "all", False),
            ("workflow_dispatch", TAG, "branch", "false", "all", False),
            ("workflow_dispatch", TAG, "branch", "true", "", False),
            ("push", "", "tag", "", "", True),
            ("push", "", "branch", "", "", False),
        ):
            with self.subTest(event=event, dispatch_tag=dispatch_tag, ref_type=ref_type, approved=approved, target=target):
                result, output, state = self.run_step(
                    step, GITHUB_EVENT_NAME=event, DISPATCH_TAG=dispatch_tag, GITHUB_REF_NAME=TAG,
                    GITHUB_REF_TYPE=ref_type, APPROVED=approved, DISPATCH_TARGET=target,
                )
                if valid:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(output, f"ref=refs/tags/{TAG}\n")
                    self.assertEqual(state, f"RELEASE_REF={TAG}\nPUBLISH_TARGET={target or 'all'}\n")
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual((output, state), ("", ""))

    def test_both_workflows_use_validated_tag_for_checkout(self):
        for steps, validation, checkout in (
            (self.release, "validate release tag", "checkout repository"),
            (self.retry, "validate retry inputs", "checkout approved notes at release tag"),
        ):
            with self.subTest(checkout=checkout):
                self.assertIn("DISPATCH_TAG: ${{ inputs.release_ref }}", steps[validation])
                self.assertIn("id: release_tag", steps[validation])
                self.assertLess(list(steps).index(validation), list(steps).index(checkout))
                self.assertIn("ref: ${{ steps.release_tag.outputs.ref }}", steps[checkout])
        self.assertIn("ref: ${{ github.workflow_sha }}", self.retry["checkout retry tooling"])
        self.assertIn("path: release-source", self.retry["checkout approved notes at release tag"])

    def test_main_publishes_both_artifact_pairs_and_uses_rendered_public_notes(self):
        create = self.release["create github release"]
        verify = self.release["verify tagged version and preview notes"]
        self.assertLess(list(self.release).index("verify tagged version and preview notes"), list(self.release).index("build"))
        self.assertLess(list(self.release).index("require a new github release"), list(self.release).index("build"))
        self.assertIn('gh release view "$RELEASE_REF"', self.release["require a new github release"])
        self.assertIn("mod_version", verify)
        self.assertIn('scripts/release-notes.py "$version" --output "$RUNNER_TEMP/signport-release-notes.md"', verify)
        self.assertIn('--verify-tag --title "$RELEASE_REF" --notes-file "$RUNNER_TEMP/signport-release-notes.md"', create)
        self.assertNotIn("--generate-notes", create)
        self.assertNotIn("--clobber", read(".github/workflows/release.yml"))
        for loader, directory in LOADERS.items():
            for suffix in ("", "-sources"):
                artifact = f"{directory}/signport-{loader}-${{version}}{suffix}.jar"
                self.assertIn(artifact, self.release["verify release artifacts"])
                self.assertIn(artifact, create)
            for marketplace in ("curseforge", "modrinth"):
                with self.subTest(loader=loader, marketplace=marketplace):
                    step = self.release[f"publish {loader} {marketplace} release"]
                    self.assertIn("steps.github_release.outcome == 'success'", step)
                    self.assertEqual("env.PUBLISH_TARGET == 'all'" in step, loader == "fabric")
                    self.assertIn(f"./scripts/upload-{marketplace}.ps1", step)
                    self.assertIn('-Slug "signport"', step)
                    self.assertIn(f'-Loader "{loader}"', step)
                    self.assertIn(f'-JarPath "{directory}/signport-{loader}-$version.jar"', step)
                    self.assertNotIn("-SourcesJarPath", step)
            self.assertIn(
                f"steps.curseforge_{loader}.outputs.curseforge_file_id",
                self.release["report curseforge file ID"],
            )

    @unittest.skipIf(os.name == "nt" and not shutil.which("bash"), "Git Bash is required on Windows")
    def test_retry_validates_inputs_and_selects_one_loader_asset(self):
        step = self.retry["validate retry inputs"]
        for loader, marketplace, approved, tag in (
            ("fabric", "curseforge", "true", TAG),
            ("neoforge", "modrinth", "true", TAG),
            ("neoforge", "bogus", "true", TAG),
            ("bogus", "curseforge", "true", TAG),
            ("fabric", "modrinth", "false", TAG),
            ("fabric", "modrinth", "true", ""),
        ):
            with self.subTest(loader=loader, marketplace=marketplace, approved=approved, tag=tag):
                result, output, state = self.run_step(
                    step, DISPATCH_TAG=tag, MARKETPLACE=marketplace, MOD_LOADER=loader, APPROVED=approved,
                )
                if loader not in LOADERS or marketplace == "bogus" or approved == "false" or not tag:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual((output, state), ("", ""))
                    continue
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(output, f"ref=refs/tags/{TAG}\n")
                values = dict(line.split("=", 1) for line in state.splitlines())
                asset = f"signport-{loader}-{VERSION}.jar"
                self.assertEqual(values, {
                    "RELEASE_REF": TAG, "RELEASE_VERSION": VERSION, "MOD_LOADER": loader,
                    "ARTIFACT_DIRECTORY": LOADERS[loader], "RELEASE_ASSET": asset,
                    "JAR_PATH": f"{LOADERS[loader]}/{asset}",
                })

    def test_retry_downloads_original_asset_and_only_routes_selected_marketplace(self):
        retry = read(".github/workflows/retry-marketplace.yml")
        self.assertIn("workflow_dispatch:", retry)
        self.assertIn("contents: read", retry)
        download = self.retry["download released artifact"]
        self.assertIn("--json isDraft", download)
        self.assertIn('[[ "$draft" != "false" ]]', download)
        self.assertIn('gh release download "$RELEASE_REF" --repo "$GITHUB_REPOSITORY"', download)
        self.assertIn('--pattern "$RELEASE_ASSET" --dir "$ARTIFACT_DIRECTORY"', download)
        self.assertIn('test -s "$JAR_PATH"', download)
        for forbidden in ("./gradlew", "gh release create", "gh release upload", "gh release edit"):
            self.assertNotIn(forbidden, retry)
        for marketplace in ("curseforge", "modrinth"):
            with self.subTest(marketplace=marketplace):
                step = self.retry[f"retry {marketplace} upload"]
                self.assertIn("inputs.marketplace == '" + marketplace + "'", step)
                self.assertIn(f"./scripts/upload-{marketplace}.ps1", step)
                self.assertIn('-Slug "signport"', step)
                self.assertIn("-Loader $env:MOD_LOADER", step)
                self.assertIn("-Version $env:RELEASE_VERSION", step)
                self.assertIn("-JarPath $env:JAR_PATH", step)
                self.assertIn('-NotesRoot "release-source"', step)
                self.assertNotIn("-SourcesJarPath", step)
        self.assertIn("-SkipListingSync", self.retry["retry modrinth upload"])
        self.assertIn("steps.curseforge.outputs.curseforge_file_id", self.retry["report curseforge file ID"])

    def test_upload_metadata_and_defaults(self):
        for marketplace in ("curseforge", "modrinth"):
            publisher = read(f"scripts/upload-{marketplace}.ps1")
            for loader, directory in LOADERS.items():
                self.assertIn(f"{directory}/signport-{loader}-$Version.jar", publisher)
            self.assertIn('Join-Path $PSScriptRoot "release-notes.py"', publisher)
            self.assertIn('"--loader", $Loader, "--root", $NotesRoot', publisher)
            self.assertIn('"--override", $ChangelogPath', publisher)
            self.assertIn("changelog = $changelog", publisher)
            self.assertNotIn('$SourcesJarPath = "build/', publisher)
            self.assertNotIn("build/libs/signport-$Version.jar", publisher)
        modrinth = read("scripts/upload-modrinth.ps1")
        self.assertIn('file_parts = @("file")', modrinth)
        self.assertIn("if (!$SkipListingSync) {", modrinth)
        curseforge = read("scripts/upload-curseforge.ps1")
        for term in ("errorCode", "errorMessage", "$curseForgeFile.id", "curseforge_file_id", "CurseForgeFileId"):
            self.assertIn(term, curseforge)
        for environment in ("Client", "Server"):
            self.assertIn(f'Get-CurseForgeGameVersionId -GameVersions $gameVersions -Name "{environment}"', curseforge)
        build = read("build.gradle")
        self.assertIn("artifactId = project.archives_base_name", build)
        self.assertNotIn("artifactId = project.base.archivesName.get()", build)


if __name__ == "__main__":
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout, verbosity=2))
