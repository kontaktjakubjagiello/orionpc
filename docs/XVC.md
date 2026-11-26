# Kontener `.xvc` — co rozpoznaliśmy

Pakiet `.xvc` z CDN Xboxa (`assets1.xboxlive.com/.../*_xs.xvc`, build 1.0.2.1) ma **209,86 GiB**. Format
rozpoznaliśmy w całości — **poza samym kluczem treści**, który siedzi w licencji, nie w pakiecie.

## Co jest jawne

- **Deskryptor XVC** (3 bloki danych za drzewem hashy) — typ, rozmiar dysku, 31 regionów, 108 segmentów,
  GUID klucza (`KeyCount=1`), jawne regiony metadanych (`XVC-HD`, `XVC-EXVD`, `XVC-MDU`, `XVC-MD`, `FS-MD`, config).
- **Layout pakietu** — XML w stronie 411720 i jego kopia; kolejność `Include=` odpowiada kolejności danych.
- **Region config** — `MicrosoftGame.Config` z `game_scarlett_master.exe`, TitleId, StoreId.
- **Drzewo hashy** — krok wpisu `0x18`, `dataUnit` pod `+0x14`; wpisy poziomu 0 leżą **za** poziomami wyższymi
  (baza `ceil(H/0xAA²)+…`).
- **Reguła hashy** — `SHA-256(zapisanych bajtów)[0:8]`: treść dla regionów jawnych, szyfrogram dla szyfrowanych.

## Szyfrowanie

AES-XTS, jednostki 64 KiB, **tweak** = `dataUnit | regionId | VDUID`, gdzie `VDUID` pochodzi z **nagłówka XVD**
(`0x20`), a nie z deskryptora — klucz dzielony jak w `xvdtool` (pierwsza połowa tweak-klucz, druga danych).
Tabele chunków (`AXPC`/`AXCT`) i drzewo plików są w części szyfrowanej — bez klucza nie ma czego parsować.

## Gdzie jest klucz

W deskryptorze jest tylko **GUID** klucza. Same 32 bajty przychodzą z licencji, opakowane dla urządzenia:

1. licencja z `licensing.mp.microsoft.com` (bilet ClipSVC, challenge, `keyOnly`),
2. blok `PackedContentKeys` (76 B, `20 00 28 00` + 16 B id + 56 B) — **opakowany**, identyczny niezależnie od
   challenge'u i w magazynie ClipSp,
3. odpakowanie kluczem urządzenia: `clipsp` wyprowadza go z kluczy rund (XOR + AES-ECB, samokontrola
   `decrypt(k) == k`), dalej AES-KW (RFC 3394).

Wyprowadzenie klucza urządzenia **odtworzyliśmy niezależnie** i zgadza się z narzędziem zewnętrznym, ale
otrzymany CIK **nie pasuje do pakietu `_xs`**: Sklep na PC wydaje licencje na treść wersji PC. Widać to po
identyfikatorach (deskryptor chce `d4b2880b-884d-cf1b-eea5-bef5a2a7d4f6`, licencje niosą
`f877d839-4fca-f684-233e-d75366cfd4ef`). Rozstrzygnięcie wymaga licencji na wersję Xbox (konsola) albo
surowego CIK od posiadacza tego builda.

## Narzędzia

| Plik | Rola |
|---|---|
| `tools/xvc_descriptor.py` | mapa pakietu bez klucza (regiony, segmenty, GUID klucza) |
| `tools/xvc.py` | XTS, drzewo hashy, layout, deszyfrowanie stron z poprawnym tweakiem |
| `tools/xvc_extract.py` | `layout` (mapa samo-weryfikująca), `extract-layout` |
| `tools/validate_key.py` | kandydat na klucz w sekundę, `--selftest` |
| `tools/cik_extract.py` | hive → licencja → klucz urządzenia → AES-KW → `.cik` |
| `tools/xbl_content_license.py` | żądanie licencji (`keyOnly`, `--alternates`) + parser bloków |
| `tools/xbl_license.py` | bilet konta i żądanie licencji (starsza ścieżka) |
| `tools/mitm_capture.py` | przechwyt HTTPS do diagnostyki |
| `tools/test_xvc.py` | 11 testów: XTS w obie strony, kolejność poziomów drzewa, podział klucza, ekstrakcja |

Weryfikacja na prawdziwym pakiecie: 108 wpisów, 0 niezgodności rozpiętości, 9/9 plików jawnych identycznych.
