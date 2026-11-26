"""Rdzeń pracy z zaszyfrowanym kontenerem Xbox: XTS-AES, wykrywanie struktur i ranking hipotez układu tabel.

Zakres: `.xvc`/`.xvd`/`.EAppx`. Nic nie zakłada, że układ tabel jest znany - przeciwnie, `parse_table` bierze
surowe bajty po magicu i **rankuje hipotezy** (rozmiar wpisu, pozycja pola offsetu i rozmiaru), walidując każdą
wobec rozmiaru pliku i wyrównania do jednostki danych. Człowiek wybiera hipotezę, narzędzie jej nie udaje.

Ta warstwa jest czysta (bez CLI) i testowalna na danych syntetycznych; CLI jest w `xvc_extract.py`.

XTS jest tu zrobiony ręcznie, bo jednostka danych jest częścią formatu (4 KiB w XVD, 64 KiB w MSIXVC), a
`cryptography.modes.XTS` nie pozwala jej ustawić. Wymaga `cryptography` (wyjątek od reguły samej biblioteki
standardowej, jak w skryptach w korzeniu).
"""
import hashlib
import io
import struct

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

UNIT_XVD = 0x1000        # strona XVD
UNIT_MSIXVC = 0x10000    # blok MSIXVC
UNITS = (UNIT_XVD, UNIT_MSIXVC)

MAGICS_STRONG = (b"AXPC", b"AXCT", b"AppxBlockMap", b"AppxManifest", b"PK\x03\x04", b"PK\x01\x02", b"<?xml")
MAGICS_WEAK = (b"MZ",)

_R = 0xE1 << 120
ENTRY_SIZES = (0x10, 0x18, 0x20, 0x28, 0x30, 0x40)
# (nazwa, przesunięcie offsetu, szerokość offsetu, przesunięcie rozmiaru, szerokość rozmiaru)
LAYOUTS = (
    ("u32 off/size", 0, 4, 4, 4),
    ("u64 off/size", 0, 8, 8, 8),
    ("u64 size/off", 8, 8, 0, 8),
    ("u32 size/off", 4, 4, 0, 4),
)


def _mul_alpha(tweak: bytearray) -> bytearray:
    """tweak * 2 w GF(2^128) po bajtach (little-endian), redukcja 0x87 - jak xvdtool."""
    out = bytearray(16)
    carry = 0
    for index in range(16):
        value = tweak[index]
        out[index] = ((value << 1) | carry) & 0xFF
        carry = value >> 7
    if carry:
        out[0] ^= 0x87
    return out


def _ecb(key: bytes):
    return Cipher(algorithms.AES(key), modes.ECB())


def xts_crypt_tweak(key: bytes, tweak: bytes, data: bytes, encrypt: bool = False) -> bytes:
    """XTS z podanym 16-bajtowym tweakiem.

    Kolejność klucza jak w xvdtool: **pierwsza połowa = klucz tweaka, druga = klucz danych**
    (`tweakAesKey = key[0:16]`, `dataAesKey = key[16:32]`).
    """
    half = len(key) // 2
    k_tweak, k_data = key[:half], key[half:]
    current = bytearray(_ecb(k_tweak).encryptor().update(tweak))
    cipher = _ecb(k_data)
    body = cipher.encryptor() if encrypt else cipher.decryptor()

    out = bytearray()
    for start in range(0, len(data), 16):
        piece = data[start:start + 16]
        mixed = bytes(a ^ b for a, b in zip(piece, current))
        result = body.update(mixed)
        out += bytes(a ^ b for a, b in zip(result, current))
        current = _mul_alpha(current)
    return bytes(out)


