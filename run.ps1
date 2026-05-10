#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Launch MeetIQ.

.DESCRIPTION
    Wraps the CLI and dashboard into one entry point.

    Subcommands (passed through to the Typer CLI):
        process <path>          Transcribe and summarize audio/text files
        list                    List all stored meetings
        show <stem>             Show a meeting summary
        search "<query>"        Search across transcripts
        listen [<dir>]          Watch a folder for new audio files

    Special subcommand:
        dashboard               Launch the Streamlit web dashboard

.EXAMPLE
    .\run.ps1 dashboard
    .\run.ps1 process recordings\
    .\run.ps1 list
    .\run.ps1 show 20260428_sai_newrez
    .\run.ps1 search "action items"
#>

param(
    [Parameter(Position = 0, ValueFromRemainingArguments)]
    [string[]] $Args
)

$ProjectRoot = $PSScriptRoot
Set-Location $ProjectRoot

if ($Args.Count -eq 0 -or $Args[0] -eq 'dashboard') {
    Write-Host "Starting Streamlit dashboard..." -ForegroundColor Cyan
    streamlit run "$ProjectRoot\src\dashboard\streamlit_app.py"
} else {
    python -m src.cli @Args
}
