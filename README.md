# Leonida Forge

Nasz własny warsztat uruchamiania **GTA VI (build 1.0.2.1, Xbox Series)** na zwykłym PC — wraz z warstwą
wydajnościową, narzędziami do kontenera `.xvc` i pełną dokumentacją pomiarów.

Projekt rozwijamy stale. Nazwa robocza rodziny narzędzi: **Leonida**; nasze zmiany do warstwy zgodności:
**Forge**.

> Gra i jej dane nie są tu wrzucone — repozytorium zawiera **tylko nasz kod, patche, skrypty i pomiary**.

## Co to jest

Warstwa zgodności (port) uruchamia tytuł konsolowy na Windows: ładuje PE, podstawia shimy GDK/D3D12→Vulkan,
tłumaczy shadery RDNA2 na SPIR-V/DXIL i renderuje scenę na karcie PC. Nasza robota to:

1. **Wydajność** — trzy zmierzone rundy: wątki kopiowania pamięci tytułu, bloki 64 KiB zamiast stron 4 KiB,
   scalanie zapisów AVX2, kopie poza zamkiem bufora, nakładka CPU/GPU. Wynik: **3,6–5,4 fps → 10,1–10,6 fps**
   w tej samej scenie, klatka 168–270 ms → 92–99 ms, GPU 41–55 ms → 10,5 ms.
2. **Poprawność obrazu** — 16-bitowe formaty na RGBA8 (16/86/87/114/115/116), zerowe bufory dla slotów
   UAV czytanych jako `null`, śledzenie barier wg **żywego** stanu zasobu, próbkowanie odczytu zwrotnego
   dopiero na etapach compute/pixel.
3. **Uruchamialność** — TDR (`TdrDelay=20`, potwierdzone), brak crashy `device removed`, stabilne 10 fps.
4. **Kontener `.xvc`** — rozpoznany do końca poza samym kluczem: jawny deskryptor, layout w kontenerze,
   reguła hashy, drzewo hashy, tweak XTS. Zobacz `docs/XVC.md`.

## Status

| Element | Stan |
|---|---|
| Pakiet gry | 108/108 plików, `sha256` zgodne z manifestem |
| Start gry | tak — menu, intro, świat, misja INTRO |
| Obraz | renderuje się, oświetlony; znane defekty: miganie tekstur, uproszczone oświetlenie |
| Wydajność | 10,1–10,6 fps w ciężkiej scenie (GPU ma zapas, ścianą jest emulacja pamięci tytułu) |
| Błędy | `refused buffer view = 0`, `device removed = 0`, `first-chance exception = 0` |
| `.xvc` | mapa, layout i ekstraktor gotowe; brakuje klucza treści (CEK) po stronie pakietu |

Sprzęt referencyjny: Core Ultra 9 275HX, 32 GB DDR5-5600 (dual channel), RTX 5080 Laptop 16 GB, Windows 11.

## Szybki start

```cmd
REM 1) raz: podnieś limit TDR (UAC + restart)
scripts\apply_tdr.bat

REM 2) zbuduj warstwę zgodności (Rust, profil release)
git clone https://github.com/DoubleGhosty/cool_fox warstwa
cd warstwa && cargo build --release -p victory

REM 3) odpal (ścieżki do gry ustaw w skrypcie)
scripts\Play-VIctory-ours.cmd
```

Skrypty zakładają katalog `GTA6.Xbox.v1.0.2.1-CYBERLEEK` z jawnymi plikami pakietu.

## Patche

`patches/` to gotowe `git format-patch` naszych zmian:

- `0001-Copy-title-ranges-in-64-KiB-blocks…`, `0002-Merge-shader-writes-back-in-AVX2…` — wydajność (warstwa zgodności),
- `0001-victory-gpu-null_uav-returns-Option…` — brak paniki przy braku pamięci,
- `0001-local-slot-73…`, `0001-local-translate-every-stage…`, `0001-local-dump-the-*` — poprawność i diagnostyka.

## Narzędzia

`tools/` — kontener `.xvc` (deskryptor, layout, ekstrakcja), łańcuch licencji i klucza (ClipSVC/TPM, AES-KW),
translacja brakujących shaderów, wyciąganie cache PSO, walidacja klucza, testy.

## Dokumentacja

- `docs/PERFORMANCE.md` — wszystkie trzy rundy: co zmierzone, co wdrożone, co odrzucone i dlaczego.
- `docs/XVC.md` — budowa kontenera, co jest jawne, gdzie jest klucz, jak używać narzędzi.
- `docs/HARDWARE.md` — pomiary sprzętu (RAM, rdzenie, użycie CPU) i wnioski.

## Pochodzenie i licencja

Kod jest nasz, ale stoi na dwóch projektach społecznościowych (GPL-3): warstwa zgodności na
`codec-d/cool_fox` (mirror `DoubleGhosty/cool_fox`), wcześniejszy wariant na `Marvisak/VIctory`.
Patche stosuje się na te drzewa. Szczegóły w `NOTICE`.

Licencja: **GPL-3.0** (patche dziedziczą licencję drzew bazowych).
