param([Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference='Stop'
if(Test-Path $Destination){throw 'Destination must not exist.'}
$lock=Get-Content (Join-Path $PSScriptRoot 'source-lock.json') -Raw | ConvertFrom-Json
New-Item -ItemType Directory $Destination | Out-Null
git -C $Destination init
if($LASTEXITCODE){throw 'git init failed'}
git -C $Destination remote add origin $lock.source_repository
if($LASTEXITCODE){throw 'git remote failed'}
git -C $Destination sparse-checkout init --cone
if($LASTEXITCODE){throw 'sparse checkout init failed'}
git -C $Destination sparse-checkout set $lock.android_path
if($LASTEXITCODE){throw 'sparse checkout path failed'}
git -C $Destination fetch --depth=1 --filter=blob:none origin $lock.commit
if($LASTEXITCODE){throw 'fetch failed'}
git -C $Destination checkout --detach FETCH_HEAD
if($LASTEXITCODE){throw 'checkout failed'}
$sha=(git -C $Destination rev-parse HEAD).Trim()
if($sha -ne $lock.commit){throw 'Commit mismatch'}
Write-Host "Source pinned at $sha. Review dependencies, permissions and signing before building or installing. No device modified."
