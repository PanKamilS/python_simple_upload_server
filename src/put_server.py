#!/usr/bin/env python3
"""Minimal HTTP server that accepts file uploads via PUT.

Standard library only. Intended for moving files between machines you
control, on a network you trust. It has no authentication and no TLS.
"""

import argparse
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

CHUNK = 64 * 1024


def safe_filename(url_path):
    """Return the file name from a request path, or None if it is unusable.

    Only the last path component is used, so a request can never write
    outside the upload directory.
    """
    name = unquote(urlsplit(url_path).path)
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    if name in ("", ".", "..") or "\x00" in name:
        return None
    return name


class PutHandler(BaseHTTPRequestHandler):
    server_version = "put_server"

    def reply(self, status, text):
        body = (text + "\n").encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def reject(self, status, text):
        # The request body has not been read, so the connection cannot be reused.
        self.close_connection = True
        self.reply(status, text)

    def do_PUT(self):
        cfg = self.server.config
        name = safe_filename(self.path)
        if name is None:
            return self.reject(HTTPStatus.BAD_REQUEST, "No usable file name in the URL.")

        length = self.headers.get("Content-Length")
        if length is None:
            return self.reject(HTTPStatus.LENGTH_REQUIRED, "Content-Length is required.")
        try:
            length = int(length)
            if length < 0:
                raise ValueError
        except ValueError:
            return self.reject(HTTPStatus.BAD_REQUEST, "Invalid Content-Length.")
        if cfg.max_size and length > cfg.max_size:
            return self.reject(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                               f"File is larger than the limit of {cfg.max_size} bytes.")

        target = os.path.join(cfg.directory, name)
        if os.path.isdir(target):
            return self.reject(HTTPStatus.CONFLICT, f"'{name}' is a directory.")
        existed = os.path.exists(target)
        if existed and not cfg.overwrite:
            return self.reject(HTTPStatus.CONFLICT,
                               f"'{name}' already exists. Start the server with --overwrite to replace files.")

        # Write to a temporary file first so an interrupted upload never
        # leaves a truncated file under the final name.
        partial = target + ".part"
        remaining = length
        try:
            with open(partial, "wb") as out:
                while remaining:
                    chunk = self.rfile.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    out.write(chunk)
                    remaining -= len(chunk)
            if remaining:
                os.remove(partial)
                self.close_connection = True
                return self.reply(HTTPStatus.BAD_REQUEST, "Upload ended before Content-Length bytes arrived.")
            os.replace(partial, target)
        except OSError as exc:
            if os.path.exists(partial):
                os.remove(partial)
            self.close_connection = True
            return self.reply(HTTPStatus.INTERNAL_SERVER_ERROR, f"Could not save the file: {exc.strerror}.")

        self.log_message("saved %s (%d bytes)", target, length)
        self.reply(HTTPStatus.OK if existed else HTTPStatus.CREATED, f"Saved '{name}' ({length} bytes).")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Minimal HTTP server that accepts file uploads via PUT.")
    parser.add_argument("-b", "--bind", default="127.0.0.1",
                        help="address to listen on (default: 127.0.0.1; use 0.0.0.0 for all interfaces)")
    parser.add_argument("-p", "--port", type=int, default=8080, help="port to listen on (default: 8080)")
    parser.add_argument("-d", "--directory", default=".", help="directory to save uploads in (default: current directory)")
    parser.add_argument("--overwrite", action="store_true", help="allow replacing existing files")
    parser.add_argument("--max-size", type=int, default=0, metavar="BYTES",
                        help="reject uploads larger than this many bytes (default: no limit)")
    return parser.parse_args(argv)


def make_server(config):
    config.directory = os.path.abspath(config.directory)
    os.makedirs(config.directory, exist_ok=True)
    server = ThreadingHTTPServer((config.bind, config.port), PutHandler)
    server.config = config
    return server


def main(argv=None):
    config = parse_args(argv)
    try:
        server = make_server(config)
    except OSError as exc:
        sys.exit(f"Cannot start the server: {exc}")
    host, port = server.server_address[:2]
    print(f"Listening on http://{host}:{port}/  saving to {config.directory}", flush=True)
    if host not in ("127.0.0.1", "::1", "localhost"):
        print("Warning: no authentication. Anyone who can reach this address can upload files.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
