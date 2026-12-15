"""Start the Streamlit server and exercise the endpoints used by users and Kubernetes."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

APP = Path(__file__).resolve().parents[1] / "src/ui/main.py"


def test_streamlit_server(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    with (tmp_path / "streamlit.log").open("w+") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(APP),
                "--server.headless=true",
                "--server.address=127.0.0.1",
                f"--server.port={port}",
            ],
            env={**os.environ, "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=1) as client:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline and process.poll() is None:
                    try:
                        health = client.get("/_stcore/health")
                    except httpx.RequestError:
                        time.sleep(0.1)
                        continue
                    assert health.status_code == 200 and health.text == "ok"
                    break
                else:
                    log.seek(0)
                    raise AssertionError(f"Streamlit failed to start: {log.read()}")

                page = client.get("/")
                assert page.status_code == 200
                assert "text/html" in page.headers["Content-Type"]
                assert "streamlit" in page.text.lower()
        finally:
            process.terminate()
            process.wait(timeout=10)
