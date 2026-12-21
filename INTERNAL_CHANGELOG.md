# Internal Changelog

Internal repo, build, workflow, and release-process changes are documented here. These notes are for maintainers and are not published to GitHub Releases, Modrinth, or CurseForge.

## Unreleased

- Merged the [standardized release tooling](docs/release.md) from `809bbfd` into the Minecraft 26.4.1 branch. The full Linux build passed with 96 root and 13 NeoForge JUnit tests, both jar checks, and 16 publishing fixtures. Workflow lint and a local `2.3.3+mc26.4.1` notes fixture passed. The [packaged gameplay checklist](docs/validation.md#packaged-release-checks) and approval of the versioned release notes remain pending.

- Built the Minecraft 26.4.1 port in `07b6da5` against Java 25, Fabric Loader 0.20.0, Fabric API 0.169.5+26.4.1, and NeoForge 26.4.1.0-beta. The local build, Fabric mixin checks, and [CI build](https://github.com/TnTBass/signport/actions/runs/50676157117) passed. A player smoke test passed on Minecraft 26.4.1. The report did not identify a loader or cover the detailed checks for command permissions, vanilla-client suggestions, and client screens.

- Applied the review of `eb29b2f`. Initial releases attach a source commit and SHA-256 manifest for both runtime jars. Marketplace retries verify it or check embedded metadata for pre-manifest tags. Manual initial publication requires the current tooling at the tag. The changelog updater shares the notes renderer, and the [release guide](docs/release.md) describes the Python 3.11 minimum, `PYTHON`, and notes paths.
  - Verified with Corretto 25.0.5.1 using `bash ./gradlew build --offline --quiet` without PowerShell on PATH. All 16 source and fixture tests passed, including an explicit `PYTHON` executable. Manifest creation and verification passed for both packaged jars. Actionlint 1.7.12, publisher syntax checks, and mocked PowerShell upload and changelog-update checks passed. Packaged gameplay checks below remain pending.

- Standardized the [release process](docs/release.md). The local build uses Python for publishing checks, the initial publish checks out the exact release tag, and marketplace retries reuse the selected GitHub release jar and notes from that tag.
  - Verified on Linux with Corretto 25.0.5.1 and Minecraft 26.3. `bash ./gradlew build --quiet` passed without PowerShell on PATH and produced both mod and sources jars. The root suite passed 95 tests and NeoForge passed 13. `checkReleasePublishingSources` passed all nine Python tests for notes, dispatch and tag checkout, artifacts, and retries. The PowerShell publishers parsed and passed mocked metadata checks against tagged notes.
  - `checkNeoForgeRuntimeStartupLoad` passed metadata, mixin, mod classloader, server startup, and entrypoint markers in the NeoForge 26.3.0.8-beta ModDev harness. Dedicated server startup, vanilla-client fallback, permissions (Fabric LuckPerms and NeoForge native), portal and anchor gameplay, and optional modded-client behavior remain pending on both packaged jars. See the [in-game checklist](docs/validation.md#packaged-release-checks).

- Updated the agent handoff and release guidance for Fabric and NeoForge. The changelog gate now covers both loaders’ production sources and resources, NeoForge build configuration, release scripts, and marketplace notes.

- Updated Gradle, JUnit, the compile-only BlueMap API, and pinned GitHub Actions; grouped weekly Dependabot version updates by ecosystem.
- Added required Client/Server environment metadata to CurseForge uploads and made CurseForge retries reuse the original GitHub release jars.

## 2.3.2+mc26.3 - 2026-09-21

- Updated the Fabric/NeoForge build toolchains and optional ModMenu API for Minecraft 26.3; constrained loader metadata to the supported Minecraft 26.3 series.
- Added per-loader marketplace release notes, with the public changelog as the fallback for releases without loader-specific notes.

## 2.3.1+mc26.2 - 2026-07-13

- Embedded the version plus a unique build identifier in both loader manifests, including a dirty-content fingerprint for uncommitted local test builds.
- Retargeted the multiloader Fabric and NeoForge local build inputs and runtime-validation metadata to Minecraft 26.2.
- Added a bounded NeoForge runtime startup/load check that launches the local ModDev server harness, verifies SignPort metadata, mixin, classloader, server-start, and entrypoint markers, then stops the server.
- Added a local NeoForge ModDev server run harness and strengthened the runtime/load boundary check to validate the generated runServer launch script and SignPort mod-folder wiring.
- Added the initial NeoForge runtime/load boundary check that exercises ModDev launch-script generation and verifies the packaged metadata and entrypoint artifacts.
- Wired the NeoForge subproject through ModDev Gradle while preserving the loader-qualified Fabric and NeoForge artifact boundary.
- Moved the shared SignPort icon into the common resource root and kept Fabric client keybind translations in the Fabric client resource root so Fabric and NeoForge jars do not leak loader-specific metadata.
- Normalized future Fabric and NeoForge build artifact filenames to include the loader before the mod version and pinned Java source compilation to UTF-8 for Windows builds.
- Wired the NeoForge client payload/status/anchor-sync transport runtime through loader-native client handlers and capability-gated sends.
- Wired the NeoForge payload/status/anchor-sync transport slice through loader-native payload registration and capability-gated server sends.
- Wired NeoForge portal sign use/break events and enabled the shared sign create/edit protection mixin for the sign-event adapter slice, with source-contract tests until a NeoForge runtime harness is added.
- Wired the first NeoForge runtime bootstrap slice for config/version setup, command/lifecycle hooks, and native permission node registration.
- Added the initial NeoForge source-root, metadata, and build skeleton for the multiloader baseline.
- Added common permission policy and payload channel contract seams for the multiloader boundary.
- Began the multiloader transition with Fabric-preserving common/Fabric source roots and loader-boundary checks.
- Hardened CurseForge upload verification to detect API error payloads, report the returned file ID, use the real SignPort CurseForge slug, and gate the CurseForge-only retry workflow.
- Added a release recovery workflow for retrying CurseForge uploads after upstream API failures.
