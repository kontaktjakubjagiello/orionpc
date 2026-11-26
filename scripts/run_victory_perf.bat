@echo off
REM Start "lit-world" (PR 1965 series merged, 37 commits). Klucze z opisu PR:
REM  - VICTORY_VIEW_MARKS=0  (prologue cutscene crash przy marks on)
REM  - VICTORY_PATCH_HEAVY=0 (title patches 4,5,7-9 zostawiajainteriors czarne)
REM  - Title patch 6 (world render resolution mode) - BY DEFAULT on w tym PR
REM  - VICTORY_PRESENT_STAND_IN=1 (swapchain do title stand-in window od startu)
REM  - VICTORY_MIRROR_FAST=1 (descriptor tables bez serializacji watkow)
REM  - VICTORY_AUTO_A=1 do chwili core_restofworld
REM  - VICTORY_ASYNC_SUBMIT=1 (CPU prep nachodzi na GPU)
REM  - loop cap 1024 na pixel/mesh/vertex
title VIctoryRunner2
set VICTORY_CONFIG=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\victory.toml
set VICTORY_CAPTURE=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\victory-capture
set VICTORY_SHADER_LOOP_LIMIT=1024
set VICTORY_D3D12_DEBUG=1
set VICTORY_D3D12_DRED=1
set VICTORY_VIEW_MARKS=0
set VICTORY_PATCH_HEAVY=0
set VICTORY_PRESENT_STAND_IN=1
set VICTORY_MIRROR_FAST=1
set VICTORY_AUTO_A=1
set VICTORY_ASYNC_SUBMIT=1
set VICTORY_DSTORAGE_STAGING=96
set VICTORY_HEAP_USAGE=1
set VICTORY_HEAP_TABLE_MARKS=1
set VICTORY_DESCRIPTOR_PHI=1
set VICTORY_WHOLE_WAVE_EXT=1
set VICTORY_LANE_MASK_SCC=1
set VICTORY_SELECT_UNTRACKED_MASK=1
set VICTORY_MASK_DATA_JOIN=1
set VICTORY_DESCRIPTOR_DIMENSIONS=1
cd /d C:\Users\konta\Documents\deepseek-harness\default-workspace\victory
target\diag\victory.exe run --execute --console series-s C:\Users\konta\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK\game_scarlett_master.exe


