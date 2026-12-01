param([ValidateSet('setup','run','check','test','build')][string]$Command='run')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$uvExe=Join-Path $projectRoot '.tools/uv/uv.exe'
$env:UV_CACHE_DIR=Join-Path $projectRoot '.cache/uv'
$env:UV_PYTHON_INSTALL_DIR=Join-Path $projectRoot '.tools/python'
$env:UV_PYTHON_PREFERENCE='only-managed'
$env:REFLEX_DIR=Join-Path $projectRoot '.reflex'
$env:REFLEX_USE_NPM='1'
$env:REFLEX_USE_GRANIAN='false'
$env:npm_config_cache=Join-Path $projectRoot '.cache/npm'
$env:PYTHONUTF8='1'
function Invoke-Uv {
    & $uvExe @args
    if($LASTEXITCODE -ne 0){throw "uv exited with code $LASTEXITCODE."}
}
Push-Location $projectRoot
try {
    if($Command -eq 'setup'){
        if(-not(Get-Command node -ErrorAction SilentlyContinue)){throw 'Install Node.js 22.22 or later first.'}
        if(-not(Test-Path -LiteralPath $uvExe)){
            $toolDirectory=Split-Path -Parent $uvExe
            New-Item -ItemType Directory -Path $toolDirectory -Force | Out-Null
            $archive=Join-Path $toolDirectory 'uv.zip'
            Invoke-WebRequest -UseBasicParsing 'https://github.com/astral-sh/uv/releases/download/0.13.9/uv-x86_64-pc-windows-msvc.zip' -OutFile $archive
            Expand-Archive -LiteralPath $archive -DestinationPath $toolDirectory -Force
        }
        Invoke-Uv sync --python 3.13
        Invoke-Uv run --frozen python -m bloomcart.frontend.art
        Invoke-Uv run --frozen reflex init --template blank --no-agents
    } elseif(-not(Test-Path -LiteralPath $uvExe)){throw 'Run scripts/dev.ps1 setup first.'
    } elseif($Command -eq 'run'){Invoke-Uv run --frozen reflex run
    } elseif($Command -eq 'test'){
        Invoke-Uv run --frozen python -m unittest discover -s tests -v
        & node --test tests/purchase_ui.test.cjs tests/tab_session.test.cjs
        if($LASTEXITCODE -ne 0){throw 'Purchase interaction tests failed.'}
    } elseif($Command -eq 'build'){
        $env:CI='1'
        Invoke-Uv run --frozen reflex export --frontend-only --no-zip
    } else {
        Invoke-Uv sync --locked --check
        Invoke-Uv pip check
        Invoke-Uv run --frozen python -m compileall -q bloomcart rxconfig.py
        Invoke-Uv run --frozen python -c 'from bloomcart.bloomcart import app; print(type(app).__name__)'
    }
} finally {Pop-Location}
