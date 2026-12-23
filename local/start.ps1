# Downloads private copies of Node.js and Python, installs the packages, then runs local/run.mjs.
# Everything goes under %LOCALAPPDATA%\corplaw. Delete that folder to remove it all, including saved data.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Source = Split-Path -Parent $PSScriptRoot
$Base = Join-Path $env:LOCALAPPDATA 'corplaw'
$App = Join-Path $Base 'app'
$NodeVersion = 'v22.24.0'
$NodeHash = '4263b6f719b291ceec663d4416100e745429f3981e76eb97d362409e635e3366'
$UvVersion = '0.14.0'
$UvHash = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'

function Get-Tool($Name, $Url, $Hash, $Folder, $Exe) {
    if (Test-Path $Exe) { return }
    Write-Host "Downloading $Name..."
    $Zip = Join-Path $Base "$Name.zip"
    Invoke-WebRequest -Uri $Url -OutFile $Zip -UseBasicParsing
    if ((Get-FileHash $Zip -Algorithm SHA256).Hash -ne $Hash) { throw "The $Name download is damaged. Run this again." }
    New-Item -ItemType Directory -Force $Folder | Out-Null
    & "$env:SystemRoot\System32\tar.exe" -xf $Zip -C $Folder
    if ($LASTEXITCODE -ne 0) { throw "$Name could not be unpacked." }
    Remove-Item $Zip
}

# Runs a step only when the file it depends on has changed since the last success.
function Invoke-Once($Label, $File, $Marker, [scriptblock]$Step) {
    $Now = (Get-FileHash $File -Algorithm SHA256).Hash
    if ((Test-Path $Marker) -and ((Get-Content $Marker) -eq $Now)) { return }
    Write-Host "$Label..."
    & $Step
    if ($LASTEXITCODE -ne 0) { throw "$Label failed. The messages above say why." }
    Set-Content $Marker $Now
}

try {
    New-Item -ItemType Directory -Force $Base | Out-Null
    $NodeDir = Join-Path $Base "node-$NodeVersion-win-x64"
    $Node = Join-Path $NodeDir 'node.exe'
    $Npm = Join-Path $NodeDir 'node_modules\npm\bin\npm-cli.js'
    $Uv = Join-Path $Base 'uv\uv.exe'
    $Venv = Join-Path $Base 'python'
    $Python = Join-Path $Venv 'Scripts\python.exe'
    Get-Tool 'Node' "https://nodejs.org/dist/$NodeVersion/node-$NodeVersion-win-x64.zip" $NodeHash $Base $Node
    Get-Tool 'uv' "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip" $UvHash (Join-Path $Base 'uv') $Uv
    $env:PATH = "$NodeDir;$env:PATH"

    # Work on a copy, so the project folder stays clean for uploading.
    robocopy $Source $App /MIR /XD node_modules dist .git .venv __pycache__ docs /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw 'The project could not be copied.' }

    Invoke-Once 'Installing Python packages' "$App\agent-service\requirements.txt" "$Base\python.done" {
        & $Uv venv --quiet --clear --managed-python --python 3.13 $Venv
        if ($LASTEXITCODE -eq 0) { & $Uv pip install --quiet --python $Python -r "$App\agent-service\requirements.txt" }
    }
    foreach ($Part in 'local', 'backend', 'frontend') {
        Invoke-Once "Installing $Part packages" "$App\$Part\package-lock.json" "$Base\$Part.done" {
            Push-Location "$App\$Part"
            & $Node $Npm ci --no-audit --no-fund --loglevel=error
            Pop-Location
        }
    }
    Write-Host 'Building...'
    foreach ($Part in 'backend', 'frontend') {
        Push-Location "$App\$Part"
        & $Node $Npm run build --silent
        $Code = $LASTEXITCODE
        Pop-Location
        if ($Code -ne 0) { throw "The $Part build failed. The messages above say why." }
    }
    & $Node "$App\local\run.mjs" $Python (Join-Path $Base 'data')
    exit $LASTEXITCODE
} catch {
    Write-Host ''
    Write-Host "Stopped: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
