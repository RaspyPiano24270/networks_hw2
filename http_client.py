#!/usr/bin/env python3

"""
HTTP/HTTPS Client Implementation

This module implements a minimal HTTP/HTTPS client that can:
- Download files from HTTP and HTTPS URLs
- Follow a single redirect (3xx status codes)
- Support both secure (TLS/SSL) and insecure connections
- Handle chunked transfer encoding and content-length responses
- Provide verbose output for debugging

How to run:
    open Linux terminal
    navigate to the directory containing http_client.py
    run these commands in order:
        chmod +x http_client.py
        ./http_client.py -u <URL> -o <output file name> -v:
    you'll know it works if you see a .txt file downloaded to your directory
"""

# Standard library imports for argument parsing, networking, SSL, and URL handling
import argparse
import socket
import ssl
from urllib.parse import urlparse

# Protocol constants
CRLF = "\r\n"          # HTTP line ending (Carriage Return + Line Feed)
BUF_SIZE = 65536       # Buffer size for socket operations (64KB)

# ============================================================================
# COMMAND LINE ARGUMENT PARSING
# ============================================================================

def parse_args():
    """
    Parse and validate command line arguments for the HTTP client.
    
    This function sets up the argument parser with all supported options:
    - URL: Required target URL (must be HTTP or HTTPS)
    - Output: Required file path where downloaded content will be saved
    - Verbose: Optional flag to show detailed request/response information
    - Insecure: Optional flag to skip SSL certificate verification (for testing)
    - Follow: Optional flag to follow a single HTTP redirect
    
    Returns:
        argparse.Namespace: Parsed arguments object containing all user options
    """
    p = argparse.ArgumentParser(description="Minimal HTTP/HTTPS client.")
    p.add_argument("-u", "--url", required=True, help="URL to download (http:// or https://)")
    p.add_argument("-o", "--output", required=True, help="Output file path")
    p.add_argument("-v", "--verbose", action="store_true", help="Print request/response headers")
    p.add_argument("--insecure", action="store_true", help="Skip TLS certificate verification (HTTPS)")
    p.add_argument("--follow", action="store_true", help="Follow a single redirect (3xx with location)")
    return p.parse_args()

# ============================================================================
# HTTP REQUEST CONSTRUCTION
# ============================================================================

def build_request(host, path, user_agent="CSCI4406-HTTP-Client/1.0"):
    """
    Construct a properly formatted HTTP/1.0 GET request.
    
    This function builds a complete HTTP request following RFC standards:
    - Uses HTTP/1.0 for simplicity (no persistent connections)
    - Includes required Host header for virtual hosting support
    - Sets User-Agent to identify our client
    - Accepts all content types with Accept: */*
    - Requests connection closure after response
    - Terminates with blank line as required by HTTP protocol
    
    Args:
        host (str): Target hostname (e.g., "www.example.com")
        path (str): URL path including query string (e.g., "/index.html?q=test")
        user_agent (str): User-Agent string to identify the client
        
    Returns:
        bytes: Complete HTTP request encoded as ASCII bytes, ready to send
    """
    lines = [
        f"GET {path} HTTP/1.0",      # Request line: method, path, HTTP version
        f"Host: {host}",             # Host header (required for HTTP/1.1, good practice for 1.0)
        f"User-Agent: {user_agent}", # Client identification
        "Accept: */*",               # Accept any content type
        "Connection: close",         # Close connection after response (HTTP/1.0 default)
        "",                          # Empty line before body (no body for GET)
        ""                           # Additional empty line to ensure proper termination
    ]
    return CRLF.join(lines).encode("ascii")

# ============================================================================
# NETWORK CONNECTION MANAGEMENT
# ============================================================================

