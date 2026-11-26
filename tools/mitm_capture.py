"""Lokalny MITM dla HTTPS: generuje CA, podpisuje certyfikaty per host i loguje ruch w plaintekście."""
import datetime
import os
import socket
import ssl
import sys
import threading
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

HERE = os.path.dirname(os.path.abspath(__file__))
CA_KEY = os.path.join(HERE, "ca.key")
CA_PEM = os.path.join(HERE, "ca.pem")
LOG = os.path.join(HERE, "..", "reports", "xvc", "capture.log")
PORT = 8890


def load_ca():
    if os.path.exists(CA_KEY):
        key = serialization.load_pem_private_key(open(CA_KEY, "rb").read(), None)
        cert = x509.load_pem_x509_certificate(open(CA_PEM, "rb").read())
        return key, cert
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "XKE MITM CA")])
    now = datetime.datetime.utcnow()
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    open(CA_KEY, "wb").write(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()))
    open(CA_PEM, "wb").write(cert.public_bytes(serialization.Encoding.PEM))
    return key, cert


CA_KEY_OBJ, CA_CERT = load_ca()


def leaf(host):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
    now = datetime.datetime.utcnow()
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(CA_CERT.subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),
                           critical=False)
            .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=True,
                                         content_commitment=False, data_encipherment=False,
                                         key_agreement=False, key_cert_sign=False,
                                         crl_sign=False, encipher_only=False,
                                         decipher_only=False), critical=True)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(
                CA_KEY_OBJ.public_key()), critical=False)
            .sign(CA_KEY_OBJ, hashes.SHA256()))
    return key, cert


def log(line):
    with open(LOG, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def pump(src, dst, tag=None):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            if tag:
                with open(LOG, "a", encoding="utf-8", errors="replace") as handle:
                    handle.write(f"\n<<{tag} {len(data)}>>\n" + data.decode("utf-8", "replace"))
            dst.sendall(data)
    except OSError:
        pass


def handle(client):
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = client.recv(4096)
        if not chunk:
            return
        buf += chunk
    first = buf.split(b"\r\n", 1)[0].decode("latin-1")
    log(f"{time.strftime('%H:%M:%S')} RAW {first}")
    if not first.upper().startswith("CONNECT"):
        client.sendall(b"HTTP/1.1 405 Only CONNECT\r\n\r\n")
        return
    host = first.split()[1].split(":")[0]
    log(f"{time.strftime('%H:%M:%S')} CONNECT {host}")
    upstream = socket.create_connection((host, 443), timeout=20)
    client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")

    key, cert = leaf(host)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    cert_path, key_path = _write_temp(key, cert)
    ctx.load_cert_chain(cert_path, key_path)
    try:
        tls = ctx.wrap_socket(client, server_side=True)
    except ssl.SSLError as error:
        log(f"{time.strftime('%H:%M:%S')} TLS {host}: {error}")
        return

    # Czytamy żądanie z odszyfrowanego strumienia i logujemy je w całości.
    request = b""
    while b"\r\n\r\n" not in request:
        chunk = tls.recv(65536)
        if not chunk:
            return
        request += chunk
    head, _, rest = request.partition(b"\r\n\r\n")
    length = 0
    for line in head.split(b"\r\n"):
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":")[1])
    body = rest
    while len(body) < length:
        chunk = tls.recv(65536)
        if not chunk:
            break
        body += chunk
    text = (head + b"\r\n\r\n" + body).decode("utf-8", "replace")
    log(f"{time.strftime('%H:%M:%S')} === {host} {first.split()[1]}\n{text[:200000]}\n")

    up_ctx = ssl.create_default_context()
    with up_ctx.wrap_socket(upstream, server_hostname=host) as up:
        up.sendall(head + b"\r\n\r\n" + body)
        threading.Thread(target=pump, args=(tls, up, "UP"), daemon=True).start()
        pump(up, tls, "DOWN")
    tls.close()


def _write_temp(key, cert):
    import tempfile
    handle, key_path = tempfile.mkstemp(suffix=".key.pem")
    os.close(handle)
    handle, cert_path = tempfile.mkstemp(suffix=".crt.pem")
    os.close(handle)
    open(key_path, "wb").write(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()))
    open(cert_path, "wb").write(cert.public_bytes(serialization.Encoding.PEM) +
                                CA_CERT.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


server = socket.socket()
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("127.0.0.1", PORT))
server.listen(64)
print(f"mitm 127.0.0.1:{PORT}", flush=True)
log("listening")
while True:
    conn, _ = server.accept()
    log(f"{time.strftime('%H:%M:%S')} accepted")
    threading.Thread(target=handle, args=(conn,), daemon=True).start()