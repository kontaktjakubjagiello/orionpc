#!/usr/bin/env python3
"""CLI do pracy z zaszyfrowanym kontenerem Xbox: `probe`, `map`, `extract`.

Rdzeń (XTS, ranking hipotez, ekstrakcja) jest w `xvc.py`; ten plik tylko go woła. Układ tabel nie jest znany,
więc `map` **rankuje hipotezy** i wypisuje je z pierwszych/ostatnich wpisów - wybór zostaje przy człowieku.

    python -I tools/xvc_extract.py probe   --file c.xvc --key-hex <hex> --out dec
    python -I tools/xvc_extract.py map     --file c.xvc --key-hex <hex> --out map.json --where both
    python -I tools/xvc_extract.py extract --file c.xvc --key-hex <hex> --map map.json --hyp 0 --out files

`extract` dodatkowo porównuje rozmiary z manifestem wersji (`--manifest`, domyślnie game/xbox-<wersja>.json) i
mówi, ile rozmiarów się zgadza - to jedyny tani dowód, że hipoteza jest właściwa, dopóki nie mamy nazw plików.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xvc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def key_from(args):
    keys = [bytes.fromhex(text.strip()) for text in args.key_hex]
    return [k for k in dict.fromkeys(keys) if len(k) in (32, 64)]


def regions(args, size):
    """Obszary do odszyfrowania: początek i/lub koniec pliku, zawsze wyrównane do jednostki."""
    out = []
    if args.where in ("head", "both"):
        out.append((args.offset - args.offset % args.unit, args.length))
    if args.where in ("tail", "both"):
        out.append((max(0, size - args.tail) // args.unit * args.unit, args.tail))
    return [(o, min(n, max(0, size - o))) for o, n in out if o < size]


def cmd_probe(args):
    size = os.path.getsize(args.file)
    total = 0
    os.makedirs(args.out, exist_ok=True)
    with open(args.file, "rb") as handle:
        for key in key_from(args):
            for offset, length in regions(args, size):
                data = xvc.xor_chunk(handle, key, offset, length, args.unit)
                path = os.path.join(args.out, f"{key.hex()[:16]}_u{args.unit:x}_{offset:x}.bin")
                with open(path, "wb") as out:
                    out.write(data)
                strong, weak = xvc.scan_structures(data, offset)
                print(f"[*] {key.hex()[:8]} u0x{args.unit:x} 0x{offset:x}+0x{len(data):x} -> {path}")
                for at, magic in sorted(strong):
                    print(f"    mocne 0x{at:x} {magic!r}")
                for at, magic in sorted(weak)[:10]:
                    print(f"    słabe 0x{at:x} {magic!r}")
                total += len(strong)
    print(f"\n[{'ZNALAZŁEM' if total else 'BRAK'}] trafień mocnych: {total}")
    return 0 if total else 1


def cmd_map(args):
    size = os.path.getsize(args.file)
    found = []
    with open(args.file, "rb") as handle:
        for key in key_from(args):
            for offset, length in regions(args, size):
                data = xvc.xor_chunk(handle, key, offset, length, args.unit)
                for magic in (b"AXPC", b"AXCT"):
                    hypotheses = xvc.parse_table(data, offset, size, args.unit, magic)
                    for hypothesis in hypotheses:
                        hypothesis["key"] = key.hex()
                        hypothesis["unit"] = args.unit
                        found.append(hypothesis)
                if found:
                    print(f"ciągi UTF-16 w oknie 0x{offset:x}:")
                    for at, text in xvc.utf16_strings(data)[:15]:
                        print(f"    0x{offset + at:x} {text!r}")
    for hypothesis in found:
        print(xvc.describe_table(hypothesis))
    if not found:
        print("[-] brak hipotez tabeli; spróbuj --where both, innej jednostki (--unit) albo większego okna")
        return 1
    with open(args.out, "w", encoding="utf-8") as out:
        json.dump({"file": os.path.abspath(args.file), "hypotheses": found}, out, indent=1)
    print(f"\n{len(found)} hipotez -> {args.out}")
    return 0



def compare_sizes(results, manifest):
    """Ile rozmiarów z manifestu zgadza się z rozpakowanymi wpisami (tani dowód poprawności hipotezy)."""
    with open(manifest, encoding="utf-8") as handle:
        wanted = sorted(int(info["size"]) for info in json.load(handle)["files"].values())
    have = sorted(result["size"] for result in results)
    unique = set(wanted)
    matched = sum(1 for size in have if size in unique)
    return matched, len(have), len(wanted)


def cmd_extract(args):
    with open(args.map, encoding="utf-8") as handle:
        document = json.load(handle)
    hypotheses = document["hypotheses"]
    if not hypotheses:
        print("[-] pusta mapa")
        return 1
    if args.hyp >= len(hypotheses):
        print(f"[-] brak hipotezy {args.hyp} (są {len(hypotheses)})")
        return 2
    hypothesis = hypotheses[args.hyp]
    key = bytes.fromhex(args.key_hex[0] if args.key_hex else hypothesis["key"])
    unit = args.unit or hypothesis["unit"]
    print(f"hipoteza {args.hyp}: {hypothesis['layout']} stride 0x{hypothesis['stride']:x}, "
          f"{len(hypothesis['entries'])} wpisów, unit 0x{unit:x}")

    if "offsets" in document:
        results = xvc.extract_with_map(args.file, key, [tuple(e) for e in hypothesis["entries"]],
                                       document, args.out)
    else:
        results = xvc.extract_all(args.file, key, unit, [tuple(e) for e in hypothesis["entries"]],
                                  args.out)
    manifest = args.manifest or os.path.join(ROOT, "game", "xbox-1.0.2.1.json")
    summary = {"file": os.path.abspath(args.file), "unit": unit, "hypothesis": args.hyp, "chunks": results}
    if os.path.isfile(manifest):
        matched, have, wanted = compare_sizes(results, manifest)
        summary["size_matches"] = matched
        print(f"rozmiary zgodne z manifestem: {matched}/{have} (manifest ma {wanted} plików)")
    else:
        print(f"[!] brak manifestu {manifest}; pomijam porównanie rozmiarów")
    with open(os.path.join(args.out, "extract.json"), "w", encoding="utf-8") as out:
        json.dump(summary, out, indent=1)
    print(f"{len(results)} wpisów -> {args.out}")
    return 0


def cmd_layout(args):
    """Mapa plik->offset z layoutu zapisanego w kontenerze; nie potrzebuje klucza."""
    with open(args.desc, encoding="utf-8") as handle:
        document = json.load(handle)
    manifest_path = args.manifest or os.path.join(ROOT, "game", "xbox-1.0.2.1.json")
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)["files"]
    with open(args.file, "rb") as handle:
        entries, notes = xvc.build_layout_map(handle, document, manifest, args.unit)
    for note in notes:
        print("[!]", note)
    known = [e for e in entries if e["size"] and e["file"] != "Update.alignmentchunk"]
    bad = [e for e in known if e["span"] != (e["size"] + args.unit - 1) // args.unit]
    print(f"wpisów: {len(entries)}, z rozmiarem: {len(known)}, niezgodnych rozpiętości: {len(bad)}")
    same = checked = 0
    with open(args.file, "rb") as handle:
        for entry in entries:
            if not entry["size"] or entry["offset"] >= args.plain_until:
                continue
            path = os.path.join(args.game, entry["file"].replace("/", os.sep))
            if not os.path.exists(path):
                continue
            size = min(entry["size"], entry["bytes"])
            handle.seek(entry["offset"])
            checked += 1
            if handle.read(size) == open(path, "rb").read(size):
                same += 1
    if checked:
        print(f"kontrola bajtowa w obszarze jawnym do 0x{args.plain_until:x}: {same}/{checked} identycznych")
    for entry in entries[:8]:
        print(f"  0x{entry['offset']:012x} {entry['file']} ({entry['size']})")
    print("  ...")
    with open(args.out, "w", encoding="utf-8") as out:
        json.dump(entries, out, indent=1)
    print(f"mapa -> {args.out}")
    return 0 if not bad else 1


def cmd_extract_layout(args):
    """Ekstrakcja po mapie z `layout` (nazwy plików z layoutu, tweak z drzewa hashy)."""
    with open(args.desc, encoding="utf-8") as handle:
        document = json.load(handle)
    with open(args.map, encoding="utf-8") as handle:
        entries = json.load(handle)
    keys = key_from(args)
    if not keys:
        print("[-] brak klucza")
        return 2
    wanted = [e for e in entries if e.get("size")]
    if args.only:
        wanted = [e for e in wanted if any(part in e["file"] for part in args.only)]
    plan = [(e["offset"], min(e["size"], e["bytes"])) for e in wanted]
    results = xvc.extract_with_map(args.file, keys[0], plan, document, args.out)
    for entry, result in zip(wanted, results):
        target = os.path.join(args.out, os.path.basename(entry["file"]))
        os.replace(os.path.join(args.out, result["file"]), target)
        result["name"] = entry["file"]
        result["path"] = target
    print(f"wyekstrahowano {len(results)} plików -> {args.out}")
    with open(os.path.join(args.out, "extract.json"), "w", encoding="utf-8") as out:
        json.dump(results, out, indent=1)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="probe / map / extract zaszyfrowanego kontenera Xbox")
    sub = ap.add_subparsers(dest="command", required=True)

    def common(parser):
        parser.add_argument("--file", required=True)
        parser.add_argument("--key-hex", action="append", default=[], help="klucz 32 albo 64 B (można wielokrotnie)")
        parser.add_argument("--unit", type=lambda v: int(v, 0), default=xvc.UNIT_XVD, choices=xvc.UNITS)
        parser.add_argument("--offset", type=lambda v: int(v, 0), default=0x3000)
        parser.add_argument("--length", type=lambda v: int(v, 0), default=16 << 20)
        parser.add_argument("--tail", type=lambda v: int(v, 0), default=32 << 20)
        parser.add_argument("--where", choices=("head", "tail", "both"), default="head")

    probe = sub.add_parser("probe", help="odszyfruj fragment i wypisz trafienia struktur")
    common(probe)
    probe.add_argument("--out", default="dec")
    probe.set_defaults(func=cmd_probe)

    mapper = sub.add_parser("map", help="znajdź tabele AXPC/AXCT i zrankuj hipotezy ich układu")
    common(mapper)
    mapper.add_argument("--out", default="map.json")
    mapper.set_defaults(func=cmd_map, where="both")

    extractor = sub.add_parser("extract", help="rozpakuj wpisy według wybranej hipotezy")
    extractor.add_argument("--file", required=True)
    extractor.add_argument("--key-hex", action="append", default=[])
    extractor.add_argument("--unit", type=lambda v: int(v, 0), choices=xvc.UNITS)
    extractor.add_argument("--map", required=True)
    extractor.add_argument("--hyp", type=int, default=0)
    extractor.add_argument("--manifest")
    extractor.add_argument("--out", required=True)
    extractor.set_defaults(func=cmd_extract)

    layout = sub.add_parser("layout", help="mapa plik->offset z layoutu w kontenerze (bez klucza)")
    layout.add_argument("--file", required=True)
    layout.add_argument("--desc", required=True, help="mapa deskryptora z xvc_descriptor.py --json")
    layout.add_argument("--out", default="layout.json")
    layout.add_argument("--manifest")
    layout.add_argument("--game", default="")
    layout.add_argument("--plain-until", type=lambda v: int(v, 0), default=0x64914000)
    layout.add_argument("--unit", type=lambda v: int(v, 0), default=xvc.UNIT_XVD, choices=xvc.UNITS)
    layout.set_defaults(func=cmd_layout)

    bymap = sub.add_parser("extract-layout", help="ekstrakcja plików po mapie z `layout`")
    bymap.add_argument("--file", required=True)
    bymap.add_argument("--desc", required=True)
    bymap.add_argument("--map", required=True)
    bymap.add_argument("--key-hex", action="append", default=[])
    bymap.add_argument("--only", action="append", default=[], help="fragment nazwy (można wielokrotnie)")
    bymap.add_argument("--unit", type=lambda v: int(v, 0), default=xvc.UNIT_XVD, choices=xvc.UNITS)
    bymap.add_argument("--out", required=True)
    bymap.set_defaults(func=cmd_extract_layout)

    args = ap.parse_args(argv)
    if args.command not in ("extract", "layout") and not key_from(args):
        print("[!] brak klucza (--key-hex, 32 albo 64 B)")
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
