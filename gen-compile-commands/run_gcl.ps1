# Nightly clangd database for the seven local MCU workspaces.
# APA: regenerate APP/.vscode/compile_commands.json.
# J6B: retarget directory in output/objs/compile_commands.json. Does not compile.
$ErrorActionPreference = "Continue"
$Python = "C:\Users\jinchao.liu\AppData\Local\Programs\Python\Python310\python.exe"
$Script = "E:\AI_Tools\gen-compile-commands\gen_compile_commands.py"
$LogFile = "E:\AI_Tools\gen-compile-commands\gcl.log"
$Failed = 0

$Jobs = @(
    @("apa", "apa04"),
    @("apa", "apa02"),
    @("apa", "apa01"),
    @("j6", "wq"),
    @("j6", "zy"),
    @("j6", "cl"),
    @("j6", "i9")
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
    Write-Host $line
}

Rotate-Log $LogFile
$env:PYTHONIOENCODING = "utf-8"
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8

if (-not (Test-Path $Python)) {
    Write-Log "GCL_ERROR python not found: $Python"
    exit 1
}
if (-not (Test-Path $Script)) {
    Write-Log "GCL_ERROR script not found: $Script"
    exit 1
}

Write-Log "GCL_START jobs=$($Jobs.Count)"

foreach ($job in $Jobs) {
    $kind = $job[0]
    $name = $job[1]
    Write-Log ("GCL_RUN {0} {1}" -f $kind, $name)
    $raw = & $Python $Script $kind $name 2>&1
    $code = $LASTEXITCODE
    foreach ($item in @($raw)) {
        Write-Log ("GCL_OUT {0} {1} {2}" -f $kind, $name, [string]$item)
    }
    if ($code -ne 0) {
        Write-Log ("GCL_ERROR {0} {1} exit {2}" -f $kind, $name, $code)
        $Failed = 1
    } else {
        Write-Log ("GCL_OK {0} {1}" -f $kind, $name)
    }
}

if ($Failed -eq 0) {
    Write-Log "GCL_DONE ok"
} else {
    Write-Log "GCL_DONE with_errors"
}
exit $Failed
