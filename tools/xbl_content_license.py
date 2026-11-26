#!/usr/bin/env python3
"""Pyta usługę licencyjną o klucz treści (keyOnly/needKey) i rozkłada odpowiedź.

Żądanie jest budowane tak, jak robi to ClipSVC (`WindowsLicenseManager`): `clientChallenge`, `users` z tożsamością
Msa, `deviceContext`, `market`, `contentId`. Odpowiedź to licencja (`SPLicenseBlock`): bloki TLV, w tym
`PackedContentKeys` (0xca) i `EncryptedDeviceKey` (0x01).

Wymagane: bilet użytkownika w nagłówku `Authorization` (przechwycony z ruchu ClipSVC). Bez uprawnienia kończy się
`satisfactionFailure` (code 1, lista alternatywnych contentId).

    python -I tools/xbl_content_license.py --content-id <guid> --auth "t=...&p=" --out reports/xvc/lic
    python -I tools/xbl_content_license.py --selftest
"""
import argparse
import base64
import json
import os
import re
import struct
import subprocess
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xbl_license as xl  # noqa: E402

ENDPOINT = "https://licensing.mp.microsoft.com/v7.0/licenses/content"
CHALLENGE = (
    '<?xml version="1.0" encoding="utf-8" ?>'
    '<ClientChallenge xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
    'xmlns="http://schemas.microsoft.com/onestore/security/mkms/LicReq/v1" Version="2">'
    "<LicenseProtocolVersion>5</LicenseProtocolVersion>"
    "<SigningKeyVersion>1</SigningKeyVersion>"
    "<ClientVersion>2</ClientVersion></ClientChallenge>"
)


def build_body(content_id, sid, auth, market, challenge=None):
    if challenge is None:
        challenge = base64.b64encode(CHALLENGE.encode()).decode()
    return {
        "clientChallenge": challenge,
        "contentId": content_id,
        "deviceContext": {"hardwareManufacturer": "Public", "hardwareType": "Public",
                          "mobileOperator": "Public"},
        "keyOnly": True,
        "licenseVersion": 4,
        "market": market,
        "needKey": True,
        "users": {sid: [{"identityType": "Msa", "identityValue": auth,
                         "localTicketReference": "0003BFFD62B06F9E"}]},
    }


def parse_response(text):
    """Zwraca (licencje, bledy)."""
    document = json.loads(text)
    if "satisfactionFailure" in document:
        failure = document["satisfactionFailure"]
        return [], {"code": failure.get("code"), "description": failure.get("description"),
                    "alternates": failure.get("alternateContentIds", [])}
    licences = []
    for entry in document.get("license", {}).get("keys", []):
        meta = entry.get("metadata", {})
        raw = base64.b64decode(entry["value"])
        xml = raw.decode("utf-8", "replace")
        blocks = {}
        for match in re.findall(r"<SPLicenseBlock[^>]*>(.*?)</SPLicenseBlock>", xml, re.S):
            for block_type, data in xl.walk(base64.b64decode(re.sub(r"\s+", "", match))):
                blocks.setdefault(xl.BLOCKS.get(block_type, f"0x{block_type:x}"), []).append(data)
        licences.append({"drmType": meta.get("drmType"), "keyId": meta.get("keyId"),
                         "xml": xml, "raw": raw, "blocks": blocks})
    for index, entry in enumerate(document.get("license", {}).get("leases", [])):
        if index < len(licences) or index == 0:
            leases = base64.b64decode(entry["value"]).decode("utf-8", "replace")
            if licences:
                licences[0].setdefault("leases", []).append(leases)
    return licences, {}


def report(licences, errors, out_dir):
    if errors:
        print(f"brak uprawnienia: code={errors['code']} {errors['description']}")
        if errors["alternates"]:
            print(f"alternatywne contentId: {len(errors['alternates'])}, pierwszy {errors['alternates'][0]}")
        return 1
    for index, licence in enumerate(licences):
        print(f"licencja {index}: drmType={licence['drmType']} keyId={licence['keyId']} "
              f"bloki={sorted(licence['blocks'])}")
        for name in ("PackedContentKeys", "EncryptedDeviceKey", "PackageFullName", "LicenseId"):
            for data in licence["blocks"].get(name, []):
                shown = data.decode("utf-16-le", "replace").strip("\x00") if name == "PackageFullName" \
                    else data.hex()
                print(f"  {name}: {shown[:120]}")
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
            open(os.path.join(out_dir, f"license{index}.xml"), "wb").write(licence["raw"])
    return 0


