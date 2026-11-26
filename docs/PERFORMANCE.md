# Pomiary wydajności (2026-11-26)

Metoda: jedna scena (INTRO, seria-s), wejście skryptem klawiszy `VICTORY_KEYS` (A na padzie to `Enter`),
odczyt linii `fps, N ms/frame (N preparing ... N on the GPU ... N copying back)` z logu, porównywane tylko
próbki przy podobnej liczbie draws (4,2–5,2 tys.). Każda zmiana: build + test modułu + przebieg na scenie.

## Punkt wyjścia

Klatka 168–270 ms: kopie 77–154 ms, GPU 41–55 ms, write-back 45–66 ms. Użycie CPU: **6 wątków z 138,
408% z 2400%** — sprzęt nie jest wąskim gardłem, praca jest zwężona do kilku etapów.

## Runda 1 — wątki (przełączniki)

| Wariant | fps | preparing | GPU | back |
|---|---|---|---|---|
| wyjściowy (LAND 4, THIN 8) | 3,6–5,4 | 77–154 ms | 41–55 ms | 45–66 ms |
| `INPLACE=2` (zero kopii, bufory na pamięci tytułu) | 2,5–4,7 | 61–94 ms | 73–139 ms | 40–59 ms |
| `INPLACE=2` + wątki | 7,2 | 43–56 ms | 56 ms | 34–40 ms |
| **LAND 10 / THIN 16 / UNDER_WIDE / FAST 6** | **8,5–8,9** | **42–45 ms** | **34 ms** | 31–34 ms |

Wniosek: `INPLACE=2` przegrywa — likwiduje kopie, ale pamięć tytułu jest pamięcią systemową, więc każdy dostęp
GPU idzie przez PCIe (GPU 34 → 56–139 ms).

## Runda 2 — kod

Kopie szły stronami 4 KiB: każde to wejście w handler błędu (`rep movsb`) i **dwie blokady** — 35 000 stron × 2
zamki na klatkę, przy 10 wątkach na jednym muteksie. Wymierzone 137,8 MB w 220 ms (626 MB/s).

- kopie **blokami 64 KiB jednym `copy_mapped`**, blokady raz na zakres, bez porównania dla świeżej treści:
  **220 ms → 19–27 ms** (~6 GB/s),
- porównania na AVX2 (`word_runs`) zamiast skalarnych dwordów,
- nakładka CPU/GPU (`LATE_WAIT=2`): GPU 35 → 10 ms.

| Wariant | fps | frame | GPU |
|---|---|---|---|
| runda 1 | 8,5–8,9 | 116–120 ms | 34–36 ms |
| `LATE_WAIT=1` | 9,6–9,8 | 102–104 ms | 17–18 ms |
| **`LATE_WAIT=2` + bloki 64 KiB** | **9,9–10,8** | **93–101 ms** | **10–12 ms** |

## Runda 3 — write-back i zamek bufora

- write-back scalany AVX2 (`back_avx2`, jedno przejście 32-bajtowe; 32 testy modułu),
- kopie poza zamkiem bufora (markowanie pod zamkiem, bajty bez niego): `preparing` 45 → 43 ms.

## Odrzucone (zmierzone)

| Próba | Wynik |
|---|---|
| `SUBMIT_FRAMES=2`, `HEAP_SYNC=0`, `JOIN_PARTS=24`, `PAGE_PARTS=0` | bez zmian (9,7–10,6) |
| `COPY_MODE=plain` | bez zmian — strażnik stron nie jest kosztem, kosztem są bajty |
| `CARD_BUFFERS_MIN_MB=1` | **6,1** — `MIN_MB` nadpisuje `MIN_KB` |
| `CARD_BUFFERS_MB=4096` | **5,4**, GPU 10 → 95 ms (wypieranie z VRAM) |
| `ASYNC_SUBMIT=1` | bez zmian — przy `LATE_WAIT=2` etap submitowania jest już przykryty |
| **`CARD_BUFFERS_MIN_KB=64` + limit domyślny** | **10,1–10,6** ✔ |

