<#
.SYNOPSIS
    SpikeAI v2 L2 独立语义复核与 OpenCodeReview 快捷封装脚本

.DESCRIPTION
    结合仓库根目录 `.opencodereview/rule.json` 与 `scripts/review_diff.py` 风险分层摘要，
    支持对暂存区、指定提交、Tier 1 高危核心变更及指定目录执行语义复核与本地 WebUI 回放。

.PARAMETER Staged
    仅审查 Git 暂存区变更。

.PARAMETER Commit
    审查指定 Git Commit Hash（例如 `-Commit abc1234`）。

.PARAMETER Delegate
    以委托模式（Delegation Mode）预览待审清单与绑定规约，免 API Key。

.PARAMETER Tier1
    调用 `scripts/review_diff.py --tier 1` 输出 Tier 1 高危核心变更与断言弱化扫描摘要。

.PARAMETER Scan
    全量扫描指定目录或文件（例如 `-Scan backend/src/app/core`）。

.PARAMETER Viewer
    启动本地 OpenCodeReview WebUI 查看器（默认端口 5483）。

.PARAMETER Config
    启动 OCR 模型提供商交互式配置向导。

.PARAMETER NoPause
    执行完毕后直接退出，不等待按键（适用于自动化脚本）。
#>

[CmdletBinding(DefaultParameterSetName = 'Default')]
param(
    [Parameter(ParameterSetName = 'Staged')]
    [Alias('s')]
    [switch]$Staged,

    [Parameter(ParameterSetName = 'Commit')]
    [Alias('c')]
    [string]$Commit,

    [Parameter(ParameterSetName = 'Delegate')]
    [Alias('d')]
    [switch]$Delegate,

    [Parameter(ParameterSetName = 'Tier1')]
    [Alias('t')]
    [switch]$Tier1,

    [Parameter(ParameterSetName = 'Scan')]
    [string]$Scan,

    [Parameter(ParameterSetName = 'Viewer')]
    [Alias('v')]
    [switch]$Viewer,

    [Parameter(ParameterSetName = 'Config')]
    [switch]$Config,

    [switch]$NoPause
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Write-BrandHeader {
    Write-Host "==================================================================" -ForegroundColor DarkYellow
    Write-Host "     SpikeAI v2 · L2 独立语义复核控制台 (OpenCodeReview)" -ForegroundColor Yellow
    Write-Host "==================================================================" -ForegroundColor DarkYellow
}

function Write-Info { param([string]$Message) Write-Host "[SpikeAI OCR] $Message" -ForegroundColor Cyan }
function Write-Success { param([string]$Message) Write-Host "[SpikeAI OCR] $Message" -ForegroundColor Green }
function Write-Warn { param([string]$Message) Write-Host "[SpikeAI OCR] $Message" -ForegroundColor Yellow }
function Write-Err { param([string]$Message) Write-Host "[SpikeAI OCR] $Message" -ForegroundColor Red }

function Test-OcrInstalled {
    if (-not (Get-Command ocr -ErrorAction SilentlyContinue)) {
        $npmPrefix = (npm config get prefix 2>$null)
        if ($npmPrefix -and (Test-Path (Join-Path $npmPrefix "ocr.cmd"))) {
            $env:Path += ";$npmPrefix"
            return $true
        }
        Write-Err "未找到 'ocr' 命令，请执行: npm install -g @alibaba-group/open-code-review"
        return $false
    }
    return $true
}

function Invoke-Tier1Diff {
    Write-Info "提取 Tier 1 高危变更与测试断言弱化告警 (scripts/review_diff.py)..."
    & uv run --project backend python scripts/review_diff.py --tier 1
}

function Invoke-OcrSafely {
    param([string[]]$OcrArgs)
    if (-not (Test-OcrInstalled)) { return }
    try {
        & ocr @OcrArgs
        if ($LASTEXITCODE -ne 0) {
            Write-Warn "OCR 执行返回非零退出码，可改用 -Delegate 委托模式或运行 ocr config provider 配置模型。"
        } else {
            Write-Success "L2 语义复核指令执行完成。"
        }
    }
    catch {
        Write-Err "执行异常: $_"
    }
}

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

$HasExplicitParam = $Staged -or $Commit -or $Delegate -or $Tier1 -or $Scan -or $Viewer -or $Config

if ($HasExplicitParam) {
    Write-BrandHeader
    if ($Tier1) {
        Invoke-Tier1Diff
    }
    elseif ($Viewer) {
        if (Test-OcrInstalled) { & ocr viewer }
    }
    elseif ($Delegate) {
        if (Test-OcrInstalled) { & ocr delegate preview --format json }
    }
    elseif ($Config) {
        if (Test-OcrInstalled) { & ocr config provider }
    }
    elseif ($Scan) {
        Invoke-OcrSafely @('scan', $Scan)
    }
    elseif ($Commit) {
        Invoke-OcrSafely @('review', '-c', $Commit)
    }
    elseif ($Staged) {
        Invoke-OcrSafely @('review', '--staged')
    }
}
else {
    while ($true) {
        Clear-Host
        Write-BrandHeader
        Write-Host "仓库根目录: $RepoRoot" -ForegroundColor DarkGray
        Write-Host "规约文件  : .opencodereview/rule.json`n" -ForegroundColor DarkCyan

        Write-Host "请选择复核操作:" -ForegroundColor White
        Write-Host "  [1] 提取 Tier 1 高危变更与断言告警 (scripts/review_diff.py)" -ForegroundColor Green
        Write-Host "  [2] OCR 委托模式预览 (免 API Key - ocr delegate preview)" -ForegroundColor Green
        Write-Host "  [3] 启动本地 WebUI 查看器 (ocr viewer)" -ForegroundColor Cyan
        Write-Host "  [4] 审查 Git 暂存区变更 (ocr review --staged)" -ForegroundColor White
        Write-Host "  [5] 审查工作区全量变更 (ocr review)" -ForegroundColor White
        Write-Host "  [6] 配置 OCR 模型端点 (ocr config provider)" -ForegroundColor Yellow
        Write-Host "  [0] 退出`n" -ForegroundColor Gray

        $choice = Read-Host "请输入编号 [0-6]"
        switch ($choice.Trim()) {
            '1' { Invoke-Tier1Diff; break }
            '2' { Invoke-OcrSafely @('delegate', 'preview', '--format', 'json'); break }
            '3' { if (Test-OcrInstalled) { & ocr viewer }; break }
            '4' { Invoke-OcrSafely @('review', '--staged'); break }
            '5' { Invoke-OcrSafely @('review'); break }
            '6' { if (Test-OcrInstalled) { & ocr config provider }; break }
            '0' { exit 0 }
            default { Write-Warn "无效选择，请重新输入。"; Start-Sleep -Seconds 1; continue }
        }

        Write-Host "`n------------------------------------------------------------------" -ForegroundColor DarkGray
        $subChoice = Read-Host "按回车返回主菜单，或输入 q 退出"
        if ($subChoice.Trim().ToLower() -eq 'q') { exit 0 }
    }
}

if (-not $NoPause) {
    Write-Host "`n按回车键退出..." -ForegroundColor Gray
    [void][System.Console]::ReadLine()
}