def xts_crypt(key: bytes, first_unit: int, data: bytes, unit: int, encrypt: bool = False) -> bytes:
    """Szyfruje/odszyfrowuje `data` jako ciąg jednostek XTS (tweak = numer jednostki, LE)."""
    out = bytearray()
    for start in range(0, len(data), unit):
        block = data[start:start + unit]
        tweak = (first_unit + start // unit).to_bytes(16, "little")
        out += xts_crypt_tweak(key, tweak, block, encrypt)
    return bytes(out)



def xor_chunk(handle, key, offset, length, unit) -> bytes:
    """Odszyfrowuje `length` bajtów pod `offset` (offset musi być wyrównany do jednostki)."""
    if offset % unit:
        raise ValueError(f"offset 0x{offset:x} nie jest wyrównany do 0x{unit:x}")
    handle.seek(offset)
    data = handle.read(length)
    data = data[:len(data) - len(data) % unit]
    return xts_crypt(key, offset // unit, data, unit)


def printable_ratio(data: bytes) -> float:
    if not data:
        return 0.0
    return sum(1 for b in data if 9 <= b <= 13 or 32 <= b < 127) / len(data)


def find_all(data: bytes, needle: bytes, limit: int = 0):
    start = 0
    while True:
        at = data.find(needle, start)
        if at < 0:
            return
        yield at
        if limit and at >= limit:
            return
        start = at + 1


def scan_structures(data: bytes, base: int):
    """Zwraca (mocne, słabe) trafienia jako (offset_bezwzględny, magic)."""
    strong, weak = [], []
    for magic in MAGICS_STRONG:
        for at in find_all(data, magic):
            strong.append((base + at, magic))
    for magic in MAGICS_WEAK:
        for at in find_all(data, magic):
            weak.append((base + at, magic))
    return strong, weak


def _read_int(blob: bytes, at: int, width: int):
    if at < 0 or at + width > len(blob):
        return None
    return int.from_bytes(blob[at:at + width], "little")



def _score_layout(blob, at, count, start_delta, stride, layout, file_size, unit):
    """Ocenia jedną hipotezę układu wpisu. Zwraca (score, wpisy, rosnące)."""
    _, off_pos, off_w, size_pos, size_w = layout
    if max(off_pos + off_w, size_pos + size_w) > stride:
        return 0.0, [], False
    entries, checked, increasing = [], 0, True
    previous = -1
    for index in range(count):
        entry_at = at + start_delta + index * stride
        if entry_at + stride > len(blob):
            break
        offset = _read_int(blob, entry_at + off_pos, off_w)
        size = _read_int(blob, entry_at + size_pos, size_w)
        checked += 1
        if offset is None or size is None:
            break
        if offset % unit or size == 0 or offset + size > file_size:
            continue
        if offset <= previous:
            increasing = False
        previous = offset
        entries.append((offset, size))
    if not entries:
        return 0.0, [], increasing
    score = len(entries) / max(1, count)
    if increasing and len(entries) == count:
        score += 0.25
    return score, entries, increasing


def parse_table(blob: bytes, base: int, file_size: int, unit: int, magic: bytes, top: int = 5):
    """Rankuje hipotezy układu tabeli. Zwraca listę dictów posortowanych po score, bez rozstrzygania za człowieka."""
    ranked = []
    for at in find_all(blob, magic):
        count = _read_int(blob, at + 4, 4)
        if not count or count > 50_000_000:
            continue
        for start_delta in range(8, 33, 4):   # początek wpisów bywa za licznikiem albo za licznikiem i paddingiem
            for stride in ENTRY_SIZES:
                for layout in LAYOUTS:
                    score, entries, increasing = _score_layout(
                        blob, at, count, start_delta, stride, layout, file_size, unit)
                    if score < 0.5 or len(entries) < 2:
                        continue
                    ranked.append({
                        "magic": magic.decode("ascii", "replace"),
                        "at": base + at,
                        "count": count,
                        "start": start_delta,
                        "stride": stride,
                        "layout": layout[0],
                        "score": round(score, 3),
                        "increasing": increasing,
                        "entries": entries,
                    })
    ranked.sort(key=lambda r: (-r["score"], r["stride"]))
    return ranked[:top]


def describe_table(hypothesis):
    first = hypothesis["entries"][:3]
    last = hypothesis["entries"][-2:]
    lines = [
        f"  {hypothesis['magic']} @0x{hypothesis['at']:x}  count={hypothesis['count']} "
        f"stride=0x{hypothesis['stride']:x} start=+{hypothesis['start']} layout={hypothesis['layout']} "
        f"score={hypothesis['score']} increasing={hypothesis['increasing']}",
    ]
    lines += [f"     wpis {index}: offset 0x{offset:x} rozmiar 0x{size:x}"
              for index, (offset, size) in enumerate(first)]
    if len(hypothesis["entries"]) > 3:
        lines.append("     ...")
        lines += [f"     wpis -{len(hypothesis['entries']) - index}: offset 0x{offset:x} rozmiar 0x{size:x}"
                  for index, (offset, size) in enumerate(last)]
    return "\n".join(lines)


def utf16_strings(blob: bytes, minimum: int = 6, limit: int = 40):
    """Ciągi UTF-16LE, które w tabeli treści mogą być nazwami. Zwraca (offset, tekst)."""
    found, run, start = [], bytearray(), None
    for index in range(0, len(blob) - 1, 2):
        low, high = blob[index], blob[index + 1]
        if high == 0 and 32 <= low < 127:
            if start is None:
                start = index
            run.append(low)
            continue
        if start is not None:
            if len(run) >= minimum:
                found.append((start, run.decode("ascii", "replace")))
                if len(found) >= limit:
                    return found
            run, start = bytearray(), None
    return found


def extract_chunk(handle, key, offset, size, unit, out_path):
    """Odszyfrowuje jeden wpis do pliku i zwraca (sha256, bajty).

    Zawsze odszyfrowuje całe jednostki i przycina nadmiar - dzięki temu wpis nie musi kończyć się na granicy
    jednostki, a tweak pozostaje numerem jednostki w pliku."""
    digest = hashlib.sha256()
    written = 0
    with open(out_path, "wb") as out:
        while written < size:
            absolute = offset + written
            base = absolute // unit * unit
            data = xor_chunk(handle, key, base, unit, unit)[absolute - base:]
            data = data[:size - written]
            if not data:
                break
            out.write(data)
            digest.update(data)
            written += len(data)
    return digest.hexdigest(), written


def region_for(regions, offset):
    for region in regions:
        if region["offset"] <= offset < region["offset"] + region["length"]:
            return region
    return None


def hash_entry_offset(hash_tree: int, user_data: int, page: int, hashed_pages: int, unit: int = 0x1000) -> int:
    """Offset wpisu drzewa dla strony. Wyższe poziomy drzewa leżą **przed** poziomem 0 (jak w xvdtool)."""
    index = (page * unit - user_data) // unit
    base, remaining, needed = 0, 0, hashed_pages
    while needed > 1 and remaining < 4:
        needed = (needed + 169) // 170
        remaining += 1
    level = remaining
    if level > 1:
        base += (hashed_pages + 0xAA ** 2 - 1) // 0xAA ** 2
    if level > 2:
        base += (hashed_pages + 0xAA ** 3 - 1) // 0xAA ** 3
    if level > 3:
        base += (hashed_pages + 0xAA ** 4 - 1) // 0xAA ** 4
    return hash_tree + (base + index // 0xAA) * unit + (index % 0xAA) * 0x18


def decrypt_pages(handle, key, offset, size, regions, vduid, hash_tree, user_data,
                  unit=0x1000, hashed_pages=None):
    """Odszyfrowuje `size` bajtów strony po stronie, tweak = [dataUnit][regionId][VDUID]."""
    out = bytearray()
    position = offset
    while len(out) < size:
        page = position // unit * unit
        region = region_for(regions, page)
        if region is None:
            raise ValueError(f"brak regionu dla 0x{page:x}")
        index = (page - user_data) // unit
        if hashed_pages:
            at = hash_entry_offset(hash_tree, user_data, page // unit, hashed_pages, unit)
        else:
            at = hash_tree + (index // 170) * unit + (index % 170) * 0x18
        handle.seek(at)
        entry = handle.read(0x18)
        data_unit = int.from_bytes(entry[0x14:0x18], "little")
        handle.seek(page)
        block = handle.read(unit)
        tweak = data_unit.to_bytes(4, "little") + region["id"].to_bytes(4, "little") + vduid
        plain = xts_crypt_tweak(key, tweak, block)
        start = position - page
        out += plain[start:start + min(size - len(out), unit - start)]
        position = page + unit
    return bytes(out[:size])


def build_layout_map(handle, map_doc, manifest, unit=0x1000):
    """Buduje mapę plik->offset z **layoutu zapisanego w kontenerze** + rozpiętości segmentów + rozmiarów z manifestu.

    Kolejność plików bierze się z XML-a leżącego w kontenerze (segment zaczynający się od `<?xml`), a pozycje z
    rosnącej listy segmentów: rozpiętość segmentu musi się zgadzać z `ceil(rozmiar/unit)`. Elementy spoza layoutu
    (hive konfiguracji, kopie layoutu, katalog) rozpoznajemy po zawartości i rozmiarze. Zwraca (wpisy, uwagi).
    """
    import re
    segs = sorted(s["page"] for s in map_doc["descriptor"]["segments"])
    sizes = {name: (info["size"] if isinstance(info, dict) else info) for name, info in manifest.items()}
    xml_at = {}
    for page in segs:
        handle.seek(page * unit)
        if handle.read(5) == b"<?xml":
            xml_at[page] = True
    if not xml_at:
        raise ValueError("nie znalazłem layoutu XML w kontenerze")
    biggest = max(xml_at, key=lambda p: (segs[segs.index(p) + 1] - p) if segs.index(p) + 1 < len(segs) else 1)
    span = (segs[segs.index(biggest) + 1] - biggest) if segs.index(biggest) + 1 < len(segs) else 1
    handle.seek(biggest * unit)
    xml = handle.read(max(span * unit, 0x10000)).decode("utf-8-sig", "replace")
    names = [n for _, body in re.findall(r'<Chunk Id="(\d+)"(.*?)</Chunk>', xml, re.S)
             for n in re.findall(r'Include="([^"]*)"', body)]
    if not names:
        raise ValueError("layout w kontenerze nie ma listy plików")

    by_span = {}
    for name, size in sizes.items():
        by_span.setdefault((size + unit - 1) // unit, []).append(name)

    entries, notes, cursor = [], [], 0
    xml_name = next((n for n in names if "layout_" in n), "layout.xml")
    for index, page in enumerate(segs):
        span = (segs[index + 1] - page) if index + 1 < len(segs) else 1
        if page in xml_at:
            name = xml_name if not any(e["file"].startswith(xml_name) for e in entries) else f"{xml_name}#2"
        else:
            extra = None
            for candidate in ("microsoft_gameconfig.bin", "Catalog000.bin", "Update.alignmentchunk"):
                if candidate not in {e["file"] for e in entries} and (sizes.get(candidate, 0) + unit - 1) // unit == span:
                    extra = candidate
                    break
            expected = names[cursor] if cursor < len(names) else None
            if extra is not None and (expected is None or sizes.get(expected) is None
                                      or (sizes[expected] + unit - 1) // unit != span):
                name = extra
            elif expected is not None:
                name = expected
                cursor += 1
                if sizes.get(name) is not None and (sizes[name] + unit - 1) // unit != span:
                    notes.append(f"span {span} nie zgadza się z rozmiarem {name}")
            else:
                name = f"extra{index}"
        entries.append({"file": name, "page": page, "offset": page * unit, "bytes": span * unit,
                        "span": span, "size": sizes.get(name), "hash": None})
    return entries, notes


def extract_with_map(container, key, entries, map_doc, out_dir, prefix="chunk", unit=0x1000):
    """Ekstrakcja z tweakiem regionu i numerami jednostek z drzewa hashy."""
    import os
    regions = map_doc["descriptor"]["regions"]
    hash_tree = map_doc["offsets"]["hashTreeOffset"]
    user_data = map_doc["offsets"]["userDataOffset"]
    hashed = map_doc["offsets"].get("hashedPages")
    content_id = bytes.fromhex(map_doc["descriptor"]["contentId"].replace("-", ""))
    first, second, third = struct.unpack_from("<IHH", content_id, 0)
    vduid = struct.pack("<IHH", first, second, third)
    # W tweaku XTS wchodzi VDUID z naglowka XVD (pole 0x20), a nie ContentId z deskryptora.
    header_vduid = map_doc["header"].get("vduid") if "header" in map_doc else None
    if header_vduid:
        vduid = bytes.fromhex(header_vduid)
    os.makedirs(out_dir, exist_ok=True)
    results = []
    with open(container, "rb") as handle:
        for index, (offset, size) in enumerate(entries):
            name = f"{prefix}{index:05d}.bin"
            data = decrypt_pages(handle, key, offset, size, regions, vduid, hash_tree, user_data, unit, hashed)
            with open(os.path.join(out_dir, name), "wb") as out:
                out.write(data)
            results.append({"index": index, "offset": offset, "size": size,
                            "sha256": hashlib.sha256(data).hexdigest(), "file": name})
    return results


def extract_all(container, key, unit, entries, out_dir, prefix="chunk"):
    """Odszyfrowuje wszystkie wpisy (tweak = numer jednostki); zwraca listę dictów."""
    import os
    os.makedirs(out_dir, exist_ok=True)
    results = []
    with open(container, "rb") as handle:
        for index, (offset, size) in enumerate(entries):
            name = f"{prefix}{index:05d}.bin"
            digest, written = extract_chunk(handle, key, offset, size, unit, os.path.join(out_dir, name))
            results.append({"index": index, "offset": offset, "size": size, "written": written,
                            "sha256": digest, "file": name})
    return results