## Runda 4 — gdzie jest ściana (sprzęt sprawdzony)

RAM 5600 MT/s ustawione = katalogowo (XMP/EXPO), CPU 24 rdzenie, ale w grze zajęte **6 wątków z 138**
i **408% z 2400%** (17%). GPU 10,5 ms — karta ma zapas. Wąskim gardłem jest zwężenie pracy do kilku etapów.
Z tego powodu `ASYNC_SUBMIT=1` dało tyle samo (10,2–10,5) — etap submitowania jest już przykryty.

## Runda 5 — równoległy write-back

Merge zapisów szedł na jednym wątku; zakresy leżą rozłącznie, więc idą na pulę (`wide_each`) z progiem:

- próg 4 zakresy / 256 KiB: 8,0–11,4 fps, `back` 26–38 ms — kolejka przy 25 submisjach zjadała zysk,
- próg **16 zakresów / 1 MiB**: `back` 31–35 → **28–30 ms**, 9,7–11,1 fps przy ~4 tys. draws, 0 błędów.

Wniosek: równoległość opłaca się tylko przy dużych zakresach; drobnica to czysty narzut kolejki.


3,6–5,4 fps → **10,1–10,6 fps** przy tej samej scenie. Klatka 92–99 ms: write-back 32 ms, kopie 22 ms,
GPU 10,5 ms. Karta ma zapas — ścianą jest emulacja pamięci tytułu (~200 MB ruchu na klatkę przez magistralę)
i to, że praca siedzi w kilku etapach, a nie na 24 rdzeniach.

Dalsze kierunki: wsadowe odczyty zwrotne, porównania na compute po stronie GPU, `inplace` bez spychania GPU na PCIe.

## Runda 6 - tekstury (koniec mydla)

Migotanie i niska rozdzielczosc tekstur to `VICTORY_LEVELS_ON_DEMAND=1`: poziomy mipmap ponad 1 MB powstawaly dopiero na zadanie, wiec w kadrze siedzialy najnizsze. `LEVELS_ON_DEMAND=0` tworzy wszystkie od razu - obraz jest ostry (dowod: docs/screenshot-intro.jpg), kosztem ~1,5 fps i GPU 10 -> 15-21 ms. Zostaje 0.

Dodatkowo: `INDIRECT_BATCH=16` i `WIDE_FILLS=1` - oba zostaja. Odrzucone: `WAVE_WIDE=1` (dwa razy device removed w menu), `QUICK_MIRROR`, `REFRESH_FRONT`, `SEND_CHANGED`, `LATE_WAIT=3` (bez zmiany / gorzej).

## Ocena 30 fps

50 kolejnych probek: avg 9,3 / max 10,5 fps, GPU 12,7 ms, 0 bledow, obraz ostry. Klatka ~100 ms to 22-25 ms kopii + 33-36 ms write-back; karta ma zapas (12 ms), wiec sciana jest emulacja pamieci tytulu. Do 30 fps trzeba by te ~58 ms niemal wyeliminowac - to praca nad modelem pamieci, nie nad przelacznikami.

## Runda 7 � rozklad i pula watkow

Wariant diagnostyczny pokazal rozklad przygotowania na klatke: 3,8 ms write-watch, 25,1 ms kroki list (21,2 ms odswiezenia, z czego 4844 z 5738 wie, ze nic nie kopiuje), 13,0 ms kopie w karcie, 15,7 ms czekanie na flights. Pula watkow byla rdzenie/4 z limitem 6, wiec 16 rdzeni stalo - teraz 3/4 rdzeni (limit 16) plus `VICTORY_WIDE_THREADS`. Odswiezanie bez dwoch alokacji na raz (bufory watku, wyjmowane `mem::take`; trzymana pozyczka `RefCell` wywalala tytul na zapisie do 0x0).

Wynik: **9,2 -> 11,9 fps** (max 9,6 -> 12,3), CPU **428% -> 549%**, nadal 0 bledow.
