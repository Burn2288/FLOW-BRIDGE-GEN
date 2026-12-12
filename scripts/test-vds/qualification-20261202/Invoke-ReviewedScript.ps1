param([Parameter(Mandatory=$true)][string]$ScriptPath)
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot '../Connect-Qualification.ps1')
$keyPath = Join-Path $env:USERPROFILE '.ssh/flowbridge_test'
$knownHostsPath = (Join-Path $env:USERPROFILE '.ssh/known_hosts').Replace('\', '/')
$scriptText = [IO.File]::ReadAllText((Resolve-Path -LiteralPath $ScriptPath)).Replace("`r`n", "`n").TrimEnd() + "`nexit 0`n"
$guard = 'set -euo pipefail; [[ $(id -un) == root && $(hostname -s) == vps45293 ]] || exit 78' + "`n"
($guard + $scriptText) | & ssh.exe -F NUL -i $keyPath -p 22 -o BatchMode=yes -o IdentitiesOnly=yes -o ForwardAgent=no -o PreferredAuthentications=publickey -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no -o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519 -o UpdateHostKeys=no -o UserKnownHostsFile=$knownHostsPath -o GlobalKnownHostsFile=NUL -o ClearAllForwardings=yes -o RequestTTY=no -o ConnectTimeout=15 root@103.65.231.24 'bash -s'
if ($LASTEXITCODE -ne 0) { throw "Remote script failed: $LASTEXITCODE" }