def connect(host, port, use_tls, insecure):
    """
    Establish a TCP connection to the target server, optionally with TLS encryption.
    
    This function handles both HTTP (plain TCP) and HTTPS (TLS-encrypted TCP) connections:
    - Creates a standard TCP socket connection to the specified host and port
    - For HTTPS, wraps the socket with SSL/TLS encryption
    - Supports insecure mode that skips certificate verification (for testing only)
    - Uses proper SSL context configuration for security
    
    Args:
        host (str): Target hostname to connect to
        port (int): Target port number (typically 80 for HTTP, 443 for HTTPS)
        use_tls (bool): Whether to use TLS/SSL encryption (True for HTTPS)
        insecure (bool): Whether to skip SSL certificate verification
        
    Returns:
        socket.socket: Connected socket object (plain or SSL-wrapped)
        
    Raises:
        socket.error: If connection fails
        ssl.SSLError: If TLS handshake fails
    """
    # Create basic TCP connection to the target server
    sock = socket.create_connection((host, port))
    
    if use_tls:
        if insecure:
            # Insecure mode: disable certificate verification (TESTING ONLY)
            # This allows connections to servers with self-signed or invalid certificates
            ctx = ssl.create_default_context()
            ctx.check_hostname = False        # Don't verify hostname matches certificate
            ctx.verify_mode = ssl.CERT_NONE   # Don't verify certificate chain
        else:
            # Secure mode: use default SSL context with full certificate verification
            ctx = ssl.create_default_context()
        
        # Wrap the plain socket with SSL/TLS encryption
        sock = ctx.wrap_socket(sock, server_hostname=host)
    
    return sock

# ============================================================================
# HTTP RESPONSE PARSING UTILITIES
# ============================================================================

def read_until_close(sock):
    """
    Read all available data from a socket until the connection is closed.
    
    This function is used when the server doesn't specify content-length
    and isn't using chunked encoding. It reads data in chunks until the
    server closes the connection, indicating end of response.
    
    Args:
        sock (socket.socket): Connected socket to read from
        
    Returns:
        bytes: All data received from the socket
    """
    chunks = []
    while True:
        data = sock.recv(BUF_SIZE)
        if not data:  # Empty data indicates connection closed
            break
        chunks.append(data)
    return b"".join(chunks)

def split_headers_body(raw):
    """
    Split raw HTTP response into headers and body sections.
    
    HTTP responses have headers and body separated by a blank line (CRLF CRLF).
    This function handles both standard (\r\n\r\n) and Unix-style (\n\n) separators.
    
    Args:
        raw (bytes): Raw HTTP response data
        
    Returns:
        tuple: (header_bytes, body_bytes) - headers and body as separate byte strings
    """
    # Try standard HTTP line endings first (\r\n\r\n)
    sep = b"\r\n\r\n"
    i = raw.find(sep)
    
    if i == -1:
        # Fall back to Unix-style line endings (\n\n)
        sep = b"\n\n"
        i = raw.find(sep)
        if i == -1:
            # No separator found - treat entire response as headers
            return raw, b""
    
    return raw[:i], raw[i+len(sep):]

def parse_headers(header_bytes):
    """
    Parse HTTP response headers into status line and header dictionary.
    
    Converts raw header bytes into structured data:
    - Extracts the status line (first line with HTTP version, status code, reason)
    - Parses individual headers into a case-insensitive dictionary
    - Handles header continuation and proper encoding
    
    Args:
        header_bytes (bytes): Raw header section from HTTP response
        
    Returns:
        tuple: (status_line, headers_dict)
            - status_line (str): First line of response (e.g., "HTTP/1.1 200 OK")
            - headers_dict (dict): Case-insensitive header names to values
    """
    # Decode headers using ISO-8859-1 (HTTP standard encoding for headers)
    header_text = header_bytes.decode("iso-8859-1")
    lines = header_text.splitlines()
    
    # First line is the status line (HTTP/1.1 200 OK)
    status_line = lines[0] if lines else ""
    
    # Parse remaining lines as headers (Name: Value)
    headers = {}
    for line in lines[1:]:
        if ": " in line:
            k, v = line.split(":", 1)  # Split on first colon only
            headers[k.strip().lower()] = v.strip()  # Case-insensitive keys
    
    return status_line, headers

def read_exact(sock, n):
    """
    Read exactly n bytes from a socket, blocking until all bytes are received.
    
    Unlike sock.recv(), which may return fewer bytes than requested,
    this function ensures exactly the specified number of bytes are read.
    Used when Content-Length specifies exact response body size.
    
    Args:
        sock (socket.socket): Connected socket to read from
        n (int): Exact number of bytes to read
        
    Returns:
        bytes: Exactly n bytes of data, or fewer if connection closes early
    """
    buf = bytearray()
    while len(buf) < n:
        # Read remaining bytes, up to buffer size limit
        chunk = sock.recv(min(BUF_SIZE, n - len(buf)))
        if not chunk:  # Connection closed before getting all bytes
            break
        buf.extend(chunk)
    return bytes(buf)

