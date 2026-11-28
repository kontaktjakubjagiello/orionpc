# `.xvc` — cała nasza wiedza (2026-11-27)

Dokument zbiera **wszystko**, co ustaliliśmy o kontenerze `.xvc` z GTA VI (build 1.0.2.1, Xbox Series):
metadane pliku, budowę, kryptografię, co da się odczytać bez klucza, cały łańcuch licencyjny z **wyprowadzonym
kluczem urządzenia i CIK**, listę ContentID, blokady i kody błędów, narzędzia, hashe i wnioski.

> Wartości kluczy pochodzą z naszego konta i naszej maszyny. Klucz treści (CEK) **nie pasuje** do tego pakietu —
> powód w §9. Wszystko poniżej jest odtwarzalne naszymi narzędziami.

---

## 1. Plik

| Pole | Wartość |
|---|---|
| URL | `http://assets1.xboxlive.com/14/f6a80f58-7803-496c-95b7-38c1833a442b/3202719e-b4b4-421c-9f8f-70d1c4a7d60b/1.0.2.1.ad652b5c-9936-4405-ad7d-19252361022a/RockstarGamesInc.28872443D20A7_1.0.2.1_neutral__k2ss7vbb13xte_xs.xvc` |
| Rozmiar | **225 336 647 680 B** = 209,86 GiB (nagłówek CDN zgodny co do bajtu) |
| `Content-Type` | `application/octet-stream`, `Accept-Ranges: bytes` |
| `ETag` | `"0x8DF42BDBBDA61FF"` |
| `Last-Modified` | 2026-11-15 02:11 UTC |
| Uwierzytelnianie | **brak** — CDN oddaje bajty bez tokena i licencji |
| Nazwa | wydawca `RockstarGamesInc`, produkt `28872443D20A7`, wersja `1.0.2.1`, `neutral`, hash wydawcy `k2ss7vbb13xte`, sufiks **`_xs` = Scarlett (Series X\|S)** |
| Magia | `msft-xvdA` pod offsetem `0x200` |

Plik pobrany w całości.

## 2. Co jest w środku — bez klucza

Deskryptor XVC (pierwsze 3 bloki danych) jest **jawny** i w pełni sparsowany:

- `contentId` = `3202719e-b4b4-421c-9f8f-70d1c4a7d60b` (ten sam GUID, co w URL),
- `contentType` = 1 (Title), `XvdType` = Fixed, `RegionIdInXts` ustawione,
- `driveSize` = 223 663 337 472 B,
- **`keyCount` = 1**, GUID klucza = `d4b2880b-884d-cf1b-eea5-bef5a2a7d4f6`,
- **31 regionów**: 6 jawnych metadanych + 25 szyfrowanych kluczem 0,
- **108 segmentów** — tyle samo, ile plików w manifeście (108 pozycji, 208,51 GiB),
- region config (jawny `MicrosoftGame.Config`): `game_scarlett_master.exe`, „Grand Theft Auto VI", `Scarlett`,
  TitleId `7952987A`, StoreId `9NL3WWNZLZZN`.

Regiony z `keyId` = 65535 są jawne; z `keyId` = 0 szyfrowane. Jawne: `XVC-HD` (0x0, 12 288), `XVC-EXVD`
(0x3000, 348 069 888), `XVC-MDU` (0x14BF5000, 4 096), `XVC-MD` (0x14BF6000, 1 325 223 936), `FS-MD`
(0x63BCB000, 1 100 638 720), config (0x64564000, 386 664). Szyfrowane mają `id` 1000-1014 i 3000-3009 —
pełna tabela w `Leonida/reports/xvc/gta6/map.json`.

## 3. Szyfrowanie

- **AES-XTS**, jednostka danych **64 KiB**, tweak = `dataUnit | regionId | VDUID`.
- **`VDUID` bierzemy z nagłówka XVD pod `0x20`**, a nie z deskryptora — to inna wartość:
  VDUID = `b26bbb38a85e06429663aef36639209ad`, ContentId (deskryptor) = `3202719e-…`. Pomylenie tych dwóch
  daje „prawie działające" deszyfrowanie i jest najczęstszym błędem.
