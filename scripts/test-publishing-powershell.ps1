$ErrorActionPreference = "Stop"

foreach ($name in @(
    "release-notes.ps1",
    "update-release-changelogs.ps1",
    "upload-curseforge.ps1",
    "upload-modrinth.ps1"
)) {
    $tokens = $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile(
        (Join-Path $PSScriptRoot $name), [ref] $tokens, [ref] $errors
    )
    if ($errors.Count) {
        throw ("PowerShell syntax error in ${name}: " + ($errors | Out-String))
    }
    Write-Output "Parsed $name"
}
