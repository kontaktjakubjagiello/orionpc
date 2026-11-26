@echo off
REM Widoczne uruchomienie VIctory (nie hidden): okno gry pojawi sie na pulpicie.
REM Klatki sa zapisywane do ctest_tmp\victory-capture\<numer>.png, nawet gdy okno
REM jest schowane albo przechwycony przez Parsec.
set VICTORY_CONFIG=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\victory.toml
set VICTORY_CAPTURE=C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\victory-capture
set VICTORY_SKIP_PIPELINES=0f0b95cf52ddeb26,495c6013589afd60
set VICTORY_D3D12_DEBUG=1
set VICTORY_D3D12_DRED=1
set VICTORY_SHADER_LOOP_LIMIT=256
cd /d C:\Users\konta\Documents\deepseek-harness\default-workspace\victory
target\diag\victory.exe run --execute C:\Users\konta\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK\game_scarlett_master.exe
pause