- Klucz dzielony **jak w `xvdtool`**: pierwsza połowa to tweak-klucz, druga danych.
- Tabele chunków (`AXPC`/`AXCT`) i drzewo plików leżą **w części szyfrowanej** — bez klucza nie ma czego
  parsować; szukanie magic w 210 GB daje fałszywe trafienia (4-bajtowy wzorzec wypada losowo ~2,4 raza na 10 GB).

## 4. Drzewo hashy i reguła hashy (rozpracowane)

- wpis drzewa: krok `0x18`, `dataUnit` pod `+0x14`,
- wpisy poziomu 0 leżą **za** poziomami wyższymi (baza `ceil(H/0xAA^2)+…`) — bez tego kolejność poziomów jest zła,
- **hash segmentu = `SHA-256(zapisanych bajtów)[0:8]`**: dla regionów jawnych to treść, dla szyfrowanych szyfrogram,
- layout pakietu (XML) leży w stronie 411720 i w jej kopii; kolejność `Include=` odpowiada kolejności danych,
- segment = plik, rozpiętość do następnej strony; na 37 plikach manifestu rozpiętość zgadza się co do jednej
  z `ceil(rozmiar/4096)`.

## 5. Łańcuch licencyjny (cały wykonany na naszej maszynie)

1. **Bilet konta** `MBI_SSL` z WinRT `OnlineIdSystemAuthenticator` → nagłówek `Authorization: t=…&p=`.
2. Żądanie do `licensing.mp.microsoft.com/v7.0/licenses/content` musi nieść: `From`/`User-Agent`
   `WindowsLicenseManager`, `clientChallenge` (XML z wersjami protokołu), `keyOnly:true`, `needKey:true`,
   `licenseVersion:4`, `contentId`, `deviceContext`, `users` z tożsamością Msa, `market`.
3. Bez biletu urządzenia: `HTTP 400, faultcode 30600, DeviceClaimRequired` — **samo konto nie wystarczy**.
4. Challenge urządzenia robi ClipSVC: `ClipGenerateClientChallengeData` (`session, NULL, &size, &ptr`) →
   377 B XML; żądanie z tym challenge'em → `HTTP 200` z licencją (8,2 KB).
5. `ClipInstallLicense(session, cbXml, xml, flags, out)` → `S_OK`; licencja i lease **lądują w magazynie ClipSp**
   (151 wartości, `LicenseEntryId` = `SHA-256(PFN w UTF-16LE)`), zdarzenia ClipSVC: „pomyślnie zainstalowano".
6. `ClipGetLicenseData(session, klucz, flagi, out, size)` — **argumenty 3 i 4 są odwrotnie**, niż się wydaje
   (ścieżka sukcesu ustawia `[r15]=size`, `[r14]=ptr`); klucz to 16-bajtowy GUID. U nas **zawsze `0xC03F6506`**
   — i to samo dla legalnej aplikacji ze Sklepu, więc wina jest w kontrakcie wywołania, nie w licencji.

### Kody i blokady, które widzieliśmy

| Sytuacja | Odpowiedź |
|---|---|
| bez biletu urządzenia | `400 / 30600 DeviceClaimRequired` |
| ContentID pakietu, konto bez uprawnienia | `satisfactionFailure, code 1` + 20 alternatywnych ContentID |
| po zakupie, ContentID pakietu | nadal `code 1` — uprawnienie mapuje się na **inne** ContentID |
| 6 z 20 alternatywnych ContentID | `HTTP 200` z `PackedContentKeys` |
| dalsze próby | `code 501 Device group is full, please remove a device` |

## 6. Blok klucza i wyprowadzenie klucza urządzenia (WYNIK)

Blok `PackedContentKeys`: **76 B**, układ `20 00 28 00` + 16 B identyfikatora + 56 B treści, **identyczny**
niezależnie od challenge'u (nasz statyczny, świeży od ClipSVC) i **identyczny w magazynie** — nie jest związany
z challenge'em, jest opakowany.

Odtworzone niezależnie i zgodne z narzędziem zewnętrznym:

1. `reg save HKLM\SYSTEM\ControlSet001\Control` → hive,
2. z magazynu ClipSVC: blob licencji urządzenia,
3. klucz urządzenia z kluczy rund: XOR + AES-ECB, z samokontrolą `decrypt(k) == k`:
   **`0E179241B38BA0081A2481A0BAC05D33A`**
