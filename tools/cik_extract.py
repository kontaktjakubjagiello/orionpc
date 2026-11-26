"""Wyprowadzenie klucza urzadzenia i odpakowanie kluczy tresci (CIK) z magazynu licencji ClipSVC.

Nie wymaga konsoli i nie wymaga TPM: klucz urzadzenia wynika z algorytmu w licencji urzadzenia,
a opakowane klucze tresci odpakowuje AES-KW tym kluczem.

    python -I tools/cik_extract.py --hive control.hive --out reports/xvc/cik
    python -I tools/cik_extract.py --save-hive reports/xvc/control.hive   # wymaga podniesienia
    python -I tools/cik_extract.py --selftest

`--save-hive` wola `reg save HKLM\\SYSTEM\\ControlSet001\\Control`, co wymaga administratora.
Bez `--hive` narzedzie probuje uzyc zapisanego hive'a i konczy czytelnym bledem.
"""
from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
import tempfile

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.keywrap import InvalidUnwrap, aes_key_unwrap

REG_CONTROL = r"HKLM\SYSTEM\ControlSet001\Control"

# Klucz magazynu blobow licencji (ClipSp) i typy blokow licencji.
KEY_ROOT = "{7746D80F-97E0-4E26-9543-26B41FC22F79}"
KEY_BLOBS = "{A25AE4F2-1B96-4CED-8007-AA30E9B1A218}"
BLOCK_LICENSE_INFO = 0xC9
BLOCK_PACKED_KEYS = 0xCA
BLOCK_LICENSE_ID = 0xCB
BLOCK_PACKAGE_NAME = 0xCE
BLOCK_DEVICE_ID = 0xD2
BLOCK_ENCRYPTED_CIK = 0xCD
BLOCK_ENCRYPTED_DEVICE_KEY = 0xCC
LICENSE_TYPE_DEVICE = 2


def blocks(blob: bytes):
    """Ramki licencji: [id int32][dlugosc int32][dane]."""
    pos = 8
    while pos + 8 <= len(blob):
        kind, length = struct.unpack_from("<ii", blob, pos)
        data = blob[pos + 8:pos + 8 + length]
        if len(data) < length:
            return
        yield kind, data
        pos += 8 + length


def license_type(blob: bytes) -> int | None:
    for kind, data in blocks(blob):
        if kind == BLOCK_LICENSE_INFO and len(data) >= 4:
            return struct.unpack_from("<H", data, 2)[0]
    return None


def derive_device_key(device_license: bytes) -> bytes:
    """Klucz urzadzenia z licencji urzadzenia (wersja 4): XOR slow kluczy rund + AES-ECB z kontrola."""
    if struct.unpack_from("<I", device_license, 0)[0] != 4:
        raise ValueError("obslugiwana jest tylko wersja 4 licencji urzadzenia")
    schedule = struct.unpack_from("<57I", device_license, 0x4)
    encrypted = device_license[0x204:0x214]
    key = struct.pack(
        "<IIII",
        schedule[46] ^ schedule[56] ^ 0xE20DF371 ^ 0xCCB22FE6,
        schedule[36] ^ schedule[47] ^ 0xDF080E39,
        schedule[40] ^ schedule[51] ^ 0x6D09B2F5 ^ 0x2AE17AB9,
        schedule[30] ^ schedule[41] ^ 0x37288CEC,
    )
    plain = Cipher(algorithms.AES(key), modes.ECB()).decryptor().update(encrypted)
    if plain != key:
        raise ValueError("klucz urzadzenia nie zgadza sie z kontrola")
    return key


def packed_keys(blob: bytes):
    """(guid, opakowany klucz) z bloku PackedContentKeys."""
    for kind, data in blocks(blob):
        if kind != BLOCK_PACKED_KEYS:
            continue
        pos = 0
        while pos + 4 <= len(data):
            id_len, key_len = struct.unpack_from("<HH", data, pos)
            start = pos + 4
            yield data[start:start + id_len], data[start + id_len:start + id_len + key_len]
            pos = start + id_len + key_len


def encrypted_cik(blob: bytes) -> bytes | None:
    for kind, data in blocks(blob):
        if kind == BLOCK_ENCRYPTED_CIK and len(data) > 2:
            return data[2:]
    return None


def guid_text(raw: bytes) -> str:
    return "%s-%s-%s-%s-%s" % (
        raw[3::-1].hex(), raw[5:3:-1].hex(), raw[7:5:-1].hex(), raw[8:10].hex(), raw[10:16].hex())


