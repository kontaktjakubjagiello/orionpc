@echo off
REM Start bazowy (bez diagnostyki, bez zrzutow) - referencja: co widzi ekran
REM na czystym Series-S z dostepnym cache potokow.
title VIctoryBase
set VICTORY_CONFIG=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\victory.toml
set VICTORY_SHADER_LOOP_LIMIT=1024
cd /d C:\Users\konta\Documents\deepseek-harness\default-workspace\victory
target\release\victory.exe run --execute --console series-s C:\Users\konta\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK\game_scarlett_master.exe
