"""Local, offline tests for release notes and publishing workflow contracts."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "2.3.2+mc26.3"
TAG = f"v{VERSION}"
COMMIT = "a" * 40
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
            public_override = ("--root", root, "--override", override)
            self.assertEqual(self.render(VERSION, *public_override).stdout, "- Explicit notes\n")
            override.unlink()
            self.assertEqual(self.render(VERSION, *public_override).stdout, expected)

    def test_missing_empty_and_invalid_versions_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "CHANGELOG.md").write_text(f"## {VERSION}\n\n", encoding="utf-8")
            for version in (VERSION, "99.0.0+mc26.3", TAG):
                with self.subTest(version=version):
                    result = self.render(version, "--root", directory, check=False)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")


def write_jar(path, loader, version="2.3.2+build"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w") as jar:
        if loader == "fabric":
            jar.writestr("fabric.mod.json", json.dumps({"id": "signport", "version": version}))
        else:
            jar.writestr("META-INF/neoforge.mods.toml", f'[[mods]]\nmodId="signport"\nversion="{version}"\n')


class ReleaseArtifactTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.jars = {
            loader: self.root / directory / f"signport-{loader}-{VERSION}.jar"
            for loader, directory in LOADERS.items()
        }
        for loader, jar in self.jars.items():
            write_jar(jar, loader)
        self.manifest = self.root / "signport-release-manifest.json"

    def run_artifacts(self, mode, *args, commit=COMMIT):
        return subprocess.run(
            [sys.executable, ROOT / "scripts/release-artifacts.py", mode,
             "--version", VERSION, "--commit", commit, *args],
            capture_output=True, text=True, cwd=self.root,
        )

    def create_manifest(self):
        result = self.run_artifacts("create", "--output", self.manifest)
        self.assertEqual(result.returncode, 0, result.stderr)

    def verify(self, loader, *args, **kwargs):
        return self.run_artifacts("verify", "--loader", loader, "--jar", self.jars[loader], *args, **kwargs)

    def test_manifest_records_only_runtime_assets_and_checks_both_jars(self):
        self.create_manifest()
        self.assertEqual(json.loads(self.manifest.read_text()), {
            "source_commit": COMMIT,
            "sha256": {jar.name: hashlib.sha256(jar.read_bytes()).hexdigest() for jar in self.jars.values()},
        })
        for loader in LOADERS:
            with self.subTest(loader=loader):
                result = self.verify(loader, "--manifest", self.manifest)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_manifest_rejects_moved_tag_changed_jar_and_bad_manifest(self):
        self.create_manifest()
        result = self.verify("fabric", "--manifest", self.manifest, commit="b" * 40)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("source commit does not match", result.stderr)

        with self.jars["fabric"].open("ab") as jar:
            jar.write(b"modified")
        result = self.verify("fabric", "--manifest", self.manifest)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256 mismatch", result.stderr)

        self.manifest.write_text("{malformed", encoding="utf-8")
        result = self.verify("fabric", "--manifest", self.manifest)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Release artifact verification failed", result.stderr)

    def test_legacy_checks_loader_and_public_mod_version(self):
        for loader in LOADERS:
            with self.subTest(loader=loader):
                result = self.verify(loader, "--legacy")
                self.assertEqual(result.returncode, 0, result.stderr)
                write_jar(self.jars[loader], loader, "2.3.1+other")
                result = self.verify(loader, "--legacy")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("expected SignPort version", result.stderr)

                other = "neoforge" if loader == "fabric" else "fabric"
                write_jar(self.jars[loader], other)
                result = self.verify(loader, "--legacy")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"unambiguous {loader} metadata", result.stderr)

    @unittest.skipIf(os.name == "nt" and not shutil.which("bash"), "Git Bash is required on Windows")
    def test_retry_workflow_routes_manifest_and_legacy_fixtures(self):
        self.create_manifest()
        runner = self.root / "runner"
        runner.mkdir()
        fixture = self.root / "fixture"
        fixture.mkdir()
        shutil.copyfile(self.manifest, fixture / self.manifest.name)
        jar = self.jars["fabric"]
        jar.rename(fixture / jar.name)
        (self.root / "scripts").mkdir()
        shutil.copyfile(ROOT / "scripts/release-artifacts.py", self.root / "scripts/release-artifacts.py")
        tag_scripts = self.root / "release-source/scripts"
        tag_scripts.mkdir(parents=True)
        marker = tag_scripts / "release-artifacts.py"
        retry = workflow_steps("retry-marketplace.yml")["download and verify released artifact"]
        stub = """