LICENSE_INFO_SIG = b"\xc9\x00\x00\x00\x0a\x00\x00\x00\x05\x00\x01\x00"


def read_hive_values(path: str):
    """Skanuje hive po sygnaturze pierwszego bloku licencji (0xC9, wersja 5, typ) i bierze cala ramke."""
    data = open(path, "rb").read()
    out = []
    at = data.find(LICENSE_INFO_SIG)
    while at >= 0:
        blob = take_license(data, max(0, at - 8))
        if blob:
            out.append(blob)
        at = data.find(LICENSE_INFO_SIG, at + 1)
    unique = []
    for blob in out:
        if blob not in unique:
            unique.append(blob)
    return unique


def take_license(data: bytes, at: int) -> bytes | None:
    """Czyta bloki od `at`+8 dopoki sa poprawne; wymaga bloku informacji o licencji."""
    pos = at + 8
    kinds = []
    while pos + 8 <= len(data):
        kind, length = struct.unpack_from("<ii", data, pos)
        if not (0 < kind < 0x200) or length < 0 or pos + 8 + length > len(data):
            break
        kinds.append(kind)
        pos += 8 + length
        if length == 0 and len(kinds) >= 3:
            break
    if BLOCK_LICENSE_INFO not in kinds:
        return None
    return data[at:pos]




def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hive", help="zapisany hive (reg save HKLM\\SYSTEM\\ControlSet001\\Control)")
    ap.add_argument("--save-hive", help="zapisz hive pod ta sciezka (wymaga administratora)")
    ap.add_argument("--out", default="reports/xvc/cik", help="katalog na pliki .cik")
    ap.add_argument("--device-key-hex", help="klucz urzadzenia wprost (pomija wyprowadzenie)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        from cryptography.hazmat.primitives.keywrap import aes_key_wrap
        k = bytes(range(16))
        wrapped = aes_key_wrap(k, bytes(range(32)))
        assert aes_key_unwrap(k, wrapped) == bytes(range(32))
        assert guid_text(bytes.fromhex("0b88b2d44d88 1bcf eea5 bef5a2a7d4f6".replace(" ", ""))) == \
            "d4b2880b-884d-cf1b-eea5-bef5a2a7d4f6"
        print("selftest OK")
        return 0

    if args.save_hive:
        os.makedirs(os.path.dirname(os.path.abspath(args.save_hive)) or ".", exist_ok=True)
        rc = subprocess.run(["reg", "save", REG_CONTROL, args.save_hive, "/Y"], capture_output=True, text=True)
        if rc.returncode:
            print("reg save nie powiodl sie (potrzebny administrator):", rc.stderr.strip() or rc.stdout.strip())
            return 1
        print("hive zapisany:", args.save_hive)

    hive = args.hive
    if not hive:
        print("podaj --hive albo --save-hive (reg save wymaga podniesienia)")
        return 2
    if not os.path.exists(hive):
        print("brak pliku hive:", hive)
        return 2

    blobs = read_hive_values(hive)
    print("znalezione bloki licencji:", len(blobs))

    device_key = None
    if args.device_key_hex:
        device_key = bytes.fromhex(args.device_key_hex)
        print("klucz urzadzenia podany wprost")
    else:
        device_licenses = [b for b in blobs if license_type(b) == LICENSE_TYPE_DEVICE]
        print("licencje urzadzenia:", len(device_licenses))
        for blob in device_licenses:
            for kind, data in blocks(blob):
                if kind == BLOCK_ENCRYPTED_DEVICE_KEY:
                    device_key = derive_device_key(data)
                    print("klucz urzadzenia wyprowadzony:", device_key.hex())
                    break
            if device_key:
                break
    if not device_key:
        print("nie udalo sie ustalic klucza urzadzenia")
        return 1

    os.makedirs(args.out, exist_ok=True)
    written = 0
    for blob in blobs:
        for key_id, packed in packed_keys(blob):
            if len(key_id) < 16 or not packed:
                continue
            try:
                cik = aes_key_unwrap(device_key, packed)
            except InvalidUnwrap:
                continue
            name = guid_text(key_id[:16])
            open(os.path.join(args.out, name + ".cik"), "wb").write(key_id[:16] + cik)
            print("  %s  %s" % (name, cik.hex()))
            written += 1
    print("zapisane klucze:", written, "->", args.out)
    return 0 if written else 1


if __name__ == "__main__":
    sys.exit(main())

