# Windows-local preflight; no private-key content is read or exported.
[CmdletBinding()]
param(
    [switch]$Connect,
    [string]$ConsoleVerifiedFingerprint = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'BLOCKED: run in the owner Windows-local Codex terminal; never transfer the key to Cloud.'
}

$targetAddress = '103.65.231.24'
$expectedFingerprint = 'SHA256:ahdszJScAbC+8UxZ859mdDXnT+0MWmFov8moUKRsC+0'
$keyPath = Join-Path $env:USERPROFILE '.ssh\flowbridge_test'
$knownHostsPath = Join-Path $env:USERPROFILE '.ssh\known_hosts'
$sshClient = (Get-Command 'ssh.exe' -CommandType Application -ErrorAction Stop).Source
$keygenClient = (Get-Command 'ssh-keygen.exe' -CommandType Application -ErrorAction Stop).Source

# Existence checks do not open or display the private key.
if (-not (Test-Path -LiteralPath $keyPath -PathType Leaf)) {
    throw 'BLOCKED: owner-local key is unavailable; do not copy it or create a replacement.'
}
if (-not (Test-Path -LiteralPath $knownHostsPath -PathType Leaf)) {
    throw 'BLOCKED: existing owner-local known_hosts is unavailable; do not enroll a host automatically.'
}

# -F also supports hashed known_hosts entries. This is an offline file lookup,
# not ssh-keyscan or a network connection. Never print the retrieved public key.
$entries = @(& $keygenClient -F $targetAddress -f $knownHostsPath 2>$null)
if ($LASTEXITCODE -ne 0) {
    throw 'BLOCKED: no existing known_hosts entry for the exact target.'
}
$ed25519Entries = @($entries | Where-Object { $_ -match '^\S+\s+ssh-ed25519\s+\S+(\s|$)' })
if ($ed25519Entries.Count -eq 0) {
    throw 'BLOCKED: the target has no existing ED25519 known_hosts entry.'
}
foreach ($entry in $ed25519Entries) {
    $details = @($entry | & $keygenClient -l -E sha256 -f - 2>$null)
    if ($LASTEXITCODE -ne 0 -or $details.Count -ne 1) {
        throw 'BLOCKED: cannot fingerprint the existing ED25519 host entry.'
    }
    if ($details[0] -notmatch '^\d+\s+(SHA256:[A-Za-z0-9+/]+)\s+.*\(ED25519\)$') {
        throw 'BLOCKED: unexpected host fingerprint format.'
    }
    if ($Matches[1] -cne $expectedFingerprint) {
        throw 'BLOCKED: host fingerprint mismatch. Do not replace known_hosts or accept a new key.'
    }
}
Write-Output 'LOCAL_PREFLIGHT=PASS; existing ED25519 entry matches the supplied fingerprint.'

if (-not $Connect) {
    Write-Output 'SSH=NOT_RUN; use explicit -Connect with the previously console-confirmed fingerprint.'
    return
}
if ($ConsoleVerifiedFingerprint -cne $expectedFingerprint) {
    throw 'BLOCKED: independently confirm the ED25519 fingerprint in the trusted hosting console first.'
}

# Ignore SSH config and all forwarding configuration. A Windows-local agent may
# serve only the explicitly selected key; it is never forwarded to the VDS/Cloud. Keep host
# verification enabled, using only the already checked local known_hosts file.
$knownHostsOption = 'UserKnownHostsFile="' + $knownHostsPath.Replace('\', '/') + '"'
$sshArguments = @(
    '-F', 'NUL', '-i', $keyPath, '-p', '22',
    '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'ForwardAgent=no',
    '-o', 'PreferredAuthentications=publickey', '-o', 'PasswordAuthentication=no',
    '-o', 'KbdInteractiveAuthentication=no', '-o', 'StrictHostKeyChecking=yes',
    '-o', 'HostKeyAlgorithms=ssh-ed25519', '-o', 'UpdateHostKeys=no',
    '-o', $knownHostsOption, '-o', 'GlobalKnownHostsFile=NUL',
    '-o', 'ClearAllForwardings=yes', '-o', 'RequestTTY=no',
    '-o', 'ConnectTimeout=15', '-o', 'LogLevel=ERROR',
    ('root@' + $targetAddress), 'whoami; hostname'
)
$result = @(& $sshClient @sshArguments)
if ($LASTEXITCODE -ne 0) {
    throw 'BLOCKED: first SSH identity check failed; do not proceed to inventory or changes.'
}
$identity = @($result | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' })
if ($identity.Count -ne 2 -or $identity[0] -cne 'root' -or $identity[1] -cnotin @('vps45293', 'vps45293.virterion.net')) {
    throw 'BLOCKED: expected root and owner-approved vps45293 or vps45293.virterion.net; stop before inventory or any modification.'
}
Write-Output ('whoami=root; hostname=' + $identity[1] + '; TARGET=CONFIRMED; first command was whoami; hostname.')
Write-Output 'No inventory, deployment, migration, key enrollment, or native experiment was performed.'
