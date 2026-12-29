@echo off
setlocal
cd /d "%~dp0"
if not exist "games\RMAE01-gamecube.wrd" (
  echo L'image de diagnostic est introuvable.
  if not defined WII_RECOMP_TRACE_LOG pause
  exit /b 1
)
if not exist "controllers-trace.ini" (
  echo La configuration manette du diagnostic est introuvable.
  if not defined WII_RECOMP_TRACE_LOG pause
  exit /b 1
)
if not exist logs mkdir logs
set "WII_RECOMP_PC_CONTROLS=gamecube"
set "WII_RECOMP_GC_DIRECT=1"
set "WII_RECOMP_GC_BINDINGS=%~dp0commandes-xbox.cfg"
set "MPT_NATIVE_PAD=1"
set "WII_RECOMP_ATTACHMENT=none"
set "MPT_GC_ENGINE=1"
set "WII_RECOMP_INPUT_STATS=1"
set "WII_RECOMP_PAD_TRACE=1"
set "WII_RECOMP_BLUETOOTH_LOG="
set "WII_RECOMP_CONTROLLERS=%~dp0controllers-trace.ini"
set "WII_RECOMP_SAVES=%~dp0shot-probe-data\saves"
set "WII_RECOMP_SHADER_CACHE=%~dp0shader-cache"
set "WII_RECOMP_TITLE_DATA=%~dp0shot-probe-data\title-data"
set "WII_RECOMP_CACHE=%~dp0native-cache-gamecube-camera"
set "WII_RECOMP_GAPS=%~dp0shot-probe-data\gaps.txt"
set "WII_RECOMP_REMOTE_SLOTS=%~dp0shot-probe-data\remotes.txt"
set "WII_RECOMP_CERTIFICATES=%~dp0certificates"
set "pcLog=logs\trace-coups-%RANDOM%-%RANDOM%.log"
if defined WII_RECOMP_TRACE_LOG set "pcLog=%WII_RECOMP_TRACE_LOG%"
if exist "%pcLog%" exit /b 1
if not exist shot-probe-data mkdir shot-probe-data
echo Trace des frappes en match. Les commandes sont celles du profil GameCube.
echo Navigation au stick gauche ou a la croix. A/Croix valide, B/Rond revient.
echo Service avec A, B ou RT. A pour le lift, B pour le slice.
echo A puis B pour le lob, B puis A pour amortir. Ensemble pour frapper a plat.
echo Anticiper avec A ou B. LB annule la charge. RB avec A ou B pour les speciaux.
echo Pause avec Menu/Options. Maintenir View + Menu deux secondes pour quitter.
echo Journal : "%pcLog%"
"%~dp0pc-gamecube\wii-recomp.exe" "games\RMAE01-gamecube.wrd" >"%pcLog%" 2>&1
set "gameResult=%ERRORLEVEL%"
if not "%gameResult%"=="0" if not defined WII_RECOMP_TRACE_LOG (
  echo Le jeu s'est termine avec le code %gameResult%. Journal : "%pcLog%"
  pause
)
exit /b %gameResult%
