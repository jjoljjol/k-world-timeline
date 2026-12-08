#!/usr/bin/env python3
"""PWA 설치 준비 상태 점검.

안드로이드 크롬의 '앱 설치' 안내가 뜨려면 manifest 에 192·512 PNG 아이콘이
있고, 매니페스트·서비스 워커·아이콘이 모두 200 으로 응답해야 한다.
이 테스트는 그것을 로컬 서버에서 실제 크로미움으로 확인한다.

  1. manifest.webmanifest 가 JSON 으로 읽히고 설치 필수 항목을 갖춘다.
  2. icon-192.png / icon-512.png / icon-maskable-512.png 가 200 이고 크기가 맞다.
  3. 서비스 워커가 등록·활성화되고 프리캐시 목록에 아이콘이 들어 있다.
  4. 크로미움 설치 가능성 검사(Page.getInstallabilityErrors)에 오류가 없다.
  5. 앱이 beforeinstallprompt 를 preventDefault() 로 가로채지 않는다
     (가로채면 안드로이드 크롬의 기본 '앱 설치' 안내가 뜨지 않는다).

사용법: python3 tests/pwa_test.py
"""
from __future__ import annotations

import functools
import http.server
import io
import json
import socketserver
import struct
import threading
import unittest
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Server:
    def __init__(self) -> None:
        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args, **kwargs):  # noqa: D401
                pass

        handler = functools.partial(QuietHandler, directory=str(ROOT))
        self.httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> "Server":
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}/"


def png_size(data: bytes) -> tuple[int, int]:
    """PNG 헤더에서 가로·세로를 읽는다."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("PNG 가 아닙니다")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


class PwaTests(unittest.TestCase):
    server: Server = None  # type: ignore[assignment]
    playwright = None
    browser = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.browser = cls.playwright.chromium.launch(
            headless=True,
            args=["--enable-unsafe-swiftshader"],
        )

    def setUp(self) -> None:
        self.context = self.browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
        self.page = self.context.new_page()
        self.errors: list[str] = []
        self.page.on("console", lambda msg: self.errors.append(msg.text) if msg.type == "error" else None)
        self.page.on("pageerror", lambda err: self.errors.append(str(err)))

    def tearDown(self) -> None:
        self.context.close()

    # ---------- 1. 매니페스트 ----------
    def test_manifest_declares_png_icons(self):
        res = self.page.request.get(self.server.base + "manifest.webmanifest")
        self.assertEqual(res.status, 200)
        self.assertIn("manifest", res.headers.get("content-type", ""))
        manifest = json.loads(res.text())
        for key in ("name", "short_name", "start_url", "display", "theme_color", "background_color"):
            self.assertIn(key, manifest)
        self.assertEqual(manifest["start_url"], "./")
        self.assertEqual(manifest["display"], "standalone")

        icons = {(i["src"], i.get("sizes"), i.get("type"), i.get("purpose")) for i in manifest["icons"]}
        self.assertIn(("icon-192.png", "192x192", "image/png", "any"), icons)
        self.assertIn(("icon-512.png", "512x512", "image/png", "any"), icons)
        self.assertIn(("icon-maskable-512.png", "512x512", "image/png", "maskable"), icons)

    # ---------- 2. 아이콘 파일 ----------
    def test_icons_are_served_with_right_size(self):
        expected = {
            "icon-192.png": (192, 192),
            "icon-512.png": (512, 512),
            "icon-maskable-512.png": (512, 512),
            "icon.svg": None,
        }
        for name, size in expected.items():
            res = self.page.request.get(self.server.base + name)
            self.assertEqual(res.status, 200, f"{name} 이 200 으로 응답해야 한다")
            body = res.body()
            if size is None:
                self.assertIn(b"<svg", body[:200])
                continue
            self.assertIn("image/png", res.headers.get("content-type", ""), f"{name} 은 PNG 여야 한다")
            self.assertEqual(png_size(body), size, f"{name} 크기")
            img = Image.open(io.BytesIO(body))
            # maskable 은 배경이 화면 끝까지 채워져야 한다(투명 모서리 없음).
            if name == "icon-maskable-512.png":
                alpha = img.convert("RGBA").getchannel("A")
                self.assertEqual(alpha.getextrema(), (255, 255), "maskable 아이콘은 투명 영역이 없어야 한다")

    # ---------- 3~5. 서비스 워커 · 설치 가능성 · 설치 안내 방해 없음 ----------
    def test_installable_and_prompt_not_blocked(self):
        page = self.page
        page.goto(self.server.base + "index.html", wait_until="networkidle")
        page.wait_for_selector('html[data-ready="true"]', timeout=15000)

        # index.html 이 아이콘 링크를 갖는다.
        hrefs = page.eval_on_selector_all(
            'link[rel="icon"], link[rel="apple-touch-icon"]', "els => els.map(e => e.getAttribute('href'))"
        )
        self.assertIn("icon-192.png", hrefs)
        self.assertIn("icon.svg", hrefs)

        # 로컬(http)에서는 app.js 가 서비스 워커를 등록하지 않으므로(https 전용) 직접 등록해 확인한다.
        self.assertTrue(
            page.evaluate(
                """async () => {
                     const reg = await navigator.serviceWorker.register('sw.js');
                     await navigator.serviceWorker.ready;
                     return !!reg.active || !!reg.installing || !!reg.waiting;
                   }"""
            ),
            "서비스 워커가 등록되어야 한다",
        )
        cached = page.evaluate(
            """async () => {
                 const keys = await caches.keys();
                 const cache = await caches.open(keys[0]);
                 return (await cache.keys()).map((r) => new URL(r.url).pathname.split('/').pop());
               }"""
        )
        for name in ("icon-192.png", "icon-512.png", "icon-maskable-512.png"):
            self.assertIn(name, cached, f"{name} 이 프리캐시에 있어야 한다")

        # 앱이 설치 안내를 가로채지 않는다. 자체 설치 버튼은 두지 않는다(푸터에서 제거).
        self.assertEqual(
            page.locator("#install, #install-button").count(), 0, "자체 설치 버튼 없이 크롬 기본 안내를 쓴다"
        )
        prevented = page.evaluate(
            """async () => {
                 const results = [];
                 for (let i = 0; i < 2; i += 1) {
                   const ev = new Event('beforeinstallprompt', {cancelable: true});
                   window.dispatchEvent(ev);
                   results.push(ev.defaultPrevented);
                   await new Promise((res) => setTimeout(res, 50));
                 }
                 return results;
               }"""
        )
        self.assertEqual(
            prevented, [False, False], "beforeinstallprompt 를 preventDefault() 로 막지 않아야 한다"
        )

        # 크로미움 자체의 설치 가능성 검사
        cdp = self.context.new_cdp_session(page)
        errors = cdp.send("Page.getInstallabilityErrors").get("installabilityErrors", [])
        details = []
        for err in errors:
            reasons = err.get("errorArguments", [])
            details.extend(a.get("name", "") for a in reasons)
            details.append(err.get("errorId", ""))
        self.assertEqual(details, [], f"설치 불가 사유가 없어야 한다 (실제: {details})")

        self.assertEqual([], [e for e in self.errors if "favicon" not in e.lower()], "console error 없음")


def main() -> int:
    with Server() as server:
        PwaTests.server = server  # type: ignore[attr-defined]
        with sync_playwright() as pw:
            PwaTests.playwright = pw
            suite = unittest.TestLoader().loadTestsFromTestCase(PwaTests)
            result = unittest.TextTestRunner(verbosity=2).run(suite)
            return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