# ============================================================================
# CHUNKED TRANSFER ENCODING DECODER
# ============================================================================

def decode_chunked(body_first, sock):
    """
    Decode HTTP response body using chunked transfer encoding.
    
    Chunked encoding allows servers to send response bodies of unknown length
    by breaking the response into chunks, each prefixed with its size in hex.
    Format: [size in hex]\r\n[data]\r\n[size in hex]\r\n[data]\r\n...0\r\n\r\n
    
    This function:
    1. Reads chunk size lines (hexadecimal numbers)
    2. Reads the corresponding amount of chunk data
    3. Continues until a zero-size chunk indicates end of response
    4. Handles trailing headers (though we ignore them)
    
    Args:
        body_first (bytes): Initial body data already received
        sock (socket.socket): Connected socket to read remaining data
        
    Returns:
        bytes: Complete decoded response body
        
    Raises:
        IOError: If chunk format is invalid or connection closes unexpectedly
    """
    data = body_first  # Buffer containing data being processed
    out = bytearray()  # Accumulator for final decoded body

    def need(n):
        """Helper function to ensure we have at least n bytes in the buffer."""
        nonlocal data
        while len(data) < n:
            chunk = sock.recv(BUF_SIZE)
            if not chunk:
                break
            data += chunk
    
    while True:
        # Read chunk size line (hex number followed by \r\n)
        while b"\r\n" not in data:
            more = sock.recv(BUF_SIZE)
            if not more:
                raise IOError("Unexpected EOF while reading chunk size")
            data += more
        
        # Extract size line and remaining data
        line, _, rest = data.partition(b"\r\n")
        data = rest
        
        # Parse chunk size (hex format, ignore extensions after semicolon)
        size_str = line.split(b";", 1)[0]  # Remove chunk extensions if present
        try:
            size = int(size_str, 16)  # Convert hex string to integer
        except ValueError:
            raise IOError(f"Bad chunk size: {line!r}")
        
        # Size 0 indicates end of chunks
        if size == 0:
            # Skip trailing headers (we don't process them)
            need(2)  # Ensure we have at least 2 bytes for potential \r\n
            if data.startswith(b"\r\r\n"):
                data = data[2:]
            else:
                # Read until we find the final \r\n\r\n sequence
                while b"\r\n\r\n" not in data:
                    more = sock.recv(BUF_SIZE)
                    if not more:
                        break
                    data += more
                if b"\r\n\r\n" in data:
                    data = data.split(b"\r\n\r\n", 1)[1]
            break
        
        # Read chunk data of specified size
        need(size)
        out += data[:size]
        data = data[size:]
        
        # Read trailing \r\n after chunk data
        need(2)
        if not data.startswith(b"\r\n"):
            while not data.startswith(b"\r\n"):
                more = sock.recv(BUF_SIZE)
                if not more:
                    break
                data += more
        data = data[2:]  # Skip the \r\n
    
    return bytes(out)

# ============================================================================
# CORE HTTP FETCH IMPLEMENTATION
# ============================================================================

