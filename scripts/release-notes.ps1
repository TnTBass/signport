function Read-ReleaseNotes {
    param(
        [string] $Version,
        [string] $Root,
        [string] $Loader,
        [string] $Override
    )

    $python = $env:PYTHON
    if ([string]::IsNullOrWhiteSpace($python)) {
        $python = if ($IsWindows) { "python" } else { "python3" }
    }
    $notesFile = [System.IO.Path]::GetTempFileName()
    try {
        $notesArgs = @($Version, "--root", $Root, "--output", $notesFile)
        if (![string]::IsNullOrWhiteSpace($Loader)) {
            $notesArgs += @("--loader", $Loader)
        }
        if (![string]::IsNullOrWhiteSpace($Override)) {
            $notesArgs += @("--override", $Override)
        }
        & $python (Join-Path $PSScriptRoot "release-notes.py") @notesArgs
        if ($LASTEXITCODE -ne 0) {
            throw "Could not render release notes for $Version."
        }
        Get-Content -Raw -LiteralPath $notesFile -Encoding UTF8
    } finally {
        Remove-Item -LiteralPath $notesFile
    }
}
