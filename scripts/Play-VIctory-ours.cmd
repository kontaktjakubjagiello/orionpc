@echo off
setlocal EnableExtensions DisableDelayedExpansion

set VICTORY_GAME_DIR=C:\Users\konta\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK
set VICTORY_CACHE_DIR=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\cf-cache
set VICTORY_DATA_DIR=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\cf-data

if not exist "%VICTORY_GAME_DIR%\game_scarlett_master.exe" (
    echo [OrionPC] BLAD: Nie znaleziono "%VICTORY_GAME_DIR%\game_scarlett_master.exe"
    exit /b 1
)

REM --- Zweryfikowany profil RTX 5080 (16 GB VRAM / 32 GB RAM / 24 rdzenie) ---
set VICTORY_AMBIENT_AIR=1.5
set VICTORY_AMBIENT=0.55
set VICTORY_TEXTURE_NO_WAIT=1
set VICTORY_RELAY=2
set VICTORY_WIDE_BACK=1
set VICTORY_CARD_REHASH_RUNS=1
set VICTORY_JOIN_COPIES=1
set VICTORY_INDIRECT_WINDOW=0
set VICTORY_RELAY_COPY=1
set VICTORY_CARD_STEPS=2
set VICTORY_INDIRECT_BATCH=1
set VICTORY_MAP_THREADS=4
set VICTORY_TITLE_AFFINITY=1
set VICTORY_WRITE_SITES=%VICTORY_CACHE_DIR%\write-sites.txt
set VICTORY_CARD_AWAKE=1
set VICTORY_SHOW_AFTER=1
set VICTORY_THIN=1
set VICTORY_JOIN_PARTS=8
set VICTORY_JOIN_LISTS=
set VICTORY_UPLOAD_AHEAD=1
set VICTORY_LEVELS_ON_DEMAND=0
set VICTORY_HELD_LEVELS=1
set VICTORY_KEEP_SHOWN=1
set VICTORY_CARD_BUFFERS_MIN_KB=64
set VICTORY_TEXTURE_STAGE_MS=16
set VICTORY_PIPELINE_WAIT_MS=50
set VICTORY_SCREEN_WAIT_MS=250

REM Wylaczone: COPY_BESIDE/STORE_BESIDE dlawily CPU gry (+42 ms, 32k zakresow),
REM a INPLACE=1 wrzucalo bufory GPU w RAM po PCIe (GPU 11.8 ms -> 32.7 ms):
set VICTORY_COPY_BESIDE=
set VICTORY_STORE_BESIDE=
set VICTORY_LAND_SKIP=1
set VICTORY_INPLACE=

REM Wylaczone przelaczniki powodujace artefakty obrazu lub rozjazd okien buforow:
set VICTORY_CLAMP_NAN=
set VICTORY_AMBIENT_REFLECT=
set VICTORY_FSPX_COMPUTE=
set VICTORY_WINDOW_KB=
set VICTORY_WINDOW_TAILS=

REM Subtelne wyostrzanie AMD FidelityFX CAS (jednokanalowe bez obwodek barwnych):
set VICTORY_SHARPEN=0.15

REM Ksiazka potokow PSO na dysku (known-pipelines.bin + known-shaders.bin) dla warm --used.
set VICTORY_PIPELINE_BOOK=1

REM Opcjonalny tryb Ray Tracing: uruchom "Play-VIctory-ours.cmd rt", aby wlaczyc
REM natywnie przetlumaczony XboxBvhBuilder + sledzenie promieni w DXIL.
set VICTORY_BVH_BUILDER=
if /i "%~1"=="rt" set VICTORY_BVH_BUILDER=1

set VICTORY_DSTORAGE_STAGING=128
set VICTORY_LOG=info

REM --- AUTO-TUNE CPU + VRAM (autotune.rs) ---
set VICTORY_FAST_CORES=
set VICTORY_LAND_THREADS=
set VICTORY_UNDER_THREADS=
set VICTORY_VIEW_THREADS=
set VICTORY_THIN_THREADS=
set VICTORY_WIDE_THREADS=
set VICTORY_WIDE_SPIN=
set VICTORY_CARD_ROOM_FOR_TARGETS_MB=
set VICTORY_TEXTURE_ROOM_PERCENT=
set VICTORY_TEXTURE_STAGE_MB=

set VICTORY_UNDER_WIDE=1
set VICTORY_ASYNC_SUBMIT=1
set VICTORY_WIDE_MERGE=1
set VICTORY_ASK_ONCE=1
set VICTORY_WIDE_FILLS=1

REM --- Brak automatycznego wciskania Enter (VICTORY_KEYS puste) ---
set VICTORY_KEYS=

cd /d C:\Users\konta\Documents\deepseek-harness\default-workspace\coolfox
if /i "%~1"=="warm" (
    echo [OrionPC] Dogrzewanie uzywanych shaderow/PSO ^(warm --used^)...
    target\release\victory.exe warm --used
)
echo [OrionPC] Uruchamianie gry (log: ctest_tmp\cf-run.log)...
target\release\victory.exe run "%VICTORY_GAME_DIR%\game_scarlett_master.exe" --console series-s --execute > C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\cf-run.log 2>&1
if errorlevel 1 (
    echo [OrionPC] Gra zakonczyla sie bledem ^(kod %ERRORLEVEL%^). Ostatnie linie cf-run.log:
    powershell -NoProfile -Command "Get-Content 'C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\cf-run.log' -Tail 30"
    exit /b %ERRORLEVEL%
)
