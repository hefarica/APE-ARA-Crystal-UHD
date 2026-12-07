param([string]$SshHost = '')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $SshHost) {
    Get-Command wsl.exe -ErrorAction Stop | Out-Null
    & wsl.exe --cd $root -- sudo bash install/install-linux.sh
    exit $LASTEXITCODE
}
if ($SshHost -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*(?:@[A-Za-z0-9][A-Za-z0-9._-]*)?$') {
    throw 'Use an authorized SSH alias or user@hostname; no shell options.'
}
Get-Command ssh.exe,scp.exe -ErrorAction Stop | Out-Null
$stage = (& ssh.exe $SshHost 'mktemp -d /tmp/ape-crystal-install.XXXXXXXX').Trim()
if ($LASTEXITCODE -ne 0 -or $stage -notmatch '^/tmp/ape-crystal-install\.[A-Za-z0-9]+$') { throw 'Could not create remote staging directory.' }
$src = @((Join-Path $root 'server'),(Join-Path $root 'config'),(Join-Path $root 'install'))
& scp.exe -r @src "${SshHost}:$stage/"
if ($LASTEXITCODE -ne 0) { throw "Transfer failed. Remote staging: $stage" }
& ssh.exe -t $SshHost "sudo bash '$stage/install/install-linux.sh'"
if ($LASTEXITCODE -ne 0) { throw "Installation failed. Remote staging: $stage" }
Write-Host "Installation finished. Staging copy: $stage. Configure TLS and device enrollment separately."
