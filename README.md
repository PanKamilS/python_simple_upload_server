# python_simple_upload_server

A small HTTP server that accepts file uploads via `PUT`. One file, Python
standard library only. Useful for getting a file from one machine to another
with nothing but `curl` on the sending side.

It has no authentication and no TLS. Use it on a network you trust and stop
it when the transfer is done.

## Requirements

Python 3.9 or newer. No packages to install.

## Usage

Start the server:

```sh
python3 src/put_server.py                          # 127.0.0.1:8080, saves to the current directory
python3 src/put_server.py -b 0.0.0.0 -d uploads    # all interfaces, saves to ./uploads
```

Upload a file from another terminal or machine:

```sh
curl -T report.pdf http://<address>:8080/                 # keeps the name report.pdf
curl -T report.pdf http://<address>:8080/other-name.pdf   # saves under another name
```

PowerShell:

```powershell
Invoke-WebRequest -Method Put -InFile report.pdf -Uri http://<address>:8080/report.pdf
```

Stop the server with Ctrl+C.

## Options

| Option | Default | Meaning |
|---|---|---|
| `-b`, `--bind ADDRESS` | `127.0.0.1` | Address to listen on. `0.0.0.0` listens on all interfaces. |
| `-p`, `--port PORT` | `8080` | Port to listen on. |
| `-d`, `--directory DIR` | current directory | Where uploads are saved. Created if missing. |
| `--overwrite` | off | Allow an upload to replace an existing file. |
| `--max-size BYTES` | no limit | Reject uploads larger than this. |

## Behaviour

- Only the last component of the URL path is used as the file name, so an
  upload cannot be written outside the upload directory. `/a/b/../../x.txt`
  is saved as `x.txt`.
- Percent-encoded names are decoded: `/my%20file.txt` is saved as
  `my file.txt`.
- An upload is written to `<name>.part` and renamed when complete, so an
  interrupted transfer does not leave a truncated file under the final name.
- The body is streamed to disk in chunks; file size is not limited by memory.

| Status | When |
|---|---|
| `201 Created` | File saved. |
| `200 OK` | Existing file replaced (`--overwrite`). |
| `400 Bad Request` | No usable file name in the URL, invalid `Content-Length`, or the upload ended early. |
| `409 Conflict` | The file already exists and `--overwrite` is not set, or the name is a directory. |
| `411 Length Required` | No `Content-Length` header. Chunked uploads (`curl -T -` from stdin) are not supported. |
| `413 Content Too Large` | The file exceeds `--max-size`. |

## Security

Anyone who can reach the address can write files into the upload directory,
limited only by disk space and `--max-size`. The default bind address is
`127.0.0.1` for that reason; binding to another address prints a warning.
Traffic is unencrypted. Do not expose the server to the internet.

## Tests

```sh
python3 -m unittest discover -s tests
```

## License

MIT, see `LICENSE`.
