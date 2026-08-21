#!/usr/bin/env pwsh
#Requires -Version 7.2

<#
.SYNOPSIS
    Runs one peer's SYSVOL replication plan and reports what happened.

.DESCRIPTION
    samba-sysvol-replication discovers the domain, works out what must not move,
    writes a plan for a single peer, then starts this script in a process of its
    own. The script decides nothing: every command line is fixed by the plan,
    including the ssh options that make an unknown or changed peer host key fail
    the transfer, and including which exit codes are tolerable. It refuses any
    step whose program is not in the plan's own allow list, runs the rest in
    order, and stops at the first intolerable failure, because a pass that could
    not write to the peer must not go on to read from it.

.PARAMETER PlanPath
    The plan file, as written by the Python side.

.OUTPUTS
    One JSON object on standard output: the schema version, the peer, one record
    per step attempted, and the exit code of the step that failed, or zero.

.NOTES
    Part of samba-sysvol-replication, the replication driver recorded as this
    module's PowerShell language exception in MODULE.yaml. The plan and the
    report are the interface tickets 3, 4 and 5 consume; both carry a version.
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateNotNullOrEmpty()]
    [string] $PlanPath
)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'

$SchemaVersion = 1

# A non-zero exit code from rsync is data this script reports, not a terminating
# error, so the newer native-command error behaviour is turned off deliberately.
if (Test-Path -Path 'variable:PSNativeCommandUseErrorActionPreference') {
    $PSNativeCommandUseErrorActionPreference = $false
}

function Invoke-PlanStep {
    <#
    .SYNOPSIS
        Runs one command line from the plan and records its exit code and output.
    .DESCRIPTION
        A step that cannot be started is reported as a record like any other, so
        that a missing rsync reads as a named failure rather than as no report.

        The error preference is Continue for the invocation itself, and only
        there. rsync writes routine progress to stderr - its exit 24 has by
        definition printed "file has vanished" lines - and the 2>&1 below folds
        that stream into the record. Under a Stop preference Windows PowerShell
        turns the first such line into a terminating error, the catch fires, and
        the step's real exit code is lost: a tolerated 24 would be reported as a
        failure to start. The preference is function-scoped, so the rest of the
        script keeps Stop.
    #>
    [CmdletBinding()]
    [OutputType([pscustomobject])]
    param(
        [Parameter(Mandatory)]
        [string[]] $Argv,

        [Parameter(Mandatory)]
        [AllowEmptyCollection()]
        [string[]] $Allowed
    )

    if ($Argv[0] -notin $Allowed) {
        return [pscustomobject]@{
            command  = $Argv -join ' '
            exitCode = 126
            output   = "refused: $($Argv[0]) is not in the plan's allow list"
        }
    }

    $ErrorActionPreference = 'Continue'
    try {
        $arguments = @($Argv | Select-Object -Skip 1)
        $output = & $Argv[0] @arguments 2>&1
        $code = $LASTEXITCODE
    } catch [System.Management.Automation.CommandNotFoundException] {
        $output = $_.Exception.Message
        $code = 127
    } catch {
        $output = $_.Exception.Message
        $code = 125
    }

    # A stderr line arrives wrapped in an ErrorRecord; the record's message is
    # the line itself, and the wrapper is interpreter decoration an operator
    # reading the journal should not have to see past.
    $rendered = @($output) | ForEach-Object {
        if ($_ -is [System.Management.Automation.ErrorRecord]) {
            $_.Exception.Message
        } else {
            $_
        }
    }

    return [pscustomobject]@{
        command  = $Argv -join ' '
        exitCode = $code
        output   = ($rendered | Out-String).TrimEnd()
    }
}

function Read-ReplicationPlan {
    <#
    .SYNOPSIS
        Reads the plan file and refuses anything this driver does not understand.
    #>
    [CmdletBinding()]
    [OutputType([pscustomobject])]
    param(
        [Parameter(Mandatory)]
        [string] $Path
    )

    $plan = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    if ($plan.schemaVersion -ne $SchemaVersion) {
        throw "The plan at $Path is version $($plan.schemaVersion); this driver reads $SchemaVersion."
    }
    if (-not $plan.peer) {
        throw "The plan at $Path names no peer."
    }
    if (-not $plan.steps) {
        throw "The plan at $Path holds no step to run."
    }
    return $plan
}

$plan = Read-ReplicationPlan -Path $PlanPath
$allowed = [string[]] @($plan.allowed)
$tolerated = @($plan.tolerated)
$records = [System.Collections.Generic.List[object]]::new()
$failed = 0

foreach ($step in $plan.steps) {
    $record = Invoke-PlanStep -Argv ([string[]] $step) -Allowed $allowed
    $records.Add($record)
    if ($record.exitCode -notin $tolerated) {
        $failed = $record.exitCode
        break
    }
}

[pscustomobject]@{
    schemaVersion = $SchemaVersion
    peer          = $plan.peer
    address       = $plan.address
    steps         = $records
    failed        = $failed
} | ConvertTo-Json -Depth 5

if ($failed -ne 0) {
    exit 1
}
exit 0
