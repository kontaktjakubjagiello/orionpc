#!/usr/bin/env python3
"""Pobiera licencję ze Store dla danego produktu i rozkłada ją na bloki TLV (bez konsoli, tylko PC).

Ścieżka: bilet konta (MBI_SSL, przez WinRT OnlineId) -> POST do usługi licencyjnej -> licencja (XML z blokiem
SPLicenseBlock w base64) -> parser TLV. Interesują nas bloki `PackedContentKeys` (0xca) i `EncryptedDeviceKey` (0x01):
pierwszy zawiera klucze treści, drugi klucz urządzenia, którym są opakowane.

    python -I tools/xbl_license.py --product 9NL3WWNZLZZN --sku 0010 --out reports/xvc/lic
    python -I tools/xbl_license.py --file licence.xml                 # tylko parsowanie
    python -I tools/xbl_license.py --selftest                         # parser bez sieci

Klucze w bloku 0xca są zaszyfrowane kluczem urządzenia (blok 0x01), więc sam ten plik to jeszcze nie jawny CEK,
ale pokazuje, czy produkt w ogóle wydaje na PC licencję i w jakiej postaci.
"""
import argparse
import base64
import binascii
import json
import os
import re
import struct
import subprocess
import sys
import urllib.request

ENDPOINT = "https://licensing.mp.microsoft.com/v7.0/licenses/content"
CLIENT_ID = "3c7eb7cf-d4df-4e4e-9f8a-7a0e2a2d5e2d"
BLOCKS = {
    0x14: "SignedBlock", 0x1F: "DeviceLicenseExpirationTime", 0xD3: "PollingTime",
    0x20: "LicenseExpirationTime", 0x12D: "ClepSignState", 0xD2: "LicenseDeviceId",
    0xD1: "UnkBlock1", 0xCB: "LicenseId", 0xD0: "HardwareId", 0xCF: "UnkBlock2",
    0x18: "UplinkKeyId", 0x00: "UnkBlock3", 0x12E: "UnkBlock4", 0xD5: "UnkBlock5",
    0xCE: "PackageFullName", 0xC9: "LicenseInformation", 0xCA: "PackedContentKeys",
    0x01: "EncryptedDeviceKey", 0x02: "DeviceLicenseDeviceId", 0xCD: "LicenseEntryIds",
    0xD4: "LicensePolicies", 0xDC: "KeyholderPublicSigningKey", 0xDD: "KeyholderPolicies",
    0xDE: "KeyholderKeyLicenseId", 0xCC: "SignatureBlock",
}
TICKET_SCRIPT = r"""
[Windows.Security.Authentication.OnlineId.OnlineIdSystemAuthenticatorForUser, Windows.Security.Authentication.OnlineId, ContentType = WindowsRuntime] | Out-Null
[Windows.Security.Authentication.OnlineId.OnlineIdSystemTicketResult, Windows.Security.Authentication.OnlineId, ContentType = WindowsRuntime] | Out-Null
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($t, $rt) { $asTask = $asTaskGeneric.MakeGenericMethod($rt); $net = $asTask.Invoke($null, @($t)); $net.Wait(-1) | Out-Null; $net.Result }
$auth = [Windows.Security.Authentication.OnlineId.OnlineIdSystemAuthenticator]::Default
$req = New-Object Windows.Security.Authentication.OnlineId.OnlineIdServiceTicketRequest("service::www.microsoft.com::MBI_SSL")
$auth.ApplicationId = [System.Guid]::New("D6D5A677-0872-4AB0-9442-BB792FCE85C5")
$res = Await $auth.GetTicketAsync($req) ([Windows.Security.Authentication.OnlineId.OnlineIdSystemTicketResult])
Write-Output $res.Identity.Ticket.Value
"""


def get_ticket():
    """Bilet MBI_SSL zalogowanego konta Windows (WinRT OnlineId)."""
    out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", TICKET_SCRIPT],
                         capture_output=True, text=True)
    ticket = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else ""
    if not ticket:
        raise SystemExit(f"nie udało się pobrać biletu: {out.stderr.strip()[:400]}")
    return ticket


def walk(blob):
    """Rekurencyjnie rozbiera bloki TLV; zwraca (typ, dane)."""
    cursor = 0
    while cursor + 8 <= len(blob):
        block_type, size = struct.unpack_from("<II", blob, cursor)
        data = blob[cursor + 8:cursor + 8 + size]
        yield block_type, data
        if block_type == 0x14:
            yield from walk(data)
        cursor += 8 + size


def describe(data):
    return data[:64].hex() + ("..." if len(data) > 64 else "")


