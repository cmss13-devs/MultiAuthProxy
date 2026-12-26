"""Run after dotnet publish. No real accounts or external servers required."""

import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
USER = str(uuid4())
PROFILE = {"userId": USER, "userName": "TestMarine"}
removed_requests = []


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path)
        provider = path.path.split("/")[1]
        if provider == "removed":
            removed_requests.append(path.path)
        body = json.dumps(PROFILE).encode()
        if path.path.endswith("/hasJoined"):
            query = parse_qs(path.query)
            challenge = query["hash"][0]
            if provider == "cm" and challenge == "timeout":
                time.sleep(1.5)
                return
            expected = "stock" if challenge == "timeout" else challenge
            valid = provider == expected or provider == "wrong"
            body = json.dumps(
                {
                    "isValid": valid,
                    "userData": dict(PROFILE, userId=str(uuid4()))
                    if provider == "wrong"
                    else PROFILE,
                    "connectionData": {"hwids": [], "trust": 1},
                }
            ).encode()
        elif provider == "cm":
            body = b"<html>CM portal</html>"
        elif provider == "wrong":
            body = json.dumps({"userName": "Other", "userId": str(uuid4())}).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            # The winning provider cancels the other in-flight requests.
            pass


def check(binary):
    config = json.loads((ROOT / "authServers.docker.json").read_text())
    assert (
        config["AuthServers"] == json.loads((ROOT / "authServers.json").read_text())["AuthServers"]
    )
    assert config["AuthServers"].count("https://db.cm-ss13.com/api/ss14auth/") == 1
    assert config["Listen"] == "http://0.0.0.0:9119"
    with (
        tempfile.TemporaryDirectory() as tmp,
        ThreadingHTTPServer(("127.0.0.1", 0), Provider) as api,
    ):
        threading.Thread(target=api.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{api.server_port}/"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            proxy = f"http://127.0.0.1:{sock.getsockname()[1]}"
        config.update(
            Listen=proxy,
            StorePath="store.json",
            TimeoutMs=600,
            AuthServers=[base + "wrong", base + "cm", base + "stock"],
        )
        Path(tmp, "authServers.json").write_text(json.dumps(config))
        Path(tmp, "store.json").write_text(
            json.dumps(
                [{**PROFILE, "server": base + "removed", "lastSeen": "2099-01-01T00:00:00Z"}]
            )
        )

        def get(route):
            with urlopen(proxy + "/api/" + route, timeout=5) as response:
                return json.load(response)

        def login(challenge):
            return get(f"session/hasJoined?hash={challenge}&userId={USER}")

        proc = subprocess.Popen(["dotnet", str(binary)], cwd=tmp, stdout=subprocess.DEVNULL)
        try:
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError("Proxy exited before tests")
                try:
                    assert get("query/userid?userid=" + USER) == PROFILE
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Proxy startup timed out")
            assert not login("invalid")["isValid"]
            assert not removed_requests
            for provider in ["stock", "cm", "timeout", "cm", "stock"]:
                reply = login(provider)
                assert reply["isValid"] and reply["userData"] == PROFILE
                assert get("query/name?name=testmarine") == PROFILE
                assert get("query/userid?userid=" + USER) == PROFILE
            print(
                "Passed Docker parity, removed provider, wrong UUID, HTML, timeout and provider switching"
            )
        finally:
            proc.terminate()
            proc.wait()
            api.shutdown()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    check(Path(sys.argv[1]).resolve())
