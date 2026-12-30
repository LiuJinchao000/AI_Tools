# Daily sync for MCU local workspaces.
# - repo sync, then checkout manifest branches
# - evening task passes -Build to compile clean J6B trees
param(
    [switch]$Build
)

$ErrorActionPreference = "Continue"
$Python = "C:\Users\jinchao.liu\AppData\Local\Programs\Python\Python310\python.exe"
$RepoLauncher = "C:\Users\jinchao.liu\bin\repo"
$Git = "C:\Program Files\Git\cmd\git.exe"
$BranchCheckout = "E:\AI_Tools\sync-mcu-dev-repos\checkout_manifest_branches.py"
$StatusParser = "E:\AI_Tools\sync-mcu-dev-repos\parse_repo_status.py"
$LogFile = "E:\AI_Tools\sync-mcu-dev-repos\sync.log"
$StampDir = "E:\AI_Tools\sync-mcu-dev-repos\build-stamps"
$Failed = 0
$SyncOk = @{}
$DirtyByRoot = @{}

$RepoWorkspaces = @(
    "E:\J6B_AD26IDV01_REPO",
    "E:\J6B_AD26IDV01_CARLA_REPO",
    "E:\J6B_RD25IDV03_REPO",
    "E:\J6B_AD26IDV09_REPO",
    "E:\AD25APA04_REPO",
    "E:\AD26APA01_REPO",
    "E:\AD26APA02_REPO"
)

$GitWorkspaces = @(
)

function Rotate-Log([string]$Path) {
    if (-not (Test-Path $Path)) {
        return
    }
    $item = Get-Item $Path
    if ($item.Length -lt 512KB) {
        return
    }
    $keep = Get-Content -Path $Path -Tail 1500 -ErrorAction SilentlyContinue
    if ($keep) {
        Set-Content -Path $Path -Value $keep -Encoding UTF8
    }
}

function Write-Log([string]$Message) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    # Use Host so log lines do not pollute function return values.
    Write-Host $line
}

function Convert-CommandOutput($raw) {
    $lines = @()
    foreach ($item in @($raw)) {
        if ($item -is [System.Management.Automation.ErrorRecord]) {
            $text = [string]$item.Exception.Message
        } else {
            $text = [string]$item
        }
        $lines += ($text -replace '\x1b\[[0-9;]*[A-Za-z]', '')
    }
    return $lines
}

