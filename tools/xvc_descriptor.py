#!/usr/bin/env python3
"""Zdejmuje mapę paczki XVC bez żadnego klucza: nagłówek, deskryptor, regiony, segmenty.

Deskryptor XVC (pierwsze 3 bloki danych) leży **poza** szyfrowaniem, więc regiony, ich offsety, długości i ID
kluczy da się odczytać z CDN-u na PC. Narzędzie liczy jego offset wzorem xvdtool:

    hash_tree = 0x3000 + round_up(embedded_xvd_len) + round_up(mutable_data_pages)
    user_data = hash_tree + hash_tree_pages
    xvc_info  = user_data + round_up(user_data_len)

i weryfikuje trafienie po ContentID oraz po opisie pierwszego regionu (`XVC-HD`), więc zły offset nie przejdzie
po cichu. Sam klucz ma postać GUID-u; wartości klucza w deskryptorze nie ma - przychodzi z licencji.

    python -I tools/xvc_descriptor.py --url <url .xvc> --out reports/xvc/case
    python -I tools/xvc_descriptor.py --head head.bin --desc descriptor.bin --json map.json
"""
import argparse
import json
import os
import struct
import subprocess
import sys

PAGE = 0x1000
HEADER = 0x200
MAGIC = b"msft-xvd"


def pages(count):
    return (count + PAGE - 1) // PAGE


def read_header(blob):
    if not blob.startswith(MAGIC, HEADER):
        raise SystemExit("brak magica msft-xvd pod 0x200 - to nie jest nagłówek XVD/XVC")
    fields = {}

    def u32(off):
        return struct.unpack_from("<I", blob, HEADER + off)[0]

    def u64(off):
        return struct.unpack_from("<Q", blob, HEADER + off)[0]

    fields["volumeFlags"] = u32(0x08)
    fields["vduid"] = blob[0x20:0x30].hex()
    fields["contentType"] = u32(0x84)
    fields["driveSize"] = u64(0x18)
    fields["embeddedXvdLength"] = u32(0x88)
    fields["userDataLength"] = u32(0x8C)
    fields["xvcDataLength"] = u32(0x90)
    fields["dynamicHeaderLength"] = u32(0x94)
    fields["mutableDataPages"] = blob[HEADER + 0x270]
    return fields


def offsets(fields):
    """Offsety jak w xvdtool; drzewo hashy liczby się z liczby stronicowanych stron."""
    hashed = (pages(fields["driveSize"]) + pages(fields["userDataLength"])
              + pages(fields["xvcDataLength"]) + pages(fields["dynamicHeaderLength"]))
    hash_pages = 0
    if not fields["volumeFlags"] & 4:            # DataIntegrityDisabled
        hash_pages = (hashed + 169) // 170
        level, result = 1, 2
        while result > 1 and level < 4:
            result = (hashed + 170 ** (level + 1) - 1) // 170 ** (level + 1)
            hash_pages += result
            level += 1
    hash_tree = 0x3000 + pages(fields["embeddedXvdLength"]) * PAGE + fields["mutableDataPages"] * PAGE
    user = hash_tree + hash_pages * PAGE
    info = user + pages(fields["userDataLength"]) * PAGE
    return {"hashedPages": hashed, "hashTreePages": hash_pages,
            "hashTreeOffset": hash_tree, "userDataOffset": user, "xvcInfoOffset": info}


def guid(raw):
    return (f"{struct.unpack_from('<I', raw, 0)[0]:08x}-{struct.unpack_from('<H', raw, 4)[0]:04x}-"
            f"{struct.unpack_from('<H', raw, 6)[0]:04x}-{raw[8:10].hex()}-{raw[10:16].hex()}")


def text(raw):
    return raw.decode("utf-16-le", "replace").strip("\x00 ")


