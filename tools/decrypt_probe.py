"""Odszyfrowuje wskazany fragment kontenera Xbox podanym kluczem i pokazuje, gdzie pojawia się tekst.

Po co: tabele `AXPC`/`AXCT` i drzewo plików leżą w zaszyfrowanej części, więc bez klucza nie ma czego parsować.
To narzędzie robi pierwszy krok reverse'u: z poprawnym kluczem wypluwa fragment do pliku i wskazuje offsety, w których
pojawiają się magics (`AXPC`, `AXCT`, `PK`, `MZ`, `<?xml`). Nic nie zgaduje - bez trafienia mówi wprost, że nie ma.

    python decrypt_probe.py --file plik.xvc --key-hex <hex> --out dec
    python decrypt_probe.py --file plik.xvc --key-hex <hex> --unit 0x10000 --offset 0x10000 --length 0x200000

Domyślnie: offset 0x3000 (za jawnym nagłówkiem i drzewem hashy), 8 MiB, obie jednostki danych (4 KiB i 64 KiB).
"""
import argparse
import os
import sys

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGICS = [b"AXPC", b"AXCT", b"AppxBlockMap", b"AppxManifest", b"PK\x03\x04", b"PK\x01\x02", b"<?xml"]
WEAK = [b"MZ"]   # 2-bajtowy magic trafia losowo ~4x na 256 KiB, więc sam nie rozstrzyga
_R = 0xE1 << 120


def _mul_alpha(tweak):
    value = int.from_bytes(tweak, "little")
    carry = value >> 127
    value = (value << 1) & ((1 << 128) - 1)
    if carry:
        value ^= _R
    return bytearray(value.to_bytes(16, "little"))


def xts_decrypt(key, first_unit, data, unit):
    """Odszyfrowuje kolejne jednostki XTS; pierwszy tweak = numer jednostki `first_unit`."""
    half = len(key) // 2
    k1, k2 = key[:half], key[half:]
    tweaks = Cipher(algorithms.AES(k2), modes.ECB()).encryptor()
    body = Cipher(algorithms.AES(k1), modes.ECB()).decryptor()

    out = bytearray()
    for start in range(0, len(data), unit):
        block = data[start:start + unit]
        tweak = bytearray(tweaks.update((first_unit + start // unit).to_bytes(16, "little")))
        for inner in range(0, len(block), 16):
            piece = block[inner:inner + 16]
            plain = body.update(bytes(a ^ b for a, b in zip(piece, tweak)))
            out += bytes(a ^ b for a, b in zip(plain, tweak))
            tweak = _mul_alpha(tweak)
    return bytes(out)


def printable_ratio(data):
    if not data:
        return 0.0
    return sum(1 for b in data if 9 <= b <= 13 or 32 <= b < 127) / len(data)


def report(plain, base, label):
    strong = 0
    for magic in MAGICS + WEAK:
        weak = magic in WEAK
        start = 0
        while True:
            at = plain.find(magic, start)
            if at < 0:
                break
            if not weak:
                strong += 1
            print(f"    {label} 0x{base + at:x}  {magic!r}{' (słaby)' if weak else ''}")
            start = at + 1
    # Strony, które wyglądają na tekst, to trop do dalszego oglądania bajt po bajcie.
    pages = []
    for offset in range(0, len(plain), 4096):
        ratio = printable_ratio(plain[offset:offset + 4096])
        if ratio > 0.55:
            pages.append((offset, ratio))
    for offset, ratio in sorted(pages, key=lambda p: -p[1])[:12]:
        print(f"    {label} 0x{base + offset:x}  printable {ratio:.0%}")
    return strong


def main(argv=None):
    ap = argparse.ArgumentParser(description="Odszyfruj fragment i wskaż, gdzie jest tekst (bez zgadywania).")
    ap.add_argument("--file", required=True)
    ap.add_argument("--key-hex", action="append", default=[], help="klucz 32 albo 64 B (można wielokrotnie)")
    ap.add_argument("--keys", default="extracted_keys.txt")
    ap.add_argument("--out", default="dec", help="katalog na odszyfrowane fragmenty")
    ap.add_argument("--offset", type=lambda v: int(v, 0), default=0x3000)
    ap.add_argument("--length", type=lambda v: int(v, 0), default=0x800000)
    ap.add_argument("--unit", type=lambda v: int(v, 0), choices=(0x1000, 0x10000), action="append")
    args = ap.parse_args(argv)

    keys = []
    for text in args.key_hex:
        keys.append(bytes.fromhex(text.strip()))
    if not args.key_hex:
        try:
            with open(args.keys, encoding="utf-8") as f:
                for line in f:
                    try:
                        keys.append(bytes.fromhex(line.strip().lower()))
                    except ValueError:
                        continue
        except FileNotFoundError:
            pass
    keys = [k for k in dict.fromkeys(keys) if len(k) in (32, 64)]
    if not keys:
        print("[!] brak kluczy (--key-hex albo extracted_keys.txt)")
        return 2

    try:
        handle = open(args.file, "rb")
    except OSError as error:
        print(f"[!] {args.file}: {error}")
        return 2

    os.makedirs(args.out, exist_ok=True)
    units = args.unit or [0x1000, 0x10000]
    total = 0
    with handle:
        for key in keys:
            for unit in units:
                offset = args.offset - args.offset % unit
                handle.seek(offset)
                data = handle.read(args.length)
                data = data[:len(data) - len(data) % unit]
                if not data:
                    continue
                label = f"key {key.hex()[:8]} unit 0x{unit:x}"
                plain = xts_decrypt(key, offset // unit, data, unit)
                path = os.path.join(args.out, f"{key.hex()[:16]}_u{unit:x}_{offset:x}.bin")
                with open(path, "wb") as out:
                    out.write(plain)
                print(f"[*] {label}: 0x{offset:x}..0x{offset + len(data):x} -> {path}")
                total += report(plain, offset, label)

    print(f"\n[{'ZNALAZŁEM' if total else 'BRAK'}] trafień strukturalnych: {total}")
    return 0 if total else 1


if __name__ == "__main__":
    sys.exit(main())
