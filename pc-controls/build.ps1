param(
    [Parameter(Mandatory = $true)][string]$Destination,
    [string]$Msys2Root = 'D:\Codex\tools\msys64',
    [string]$Python = "$env:USERPROFILE\AppData\Local\Python\pythoncore-3.15-64\python.exe"
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$runtime = Join-Path $repo 'build\runtime'
$rt = Join-Path $runtime 'recomp\runtime'
$bin = Join-Path $Msys2Root 'clang64\bin'
$testBuild = Join-Path $repo 'build\pc-controls-tests'
$tests = Join-Path $PSScriptRoot 'tests'
if (-not (Test-Path -LiteralPath (Join-Path $Destination 'wii-recomp.exe'))) {
    throw 'Destination must be an existing base installation with its libraries and game.'
}
if (-not (Test-Path -LiteralPath $Python)) { throw "Python not found: $Python" }
$revision = & git -C $runtime rev-parse HEAD
if ($LASTEXITCODE -or $revision -ne '3367ea40770084c8e669f111211444a91cdbfe96') {
    throw 'This patch requires the runtime revision pinned by game.json.'
}
foreach ($name in @('paths.patch', 'runtime.patch')) {
    $patch = Join-Path $PSScriptRoot $name
    $reverse = & git -C $runtime apply --reverse --check $patch 2>&1
    if ($LASTEXITCODE -eq 0) { continue }
    $check = & git -C $runtime apply --check $patch 2>&1
    if ($LASTEXITCODE) { throw "Patch conflicts; no reset was attempted: $check" }
    & git -C $runtime apply $patch
    if ($LASTEXITCODE) { throw "Could not apply $name" }
}
New-Item -ItemType Directory -Force -Path $testBuild | Out-Null
$oldPath = $env:PATH
$oldMsys = $env:MSYS2_ROOT
$oldBindings = $env:WII_RECOMP_GC_BINDINGS
$oldComboWindow = $env:WII_RECOMP_GC_COMBO_MS
$oldEngine = $env:MPT_GC_ENGINE
$oldNative = $env:MPT_NATIVE_PAD
$oldDirect = $env:WII_RECOMP_GC_DIRECT
try {
    Remove-Item Env:MPT_GC_ENGINE -ErrorAction SilentlyContinue
    Remove-Item Env:MPT_NATIVE_PAD -ErrorAction SilentlyContinue
    $env:PATH = "$bin;$oldPath"
    $env:MSYS2_ROOT = $Msys2Root
    Remove-Item Env:WII_RECOMP_GC_COMBO_MS -ErrorAction SilentlyContinue
    Remove-Item Env:WII_RECOMP_GC_DIRECT -ErrorAction SilentlyContinue
    $clang = Join-Path $bin 'clang.exe'
    $common = @('-O2','-Wall','-Wextra','-Werror','-I',$rt,'-I',(Join-Path $rt 'win'))
    & $Python (Join-Path $tests 'test_native.py') $clang $rt
    if ($LASTEXITCODE) { throw 'Native title adapter tests failed' }
    $unit = Join-Path $testBuild 'test_pc_controls.exe'
    & $clang @common (Join-Path $tests 'test_pc_controls.c') (Join-Path $rt 'input.c') (Join-Path $rt 'pad_map.c') -o $unit -lm -lpthread
    if ($LASTEXITCODE) { throw 'Motion test compilation failed' }
    & $unit
    if ($LASTEXITCODE) { throw 'Motion tests failed' }
    $sdl = Join-Path $testBuild 'test_pc_sdl.exe'
    $sources = @('input.c','pad_map.c','pads.c','controllers.c','settings_file.c','gc_bindings.c') | ForEach-Object { Join-Path $rt $_ }
    & $clang @common -include (Join-Path $tests 'test_compat.h') (Join-Path $tests 'test_pc_sdl.c') @sources -o $sdl -lSDL3 -lm -lpthread
    if ($LASTEXITCODE) { throw 'SDL integration test compilation failed' }
    & $sdl pc
    if ($LASTEXITCODE) { throw 'PC profile integration failed' }
    $env:WII_RECOMP_GC_BINDINGS = Join-Path $testBuild ("test-" + [guid]::NewGuid() + ".cfg")
    & $sdl gamecube
    if ($LASTEXITCODE) { throw 'GameCube profile integration failed' }
    & $sdl gamecube reload
    if ($LASTEXITCODE) { throw 'Reloading or resetting Xbox bindings failed' }
    $env:WII_RECOMP_GC_DIRECT = '1'
    & $sdl gamecube direct
    if ($LASTEXITCODE) { throw 'SDL direct requests failed' }
    $env:MPT_NATIVE_PAD = '1'
    $env:WII_RECOMP_GC_COMBO_MS = '250'
    & $sdl gamecube native
    if ($LASTEXITCODE) { throw 'Native SDL route failed' }
    $env:MPT_GC_ENGINE = '1'
    & $sdl gamecube engine
    if ($LASTEXITCODE) { throw 'Tennis gamepad routing failed' }
    Remove-Item Env:MPT_GC_ENGINE
    Remove-Item Env:MPT_NATIVE_PAD
    Remove-Item Env:WII_RECOMP_GC_COMBO_MS
    Remove-Item Env:WII_RECOMP_GC_DIRECT
    Remove-Item -LiteralPath $env:WII_RECOMP_GC_BINDINGS
    & $sdl
    if ($LASTEXITCODE) { throw 'Legacy profile regression test failed' }
    $build = Join-Path $runtime 'recomp\build'
    & $Python (Join-Path $runtime 'recomp\translate\build_file.py') $build
    if ($LASTEXITCODE) { throw 'Ninja generation failed' }
    & (Join-Path $bin 'ninja.exe') -C $build wii-recomp.exe
    if ($LASTEXITCODE) { throw 'Runtime build failed' }
    # title.dll imports wii-recomp.exe by its exact name. Isolate the modified
    # engine in a subfolder instead of renaming it or replacing the original.
    $pcFolder = Join-Path $Destination 'pc-controls'
    New-Item -ItemType Directory -Force -Path $pcFolder | Out-Null
    Copy-Item -LiteralPath (Join-Path $build 'wii-recomp.exe') -Destination (Join-Path $pcFolder 'wii-recomp.exe') -Force
    Get-ChildItem -LiteralPath $Destination -Filter '*.dll' -File | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $pcFolder -Force
    }
    Write-Output "Built PC controls: $pcFolder\wii-recomp.exe"
} finally {
    $env:PATH = $oldPath
    $env:MSYS2_ROOT = $oldMsys
    $env:WII_RECOMP_GC_BINDINGS = $oldBindings
    $env:WII_RECOMP_GC_COMBO_MS = $oldComboWindow
    $env:MPT_GC_ENGINE = $oldEngine
    $env:MPT_NATIVE_PAD = $oldNative
    $env:WII_RECOMP_GC_DIRECT = $oldDirect
}
