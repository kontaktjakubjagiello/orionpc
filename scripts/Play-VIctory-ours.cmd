@echo off
REM launcher, ktory korzysta z gotowego vykonoveho konfigu cool_fox.
REM cesty ustawione na nasz komputer (victory-data/cache w ctest_tmp).
REM LOG: ctest_tmp\cf-run.log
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
set VICTORY_INDIRECT_BATCH=32
set VICTORY_MAP_THREADS=1
set VICTORY_CARD_AWAKE=1
set VICTORY_SHOW_AFTER=1
set VICTORY_AMBIENT=0.8
set VICTORY_THIN=1
set VICTORY_JOIN_PARTS=8
set VICTORY_UPLOAD_AHEAD=1
set VICTORY_LEVELS_ON_DEMAND=0
REM MIN_KB to NIE to samo co MIN_MB: MIN_MB nadpisuje MIN_KB (wtedy 1 MiB,
REM czyli prawie nic na karcie i 10,6 -> 6,1 fps). MIN_KB=64 KiB bierze
REM KAZDY bufor na karte - na niej zapis i porownanie nie ida przez magistrale.
REM Limitu NIE podnosic: CARD_BUFFERS_MB=4096 dawalo 5,4 fps (GPU 10 -> 95 ms,
REM wypieranie z VRAM). Zostaje domyslny.
set VICTORY_CARD_BUFFERS_MIN_KB=64
set VICTORY_DSTORAGE_STAGING=96
set VICTORY_LOG=info

REM --- wydajnosc: kopiowanie i przywracanie na wielu watkach ---
REM Domyslnie kopiuje 4 watki (24/6), a "copying back" i "preparing"
REM to bylo 45-150 ms na klatke. 10/16 watkow + szerokie porownywanie
REM dalo 3,6-4,7 -> 8,5-8,9 fps w tej samej scenie (pomiar 26.11).
REM Uwaga: VICTORY_INPLACE=2 (bufory na pamieci tytulu) tu przegrywa -
REM GPU rosnie 34 -> 56 ms, bo kazdy dostep idzie przez PCIe. Nie wlaczac.
set VICTORY_LAND_THREADS=10
set VICTORY_THIN_THREADS=16
set VICTORY_UNDER_WIDE=1
set VICTORY_FAST_CORES=6

REM --- nakladka CPU/GPU: submisje bez czekania na kazda (1), a wpisywanie
REM pod zapisy shaderow na wielu watkach (2). GPU spadlo 35 -> 10 ms,
REM klatka 168 -> 93 ms. Bez tego pipeline czeka na kazda submisje. ---
set VICTORY_LATE_WAIT=2
REM write-back na 8 watkach (WIDE_MERGE) i krotsze budzenie (WIDE_SPIN);
REM ASK_ONCE: jedno pytanie o zapisy na bufor zamiast tysiecy.
REM back spadl 33-36 -> 18-19 ms, max fps 10,5 -> 12,1. Nie laczyc z WAVE_WIDE.
set VICTORY_WIDE_MERGE=1
set VICTORY_WIDE_SPIN=80
set VICTORY_ASK_ONCE=1
REM pula watkow: domyslnie 3/4 rdzeni (bylo 1/4 i max 6 - 16 rdzeni stalo)
set VICTORY_WIDE_THREADS=20
set VICTORY_WIDE_FILLS=1
REM LEVELS_ON_DEMAND=0 trzyma wszystkie mipmapy - tekstury ostre

REM --- VICTORY_INPLACE=2 nie laczyc z LATE_WAIT (wlasne ograniczenie) ---

REM --- samo wejscie do gry: Enter to przycisk A pada (FALLBACK_BUTTONS),
REM wiec menu "PRESS SPACE"/"PRESS A" przelatuje bez klikania ---
set VICTORY_KEYS=6:Enter,9:Enter,13:Enter,17:Enter,21:Enter,26:Enter,31:Enter,36:Enter,42:Enter,48:Enter,54:Enter,60:Enter,68:Enter,76:Enter,84:Enter,92:Enter,100:Enter,110:Enter

cd /d C:\Users\konta\Documents\deepseek-harness\default-workspace\coolfox
target\release\victory.exe run "%VICTORY_GAME_DIR%\game_scarlett_master.exe" --console series-s --execute > C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\cf-run.log 2>&1