gh() {
    [[ "$1" == release && "$3" == "$RELEASE_REF" && "$4" == --repo && "$5" == "$GITHUB_REPOSITORY" ]] || return 99
    case "$2" in
        view) printf '%s\n' "$FIXTURE_STATE" ;;
        download)
            [[ "$6" == --pattern && "$8" == --dir ]] || return 99
            cp "fixture/$7" "$9/"
            ;;
        *) return 99 ;;
    esac
}
git() {
    [[ "$*" == "-C release-source rev-parse HEAD" ]] || return 99
    printf '%s\n' "$FIXTURE_COMMIT"
}
"""
        for state, has_tooling, commit, message, success in (
            ("manifest", True, COMMIT, "manifest and embedded metadata", True),
            ("manifest", True, "b" * 40, "source commit does not match", False),
            ("legacy", True, COMMIT, "Recover the original manifest", False),
            ("legacy", False, COMMIT, "embedded metadata (legacy release)", True),
            ("draft", False, COMMIT, "requires a published GitHub Release", False),
        ):
            with self.subTest(state=state, has_tooling=has_tooling, commit=commit):
                marker.unlink(missing_ok=True)
                jar.unlink(missing_ok=True)
                (runner / self.manifest.name).unlink(missing_ok=True)
                if has_tooling:
                    marker.touch()
                result = subprocess.run(
                    ["bash", "-e", "-o", "pipefail", "-c", stub + bash_step(retry)],
                    cwd=self.root, capture_output=True, text=True,
                    env={
                        **os.environ, "PYTHON": sys.executable, "RUNNER_TEMP": str(runner),
                        "GITHUB_REPOSITORY": "offline/signport", "RELEASE_REF": TAG,
                        "RELEASE_VERSION": VERSION, "MOD_LOADER": "fabric", "RELEASE_ASSET": jar.name,
                        "ARTIFACT_DIRECTORY": LOADERS["fabric"], "JAR_PATH": str(jar),
                        "FIXTURE_STATE": state, "FIXTURE_COMMIT": commit,
                    },
                )
                self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
                self.assertIn(message, result.stdout + result.stderr)
                if state == "draft" or (state == "legacy" and has_tooling):
                    self.assertFalse(jar.exists())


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

    @unittest.skipIf(os.name == "nt" and not shutil.which("bash"), "Git Bash is required on Windows")
    def test_main_rejects_tag_without_release_tooling(self):
        result, _, _ = self.run_step(
            self.release["verify tagged version and preview notes"], RELEASE_REF=TAG,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("For a published tag, use retry marketplace release", result.stdout)

    def test_main_publishes_both_artifact_pairs_and_uses_rendered_public_notes(self):
        create = self.release["create github release"]
        verify = self.release["verify tagged version and preview notes"]
        self.assertLess(list(self.release).index("verify tagged version and preview notes"), list(self.release).index("build"))
        self.assertLess(list(self.release).index("require a new github release"), list(self.release).index("build"))
        self.assertIn('gh release view "$RELEASE_REF"', self.release["require a new github release"])
        self.assertIn("mod_version", verify)
        self.assertIn('scripts/release-notes.py "$version" --output "$RUNNER_TEMP/signport-release-notes.md"', verify)
        self.assertIn('scripts/release-artifacts.py create --version "$version"', self.release["verify release artifacts and create manifest"])
        self.assertIn('--commit "$(git rev-parse HEAD)"', self.release["verify release artifacts and create manifest"])
        self.assertIn('"$RUNNER_TEMP/signport-release-manifest.json"', create)
        self.assertIn("Initial publication requires a tag containing the current release tooling", verify)
        self.assertIn("For a published tag, use retry marketplace release", verify)
        self.assertIn('--verify-tag --title "$RELEASE_REF" --notes-file "$RUNNER_TEMP/signport-release-notes.md"', create)
        self.assertNotIn("--generate-notes", create)
        self.assertNotIn("--clobber", read(".github/workflows/release.yml"))
        for loader, directory in LOADERS.items():
            for suffix in ("", "-sources"):
                artifact = f"{directory}/signport-{loader}-${{version}}{suffix}.jar"
                self.assertIn(artifact, self.release["verify release artifacts and create manifest"])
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
            self.assertIn(f"id: curseforge_{loader}", self.release[f"publish {loader} curseforge release"])
            label = "Fabric" if loader == "fabric" else "NeoForge"
            output = "${{ steps.curseforge_" + loader + ".outputs.curseforge_file_id }}"
            self.assertIn(f"{label} CurseForge file ID: {output}", self.release["report curseforge file ID"])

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
        download = self.retry["download and verify released artifact"]
        self.assertIn("--json isDraft,assets", download)
        self.assertIn("Marketplace retry requires a published GitHub Release", download)
        self.assertIn('manifest_args=(--manifest "$RUNNER_TEMP/signport-release-manifest.json")', download)
        self.assertIn('manifest_args=(--legacy)', download)
        self.assertIn('[[ -f release-source/scripts/release-artifacts.py ]]', download)
        self.assertIn('scripts/release-artifacts.py verify --version "$RELEASE_VERSION"', download)
        self.assertIn('--commit "$(git -C release-source rev-parse HEAD)"', download)
        self.assertIn('--jar "$JAR_PATH" "${manifest_args[@]}"', download)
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

    def test_release_sources_keep_loader_qualified_artifacts_and_real_slug(self):
        for path in (
            ".github/workflows/release.yml", ".github/workflows/retry-marketplace.yml",
            "scripts/upload-modrinth.ps1", "scripts/upload-curseforge.ps1",
        ):
            with self.subTest(path=path):
                text = read(path)
                self.assertNotIn("modern-signport", text)
                self.assertNotRegex(text, r"signport-\$\{?[Vv]ersion\b")

    def test_powershell_reuses_renderer_and_ci_parses_uploaders(self):
        helper = read("scripts/release-notes.ps1")
        self.assertIn('Join-Path $PSScriptRoot "release-notes.py"', helper)
        self.assertIn('"--loader", $Loader', helper)
        self.assertIn('"--override", $Override', helper)
        self.assertIn("$env:PYTHON", helper)
        update = read("scripts/update-release-changelogs.ps1")
        self.assertIn('Join-Path $PSScriptRoot "release-notes.ps1"', update)
        self.assertIn("Read-ReleaseNotes -Version $Version -Root $root -Override $ChangelogPath", update)
        self.assertIn("./scripts/test-publishing-powershell.ps1", read(".github/workflows/build.yml"))
        parser = read("scripts/test-publishing-powershell.ps1")
        self.assertIn("Parser]::ParseFile", parser)
        for marketplace in ("modrinth", "curseforge"):
            self.assertIn(f'"upload-{marketplace}.ps1"', parser)

    def test_upload_metadata_and_defaults(self):
        for marketplace in ("curseforge", "modrinth"):
            publisher = read(f"scripts/upload-{marketplace}.ps1")
            for loader, directory in LOADERS.items():
                self.assertIn(f"{directory}/signport-{loader}-$Version.jar", publisher)
            self.assertIn('Join-Path $PSScriptRoot "release-notes.ps1"', publisher)
            self.assertIn('Read-ReleaseNotes -Version $Version -Root $NotesRoot -Loader $Loader -Override $ChangelogPath', publisher)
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
