#Requires -Version 5.1
<#
.SYNOPSIS
  Upload DouYin_Spider-master to GitHub (excludes secrets and local crawl data).

.USAGE
  1. Copy upload_to_github.config.example.json to upload_to_github.config.json
  2. Fill github_username and github_token (PAT with repo scope)
  3. Run: .\scripts\upload_to_github.ps1

  Dry run only:
    .\scripts\upload_to_github.ps1 -DryRun

  With parameters:
    .\scripts\upload_to_github.ps1 -Username "user" -Token "ghp_xxx" -RepoName "DouYin_Spider"

  Token: https://github.com/settings/tokens (classic, check repo)
#>
[CmdletBinding()]
param(
    [string]$ConfigPath = "",
    [string]$Username = "",
    [string]$Token = "",
    [string]$RepoName = "",
    [string]$RepoDescription = "",
    [bool]$Private = $false,
    [string]$CommitMessage = "Initial commit: DouYin Spider project",
    [string]$Branch = "main",
    [switch]$DryRun,
    [switch]$SkipCreateRepo
)

$ErrorActionPreference = "Stop"

function Write-Step([string]$Msg) { Write-Host ""; Write-Host "==> $Msg" -ForegroundColor Cyan }
function Write-Ok([string]$Msg) { Write-Host "OK  $Msg" -ForegroundColor Green }
function Write-WarnMsg([string]$Msg) { Write-Host "!!  $Msg" -ForegroundColor Yellow }
function Write-Err([string]$Msg) { Write-Host "ERR $Msg" -ForegroundColor Red }

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $ProjectRoot

if (-not $ConfigPath) {
    $ConfigPath = Join-Path $PSScriptRoot "upload_to_github.config.json"
}

if (Test-Path $ConfigPath) {
    Write-Step "Load config: $ConfigPath"
    $cfg = Get-Content $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $Username -and $cfg.github_username) { $Username = [string]$cfg.github_username }
    if (-not $Token -and $cfg.github_token) { $Token = [string]$cfg.github_token }
    if (-not $RepoName -and $cfg.repo_name) { $RepoName = [string]$cfg.repo_name }
    if (-not $RepoDescription -and $cfg.repo_description) { $RepoDescription = [string]$cfg.repo_description }
    if ($cfg.private -eq $true) { $Private = $true }
    if ($cfg.commit_message) { $CommitMessage = [string]$cfg.commit_message }
    if ($cfg.branch) { $Branch = [string]$cfg.branch }
    if ($cfg.skip_create_repo -eq $true) { $SkipCreateRepo = $true }
}

if (-not $RepoName) { $RepoName = "dianshang_spider" }

Write-Step "Project: $ProjectRoot"
Write-Host "Repo: $RepoName | Branch: $Branch | Private: $Private | DryRun: $($DryRun.IsPresent)"

Write-Step "Check Git"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Err "Git not found. Install from https://git-scm.com/download/win"
    exit 1
}
Write-Ok (git --version)

$ForbiddenPatterns = @(
    ".env",
    "config/cookies.json",
    "config/amazon_cookies.txt",
    "config/amazon_cookies.json",
    "scripts/upload_to_github.config.json"
)

Write-Step "Check sensitive files (must stay local)"
foreach ($rel in $ForbiddenPatterns) {
    $full = Join-Path $ProjectRoot ($rel -replace "/", [IO.Path]::DirectorySeparatorChar)
    if (Test-Path $full) {
        Write-WarnMsg "Found local only: $rel"
    }
}

if (-not (Test-Path (Join-Path $ProjectRoot ".gitignore"))) {
    Write-Err "Missing .gitignore"
    exit 1
}
Write-Ok ".gitignore ready"

Write-Step "Git repository"
$gitDir = Join-Path $ProjectRoot ".git"
if (-not (Test-Path $gitDir)) {
    if ($DryRun) {
        Write-WarnMsg "(DryRun) would run: git init -b $Branch"
    }
    else {
        git init -b $Branch
        Write-Ok "git init -b $Branch"
    }
}
else {
    Write-Ok "Already a git repository"
}

if ($DryRun) {
    Write-WarnMsg "(DryRun) would run: git add . ; git commit"
    Write-Host ""
    Write-Host "Next: provide GitHub username, PAT (repo scope), repo name."
    Write-Host "Copy scripts/upload_to_github.config.example.json"
    Write-Host "  -> scripts/upload_to_github.config.json and fill in values."
    exit 0
}

if (-not $Username -or -not $Token) {
    Write-Err "Missing GitHub credentials."
    Write-Host "Edit scripts/upload_to_github.config.json or pass -Username / -Token"
    exit 1
}

if ($Token -match "xxxx|placeholder|example") {
    Write-Err "Token looks like a placeholder. Use a real GitHub PAT."
    exit 1
}

Write-Step "Stage and commit"
git add .
$staged = @(git diff --cached --name-only)
if ($staged.Count -eq 0) {
    Write-WarnMsg "Nothing to commit"
}
else {
    foreach ($rel in $ForbiddenPatterns) {
        if ($staged -contains $rel) {
            Write-Err "Sensitive file would be committed: $rel"
            exit 1
        }
    }
    git commit -m $CommitMessage
    Write-Ok "Committed $($staged.Count) files"
}

$remoteUrl = "https://github.com/$Username/$RepoName.git"
$remoteName = "origin"

Write-Step "Configure remote: $remoteUrl"
$remoteCheck = git remote get-url $remoteName 2>&1
if ($LASTEXITCODE -eq 0) {
    if ($remoteCheck -ne $remoteUrl) {
        git remote set-url $remoteName $remoteUrl
        Write-Ok "Updated remote origin"
    }
}
else {
    git remote add $remoteName $remoteUrl
    Write-Ok "Added remote origin"
}

if (-not $SkipCreateRepo) {
    Write-Step "Create GitHub repo (skip if exists)"
    $bodyObj = @{
        name        = $RepoName
        description = $RepoDescription
        private     = $Private
        auto_init   = $false
    }
    $body = $bodyObj | ConvertTo-Json
    $headers = @{
        Authorization        = "Bearer $Token"
        Accept               = "application/vnd.github+json"
        "X-GitHub-Api-Version" = "2022-11-28"
    }

    try {
        $resp = Invoke-RestMethod -Uri "https://api.github.com/user/repos" -Method Post -Headers $headers -Body $body -ContentType "application/json"
        Write-Ok "Created: $($resp.html_url)"
    }
    catch {
        $msg = $_.Exception.Message
        if ($msg -match "422|already exists") {
            Write-WarnMsg "Repo may already exist, continuing push"
        }
        else {
            Write-Err "Create repo failed: $msg"
            Write-Host "If repo exists, rerun with -SkipCreateRepo"
            exit 1
        }
    }
}

Write-Step "Push to GitHub"
$pushUrl = "https://$Username`:$Token@github.com/$Username/$RepoName.git"
& git push -u $pushUrl "HEAD:$Branch"
$pushExit = $LASTEXITCODE

if ($pushExit -ne 0) {
    Write-Err "Push failed. Check token (repo scope), repo name, network."
    exit 1
}

git remote set-url $remoteName $remoteUrl

Write-Host ""
Write-Ok "Done: https://github.com/$Username/$RepoName"
Write-Host "Note: .env, cookies, browser profiles, crawl data were NOT uploaded."
