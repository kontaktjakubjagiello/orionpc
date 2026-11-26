@echo off
REM Pomiarowy wariant: to samo co Play-VIctory-inplace.cmd, ale z
REM narzuconym skryptem klawiszy (VICTORY_KEYS), zeby wejsc w intro
REM bez klikania. A = przycisk A pada; powtarzane co 3 s.
REM LOG: ctest_tmp\cf-key.log
set VICTORY_GAME_DIR=C:\Users\konta\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK
set VICTORY_CACHE_DIR=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\cf-cache
set VICTORY_DATA_DIR=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\cf-data

set VICTORY_AMBIENT_AIR=1.5
set VICTORY_TEXTURE_NO_WAIT=1
set VICTORY_RELAY=4
set VICTORY_WIDE_BACK=1
set VICTORY_CARD_REHASH_RUNS=1
set VICTORY_JOIN_COPIES=1
set VICTORY_INDIRECT_WINDOW=1
set VICTORY_RELAY_COPY=1
set VICTORY_CARD_STEPS=4
set VICTORY_INDIRECT_BATCH=4
set VICTORY_MAP_THREADS=1
set VICTORY_CARD_AWAKE=1
set VICTORY_SHOW_AFTER=1
set VICTORY_AMBIENT=0.8
set VICTORY_THIN=1
set VICTORY_JOIN_PARTS=8
set VICTORY_UPLOAD_AHEAD=1
set VICTORY_LEVELS_ON_DEMAND=1
set VICTORY_CARD_BUFFERS_MIN_KB=64
set VICTORY_DSTORAGE_STAGING=96
set VICTORY_LOG=info
set VICTORY_INPLACE=2
set VICTORY_FAST_CORES=4

REM A na padzie to Enter (FALLBACK_BUTTONS), wiec Enter, nie litera A.
set VICTORY_KEYS=6:Enter,9:Enter,12:Enter,16:Enter,20:Enter,24:Enter,28:Enter,32:Enter,36:Enter,40:Enter,44:Enter,48:Enter,52:Enter,56:Enter,60:Enter,65:Enter,70:Enter,75:Enter,80:Enter,85:Enter,90:Enter,95:Enter,100:Enter,110:Enter,120:Enter,130:Enter

cd /d C:\Users\konta\Documents\deepseek-harness\default-workspace\coolfox
target\release\victory.exe run "%VICTORY_GAME_DIR%\game_scarlett_master.exe" --console series-s --execute > C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\cf-key.log 2>&1
