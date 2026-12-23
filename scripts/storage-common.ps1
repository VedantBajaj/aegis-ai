# Always target the separate storage project, even from another working directory.
# Exit on native command failures in both Windows PowerShell and PowerShell 7.
function Invoke-StorageCompose {
    & docker compose --project-name aegis-storage -f (Join-Path $PSScriptRoot '../compose.storage.yaml') @args
    if ($LASTEXITCODE -ne 0) { throw "Storage Compose failed with exit code $LASTEXITCODE." }
}

# Limit access to the creator, administrators and SYSTEM before writing any keys.
# A shared Windows drive may otherwise grant other local accounts read permission.
function Protect-StorageDirectory([string]$Directory) {
    if ((Get-Item -LiteralPath $Directory).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Refusing to follow a link for the storage secrets directory.'
    }
    if ($env:OS -eq 'Windows_NT') {
        $user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        icacls.exe $Directory /inheritance:r /grant:r "*${user}:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" | Out-Null
    } else {
        chmod 700 $Directory
    }
    if ($LASTEXITCODE -ne 0) { throw 'Cannot restrict access to the credential directory.' }
}

# Never regenerate keys over an initialized volume. A partial set needs investigation.
function Initialize-StorageCredentials {
    $directory = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../artifacts/phase2/secrets'))
    $names = @('pg_owner', 'pg_probe', 'vector_key', 'object_key')
    if (Test-Path -LiteralPath $directory) {
        foreach ($name in $names) {
            $path = Join-Path $directory $name
            if (!(Test-Path -LiteralPath $path) -or [IO.File]::ReadAllText($path) -cnotmatch '^[a-f0-9]{48}$') {
                throw "Invalid or missing storage credential $name. Restore the original secret files."
            }
        }
        return
    }

    $existing = docker volume ls --filter 'label=com.docker.compose.project=aegis-storage' --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Unable to inspect Docker volumes.' }
    if ($existing) { throw 'Storage volumes already exist. Restore the original secrets first.' }
    [IO.Directory]::CreateDirectory($directory) | Out-Null
    Protect-StorageDirectory $directory
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        foreach ($name in $names) {
            $bytes = [byte[]]::new(24)
            $generator.GetBytes($bytes)
            $hex = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
            $stream = [IO.File]::Open((Join-Path $directory $name), [IO.FileMode]::CreateNew)
            try { $stream.Write([Text.Encoding]::ASCII.GetBytes($hex), 0, $hex.Length) }
            finally { $stream.Dispose() }
        }
    } finally { $generator.Dispose() }
}
