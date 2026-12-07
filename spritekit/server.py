"""The local web frontend: static files from web/ and a JSON API over service.Service. Bound to 127.0.0.1 only: it
reads and writes files on this machine for whoever can reach it."""
import json
import mimetypes
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .service import Service

WEB = Path(__file__).parent / "web"


def make_handler(svc):
    lock = threading.Lock()  # one call at a time on the project's files

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # quiet: the API is polled
            pass

        def _send(self, code, body, ctype="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def _api(self, name, q, body):
            a = lambda k, d=None: body.get(k, q.get(k, [d])[0] if k in q else d)  # noqa: E731
            if name == "info":
                return svc.info()
            if name == "rev":
                return {"rev": svc.rev()}
            if name == "actions":
                return svc.actions()
            if name == "frames":
                return svc.frames(a("key"), a("slot"))
            if name == "reference":
                return svc.reference(a("key"), a("slot"))
            if name == "frame":
                return {"rev": svc.set_frame(a("key"), a("slot"), a("step"), a("frame"))}
            if name == "nudge":
                return {"rev": svc.nudge(a("key"), a("slot"), a("dx"), a("dy"), a("step"))}
            if name == "clear":
                return {"rev": svc.clear(a("key"), a("slot"))}
            if name == "copy":
                return {"rev": svc.copy(a("key"), a("slot"), a("to_key"), a("to_slot"), bool(a("mirror")))}
            if name == "meta":
                return {"rev": svc.set_meta(**body)}
            if name == "check":
                return svc.check()
            if name == "build":
                return svc.build()
            if name == "install":
                return svc.install()
            if name == "play":
                return svc.play()
            if name == "import_dw3_sprites":
                return {"report": svc.import_dw3_sprites(a("path"))}
            if name == "import_pack":
                return {"report": svc.import_pack(a("path"))}
            if name == "import_aseprite":
                anchor = a("anchor")
                if isinstance(anchor, str) and anchor.strip():
                    anchor = tuple(int(v) for v in anchor.split(","))
                return {"report": svc.import_aseprite(a("key"), a("path"), anchor or None)}
            raise KeyError(name)

        def _route(self, method):
            u = urlparse(self.path)
            try:
                if u.path.startswith("/api/"):
                    body = self._body() if method == "POST" else {}
                    name = u.path[5:]
                    if name == "preview.png":
                        q = parse_qs(u.query)
                        key, slot = q.get("key", [None])[0], q.get("slot", [None])[0]
                        with lock:
                            png = svc.preview_png(key, slot)
                        return self._send(200, png, "image/png")
                    with lock:
                        out = self._api(name, parse_qs(u.query), body)
                    return self._send(200, out)
                name = "index.html" if u.path in ("", "/") else u.path.lstrip("/")
                f = (WEB / name).resolve()
                if WEB.resolve() not in f.parents or not f.is_file():
                    return self._send(404, {"error": "not found"})
                return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            except KeyError as e:
                return self._send(404, {"error": f"no such call: {e}"})
            except (ValueError, FileNotFoundError, StopIteration) as e:
                return self._send(400, {"error": str(e) or type(e).__name__})
            except Exception as e:  # noqa: BLE001 - shown to the artist, logged for us
                traceback.print_exc()
                return self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def do_GET(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")

    return Handler


def serve(root, port=8765, open_browser=True):
    svc = Service(root)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(svc))
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"dw3-sprite-kit: {svc.project.data['name']} at {url} (Ctrl+C stops)")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
