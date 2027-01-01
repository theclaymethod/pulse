"""Serves the Wet Asphalt street without its controls, for `bin/pulse capture`.

usage: python3 -I launch/relic/asphalt.py [PORT]
       bin/pulse capture vengeance http://127.0.0.1:PORT/examples/asphalt/ 840 --target landscape \
           -o .scratch/relic/asphalt/open.mp4
VENGEANCE names the scene checkout. `vengeance` is the capture kind that steps a plain requestAnimationFrame scene.
"""
import functools
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(os.environ.get("VENGEANCE", Path.home() / "dev/moonshots/vengeance"))
# A Mac with Reduce Motion on would open the street paused, so the capture says no to that one query.
BARE = (b"<style>main,output,details{display:none!important}</style>"
        b"<script>{const m=matchMedia.bind(window);window.matchMedia=q=>m(q.includes('reduced-motion')?'not all':q)}</script>")


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".wasm": "application/wasm"}

    def do_GET(self):
        if self.path.split("?")[0] != "/examples/asphalt/":
            return super().do_GET()
        body = (ROOT / "examples/asphalt/index.html").read_bytes() + BARE
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


port = int(sys.argv[1]) if len(sys.argv) > 1 else 17907
ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(ROOT))).serve_forever()
