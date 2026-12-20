# SignPort agent handoff

SignPort lets Minecraft players create named anchors and use signs as portals. It ships separate Fabric and NeoForge jars. See the [README](README.md) for current commands, sign format, permissions, configuration, and optional client features. The [public changelog](CHANGELOG.md) and [internal changelog](INTERNAL_CHANGELOG.md) record shipped features and maintainer decisions. Keep the original author credit as `approved` for [approved-mc-mods/signport](https://github.com/approved-mc-mods/signport).

## Start here

- Read [gradle.properties](gradle.properties) in your checkout for Minecraft, mod, loader, and dependency versions. Use Java 25 and official Mojang names. Verify Minecraft API names against the dependency jars for the branch under test.
- Check the current branch and worktree with Git. Follow the user's Orca instructions when creating, reviewing, or removing child worktrees.
- Read the scoped instructions for each source root you touch. Keep shared behavior loader-neutral and put transport, lifecycle hooks, permissions, and loader metadata in the corresponding adapters.

| Source root | Ownership |
| --- | --- |
| [src/common](src/common/AGENTS.md) | Commands, anchor storage, sign rules, teleport logic, and shared facades |
| [src/commonClient](src/commonClient/AGENTS.md) | Shared client state, screens, sign editor, and HUD |
| [src/fabric](src/fabric/AGENTS.md) and [src/fabricClient](src/fabricClient/AGENTS.md) | Fabric adapters and optional Fabric integrations |
| [src/neoforge](src/neoforge/AGENTS.md) and [src/neoforgeClient](src/neoforgeClient/AGENTS.md) | NeoForge adapters |
| [src/test](src/test) and [src/neoforgeTest](src/neoforgeTest) | Shared and NeoForge verification |

## Compatibility

- Signs reference stable anchor names. Keep grouping and similar organization in metadata. Adding a rename command would break existing signs.
- Keep server-side gameplay and chat commands usable by vanilla clients. Gate server payloads on loader-specific channel support. Disable client features that rely on synced anchors when connected to a server without the channel.
- Keep optional integrations such as Cloth Config, ModMenu, and BlueMap safe to omit. Keep optional API imports inside guarded loader adapters and persist settings as plain JSON.
- Preserve permission nodes and vanilla fallbacks. Fabric uses fabric-permissions-api with optional LuckPerms. NeoForge registers native permission nodes.
- Store anchors in overworld SavedData with a dimension key on each anchor. Use the nullable `getDataStorage().get(TYPE)` for reads and reserve `computeIfAbsent` for writes so unused worlds do not acquire an anchor file.
- For SavedData migrations, decode legacy and current fields, promote the legacy data, and call `setDirty()` so the next save writes the current format. When cleaning up migrated files, preserve directories containing other data.
- The original anchor UX plan is in Git history (`git show a5d6232:AGENTS.md`). Use the README and changelogs for current behavior.

## Verify and commit

- Run `./gradlew build` on Linux or macOS, or `gradlew.bat build` from the repository on Windows (use `.\gradlew.bat build` in PowerShell). The publishing source check needs `pwsh` on Linux or macOS and `powershell` on Windows. Add `--quiet` and capture output to a log for a compact failure summary.
- Add an Unreleased bullet to [CHANGELOG.md](CHANGELOG.md) for player or admin changes, or [INTERNAL_CHANGELOG.md](INTERNAL_CHANGELOG.md) for maintainer changes. `checkChangelog` covers code and resources in all six production roots, Gradle build inputs including `neoforge/build.gradle`, GitHub workflows, release scripts, marketplace changelogs, and the README. The gate skips the `dependabot[bot]` actor and `dependabot/` branches or GitHub refs.
- Common Java classes ending in `Config`, `Format`, `Resolver`, or `State` need a matching test in `src/test/java`. The full build also checks loader boundaries, jar contents, wrapper checksum, source hygiene, and publishing scripts. See [build.gradle](build.gradle).
- Run `./gradlew checkNeoForgeRuntimeStartupLoad` when the change needs a NeoForge server startup smoke test. Use the [in-game checklist](docs/validation.md) for Fabric permission-provider and live portal behavior, with Minecraft and dependency versions from the branch under test.
- Keep the README aligned with player-facing changes. Review the staged diff and commit completed task changes on the current branch. Preserve unrelated work and staging. Push, merge, or tag only with user authorization. Check GitHub Actions after an authorized push.

## Releases

Follow the [release steps](README.md#releases) and [release workflow](.github/workflows/release.yml). Before pushing release preparation or a release tag, show the user the exact versioned public changelog section and any loader-specific marketplace notes that will be published, then wait for approval. GitHub uses the versioned public changelog section. Modrinth and CurseForge use `changelogs/<version>/fabric.md` and `changelogs/<version>/neoforge.md` when present and fall back to the public notes. The workflow publishes Fabric and NeoForge artifacts from `build/libs` and `neoforge/build/libs`. For a CurseForge retry, use the [retry workflow](.github/workflows/publish-curseforge.yml), which reuses the original GitHub release jar.
