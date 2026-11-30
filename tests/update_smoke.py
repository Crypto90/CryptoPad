"""A built CryptoPad updates itself from a fake release (run by CI on each system).

    python tests/update_smoke.py <built program or CryptoPad.app> <release file>

Copies the build into a folder of its own, serves the release file as version 9.9.9 with its
SHA-256 sum, starts the copy, presses "Update now" through the panel's API and waits until the new
copy runs (it logs "Updated.") and the old one is gone.
"""

import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

PORT = 5391


def get(path, token=None, body=None):
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **({"X-CryptoPad": token} if token else {})})
    with urllib.request.urlopen(request, timeout=5) as r:
        return r.read()


def wait(what, check, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if check():
                print("ok:", what, flush=True)
                return
        except OSError:
            pass
        time.sleep(0.5)
    raise SystemExit("timed out: " + what)


def main():
    built, asset = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    work = tempfile.mkdtemp(prefix="cryptopad-update-")
    install = os.path.join(work, "install")
    feed = os.path.join(work, "feed")
    os.makedirs(install)
    os.makedirs(feed)
    if built.endswith(".app"):
        target = os.path.join(install, "CryptoPad.app")
        subprocess.run(["ditto", built, target], check=True)
        program = os.path.join(target, "Contents", "MacOS", "CryptoPad")
    else:
        target = os.path.join(install, os.path.basename(built))
        shutil.copy2(built, target)
        program = target
    name = os.path.basename(asset)
    shutil.copy2(asset, os.path.join(feed, name))
    with open(asset, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    with open(os.path.join(feed, "SHA256SUMS.txt"), "w") as f:
        f.write(f"{digest}  {name}\n")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=feed, **kw)

        def log_message(self, *a):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"
    with open(os.path.join(feed, "latest.json"), "w") as f:
        json.dump({"tag_name": "v9.9.9", "body": "Smoke test.", "html_url": base, "draft": False, "prerelease": False,
                   "assets": [{"name": name, "size": os.path.getsize(asset), "browser_download_url": base + name},
                              {"name": "SHA256SUMS.txt", "size": 100, "browser_download_url": base + "SHA256SUMS.txt"}]}, f)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    env = {**os.environ, "CRYPTOPAD_DATA": os.path.join(work, "data"), "CRYPTOPAD_UPDATE_FEED": base + "latest.json"}
    subprocess.Popen([program, "--no-window", "--no-input", "--port", str(PORT)], env=env)
    wait("the copy found 9.9.9", lambda: (json.loads(get("/api/state"))["update"] or {}).get("release", {}) and
         json.loads(get("/api/state"))["update"]["release"]["version"] == "9.9.9")
    token = re.search(rb'cryptopad-token" content="([^"]+)"', get("/app")).group(1).decode()
    print(get("/api/update/install", token, {}).decode(), flush=True)
    wait("the new copy runs", lambda: any("Updated." in line["text"] for line in json.loads(get("/api/log"))))
    old = target[:-4] + ".old.app" if target.endswith(".app") else os.path.splitext(target)[0] + ".old" + os.path.splitext(target)[1]
    wait("the old copy is gone", lambda: not os.path.exists(old), 30)
    assert os.path.exists(target), "the program is missing"
    token = re.search(rb'cryptopad-token" content="([^"]+)"', get("/app")).group(1).decode()
    try:
        get("/api/quit", token, {})
    except OSError:
        pass
    print("update smoke test passed", flush=True)


if __name__ == "__main__":
    main()
