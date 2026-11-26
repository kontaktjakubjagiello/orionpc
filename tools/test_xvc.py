"""Testy tools/xvc.py i tools/xvc_extract.py na syntetycznym kontenerze (bez danych gry).

Kontener w teście: jawny nagłówek, zaszyfrowana tabela AXPC (stride 0x20, u32 offset/rozmiar + 24 B reszty)
i trzy zaszyfrowane "pliki". Sprawdzamy, że ranking hipotez wybiera prawdziwy układ, że ekstrakcja odtwarza
bajty i że CLI przechodzi całą drogę map -> extract.

    python -I tests/test_xvc.py
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADER = 0x3000
UNIT = 0x1000
KEY = bytes(range(32))
STRIDE = 0x20


def load_module(name, relative):
    path = os.path.join(ROOT, *relative)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


xvc = load_module("xvc_under_test", ("tools", "xvc.py"))


def build_container(directory):
    """Buduje plik: nagłówek, tabela AXPC z trzema wpisami, potem trzy "pliki" o różnych rozmiarach."""
    sizes = [UNIT, UNIT * 2, UNIT * 3 + 0x40]
    payloads = [bytes([(index + 1) * 16]) * size for index, size in enumerate(sizes)]

    table_at = HEADER
    table_len = 12 + STRIDE * len(sizes)
    data_at = table_at + (table_len // UNIT + 1) * UNIT
    offsets, position = [], data_at
    for size in sizes:
        offsets.append(position)
        position += size
        position += -position % UNIT

    table = bytearray((table_len // UNIT + 1) * UNIT)
    table[0:4] = b"AXPC"
    table[4:8] = len(sizes).to_bytes(4, "little")
    for index, (offset, size) in enumerate(zip(offsets, sizes)):
        entry = 12 + index * STRIDE
        table[entry:entry + 4] = offset.to_bytes(4, "little")
        table[entry + 4:entry + 8] = size.to_bytes(4, "little")
        table[entry + 8:entry + 16] = b"hash0000"
        table[entry + 16:entry + 24] = b"name.xml"

    body = bytearray(table)
    for payload in payloads:
        body += payload
        body += bytes(-len(body) % UNIT)
    body += b"AXCT" + bytes(12)

    plain = bytearray(os.urandom(HEADER))
    plain[0:4] = b"EXPH"
    plain += xvc.xts_crypt(KEY, HEADER // UNIT, bytes(body), UNIT, encrypt=True)

    path = os.path.join(directory, "synthetic.xvc")
    with open(path, "wb") as handle:
        handle.write(plain)
    return path, list(zip(offsets, sizes)), payloads


class XtsTests(unittest.TestCase):
    def test_roundtrip_both_units(self):
        for unit in xvc.UNITS:
            data = os.urandom(unit)
            encrypted = xvc.xts_crypt(KEY, 7, data, unit, encrypt=True)
            self.assertNotEqual(encrypted, data)
            self.assertEqual(xvc.xts_crypt(KEY, 7, encrypted, unit), data)

    def test_wrong_key_differs(self):
        data = os.urandom(UNIT)
        encrypted = xvc.xts_crypt(KEY, 0, data, UNIT, encrypt=True)
        self.assertNotEqual(xvc.xts_crypt(bytes(32), 0, encrypted, UNIT), data)

    def test_unaligned_offset_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _, _ = build_container(directory)
            with open(path, "rb") as handle:
                with self.assertRaises(ValueError):
                    xvc.xor_chunk(handle, KEY, 0x3001, UNIT, UNIT)

class TableTests(unittest.TestCase):
    def test_ranking_prefers_the_true_layout(self):
        with tempfile.TemporaryDirectory() as directory:
            path, entries, _ = build_container(directory)
            size = os.path.getsize(path)
            with open(path, "rb") as handle:
                dump = xvc.xor_chunk(handle, KEY, HEADER, UNIT * 2, UNIT)
            ranked = xvc.parse_table(dump, HEADER, size, UNIT, b"AXPC")
            self.assertTrue(ranked, "brak hipotez")
            best = ranked[0]
            self.assertEqual(best["layout"], "u32 off/size")
            self.assertEqual(best["stride"], STRIDE)
            self.assertEqual(best["count"], 3)
            self.assertTrue(best["increasing"])
            self.assertEqual(best["entries"], entries)

    def test_random_data_yields_no_hypothesis(self):
        self.assertEqual(xvc.parse_table(os.urandom(UNIT * 2), 0, UNIT * 4, UNIT, b"AXPC"), [])

    def test_utf16_strings_found(self):
        blob = b"\x00" * 4 + "AppxBlockMap.xml".encode("utf-16-le") + b"\x00" * 4
        self.assertIn("AppxBlockMap.xml", dict(xvc.utf16_strings(blob, minimum=4)).values())


class ExtractTests(unittest.TestCase):
    def test_extract_reproduces_payloads(self):
        with tempfile.TemporaryDirectory() as directory:
            path, entries, payloads = build_container(directory)
            out = os.path.join(directory, "out")
            results = xvc.extract_all(path, KEY, UNIT, entries, out)
            self.assertEqual(len(results), len(payloads))
            for result, payload in zip(results, payloads):
                with open(os.path.join(out, result["file"]), "rb") as handle:
                    self.assertEqual(handle.read(), payload)
                self.assertEqual(result["written"], len(payload))

    def test_cli_map_then_extract(self):
        with tempfile.TemporaryDirectory() as directory:
            path, _, payloads = build_container(directory)
            mapping = os.path.join(directory, "map.json")
            tool = os.path.join(ROOT, "tools", "xvc_extract.py")
            first = subprocess.run([sys.executable, "-I", tool, "map", "--file", path,
                                    "--key-hex", KEY.hex(), "--out", mapping],
                                   capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            with open(mapping, encoding="utf-8") as handle:
                self.assertTrue(json.load(handle)["hypotheses"])

            out = os.path.join(directory, "files")
            second = subprocess.run([sys.executable, "-I", tool, "extract", "--file", path,
                                     "--map", mapping, "--out", out],
                                    capture_output=True, text=True)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            with open(os.path.join(out, "chunk00000.bin"), "rb") as handle:
                self.assertEqual(handle.read(), payloads[0])


class HashTreeTests(unittest.TestCase):
    """Wpis drzewa: wyższe poziomy leżą przed poziomem 0, krok wpisu to 0x18, dataUnit pod +0x14."""

    HASHED = 54605734

    def test_poziom_zero_przesuniety_o_wyzsze_poziomy(self):
        base = (self.HASHED + 0xAA ** 2 - 1) // 0xAA ** 2
        base += (self.HASHED + 0xAA ** 3 - 1) // 0xAA ** 3
        base += (self.HASHED + 0xAA ** 4 - 1) // 0xAA ** 4
        page = 411719
        base_page = 408096
        got = xvc.hash_entry_offset(0x14BF6000, base_page * UNIT, page, self.HASHED, UNIT)
        index = page - base_page
        want = 0x14BF6000 + (base + index // 0xAA) * UNIT + (index % 0xAA) * 0x18
        self.assertEqual(got, want)
        self.assertGreater(got, 0x14BF6000)

    def test_bez_wyzszych_poziomow(self):
        got = xvc.hash_entry_offset(0, 0, 300, 200, UNIT)
        base = (200 + 0xAA ** 2 - 1) // 0xAA ** 2   # przy 200 stronach jest jeszcze jeden wyższy poziom
        self.assertEqual(got, (base + 300 // 0xAA) * UNIT + (300 % 0xAA) * 0x18)


class KeySplitTests(unittest.TestCase):
    """Klucz dzielony jak w xvdtool: pierwsza połowa to klucz tweaka, druga danych."""

    def test_kolejnosc_polowek(self):
        key = bytes(range(32))
        data = bytes(16)
        tweak = bytes(16)
        plain = xvc.xts_crypt_tweak(key, tweak, data)
        self.assertEqual(xvc.xts_crypt_tweak(key, tweak, plain, encrypt=True), data)
        swapped = bytes(range(16, 32)) + bytes(range(16))
        self.assertNotEqual(xvc.xts_crypt_tweak(swapped, tweak, data), plain)


if __name__ == "__main__":
    unittest.main(verbosity=2)
