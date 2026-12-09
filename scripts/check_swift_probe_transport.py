"""Run a compiled LinkProbeChecks against controlled invalid HTTP responses (Mac only)."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
import threading

PROTOCOL = 'photo-lab-link-probe-v1'


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def send(self, body, status=200, headers=None):
        self.send_response(status)
        self.send_header('Content-Length', str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/probe/ping':
            if self.server.scenario == 'redirect':
                self.send(b'', 307, {'Location': '/redirect-target'})
            else:
                protocol = 'wrong' if self.server.scenario == 'protocol' else PROTOCOL
                self.send(json.dumps({'protocol': protocol}).encode())
        elif self.path.startswith('/probe/download?size='):
            self.server.downloads += 1
            n = int(self.path.split('=')[-1]); body = b'x' * n
            digest = hashlib.sha256(body).hexdigest()
            if self.server.downloads > 1:  # Warmup valid; fail after one validated trial.
                digest = '0' * 64
            self.send(body, headers={'X-Probe-Protocol': PROTOCOL, 'X-Payload-SHA256': digest})
        else:
            self.server.redirect_followed = True
            self.send(b'{}', 404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        self.send(json.dumps({'protocol': PROTOCOL, 'received_bytes': len(body),
                              'sha256': hashlib.sha256(body).hexdigest()}).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('client', type=Path, help='compiled ios/LinkProbeChecks.swift executable')
    args = parser.parse_args()
    for scenario in ('protocol', 'redirect', 'hash'):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.scenario = scenario; server.downloads = 0; server.redirect_followed = False
        worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / 'result.json'
                result = subprocess.run([str(args.client.resolve()), f'http://127.0.0.1:{server.server_port}',
                                         str(output), 'ERROR'], capture_output=True, text=True, timeout=30)
                if result.returncode:
                    raise RuntimeError(result.stdout + result.stderr)
                data = json.loads(output.read_text())
                assert data['status'] == 'ERROR' and data['directions'] is None
                assert data['http_ping_median_ms'] is None
                assert not server.redirect_followed
                assert len(data['trials']) == (1 if scenario == 'hash' else 0)
                print(f'PASS {scenario}: rejected, no estimates, validated partial evidence retained')
        finally:
            server.shutdown(); server.server_close(); worker.join()


if __name__ == '__main__':
    main()