def fetch_once(url, out_path, verbose=False, insecure=False):
    """
    Perform a single HTTP/HTTPS request and save the response body to a file.
    
    This is the main HTTP client logic that:
    1. Parses the URL to extract connection details
    2. Establishes a connection (with optional TLS)
    3. Sends an HTTP request
    4. Receives and parses the HTTP response
    5. Handles different response body encoding methods
    6. Saves the response body to the specified file
    
    Args:
        url (str): Target URL to fetch (http:// or https://)
        out_path (str): Local file path where response body will be saved
        verbose (bool): Whether to print request/response details
        insecure (bool): Whether to skip SSL certificate verification
        
    Returns:
        tuple: (status_code, headers_dict)
            - status_code (int): HTTP status code from response
            - headers_dict (dict): Response headers as case-insensitive dictionary
            
    Raises:
        ValueError: If URL scheme is not http or https
        IOError: If network communication fails
        socket.error: If connection cannot be established
    """
    # ========== URL PARSING AND VALIDATION ==========
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// or https:// URLs are supported")
    
    # Extract connection parameters from URL
    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)  # Default ports
    path = parsed.path or "/"  # Default to root path
    if parsed.query:
        path += "?" + parsed.query  # Append query string if present

    use_tls = (parsed.scheme == "https")

    # ========== CONNECTION AND REQUEST ==========
    with connect(host, port, use_tls, insecure) as sock:
        # Build and send HTTP request
        req = build_request(host, path)
        if verbose:
            print("=== Outbound Request ===")
            print(req.decode("ascii", errors="replace"))
        sock.sendall(req)

        # ========== RESPONSE RECEPTION ==========
        # Read initial response data (should contain at least headers)
        first = sock.recv(BUF_SIZE)
        if not first:
            raise IOError("No response received")
        
        # Split response into headers and initial body data
        header_bytes, body_first = split_headers_body(first)
        status_line, headers = parse_headers(header_bytes)

        if verbose:
            print("=== Inbound Status/Headers ===")
            print(header_bytes.decode("iso-8859-1", errors="replace"))

        # ========== STATUS CODE EXTRACTION ==========
        if not status_line.startswith("HTTP/"):
            raise IOError(f"Bad status line: {status_line!r}")
        parts = status_line.split()
        status_code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0

        # ========== RESPONSE BODY HANDLING ==========
        # Determine how to read the response body based on headers
        te = headers.get("transfer-encoding")  # Transfer-Encoding header
        cl = headers.get("content-length")     # Content-Length header

        if te and "chunked" in te.lower():
            # Method 1: Chunked transfer encoding
            # Body is sent in chunks with size indicators
            body = decode_chunked(body_first, sock)
            
        elif cl is not None:
            # Method 2: Content-Length specified
            # Read exact number of bytes as specified by server
            try:
                expected = int(cl)
            except ValueError:
                expected = None
                
            if expected is None:
                # Invalid Content-Length, read until connection closes
                body = body_first + read_until_close(sock)
            else:
                # Read exactly the specified number of bytes
                need = expected - len(body_first)
                body_rest = b"" if need <= 0 else read_exact(sock, need)
                body = body_first + body_rest
                
        else:
            # Method 3: No Content-Length or Transfer-Encoding
            # Read until server closes connection (HTTP/1.0 behavior)
            body = body_first + read_until_close(sock)

        # ========== FILE OUTPUT ==========
        # Write the complete response body to the specified file
        # Using binary mode to preserve exact bytes (important for images, etc.)
        with open(out_path, "wb") as f:
            f.write(body)
    
    return status_code, headers

# ============================================================================
# MAIN APPLICATION LOGIC
# ============================================================================

def main():
    """
    Main application entry point that orchestrates the HTTP client operation.
    
    This function:
    1. Parses command line arguments to get user preferences
    2. Makes the initial HTTP request to the specified URL
    3. Optionally follows a single redirect if requested and applicable
    4. Provides feedback to the user about the operation results
    
    The redirect logic handles standard HTTP redirect status codes:
    - 301: Moved Permanently
    - 302: Found (temporary redirect)
    - 303: See Other
    - 307: Temporary Redirect
    - 308: Permanent Redirect
    
    Note: This implementation only follows ONE redirect to prevent infinite loops.
    Production HTTP clients typically implement recursive redirect following with
    a maximum depth limit (usually 5-10 redirects).
    """
    # ========== INITIALIZATION ==========
    args = parse_args()
    url = args.url
    out_path = args.output

    # ========== INITIAL REQUEST ==========
    # Perform the primary HTTP request to the user-specified URL
    status, headers = fetch_once(url, out_path, verbose=args.verbose, insecure=args.insecure)
    
    # ========== REDIRECT HANDLING ==========
    # Check if we should follow redirects and if this response is a redirect
    if args.follow and status in (301, 302, 303, 307, 308) and "location" in headers:
        loc = headers["location"]  # Extract redirect destination URL
        if args.verbose:
            print(f"Following redirect to {loc}")
        
        # Make a second request to the redirect destination
        # This overwrites the original file with content from the final destination
        status, headers = fetch_once(loc, out_path, verbose=args.verbose, insecure=args.insecure)
    
    if args.verbose:
        print(f"Saved to: {out_path}")
        print(f"Final status: {status}")

if __name__ == "__main__":
    main()