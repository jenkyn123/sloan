"""开发期界面自检：用 Chrome DevTools Protocol 走一遍关键流程并截图。

不属于产品代码，只是让改动后能快速目视验证（含手机尺寸模拟）。
用法：先启动服务（python run.py），再运行：
    python tools/ui_check.py
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request

import websocket
from PIL import Image, ImageDraw

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]
BASE = "http://127.0.0.1:8000"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = os.path.join(ROOT, "data")
PORT = 9333


def chrome_path():
    for p in CHROME_CANDIDATES:
        if os.path.exists(p):
            return p
    raise SystemExit("未找到 Chrome / Edge")


def make_sample_image(path):
    img = Image.new("RGB", (900, 700), "white")
    d = ImageDraw.Draw(img)
    for i in range(8):
        d.line((60, 90 + i * 60, 840, 90 + i * 60), fill="#e6e6e6", width=2)
    d.text((60, 50), "Chapter 5  MOS Amplifier  (mock sample)", fill="black")
    img.save(path)
    return path


class Cdp:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=30)
        self.i = 0

    def send(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.i:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def shot(self, name, full=False):
        res = self.send("Page.captureScreenshot", format="png",
                        captureBeyondViewport=full)
        path = os.path.join(SHOT, name)
        with open(path, "wb") as f:
            f.write(base64.b64decode(res["data"]))
        print("  saved", name)

    def close(self):
        self.ws.close()


def main():
    os.makedirs(SHOT, exist_ok=True)
    img = make_sample_image(os.path.join(SHOT, "sample_shot.png"))

    proc = subprocess.Popen(
        [chrome_path(), "--headless=new", "--disable-gpu", "--hide-scrollbars",
         f"--remote-debugging-port={PORT}", "--no-proxy-server",
         "--window-size=1280,960", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(3)
    try:
        targets = json.load(urllib.request.urlopen(
            f"http://127.0.0.1:{PORT}/json/list", timeout=10))
        page = next(t for t in targets if t["type"] == "page")
        cdp = Cdp(page["webSocketDebuggerUrl"])
        cdp.send("Page.enable")
        cdp.send("DOM.enable")

        # ---------- 桌面：走完整识别流程 ----------
        print("desktop / capture")
        cdp.send("Emulation.setDeviceMetricsOverride",
                 width=1180, height=900, deviceScaleFactor=1, mobile=False)
        cdp.send("Page.navigate", url=BASE + "/#capture")
        time.sleep(2.2)
        root = cdp.send("DOM.getDocument")["root"]["nodeId"]
        node = cdp.send("DOM.querySelector", nodeId=root, selector="#fileInput")["nodeId"]
        cdp.send("DOM.setFileInputFiles", files=[img], nodeId=node)
        time.sleep(1.2)
        cdp.send("Runtime.evaluate",
                 expression="document.getElementById('btnRecognize').click()")
        time.sleep(2.5)
        cdp.shot("ui_upload.png", full=True)

        for view in ("notes", "todos", "schedule", "cards"):
            cdp.send("Page.navigate", url=f"{BASE}/#{view}")
            time.sleep(1.6)
            cdp.shot(f"ui_{view}.png")

        # ---------- 手机尺寸 ----------
        print("mobile 390x844")
        cdp.send("Emulation.setDeviceMetricsOverride",
                 width=390, height=844, deviceScaleFactor=2, mobile=True)
        for view in ("capture", "todos", "schedule"):
            cdp.send("Page.navigate", url=f"{BASE}/#{view}")
            time.sleep(1.8)
            cdp.shot(f"m_{view}.png")

        # 横向溢出检查
        cdp.send("Page.navigate", url=BASE + "/#todos")
        time.sleep(1.5)
        res = cdp.send("Runtime.evaluate", expression=(
            "JSON.stringify({scrollW: document.documentElement.scrollWidth,"
            " innerW: window.innerWidth})"))
        print("overflow check:", res.get("result", {}).get("value"))

        cdp.close()
    finally:
        proc.terminate()


if __name__ == "__main__":
    sys.exit(main())
