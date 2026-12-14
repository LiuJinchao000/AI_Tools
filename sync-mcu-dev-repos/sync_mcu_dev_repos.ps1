# Daily sync for MCU local workspaces.
# - J6B_AD26IDV01_REPO / J6B_AD26IDV01_CARLA_REPO / J6B_RD25IDV03_REPO / AD25APA04_REPO / AD26APA01_REPO / AD26APA02_REPO: repo sync
$ErrorActionPreference = "Continue"
$Python = "C:\Users\jinchao.liu\AppData\Local\Programs\Python\Python310\python.exe"
$RepoLauncher = "C:\Users\jinchao.liu\bin\repo"
$Git = "C:\Program Files\Git\cmd\git.exe"
$LogFile = "E:\AI_Tools\sync-mcu-dev-repos\sync.log"
$Failed = 0

$RepoWorkspaces = @(
    "E:\J6B_AD26IDV01_REPO",
    "E:\J6B_AD26IDV01_CARLA_REPO",
    "E:\J6B_RD25IDV03_REPO",
    "E:\AD25APA04_REPO",
    "E:\AD26APA01_REPO",
    "E:\AD26APA02_REPO"
)

$GitWorkspaces = @(
)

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
            $lines += [string]$item.Exception.Message
        } else {
            $lines += [string]$item
        }
    }
    return $lines
}

function Sync-RepoWorkspace([string]$Root) {
    $name = Split-Path $Root -Leaf
    if (-not (Test-Path (Join-Path $Root ".repo"))) {
        Write-Log ("SYNC_ERROR {0} missing .repo" -f $name)
        return 1
    }

    Push-Location $Root
    try {
        $statusRaw = & $Python $RepoLauncher status 2>&1
        $statusLines = Convert-CommandOutput $statusRaw
        if ($LASTEXITCODE -ne 0) {
            Write-Log ("SYNC_ERROR {0} repo status failed: {1}" -f $name, (($statusLines | Select-Object -Last 10) -join " | "))
            return 1
        }

        $dirty = @($statusLines | Where-Object { $_ -match '^\s+[MADRCUm]\S*\t' })
        if ($dirty.Count -gt 0) {
            Write-Log ("SYNC_SKIP {0} dirty ({1})" -f $name, $dirty.Count)
            foreach ($item in ($dirty | Select-Object -First 10)) {
                Write-Log ("SYNC_SKIP_DETAIL {0} {1}" -f $name, $item.Trim())
            }
            return 0
        }

        $syncRaw = & $Python $RepoLauncher sync -c -j8 2>&1
        $code = $LASTEXITCODE
        $syncLines = Convert-CommandOutput $syncRaw
        if ($code -ne 0) {
            Write-Log ("SYNC_ERROR {0} repo sync exit {1}: {2}" -f $name, $code, (($syncLines | Select-Object -Last 20) -join " | "))
            return $code
        }

        Write-Log ("SYNC_OK {0} repo sync" -f $name)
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

Write-Log "SYNC_START workspaces=$($RepoWorkspaces.Count + $GitWorkspaces.Count)"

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
exit $Failed