function Get-DirtyFilePath([string]$Entry) {
    $text = $Entry.Trim()
    $parts = $text -split '\s+', 2
    if ($parts.Count -lt 2) {
        return $text.Replace('\', '/')
    }
    return $parts[1].Replace('\', '/')
}

function Test-EditorOnlyFile([string]$Path) {
    $norm = $Path.Replace('\', '/').TrimStart('/')
    return ($norm -eq ".vscode") -or $norm.StartsWith(".vscode/")
}

function Test-CompileProject([string]$Path) {
    $norm = $Path.Replace('\', '/').TrimEnd('/')
    return ($norm -eq "mcu_sdk") -or $norm.StartsWith("mcu_sdk/")
}

function Get-WorkspaceFingerprint([string]$Root) {
    $listFile = Join-Path $Root ".repo\project.list"
    if (-not (Test-Path $listFile)) {
        return $null
    }
    $rows = @()
    foreach ($raw in Get-Content -Path $listFile) {
        $rel = ([string]$raw).Trim().Replace('\', '/')
        if (-not $rel) {
            continue
        }
        $projDir = Join-Path $Root ($rel.Replace('/', '\'))
        if (-not (Test-Path $projDir)) {
            $rows += "{0} missing" -f $rel
            continue
        }
        $head = & $Git -C $projDir rev-parse HEAD 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $head) {
            $rows += "{0} unknown" -f $rel
            continue
        }
        $rows += "{0} {1}" -f $rel, ([string]$head).Trim()
    }
    return ($rows -join "`n")
}

function Get-StampPath([string]$Root) {
    return (Join-Path $StampDir ((Split-Path $Root -Leaf) + ".txt"))
}

function Test-BuildReady([string]$Root) {
    $name = Split-Path $Root -Leaf
    if (-not $SyncOk.ContainsKey($Root)) {
        return "sync not ready"
    }
    $dirty = $DirtyByRoot[$Root]
    if ($dirty) {
        foreach ($prop in @($dirty.PSObject.Properties)) {
            if (-not (Test-CompileProject $prop.Name)) {
                continue
            }
            $blockers = @()
            foreach ($entry in @($prop.Value)) {
                $filePath = Get-DirtyFilePath ([string]$entry)
                if (-not (Test-EditorOnlyFile $filePath)) {
                    $blockers += $filePath
                }
            }
            if ($blockers.Count -gt 0) {
                return ("compile tree dirty: {0}" -f $prop.Name)
            }
        }
    }
    $db = Join-Path $Root "mcu_sdk\output\objs\compile_commands.json"
    $stampPath = Get-StampPath $Root
    $fingerprint = Get-WorkspaceFingerprint $Root
    if ($fingerprint -and (Test-Path $stampPath) -and (Test-Path $db)) {
        $previous = [System.IO.File]::ReadAllText($stampPath)
        if ($previous -and ($previous.Trim() -eq $fingerprint.Trim())) {
            return "heads unchanged"
        }
    }
    return $null
}

function Checkout-ManifestBranches([string]$Root, [string[]]$SkipPaths) {
    $name = Split-Path $Root -Leaf
    $manifest = Join-Path $Root ".repo\manifests\default.xml"
    if (-not (Test-Path $manifest)) {
        Write-Log ("BRANCH_ERROR {0} missing default.xml" -f $name)
        return 1
    }
    if (-not (Test-Path $BranchCheckout)) {
        Write-Log ("BRANCH_ERROR {0} missing checkout script" -f $name)
        return 1
    }

    $env:SYNCBR_ROOT = $Root
    $env:SYNCBR_MANIFEST = $manifest
    $env:SYNCBR_GIT = $Git
    $env:SYNCBR_SKIP = (@($SkipPaths) -join "|")
    $branchRaw = & $Python $BranchCheckout 2>&1
    $branchCode = $LASTEXITCODE
    $branchLines = Convert-CommandOutput $branchRaw
    foreach ($item in $branchLines) {
        if ($item) {
            Write-Log ("BRANCH_DETAIL {0} {1}" -f $name, $item.Trim())
        }
    }
    if ($branchCode -ne 0) {
        Write-Log ("BRANCH_ERROR {0} exit {1}" -f $name, $branchCode)
        return $branchCode
    }
    Write-Log ("BRANCH_OK {0}" -f $name)
    return 0
}

function Sync-RepoWorkspace([string]$Root) {
    $name = Split-Path $Root -Leaf
    if (-not (Test-Path (Join-Path $Root ".repo"))) {
        Write-Log ("SYNC_ERROR {0} missing .repo" -f $name)
        return 1
    }

    Push-Location $Root
    try {
        if (-not (Test-Path $StatusParser)) {
            Write-Log ("SYNC_ERROR {0} missing status parser" -f $name)
            return 1
        }
        $statusRaw = & $Python $StatusParser --root $Root --python $Python --repo $RepoLauncher 2>&1
        $statusCode = $LASTEXITCODE
        $statusLines = Convert-CommandOutput $statusRaw
        if ($statusCode -ne 0) {
            Write-Log ("SYNC_ERROR {0} repo status failed: {1}" -f $name, (($statusLines | Select-Object -Last 10) -join " | "))
            return 1
        }
        try {
            $status = ($statusLines -join "`n") | ConvertFrom-Json
        } catch {
            Write-Log ("SYNC_ERROR {0} repo status parse failed: {1}" -f $name, (($statusLines | Select-Object -Last 10) -join " | "))
            return 1
        }

        $dirtyPaths = @()
        if ($status.dirty) {
            $DirtyByRoot[$Root] = $status.dirty
            foreach ($prop in @($status.dirty.PSObject.Properties)) {
                $dirtyPaths += $prop.Name
                $files = @($prop.Value)
                Write-Log ("SYNC_SKIP {0} {1} dirty ({2})" -f $name, $prop.Name, $files.Count)
                foreach ($item in ($files | Select-Object -First 5)) {
                    Write-Log ("SYNC_SKIP_DETAIL {0} {1} {2}" -f $name, $prop.Name, $item)
                }
            }
        }

        $cleanPaths = @($status.clean)
        if ($cleanPaths.Count -eq 0) {
            Write-Log ("SYNC_SKIP {0} all projects dirty" -f $name)
            return 0
        }

        $syncArgs = @($RepoLauncher, "sync", "-c", "-j1") + $cleanPaths
        $syncRaw = & $Python @syncArgs 2>&1
        $code = $LASTEXITCODE
        $syncLines = Convert-CommandOutput $syncRaw
        if ($code -ne 0) {
            Write-Log ("SYNC_ERROR {0} repo sync exit {1}: {2}" -f $name, $code, (($syncLines | Select-Object -Last 20) -join " | "))
            return $code
        }

        Write-Log ("SYNC_OK {0} repo sync clean={1} dirty={2}" -f $name, $cleanPaths.Count, $dirtyPaths.Count)
        $branchCode = Checkout-ManifestBranches $Root $dirtyPaths
        if ($branchCode -ne 0) {
            return $branchCode
        }
        $SyncOk[$Root] = $true
        return 0
    } finally {
        Pop-Location
    }
}

function Sync-GitWorkspace([string]$Root) {
    $name = Split-Path $Root -Leaf
    if (-not (Test-Path (Join-Path $Root ".git"))) {
        Write-Log ("SYNC_ERROR {0} not a git repo" -f $name)
        return 1
    }

    Push-Location $Root
    try {
        $branch = (& $Git rev-parse --abbrev-ref HEAD 2>&1)
        if ($LASTEXITCODE -ne 0) {
            Write-Log ("SYNC_ERROR {0} cannot read branch: {1}" -f $name, $branch)
            return 1
        }
        $branch = [string]$branch

        $porcelain = & $Git status --porcelain 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Log ("SYNC_ERROR {0} git status failed: {1}" -f $name, $porcelain)
            return 1
        }
        if ($porcelain) {
            $count = @($porcelain).Count
            Write-Log ("SYNC_SKIP {0} dirty on {1} ({2})" -f $name, $branch, $count)
            foreach ($item in (@($porcelain) | Select-Object -First 10)) {
                Write-Log ("SYNC_SKIP_DETAIL {0} {1}" -f $name, ([string]$item).Trim())
            }
            return 0
        }

        $fetchOut = Convert-CommandOutput (& $Git fetch origin 2>&1)
        if ($LASTEXITCODE -ne 0) {
            Write-Log ("SYNC_ERROR {0} fetch failed: {1}" -f $name, (($fetchOut | Select-Object -Last 10) -join " | "))
            return 1
        }

        $behind = & $Git rev-list --count "HEAD..@{u}" 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Log ("SYNC_ERROR {0} no upstream for {1}: {2}" -f $name, $branch, $behind)
            return 1
        }
        $behindCount = [int]$behind
        if ($behindCount -eq 0) {
            Write-Log ("SYNC_IDLE {0} {1} up to date" -f $name, $branch)
            return 0
        }

        $oldHead = (& $Git rev-parse --short HEAD).Trim()
        $pullOut = Convert-CommandOutput (& $Git pull --ff-only 2>&1)
        if ($LASTEXITCODE -ne 0) {
            Write-Log ("SYNC_ERROR {0} ff-only failed (behind {1}): {2}" -f $name, $behindCount, (($pullOut | Select-Object -Last 10) -join " | "))
            return 1
        }

        $newHead = (& $Git rev-parse --short HEAD).Trim()
        Write-Log ("SYNC_OK {0} {1} {2} -> {3} (+{4})" -f $name, $branch, $oldHead, $newHead, $behindCount)
        return 0
    } finally {
        Pop-Location
    }
}

Rotate-Log $LogFile

if (-not (Test-Path $Git)) {
    Write-Log "SYNC_ERROR git not found: $Git"
    exit 1
}
if (-not (Test-Path $Python)) {
    Write-Log "SYNC_ERROR python not found: $Python"
    exit 1
}
if (-not (Test-Path $RepoLauncher)) {
    Write-Log "SYNC_ERROR repo launcher not found: $RepoLauncher"
    exit 1
}
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUNBUFFERED = "1"

Write-Log ("SYNC_START workspaces={0} build={1}" -f ($RepoWorkspaces.Count + $GitWorkspaces.Count), [int][bool]$Build)

foreach ($root in $RepoWorkspaces) {
    $rc = Sync-RepoWorkspace $root
    if ($rc -ne 0) { $Failed = 1 }
}

foreach ($root in $GitWorkspaces) {
    $rc = Sync-GitWorkspace $root
    if ($rc -ne 0) { $Failed = 1 }
}

if ($Failed -eq 0) {
    Write-Log "SYNC_DONE ok"
} else {
    Write-Log "SYNC_DONE with_errors"
}

# Evening task passes -Build so scons can refresh compile_commands.json.
# Morning run stops after sync; clangd is updated afterwards by the cmd wrapper.
if ($Build) {
    if (-not (Test-Path $StampDir)) {
        New-Item -ItemType Directory -Path $StampDir | Out-Null
    }
    $J6Builds = @(
        @{ Root = "E:\J6B_AD26IDV01_REPO"; Board = "plus" },
        @{ Root = "E:\J6B_AD26IDV01_CARLA_REPO"; Board = "carla" },
        @{ Root = "E:\J6B_RD25IDV03_REPO"; Board = "plus" },
        @{ Root = "E:\J6B_AD26IDV09_REPO"; Board = "plus" }
    )
    foreach ($job in $J6Builds) {
        $name = Split-Path $job.Root -Leaf
        $skipReason = Test-BuildReady $job.Root
        if ($skipReason) {
            Write-Log ("BUILD_SKIP {0} {1}" -f $name, $skipReason)
            continue
        }
        $buildDir = Join-Path $job.Root "mcu_sdk\build"
        if (-not (Test-Path $buildDir)) {
            Write-Log ("BUILD_ERROR {0} missing build dir" -f $name)
            $Failed = 1
            continue
        }
        Write-Log ("BUILD_START {0} lite evm {1} j6b" -f $name, $job.Board)
        Push-Location $buildDir
        try {
            $buildRaw = & $Python build_autosar.py lite evm $job.Board j6b 2>&1
            $buildCode = $LASTEXITCODE
            $buildLines = Convert-CommandOutput $buildRaw
            if ($buildCode -ne 0) {
                Write-Log ("BUILD_ERROR {0} exit {1}: {2}" -f $name, $buildCode, (($buildLines | Select-Object -Last 20) -join " | "))
                $Failed = 1
            } else {
                Write-Log ("BUILD_OK {0}" -f $name)
                $fingerprint = Get-WorkspaceFingerprint $job.Root
                if ($fingerprint) {
                    $utf8 = New-Object System.Text.UTF8Encoding $false
                    [System.IO.File]::WriteAllText((Get-StampPath $job.Root), $fingerprint, $utf8)
                }
            }
        } finally {
            Pop-Location
        }
    }
}

exit $Failed
