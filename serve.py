#!/usr/bin/env python3
"""Serve the game locally:  python3 serve.py [port]

Same as `python3 -m http.server`, but tells the browser never to keep old
copies. Otherwise it can mix a cached module with newer ones, and the game
breaks in odd ways.
"""
import functools
import http.server
import pathlib
import sys


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()


Handler.extensions_map = {**Handler.extensions_map, '.js': 'text/javascript'}

if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8742
    root = str(pathlib.Path(__file__).resolve().parent)
    handler = functools.partial(Handler, directory=root)
    with http.server.ThreadingHTTPServer(('127.0.0.1', port), handler) as server:
        print(f'Liminal Hospital: http://localhost:{port}/   (Ctrl+C to stop)', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()
