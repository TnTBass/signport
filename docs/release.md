# SignPort release guide

## Local Linux build

Use JDK 25 and Python 3.11 or newer. Run from the repository root.

```bash
export JAVA_HOME=/path/to/jdk-25
export PATH="$JAVA_HOME/bin:$PATH"
bash ./gradlew build
```

The Gradle checks and PowerShell publishing scripts default to `python3` on Linux and macOS or `python` on Windows. Set `PYTHON` to a Python executable name or path if the default is unavailable, for example `export PYTHON=/path/to/python3.12`. Use just the executable path or name, without arguments.

The build runs unit tests, the publishing source checks, the changelog gate, and the loader boundary and jar checks. The Gradle build and publishing source checks run without PowerShell. GitHub's Linux publishing jobs still use `pwsh` for the marketplace upload utilities.

The packaged jars are `build/libs/signport-fabric-<version>.jar` and `neoforge/build/libs/signport-neoforge-<version>.jar`. Each directory also contains its loader-specific sources jar.

## Prepare the release

1. Set `mod_version` in [gradle.properties](../gradle.properties) to the planned `<major>.<minor>.<patch>+mc<mc-version>` version. The release tag is `v<version>`, for example `v2.3.2+mc26.3`.
2. Move the public entries being shipped from `Unreleased` to the matching version heading in [CHANGELOG.md](../CHANGELOG.md). Update the [internal changelog](../INTERNAL_CHANGELOG.md) for maintainer changes. When a loader needs different marketplace notes, add `changelogs/<version>/fabric.md` or `changelogs/<version>/neoforge.md`.
3. Commit the release preparation locally and run the checks on that clean commit. If verification requires another release-prep change, verify the updated commit and regenerate the notes.

`checkChangelog` combines the paths changed from the base merge point to HEAD with staged, unstaged, and untracked paths. It chooses `BASE_REF`, then `GITHUB_BASE_REF`, then `main`, preferring the corresponding `origin/` ref when available. If it cannot find a merge base, it uses the root commit. It checks changes under the six production Java/resource roots, Gradle configuration, GitHub workflows, scripts, marketplace changelogs, and the README. When those paths change, a public or internal changelog must also change and must contain an `Unreleased` bullet or a versioned section as checked by the gate. The gate skips the Dependabot actor and `dependabot/` branches or refs.

## Verify the candidate

1. Run `bash ./gradlew build` to check both packaged jars. Run `bash ./gradlew checkNeoForgeRuntimeStartupLoad` for the NeoForge ModDev server startup check. This harness loads development classes and resources.
2. Install each packaged mod jar in a fresh server of its own loader, using the Minecraft and loader dependencies from the candidate commit. Follow the [in-game release checklist](validation.md#packaged-release-checks) for startup, vanilla-client fallback, SignPort gameplay, and the optional modded client. Run the Fabric provider checklist and confirm the equivalent NeoForge native permission behavior.
3. Record the candidate commit, tested jar filenames or hashes, Minecraft and loader versions, commands and results, and any pending checks in the internal changelog or project handoff. Record actual results separately for Fabric and NeoForge, including any tests that did not run.

## Preview notes and get approval

Use the exact version from the candidate commit. Run all three commands and share the public output and any loader-specific overrides with Tyler. A loader with a missing or blank override uses the public Markdown on both marketplaces. A missing or empty public section fails the release.

```bash
version=2.3.2+mc26.3
"${PYTHON:-python3}" scripts/release-notes.py "$version"
"${PYTHON:-python3}" scripts/release-notes.py "$version" --loader fabric
"${PYTHON:-python3}" scripts/release-notes.py "$version" --loader neoforge
```

The public output goes to GitHub. The loader-specific outputs go to Modrinth and CurseForge for their respective loaders.

`--root` selects the changelog checkout and defaults to the repository containing the renderer. Relative roots are resolved from your working directory. An absolute `--override` selects that file directly, and a relative override is resolved under `--root`. An explicit override takes precedence over the loader file. If the explicit file is missing or blank, the renderer falls back to the public section.

The standalone upload scripts and [update release changelogs utility](../.github/workflows/update-release-changelogs.yml) accept `-ChangelogPath`. The update utility defaults to public notes, so give it the loader-specific file explicitly when updating a loader's notes. Preview its Markdown with `--override <path>`. Wait for Tyler's approval of the exact notes and verification results before pushing the release preparation or tag or running a manual publish.

## Publish the verified commit

After approval, push the approved release commit and a matching `v<version>` tag pointing at that commit. Tag pushes run the [initial release workflow](../.github/workflows/release.yml). It builds from the exact tag with JDK 25, attaches the Fabric and NeoForge mod and sources jars to GitHub with `signport-release-manifest.json`, and publishes the mod jar for each loader to Modrinth and CurseForge.

For explicitly approved manual initial publication of an existing tag, set `release_ref` to its full tag name and confirm `approved` in the same workflow. `publish_target` selects both loaders (`all`) or NeoForge only. The workflow verifies the tag version against `gradle.properties` and requires a new GitHub Release. The tag must contain the current release tooling. If the workflow reports missing tooling, prepare and verify a new release commit with the tooling before tagging it. For an older tag with an existing GitHub Release, use the marketplace retry workflow.

| Secret | Purpose |
| --- | --- |
| `MODRINTH_TOKEN` | Creates versions for the `signport` Modrinth project. |
| `CURSEFORGE_TOKEN` | Uploads files through the CurseForge Upload API. |
| `CURSEFORGE_PROJECT_ID` | Numeric project ID for SignPort on CurseForge. |

## Check destinations and retry failures

- On GitHub, verify the tag and approved public notes, and check both loaders' mod and sources jars. The manifest records the source commit and the SHA-256 of each runtime jar. Compare the commit with the tag and the hashes with the downloaded jars.
- On Modrinth, verify the Fabric and NeoForge versions, mod jars, Minecraft and loader metadata, and approved notes.
- On CurseForge, verify the Fabric and NeoForge file IDs, mod jars, Minecraft and loader metadata, Client/Server environments, and approved notes. Allow for marketplace processing and confirm whether the file already exists before retrying.

For a failed marketplace upload, obtain approval and run [retry marketplace release](../.github/workflows/retry-marketplace.yml) with the GitHub Release tag, the affected loader, and the failed marketplace. It downloads the exact mod jar from that GitHub Release and renders notes from the tagged checkout.

For releases with a manifest, it checks the selected jar's SHA-256, compares the manifest's source commit with the tag's checked-out commit, and checks the embedded mod metadata. If a tag contains the manifest tooling but its release asset is missing, recover the original manifest before retrying. For older releases that predate the manifest, the retry warns and checks the jar's loader descriptor, SignPort mod ID, and public mod version. Those checks cannot establish the original hash or source commit for a legacy jar.

The retry uploads just the requested loader to the selected marketplace without rebuilding. Check that destination again after the retry. If GitHub has a draft or a missing asset, inspect the initial workflow run and recover using the original jar if available before using marketplace retry.
