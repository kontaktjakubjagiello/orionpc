"""Sprawdza kandydatów na klucz XTS-AES wobec zaszyfrowanego kontenera Xbox (.xvd/.xvc/.EAppx).

Klucz jest tylko testem: nie ma tu licencji ani wyprowadzania kluczy. Narzędzie odszyfrowuje JEDNĄ jednostkę
danych pod podanym offsetem i patrzy, czy wynik wygląda na jawny początek struktury (nagłówek ZIP/PE/XML).
Jeśli wygląda - kandydat jest prawdopodobnie poprawny i wypisujemy go.

Dlaczego nie `modes.XTS` z biblioteki: XTS ma jednostkę danych (data unit), w XVD 4096 B, w MSIXVC 64 KiB, a tweak
to numer jednostki. Implementacja tutaj robi to jawnie (GF(2^128)), więc jednostka i tweak są takie, jak w formacie.

    python validate_key.py --file plik.xvc                       # klucze z extracted_keys.txt
    python validate_key.py --file plik.xvc --offset 0x3000
    python validate_key.py --key-hex 00.. --file plik.xvc --selftest

Bez --offset skanuje wyrównane offsety w pierwszym 256 KiB, bo nagłówek XVD (0x0..0xE00) i drzewo hashy są jawne,
a dane zaczynają się dopiero za nimi.
"""
import argparse
import sys

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGICS = [b"PK\x03\x04", b"PK\x01\x02", b"MZ", b"<?xml", b"EXPHX", b"<NetworkManifest", b"RBF0", b"RPF9"]
UNIT_SIZES = (0x1000, 0x10000)   # XVD: strona 4 KiB, MSIXVC: blok 64 KiB
_R = 0xE1 << 120                 # redukcja GF(2^128), wielomian 0x87


def _mul_alpha(tweak: bytearray) -> bytearray:
    """tweak * 2 w GF(2^128) - przesunięcie w lewo z redukcją, jak w XTS."""
    value = int.from_bytes(tweak, "little")
    carry = value >> 127
    value = (value << 1) & ((1 << 128) - 1)
    if carry:
        value ^= _R
    return bytearray(value.to_bytes(16, "little"))


def _ecb(key: bytes):
    return Cipher(algorithms.AES(key), modes.ECB())


def xts_crypt(key: bytes, data_unit: int, unit: bytes, encrypt: bool = False) -> bytes:
    """Szyfruje (encrypt=True) albo odszyfrowuje jedną jednostkę XTS."""
    half = len(key) // 2
    k1, k2 = key[:half], key[half:]

    tweak = bytearray(_ecb(k2).encryptor().update(data_unit.to_bytes(16, "little")))
    cipher = _ecb(k1)
    worker = cipher.encryptor() if encrypt else cipher.decryptor()

    out = bytearray()
    for start in range(0, len(unit), 16):
        block = unit[start:start + 16]
        mixed = bytes(a ^ b for a, b in zip(block, tweak))
        result = worker.update(mixed)
        out += bytes(a ^ b for a, b in zip(result, tweak))
        tweak = _mul_alpha(tweak)
    return bytes(out)


def looks_plain(unit: bytes) -> tuple[bool, str]:
    magic = next((m for m in MAGICS if unit.startswith(m)), b"")
    printable = sum(1 for b in unit if 9 <= b <= 13 or 32 <= b < 127) / len(unit)
    if magic:
        return True, f"magic {magic!r}, printable {printable:.0%}"
    if printable > 0.92:
        return True, f"printable {printable:.0%}"
    return False, f"random, printable {printable:.0%}"


def candidate_offsets(handle, explicit):
    if explicit is not None:
        return [explicit]
    handle.seek(0, 2)
    end = handle.tell()
    offsets = []
    for unit in UNIT_SIZES:
        offsets += list(range(unit, min(end, 0x40000), unit))
    return offsets


def try_key(handle, key: bytes, offsets, all_hits: bool) -> int:
    hits = 0
    for offset in offsets:
        for unit in UNIT_SIZES:
            if offset % unit:
                continue
            handle.seek(offset)
            block = handle.read(unit)
            if len(block) < unit:
                continue
            plain = xts_crypt(key, offset // unit, block)
            ok, why = looks_plain(plain)
            if ok:
                print(f"[+] KLUCZ {key.hex()} offset 0x{offset:x} unit 0x{unit:x}: {why}")
                print(f"    {plain[:32]!r}")
                hits += 1
                if not all_hits:
                    return hits
    return hits



def selftest() -> int:
    """Szyfruje losowe jednostki i sprawdza, że odszyfrowanie wraca do oryginału."""
    import os
    ok = True
    for key in (os.urandom(32), os.urandom(64)):
        for unit in UNIT_SIZES:
            data = os.urandom(unit)
            encrypted = xts_crypt(key, 12345, data, encrypt=True)
            if xts_crypt(key, 12345, encrypted) != data or encrypted == data:
                ok = False
                print(f"[!] selftest nieudany: klucz {len(key) * 8} bitów, jednostka 0x{unit:x}")
    print("[+] selftest: XTS-AES w obie strony zgadza się" if ok else "[!] selftest: BŁĄD")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Test kandydatów na klucz XTS-AES wobec kontenera Xbox.")
    ap.add_argument("--file", default="test.eappx", help="zaszyfrowany plik (domyślnie test.eappx)")
    ap.add_argument("--keys", default="extracted_keys.txt", help="plik z kluczami, jeden na linię (hex)")
    ap.add_argument("--key-hex", action="append", default=[], help="klucz wprost (hex, 32 albo 64 B)")
    ap.add_argument("--offset", type=lambda v: int(v, 0), help="offset jednostki, np. 0x3000")
    ap.add_argument("--all", action="store_true", help="testuj wszystkie offsety, nie kończ na pierwszym trafieniu")
    ap.add_argument("--selftest", action="store_true", help="tylko test implementacji XTS")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    keys = []
    for text in args.key_hex:
        try:
            keys.append(bytes.fromhex(text.strip()))
        except ValueError:
            print(f"[!] niepoprawny hex: {text}")
    try:
        with open(args.keys, encoding="utf-8") as f:
            for line in f:
                try:
                    keys.append(bytes.fromhex(line.strip().lower()))
                except ValueError:
                    continue
    except FileNotFoundError:
        if not keys:
            print(f"[!] brak {args.keys}; nie ma czym testować (użyj --key-hex)")
            return 2

    keys = [k for k in dict.fromkeys(keys) if len(k) in (32, 64)]
    if not keys:
        print("[!] żaden kandydat nie ma 32 ani 64 B (AES-128-XTS / AES-256-XTS)")
        return 2

    try:
        handle = open(args.file, "rb")
    except OSError as error:
        print(f"[!] {args.file}: {error}")
        return 2

    with handle:
        offsets = candidate_offsets(handle, args.offset)
        print(f"{len(keys)} kandydat(ów), {len(offsets)} offset(ów), {args.file}")
        for key in keys:
            if try_key(handle, key, offsets, args.all):
                return 0
    print("[-] brak jawnej struktury (może to nie XTS, inna jednostka, albo klucz jest opakowany)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
