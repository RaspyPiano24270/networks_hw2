#!/usr/bin/env python3

"""
How to run:
    open Linux terminal
    navigate to the directory containing http_client.py
    run these commands in order:
        chmod +x http_client.py
        ./http_client.py -u <URL> -o <output file name> -v:
    you'll know it works if you see a .txt file downloaded to your directory
"""
import argparse
import socket
import ssl
from urllib.parse import urlparse

CRLF = "\r\n"
BUF_SIZE = 65536

#argument parsing
def parse_args():
    p = argparse.ArgumentParser(description="Minimsl HTTP/HTTPS client.")
    p.add_argument("-u", "--url", required=True, help="URL to download (http:// or https://)")
    p.add_argument("-o", "--output", required=True, help="Output file path")
    p.add_argument("-v", "--verbose", action="store_true", help="Print request/response headers")
    p.add_argument("--insecure", action="store_true", help="Skip TLS certificate verification (HTTPS)")
    p.add_argument("--follow", action="store_true", help="Follow a single redirect (3xx with location)")
    return p.parse_args()

#builds http request
def build_request(host, path, user_agent="CSCI4406-HTTP-Client/1.0"):
    lines = [
        f"GET {path} HTTP/1.0",
        f"Host: {host}",
        f"User-Agent: {user_agent}",
        "Accept: */*",
        "Connection: close",
        "", "" #blank line terminator
    ]
    return CRLF.join(lines).encode("ascii")

#connection setup
def connect(host, port, use_tls, insecure):
    sock = socket.create_connection((host, port))
    if use_tls:
        if insecure:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        else:
            ctx = ssl.create_default_context()
        sock = ctx.wrap_socket(sock, server_hostname=host)
    return sock

#reading helpers
def read_until_close(sock):
    chunks = []
    while True:
        data = sock.recv(BUF_SIZE)
        if not data:
            break
        chunks.append(data)
    return b"".join(chunks)

def split_headers_body(raw):
    sep = b"\r\n\r\n"
    i = raw.find(sep)
    if i == -1:
        sep = b"\n\n"
        i = raw.find(sep)
        if i == -1:
            return raw, b""
    return raw[:i], raw[i+len(sep):]

def parse_headers(header_bytes):
    header_text = header_bytes.decode("iso-8859-1")
    lines = header_text.splitlines()
    status_line = lines[0] if lines else ""
    headers = {}
    for line in lines[1:]:
        if ": " in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return status_line, headers

def read_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(min(BUF_SIZE, n - len(buf)))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)

#chunked transfer decoder
def decode_chunked(body_first, sock):
    data = body_first
    out = bytearray()

    def need(n):
        nonlocal data
        while len(data) < n:
            chunk = sock.recv(BUF_SIZE)
            if not chunk:
                break
            data += chunk
    
    while True:
        while b"\r\n" not in data:
            more = sock.recv(BUF_SIZE)
            if not more:
                raise IOError("Unexpected EOF while reading chunk size")
            data += more
        line, _, rest = data.partition(b"\r\n")
        data = rest
        size_str = line.split(b";", 1)[0]
        try:
            size = int(size_str, 16)
        except ValueError:
            raise IOError(f"Bad chunk size: {line!r}")
        if size == 0:
            need(2)
            if data.startswith(b"\r\r\n"):
                data = data[2:]
            else:
                while b"\r\n\r\n" not in data:
                    more = sock.recv(BUF_SIZE)
                    if not more:
                        break
                    data += more
                if b"\r\n\r\n" in data:
                    data = data.split(b"\r\n\r\n", 1)[1]
            break
        need(size)
        out += data[:size]
        data = data[size:]
        need(2)
        if not data.startswith(b"\r\n"):
            while not data.startswith(b"\r\n"):
                more = sock.recv(BUF_SIZE)
                if not more:
                    break
                data += more
        data = data[2:]
    return bytes(out)

#core fetch logic
def fetch_once(url, out_path, verbose=False, insecure=False):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// or https:// URLs are supported")
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query

    use_tls = (parsed.scheme == "https")

    with connect(host, port, use_tls, insecure) as sock:
        req = build_request(host, path)
        if verbose:
            print("=== Outbound Request ===")
            print(req.decode("ascii", errors="replace"))
        sock.sendall(req)

        first = sock.recv(BUF_SIZE)
        if not first:
            raise IOError("No response received")
        header_bytes, body_first = split_headers_body(first)
        status_line, headers = parse_headers(header_bytes)

        if verbose:
            print("=== Inbound Status/Headers ===")
            print(header_bytes.decode("iso-8859-1", errors="replace"))

        if not status_line.startswith("HTTP/"):
            raise IOError(f"Bad status line: {status_line!r}")
        parts = status_line.split()
        status_code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0

        te = headers.get("transfer-encoding")
        cl = headers.get("content-length")

        if te and "chunked" in te.lower():
            body = decode_chunked(body_first, sock)
        elif cl is not None:
            try:
                expected = int(cl)
            except ValueError:
                expected = None
            if expected is None:
                body = body_first + read_until_close(sock)
            else:
                need = expected - len(body_first)
                body_rest = b"" if need <= 0 else read_exact(sock, need)
                body = body_first + body_rest
        else:
            body = body_first + read_until_close(sock)

    with open(out_path, "wb") as f:
        f.write(body)
    
    return status_code, headers

#main function
def main():
    args = parse_args()
    url = args.url
    out_path = args.output

    status, headers = fetch_once(url, out_path, verbose=args.verbose, insecure=args.insecure)
    
    if args.follow and status in (301, 302, 303, 307, 308) and "location" in headers:
        loc = headers["location"]
        if args.verbose:
            print(f"Following redirect to {loc}")
        status, headers = fetch_once(loc, out_path, verbose=args.verbose, insecure=args.insecure)
    
    if args.verbose:
        print(f"Saved to: {out_path}")
        print(f"Final status: {status}")

if __name__ == "__main__":
    main()