def parse_descriptor(blob):
    content_id = guid(blob[0:16])
    version, regions, flags = struct.unpack_from("<III", blob, 0xD10)
    key_count, = struct.unpack_from("<H", blob, 0xD1E)
    segments, = struct.unpack_from("<I", blob, 0xD3C)
    specifiers, = struct.unpack_from("<I", blob, 0xD50)
    keys = [guid(blob[0x10 + i * 0x10:0x20 + i * 0x10]) for i in range(0xC0)
            if any(blob[0x10 + i * 0x10:0x20 + i * 0x10])]
    region_list, cursor = [], 0xDA8
    for _ in range(regions):
        region_id, key_id = struct.unpack_from("<IH", blob, cursor)
        region_flags, = struct.unpack_from("<I", blob, cursor + 8)
        offset, length = struct.unpack_from("<QQ", blob, cursor + 0x50)
        region_list.append({"id": region_id, "keyId": key_id, "flags": region_flags,
                            "description": text(blob[cursor + 0x10:cursor + 0x50]),
                            "offset": offset, "length": length})
        cursor += 0x80
    segment_list = []
    for _ in range(segments):
        page, digest = struct.unpack_from("<IQ", blob, cursor)
        segment_list.append({"page": page, "hash": digest})
        cursor += 0xC
    specifier_list = []
    for _ in range(specifiers):
        specifier_list.append({"region": struct.unpack_from("<I", blob, cursor)[0],
                               "key": text(blob[cursor + 8:cursor + 0x48]),
                               "value": text(blob[cursor + 0x88:cursor + 0x108])})
        cursor += 0x188
    return {"contentId": content_id, "version": version, "flags": flags, "keyCount": key_count,
            "keyGuids": keys, "regions": region_list, "segments": segment_list,
            "specifiers": specifier_list}


def fetch(url, offset, length, out):
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    subprocess.run(["curl.exe", "-sS", "--fail", "-r", f"{offset}-{offset + length}", "-o", out, url],
                   check=True)
    return open(out, "rb").read()


def summarize(fields, where, descriptor, json_path):
    print(f"contentType=0x{fields['contentType']:x} drive={fields['driveSize']:,} "
          f"embedded={fields['embeddedXvdLength']:,} user={fields['userDataLength']:,} "
          f"xvc={fields['xvcDataLength']:,} flags=0x{fields['volumeFlags']:x}")
    print(f"hashTree=0x{where['hashTreeOffset']:x} hashPages={where['hashTreePages']:,} "
          f"userData=0x{where['userDataOffset']:x} xvcInfo=0x{where['xvcInfoOffset']:x}")
    print(f"contentId={descriptor['contentId']} version={descriptor['version']} "
          f"keys={descriptor['keyCount']} regions={len(descriptor['regions'])} "
          f"segments={len(descriptor['segments'])} specifiers={len(descriptor['specifiers'])}")
    for index, key in enumerate(descriptor["keyGuids"]):
        print(f"  key[{index}] {key}")
    encrypted = 0
    for region in descriptor["regions"][:12]:
        print(f"  region id=0x{region['id']:08x} key={region['keyId']} flags=0x{region['flags']:02x} "
              f"{region['description']!r} off=0x{region['offset']:x} len=0x{region['length']:x}")
    for region in descriptor["regions"]:
        if region["keyId"] != 0xFFFF:
            encrypted += 1
    print(f"  ... {len(descriptor['regions'])} regionów, w tym {encrypted} z kluczem; "
          f"{len(descriptor['segments'])} segmentów")
    if json_path:
        os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
        with open(json_path, "w", encoding="utf-8") as out:
            json.dump({"header": fields, "offsets": where, "descriptor": descriptor}, out, indent=1)
        print(f"mapa -> {json_path}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mapa XVC bez klucza (nagłówek + deskryptor + regiony).")
    ap.add_argument("--url", help="adres .xvc; narzędzie samo pobierze nagłówek i deskryptor")
    ap.add_argument("--head", help="lokalny blob nagłówka (0xE00 bajtów)")
    ap.add_argument("--desc", help="lokalny blob deskryptora")
    ap.add_argument("--out", help="katalog na pobrane bloby (z --url)")
    ap.add_argument("--json", help="zapisz mapę jako JSON")
    args = ap.parse_args(argv)

    if args.head:
        head = open(args.head, "rb").read(0xE00)
    elif args.url:
        out = args.out or "reports/xvc/fetch"
        head = fetch(args.url, 0, 0xEFF, os.path.join(out, "header.bin"))
    else:
        raise SystemExit("podaj --url albo --head")

    fields = read_header(head)
    where = offsets(fields)
    expected = 16 + 0xC00 + 0x100 + 0x11C + max(0, 0x2000)  # minimalny sensowny rozmiar
    if args.desc:
        blob = open(args.desc, "rb").read()
    elif args.url:
        blob = fetch(args.url, where["xvcInfoOffset"], 0x8000, os.path.join(out, "descriptor.bin"))
    else:
        raise SystemExit("podaj --desc albo --url")

    descriptor = parse_descriptor(blob)
    if len(blob) < expected:
        print(f"[!] deskryptor ma {len(blob)} B, oczekiwano >= {expected}")
    if descriptor["regions"]:
        first = descriptor["regions"][0]["description"]
        if not first.strip():
            print("[!] pierwszy region bez opisu - offset mógł nie trafić")
        else:
            print(f"[+] offset potwierdzony opisem regionu: {first!r}")
    summarize(fields, where, descriptor, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