def parse_license(payload):
    """Wyciąga bloki z licencji; payload to bajty bloku SPLicenseBlock (już z base64)."""
    found = {}
    for block_type, data in walk(payload):
        name = BLOCKS.get(block_type, f"0x{block_type:x}")
        found.setdefault(name, []).append(data)
    for name, items in found.items():
        for data in items:
            extra = ""
            if name == "PackageFullName":
                extra = " " + data.decode("utf-16-le", "replace").strip("\x00")
            print(f"  {name:<28} {len(data):5d} B  {describe(data)}{extra}")
    return found


def extract_blocks(xml_text):
    """Zwraca listę bajtów bloków SPLicenseBlock z XML-a licencji."""
    blocks = []
    for match in re.findall(r"<SPLicenseBlock[^>]*>(.*?)</SPLicenseBlock>", xml_text, re.S):
        try:
            blocks.append(base64.b64decode(re.sub(r"\s+", "", match)))
        except binascii.Error:
            print("[!] blok SPLicenseBlock nie jest poprawnym base64")
    return blocks


import uuid


def fetch(product, sku, ticket, market="PL"):
    body = {
        "productIds": [{"productId": product, "skuId": sku}] if sku else [{"productId": product}],
        "flightIds": [], "storeIds": [], "publisherIds": [], "catalogIds": [],
        "validationOptions": {}, "market": market, "contentId": str(uuid.uuid4()),
        "entitlementToken": ticket, "clientId": CLIENT_ID,
    }
    request = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "XboxKeyExtractor/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


def selftest():
    sample = (struct.pack("<II", 0x14, 8 + 0x20 + 8 + 4 + 8 + 4)
              + struct.pack("<II", 0xCE, 0x20) + "x".encode("utf-16-le").ljust(0x20, b"\x00")
              + struct.pack("<II", 0xCA, 4) + b"abcd"
              + struct.pack("<II", 0x01, 4) + b"efgh")
    found = parse_license(sample)
    assert found["PackedContentKeys"][0] == b"abcd", "PackedContentKeys"
    assert "EncryptedDeviceKey" in found, "EncryptedDeviceKey"
    assert found["PackageFullName"], "PackageFullName"
    print("[+] selftest: TLV i zagnieżdżony SignedBlock sparsowane")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pobierz licencję produktu i rozłóż ją na bloki TLV (tylko PC).")
    ap.add_argument("--product", help="ProductId (StoreId), np. z MicrosoftGame.Config")
    ap.add_argument("--sku", default="", help="SkuId (opcjonalnie)")
    ap.add_argument("--market", default="PL", help="rynek, np. PL/US (domyślnie PL)")
    ap.add_argument("--ticket", help="bilet MBI_SSL wprost (zamiast pobierania z WinRT)")
    ap.add_argument("--file", help="istniejący plik XML/JSON z licencją do sparsowania")
    ap.add_argument("--out", help="katalog na surową odpowiedź i bloki")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    payloads = []
    if args.file:
        text = open(args.file, encoding="utf-8", errors="replace").read()
        payloads += extract_blocks(text)
        if not payloads:
            payloads.append(binascii.unhexlify("".join(text.split())) if re.fullmatch(r"[0-9a-fA-F\s]+", text)
                            else text.encode("utf-8", "replace"))
        if args.out:
            os.makedirs(args.out, exist_ok=True)
            open(os.path.join(args.out, "license.input"), "wb").write(text.encode("utf-8", "replace"))
    else:
        if not args.product:
            raise SystemExit("podaj --product albo --file")
        ticket = args.ticket or get_ticket()
        status, body = fetch(args.product, args.sku, ticket, args.market)
        print(f"HTTP {status}, {len(body)} B odpowiedzi")
        if args.out:
            os.makedirs(args.out, exist_ok=True)
            open(os.path.join(args.out, "license.response.json"), "w", encoding="utf-8").write(body)
        if status != 200 or not body.strip().startswith("{"):
            print(body[:800])
            return 1
        payloads += extract_blocks(body)
        if not payloads:
            print("[!] odpowiedź bez SPLicenseBlock - produkt nie wydał licencji na tym koncie/urządzeniu")
            print(body[:600])
            return 1

    for index, payload in enumerate(payloads):
        print(f"\n=== blok licencji {index} ({len(payload)} B)")
        if args.out:
            open(os.path.join(args.out, f"block{index}.bin"), "wb").write(payload)
        found = parse_license(payload)
        for name in ("PackedContentKeys", "EncryptedDeviceKey", "LicenseDeviceId", "DeviceLicenseDeviceId"):
            for data in found.get(name, [])[:1]:
                for offset in range(0, min(len(data), 0x100), 32):
                    print(f"    {name} +0x{offset:02x}: {data[offset:offset + 32].hex()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