4. AES-KW (RFC 3394) tym kluczem po `PackedContentKeys` → CIK:
   **`19807CA036C85240B9FAA86145937A8FDAD388F2C1EC7F042E3666B565DE23D38A`**
   (zapis w `ctest_tmp/cik/app/win-x64/cik_out/f877d839-4fca-f684-233e-d75366cfd4ef.cik`,
   plik = GUID licencji + klucz; drugi `.cik`, `166a3036-…`, ma klucz `0E3B70D3…582CF5E0833028`).

Licencje, z których to wyszło (wszystkie `HTTP 200`, w `Leonida/reports/xvc/lic/`):

| plik | ContentID | LicenseId |
|---|---|---|
| `hit_1.xml` | `0cb5aa0da-3fca-c0c4-4312-7e22b2ebed87` | `8764f657-77e8-fe71-ee73-e0b7b4594a29` |
| `hit_2.xml` … `hit_17.xml` | 5 dalszych trafień | — |
| `gta_license.xml`, `key7.xml` | (nasz główny) | `f7f3707c-be23-2e36-6fa4-615e10fd1281` |
| `lease.xml` | — | `acbfa052-3fbb-8ad5-61d3-d55d560e739e` |
| `lease7.xml` | — | `62cd9900-91eb-fb46-d083-4206d5f67f9c` |

## 7. 20 alternatywnych ContentID (z odpowiedzi usługi)

```
0cb5aa0da-3fca-c0c4-4312-7e22b2ebed87  b9bcd93c-ca6a-b065-03e2-7d3a1acb56db
89548df6-52c8-3678-e200-c967f7b778c6  095290f3-1cf8-6916-5a07-72a559001e8e
dc243b20-5fe9-b936-9949-999b6854f3e4  77895975-bf6b-8bd8-afeb-ced61e6c90b7
7a88a37d-e1f6-1486-cde3-379afc7f8c53  9e411ee01-0910-c5a1-a57c-c7323ef93f87
b5dc1e86-dbdf-a5cb-de0d-13388d3eb76aa  7fb1924f-de0b-644f-7114-be5f5abaf85f
9db8348c-1820-2ec2-ceb6-e93030d8cfca  38f3f2ca-5cc4-a372-1b02-ca5cc999aaa029
bb2ccbb3-8c2a-16de-900d-27e5a4589231  5881e4fa-709a-49b5-32bf-357f291beeb7
619494907-8782-91d8-d77e-5d88d0ba0eea4  1772d7d1-c08f-93c1-bb16-cc3a31da37895
2f825aaf-da33-733b-3-02a1-f3f5a8d47b79  3202719e-b4b4-421c-9f8f-70d1c4a7d60b
963df403-1d6e-45fd-8f6a-4fb7cc8fd7690  7a0114c0-7512-439e-99312-db0cd8951fa6
```

Z 348 par ContentID+indeks w `keys_all.json` wyciągnęliśmy 270 okien 32-bajtowych jako kandydatów na klucz.

## 8. Czego próbowaliśmy i co nie zadziałało

- **270 okien 32 B** ze wszystkich trafień × **40 zaszyfrowanych segmentów** z prawdziwymi `dataUnit` i tweakiem
  regionu → zero zgodności z hashem segmentu.
- **30 wyprowadzeń** z `LicenseId` (ECB, XOR, SHA-256, odwrócenia) i CBC/CTR na fragmencie bloku.
- **6 wariantów tweaka**: kolejność połówek, `id` regionu vs indeks, strona vs `dataUnit`, VDUID z nagłówka vs
  ContentId, AES-128 vs AES-256.
- **Niezależna implementacja** (`XvdTool.Streaming`) — ta sama odpowiedź: `Could not find key d4b2880b-… loaded in key storage`.
- Wyszukiwania (Bing, Brave, GitHub, grep.app, Sourcegraph, Mojeek, Yandex) na GUID klucza i nazwę pakietu —
  brak publikacji.
- `clipup -p` przyjmuje licencję, ale ClipSVC nie zapisuje jej pod PFN; `ClipRefreshLicense` → `0xC03F6508`.
- Wcześniej sprawdzony `xboxoneresearch/keyhole` (martwy) — jedyna znana ścieżka „licencja na PC przez device ticket".

## 9. Dlaczego CIK nie pasuje (diagnoza)

Sklep na PC wydaje licencje na treść **wersji PC (MSIXVC)**, a plik jest pakietem **konsolowym `_xs`**:

