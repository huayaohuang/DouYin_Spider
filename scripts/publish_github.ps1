# Rename GitHub repo DouYin_Spider -> dianshang_spider (if exists) and push main
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$username = "huayaohuang"
$oldRepo = "DouYin_Spider"
$newRepo = "dianshang_spider"
$proxies = @("http://127.0.0.1:7890", $null)

function Get-GitHubToken {
    $input = "protocol=https`nhost=github.com`n`n"
    $credOut = $input | git credential fill
    $token = ($credOut -split "`n" | Where-Object { $_ -match '^password=' }) -replace '^password=', ''
    if (-not $token) { throw "No GitHub token from credential manager" }
    return $token
}

function Invoke-GitHubApi($Method, $Uri, $Token, $Body, $Proxy) {
    $headers = @{
        Authorization          = "Bearer $Token"
        Accept                 = "application/vnd.github+json"
        "X-GitHub-Api-Version" = "2022-11-28"
    }
    $params = @{
        Uri         = $Uri
        Method      = $Method
        Headers     = $headers
        ContentType = "application/json"
    }
    if ($Body) { $params.Body = $Body }
    if ($Proxy) { $params.Proxy = $Proxy }
    return Invoke-RestMethod @params
}

$token = Get-GitHubToken
$renamed = $false

foreach ($proxy in $proxies) {
    try {
        Write-Host "Try rename via proxy: $(if ($proxy) { $proxy } else { 'direct' })"
        $body = @{ name = $newRepo } | ConvertTo-Json
        $resp = Invoke-GitHubApi -Method Patch -Uri "https://api.github.com/repos/$username/$oldRepo" -Token $token -Body $body -Proxy $proxy
        Write-Host "Renamed: $($resp.html_url)"
        $renamed = $true
        break
    }
    catch {
        if ($_.Exception.Message -match "404") {
            Write-Host "Old repo $oldRepo not found"
            break
        }
        Write-Host "Rename failed: $($_.Exception.Message)"
    }
}

if (-not $renamed) {
    foreach ($proxy in $proxies) {
        try {
            Write-Host "Try create repo: $newRepo"
            $body = (@{
                name        = $newRepo
                description = "多平台电商数据采集：抖音 / 小红书 / Amazon"
                private     = $false
                auto_init   = $false
            } | ConvertTo-Json)
            $resp = Invoke-GitHubApi -Method Post -Uri "https://api.github.com/user/repos" -Token $token -Body $body -Proxy $proxy
            Write-Host "Created: $($resp.html_url)"
            break
        }
        catch {
            if ($_.Exception.Message -match "422|already exists") {
                Write-Host "Repo $newRepo already exists"
                break
            }
            Write-Host "Create failed: $($_.Exception.Message)"
        }
    }
}

$newUrl = "https://github.com/$username/$newRepo.git"
git remote set-url origin $newUrl

foreach ($proxy in $proxies) {
    if ($proxy) {
        $env:HTTP_PROXY = $proxy
        $env:HTTPS_PROXY = $proxy
    }
    else {
        Remove-Item Env:HTTP_PROXY -ErrorAction SilentlyContinue
        Remove-Item Env:HTTPS_PROXY -ErrorAction SilentlyContinue
    }
    Write-Host "Push via: $(if ($proxy) { $proxy } else { 'direct' })"
    & git push -u origin main
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Done: https://github.com/$username/$newRepo"
        exit 0
    }
}

throw "Push failed on all network paths"
