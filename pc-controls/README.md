# GameCube-style PC controls

This fork targets Windows and New Play Control! Mario Power Tennis USA RMAE01 revision 0. Both normal play and diagnostics use the same runtime and locally built game image. Other regions have not been verified with these patches.

## Build and install

1. Complete the base Windows setup from the repository root with your own disc. Keep the generated build tree. Use the same MSYS2 CLANG64 toolchain on PATH for the following commands.
2. Run `pc-controls/build.ps1 -Destination <installation> -Msys2Root <msys64> -Python <python.exe>` from PowerShell. Use absolute paths. This applies both patches to runtime revision `3367ea40770084c8e669f111211444a91cdbfe96`, runs controller tests and stages the runtime in the installation's `pc-controls` folder.
3. Build the matching title with the patched runtime library. From the repository root, set `$install` to the absolute installation path containing the original games folder.

```powershell
$recomp = (Resolve-Path .\build\runtime\recomp).Path
$ninja = (Get-Command ninja.exe).Source
& $ninja -C "$recomp\build" libconsole.a
if ($LASTEXITCODE) { throw 'Runtime library build failed' }
python .\pc-controls\build-shot-probe.py "$recomp\build-RMAE01" $ninja "$install\games\RMAE01.wrd" "$install\games\RMAE01-gamecube.wrd"
if ($LASTEXITCODE) { throw 'Controller image build failed' }
```

4. Copy the staged executable and DLLs together to `pc-gamecube` under the installation. Keep the name `wii-recomp.exe`. The runtime and title share the PcFrame layout and must be updated together. Back up any existing working pair before upgrading.
5. Copy the three BAT files, `controllers-trace.ini` and `tester-xbox.pyw` from this directory into the installation root. On first install only, copy `commandes-xbox.cfg.example` there as `commandes-xbox.cfg`. Preserve existing bindings on updates.

## Play

Run **Play-GameCube-Xbox.bat**. The original base launcher bypasses this profile. The game reads the controller state and calculates the button edges and shot selection internally. There is no host-side combination deadline in this profile.

| Xbox input | Action |
| --- | --- |
| Left stick or D-pad, A / B | Navigate, confirm / back |
| A / B | Topspin / slice |
| A then A / B then B | Strong topspin / strong slice |
| A then B / B then A | Lob / drop shot |
| A + B together | Flat shot |
| LB / LB with A or B | Cancel charge / dive when available |
| RB with A or B | Power shots when available |
| R3 | Deliberate taunt |
| View during selection | Left-handed play |
| RT | Alternate toss |
| LT | Camera request, visible effect still needs match verification |
| Menu / View + Menu held for two seconds | Pause / exit |
| F1 | Controller panel |

## Diagnostics

Run **Testeur-Xbox.bat** with Python 3 and Tkinter, or use **Play-Trace-Coups.bat** directly. Diagnostics use `shot-probe-data/saves` instead of `saves`. Bindings and caches are shared. Input events, engine decisions and actual ball contacts are separate observations.

From the repository root with Clang on PATH, run the focused checks below. These use mock memory and a chargeable player state. They do not measure physical controller response or match physics.

```powershell
python pc-controls/tests/test_native.py clang.exe build/runtime/recomp/runtime
python pc-controls/tests/test_tennis_engine.py clang.exe build/runtime/recomp/build-RMAE01/generated/m13_cold0007.c
```