| | wartość |
|---|---|
| klucz, którego chce deskryptor | `d4b2880b-884d-cf1b-eea5-bef5a2a7d4f6` |
| identyfikatory w naszych licencjach | `f877d839-4fca-f684-233e-d75366cfd4ef`, `166a3036-0d85-4024-c820-65e6d8b97cd1` |
| ContentID w licencjach | inne niż `3202719e-…` |

`XvdTool.Streaming` mówi to wprost: brak klucza o GUID `d4b2880b-…`. Czyli materiał jest prawdziwy, ale **nie ten**.
Rozstrzygnięcie wymaga licencji na wersję Xbox (konsola, Dev Mode) albo surowego CIK od posiadacza tego builda.

## 10. Hashe, które znamy

| Co | SHA-256 |
|---|---|
| ZIP z exe (`early_xmas.zip`) | `7545a2f7fb4b399cf8850987f087ed9a4d8499ddb6d6c2d642fd60c27f569730` |
| `game_scarlett_master.exe` (120 181 760 B) | `e95020b2fa4a721db3df59fdecff75621730ac559d8835252f6c3b658d5a08993` |

Exe ma 0 B overlay, zgodną sumę PE, brak śladów droppera (importy GDK, `.xbld` z GRDK April 2025).

## 11. Narzędzia

| Plik | Rola |
|---|---|
| `Leonida/tools/xvc_descriptor.py` | mapa pakietu bez klucza (regiony, segmenty, GUID klucza) |
| `Leonida/tools/xvc.py` | XTS, drzewo hashy, layout, deszyfrowanie stron |
| `Leonida/tools/xvc_extract.py` | `layout` (mapa samo-weryfikująca), `extract-layout` |
| `Leonida/tools/validate_key.py` | kandydat na klucz w sekundę, `--selftest` |
| `Leonida/tools/cik_extract.py` | hive → licencja → klucz urządzenia → AES-KW → `.cik` |
| `Leonida/tools/xbl_content_license.py` | żądanie licencji (`keyOnly`, `--alternates`) + parser bloków |
| `Leonida/tools/xbl_license.py` | bilet konta i żądanie (starsza ścieżka) |
| `Leonida/tools/mitm_capture.py` | przechwytywanie HTTPS do diagnostyki |
| `Leonida/tests/test_xvc.py` | 11 testów (XTS w obie strony, kolejność poziomów, podział klucza, ekstrakcja) |

Weryfikacja na prawdziwym pakiecie: 108 wpisów, 0 niezgodności rozpiętości, 9/9 plików jawnych identycznych.

## 12. Gdyby klucz się pojawił — kolejność

```powershell
python -I Leonida\tools\validate_key.py --file <plik.xvc> --key-hex <64 hex>      # 1 s: pasuje / nie
python -I Leonida\tools\xvc_extract.py layout --game <katalog gry>               # mapa samo-weryfikująca
python -I Leonida\tools\xvc_extract.py extract-layout --file <plik.xvc> --map <mapa> --out <katalog>
python -I Leonida\make_game.py --game <katalog> --full-check                     # 108/108 musi się zgodzić
```

Kandydata podajemy jako 64 znaki hex (32 B) — XTS-256. `--selftest` w `validate_key.py` potwierdza round-trip
XTS, więc narzędzie nie „przepuszcza" przypadkiem.

## 13. Stan i wnioski

- Format rozpoznany **do końca poza kluczem**: deskryptor, regiony, segmenty, drzewo, reguła hashy, tweak, layout.
- Klucz: cały łańcuch licencyjny działa (bilet → challenge → 200 → install → magazyn), klucz urządzenia i CIK
  wyprowadzone, ale **licencje dotyczą treści PC**.
- Ekstrakcja jest gotowa i przetestowana; brakuje jednej wartości — CIK/CEK dla `d4b2880b-…` z licencji wersji Xbox.
- Kod i pełna dokumentacja: `https://github.com/kontaktjakubjagiello/orionpc`, dokumenty `docs/XVC.md`
  i `Leonida/docs/design.md` (sekcje o licencji i ClipSp).

_Uwaga: klucze urządzenia i CIK są nasze (nasze konto, nasza maszyna). Klucz treści jest wspólny dla builda,
więc jeden surowy CIK od dowolnego posiadacza 1.0.2.1 wystarczy wszystkim._





