param(
    [string] $Slug = "signport",
    [ValidateSet("fabric", "neoforge")]
    [string] $Loader = "fabric",
    [string] $Version = "",
    [string] $JarPath = "",
    [string] $SourcesJarPath = "",
    [string] $ChangelogPath = "",
    [string] $NotesRoot = "",
    [switch] $SkipListingSync
)

$ErrorActionPreference = "Stop"

$token = $env:MODRINTH_TOKEN
if ([string]::IsNullOrWhiteSpace($token)) {
    throw "MODRINTH_TOKEN is not set."
}

$root = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($Version)) {
    $gradleProperties = Get-Content -LiteralPath (Join-Path $root "gradle.properties")
    $Version = ($gradleProperties | Where-Object { $_ -like "mod_version=*" } | Select-Object -First 1) -replace "^mod_version=", ""
}

if ([string]::IsNullOrWhiteSpace($Version)) {
    throw "Version was not provided and could not be read from gradle.properties."
}

if ([string]::IsNullOrWhiteSpace($JarPath)) {
    $JarPath = if ($Loader -eq "fabric") {
        "build/libs/signport-fabric-$Version.jar"
    } else {
        "neoforge/build/libs/signport-neoforge-$Version.jar"
    }
}

$minecraftVersion = $Version -replace "^.*\+mc", ""
$displayVersion = $Version -replace "\+mc.*$", ""
$uploadDir = Join-Path $root "build/modrinth-upload"
$versionDataPath = Join-Path $uploadDir "modrinth-version-data.json"
New-Item -ItemType Directory -Force -Path $uploadDir | Out-Null
$curl = if ($IsWindows) { "curl.exe" } else { "curl" }

if ([string]::IsNullOrWhiteSpace($NotesRoot)) {
    $NotesRoot = $root
}
$python = if ($IsWindows) { "python" } else { "python3" }
$notesFile = Join-Path $uploadDir "release-notes.md"
$notesArgs = @($Version, "--loader", $Loader, "--root", $NotesRoot, "--output", $notesFile)
if (![string]::IsNullOrWhiteSpace($ChangelogPath)) {
    $notesArgs += @("--override", $ChangelogPath)
}
& $python (Join-Path $PSScriptRoot "release-notes.py") @notesArgs
if ($LASTEXITCODE -ne 0) {
    throw "Could not render $Loader release notes for $Version."
}
$changelog = Get-Content -Raw -LiteralPath $notesFile -Encoding UTF8

# Resolve the slug to a base62 project ID — the version creation endpoint
# does not accept slugs containing characters outside base62 (e.g. '-').
$headers = @{
    "Authorization" = $token
    "User-Agent" = "TnTBass/signport Modrinth upload"
    "Accept" = "application/json"
}
$project = Invoke-RestMethod `
    -Uri "https://api.modrinth.com/v2/project/$Slug" `
    -Headers $headers
if ($null -eq $project -or [string]::IsNullOrWhiteSpace($project.id)) {
    throw "Could not resolve Modrinth project '$Slug' to an ID. Check that the project exists and the slug is correct."
}
$projectId = $project.id

# Sync the project description from docs/modrinth-listing.md.
# Initial releases sync the listing. Artifact-only retries skip it.
if (!$SkipListingSync) {
    $listingDoc = Join-Path $root "docs/modrinth-listing.md"
    if (Test-Path -LiteralPath $listingDoc) {
        $listingContent = (Get-Content -Raw -LiteralPath $listingDoc) -replace "`r`n", "`n"
        $descMatch = [regex]::Match($listingContent, '## Project Description\n+````markdown\n([\s\S]*?)````')
        if ($descMatch.Success) {
            $descBody = $descMatch.Groups[1].Value.TrimEnd()
            $descPayload = [System.Text.Encoding]::UTF8.GetBytes((@{
                        body        = $descBody
                        client_side = "optional"
                        server_side = "required"
                    } | ConvertTo-Json -Depth 2))
            try {
                Invoke-RestMethod `
                    -Uri "https://api.modrinth.com/v2/project/$Slug" `
                    -Method PATCH `
                    -Headers $headers `
                    -ContentType "application/json" `
                    -Body $descPayload | Out-Null
                Write-Host "[SignPort] Synced Modrinth project description from docs/modrinth-listing.md."
            } catch {
                Write-Warning "[SignPort] Failed to sync Modrinth project description: $_"
            }
        } else {
            Write-Warning "[SignPort] Could not find '## Project Description' block in docs/modrinth-listing.md — description not synced."
        }
    } else {
        Write-Warning "[SignPort] docs/modrinth-listing.md not found — Modrinth project description was not synced."
    }
}

$dependencies = @()
if ($Loader -eq "fabric") {
    $dependencies += @{
        project_id = "P7dR8mSH"
        version_id = $null
        file_name = $null
        dependency_type = "required"
    }
}

$versionData = @{
    name = "SignPort $displayVersion for Minecraft $minecraftVersion"
    version_number = $Version
    changelog = $changelog
    dependencies = $dependencies
    game_versions = @($minecraftVersion)
    version_type = "release"
    loaders = @($Loader)
    featured = $true
    status = "listed"
    project_id = $projectId
    file_parts = @("file")
    primary_file = "file"
}

if (![string]::IsNullOrWhiteSpace($SourcesJarPath)) {
    $versionData.file_parts += "sources"
}

$versionData = $versionData | ConvertTo-Json -Depth 10
$versionData | Set-Content -LiteralPath $versionDataPath -Encoding UTF8

$jar = Get-Item -LiteralPath (Join-Path $root $JarPath)

$curlArgs = @(
    "-sS",
    "-X", "POST", "https://api.modrinth.com/v2/version",
    "-H", "Authorization: $token",
    "-H", "User-Agent: TnTBass/signport Modrinth upload",
    "-H", "Accept: application/json",
    "-F", "data=<$versionDataPath;type=application/json",
    "-F", "file=@$($jar.FullName)"
)
if (![string]::IsNullOrWhiteSpace($SourcesJarPath)) {
    $sources = Get-Item -LiteralPath (Join-Path $root $SourcesJarPath)
    $curlArgs += @("-F", "sources=@$($sources.FullName)")
}

$versionResponse = & $curl @curlArgs

if ($LASTEXITCODE -ne 0) {
    throw "curl failed while creating Modrinth version."
}

$modrinthVersion = $versionResponse | ConvertFrom-Json
if ($modrinthVersion.error) {
    throw "Modrinth version creation failed: $($modrinthVersion.error): $($modrinthVersion.description)"
}

[pscustomobject]@{
    ProjectSlug = $Slug
    ProjectUrl = "https://modrinth.com/mod/$Slug"
    VersionId = $modrinthVersion.id
    VersionNumber = $modrinthVersion.version_number
    VersionStatus = $modrinthVersion.status
    VersionUrl = "https://modrinth.com/mod/$Slug/version/$($modrinthVersion.id)"
} | ConvertTo-Json -Depth 4
