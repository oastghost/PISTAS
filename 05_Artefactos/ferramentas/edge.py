"""Small DevTools driver for headless Microsoft Edge: open pages, screenshots and PDFs."""
import base64, json, subprocess, tempfile, time, urllib.request
from websockets.sync.client import connect
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

class Edge:
    def __init__(self, port=9341, width=1600, height=1000):
        self.prof = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.proc = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={self.prof.name}",
            "--allow-file-access-from-files", "--ignore-certificate-errors", "--hide-scrollbars", f"--window-size={width},{height}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json")); break
            except Exception: time.sleep(0.2)
        page = [t for t in tabs if t["type"] == "page"][0]
        self.ws = connect(page["webSocketDebuggerUrl"], max_size=None); self.n = 0
        self.send("Page.enable"); self.send("Runtime.enable")
    def send(self, method, **params):
        self.n += 1; self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv(timeout=60))
            if m.get("id") == self.n:
                assert "error" not in m, m["error"]; return m["result"]
    def js(self, expr):
        r = self.send("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        assert "exceptionDetails" not in r, r["exceptionDetails"]; return r["result"].get("value")
    def goto(self, url, ready="document.readyState==='complete'", timeout=30):
        self.send("Page.navigate", url=url); self.wait(ready, timeout)
    def wait(self, expr, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.js(expr): return
            except Exception: pass
            time.sleep(0.2)
        raise TimeoutError(expr)
    def viewport(self, w, h, scale=1.0):
        self.send("Emulation.setDeviceMetricsOverride", width=int(w), height=int(h), deviceScaleFactor=scale, mobile=False)
    def shot(self, path, full=False):
        r = self.send("Page.captureScreenshot", format="png", captureBeyondViewport=full)
        open(path, "wb").write(base64.b64decode(r["data"]))
    def pdf(self, path, **opts):
        r = self.send("Page.printToPDF", printBackground=True, preferCSSPageSize=True, **opts)
        open(path, "wb").write(base64.b64decode(r["data"]))
    def close(self):
        # kill() alone leaves Edge's child processes holding the debugging port: end the whole tree.
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True)