def selftest():
    body = build_body("3202719e-b4b4-421c-9f8f-70d1c4a7d60b", "S-1-5-21-1", "t=abc&p=", "PL")
    assert body["keyOnly"] and body["needKey"] and body["licenseVersion"] == 4
    assert base64.b64decode(body["clientChallenge"]).startswith(b"<?xml")
    inner = base64.b64encode(struct.pack("<II", 0xCA, 4) + b"abcd")
    sample = {"license": {"keys": [{"metadata": {"drmType": "Mkms", "keyId": "x"},
                                    "value": base64.b64encode(
                                        b"<L><SPLicenseBlock>" + inner + b"</SPLicenseBlock></L>").decode()}]}}
    licences, errors = parse_response(json.dumps(sample))
    assert not errors and licences[0]["blocks"]["PackedContentKeys"][0] == b"abcd"
    _, failure = parse_response(json.dumps(
        {"satisfactionFailure": {"code": 1, "description": "x", "alternateContentIds": ["a"]}}))
    assert failure["alternates"] == ["a"]
    print("[+] selftest: żądanie i parser OK")
    return 0


def current_sid():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "([Security.Principal.WindowsIdentity]::GetCurrent()).User.Value"],
                         capture_output=True, text=True)
    return out.stdout.strip()


def ask(content_id, sid, auth, market, out_dir, challenge=None):
    """Jedno zapytanie; zwraca (licencje, bledy, surowa odpowiedz)."""
    body = json.dumps(build_body(content_id, sid, auth, market, challenge)).encode()
    request = urllib.request.Request(ENDPOINT, data=body, headers={
        "Content-Type": "application/json; charset=utf-8",
        "Authorization": auth,
        "User-Agent": "WindowsLicenseManager/26100.1.amd64fre.ge_release.240331-1435-9445",
        "From": "WindowsLicenseManager",
    })
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8", "replace")
            print("HTTP", response.status, content_id)
    except urllib.error.HTTPError as error:
        text = error.read().decode("utf-8", "replace")
        print("HTTP", error.code, content_id)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        open(os.path.join(out_dir, "response.json"), "w", encoding="utf-8").write(text)
    licences, errors = parse_response(text)
    return licences, errors, text



def main(argv=None):
    ap = argparse.ArgumentParser(description="Zapytaj o klucz treści (keyOnly) dla contentId.")
    ap.add_argument("--content-id", help="ContentId (z deskryptora XVC)")
    ap.add_argument("--auth", help="bilet t=... (domyślnie pobierany z konta Windows)")
    ap.add_argument("--sid", help="SID użytkownika (domyślnie bieżący)")
    ap.add_argument("--market", default="PL")
    ap.add_argument("--out", help="katalog na odpowiedź i licencje")
    ap.add_argument("--alternates", action="store_true",
                    help="przy braku uprawnienia spróbuj contentId podanych przez usługę")
    ap.add_argument("--challenge", help="plik z clientChallenge od ClipSVC (XML lub już base64)")
    ap.add_argument("--raw-out", help="zapisz XML pierwszej licencji do tego pliku")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()
    if not args.content_id:
        raise SystemExit("podaj --content-id (albo --selftest)")

    sid = args.sid or current_sid()
    if not sid:
        raise SystemExit("nie udało się ustalić SID (podaj --sid)")

    ticket = args.auth or xl.get_ticket()
    challenge = None
    if args.challenge:
        raw = open(args.challenge, "rb").read().strip()
        challenge = base64.b64encode(raw).decode() if raw.startswith(b"<") else raw.decode()
    licences, errors, text = ask(args.content_id, sid, ticket, args.market, args.out,
                                 challenge)
    if args.raw_out and licences:
        open(args.raw_out, "w", encoding="utf-8").write(licences[0]["xml"])
        for lease in licences[0].get("leases", [])[:1]:
            open(args.raw_out + ".lease", "w", encoding="utf-8").write(lease)
        license_id = licences[0]["blocks"].get("LicenseId")
        if license_id:
            open(args.raw_out + ".guid", "w", encoding="utf-8").write(license_id[0].hex())

    if errors and args.alternates:
        for index, alternate in enumerate(errors["alternates"][:30], 1):
            print(f"-- alternatywa {index}/{min(30, len(errors['alternates']))}")
            alternate_licences, alternate_errors, alternate_text = ask(
                alternate, sid, ticket, args.market, args.out)
            if alternate_licences:
                licences, errors, text = alternate_licences, alternate_errors, alternate_text
                break
    return report(licences, errors, args.out)


if __name__ == "__main__":
    sys.exit(main())
