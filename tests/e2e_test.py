#!/usr/bin/env python3
"""K-World Timeline E2E 테스트 (Playwright, Chromium headless).

- 데스크톱 1280×800 / 모바일 390×844 두 뷰포트
- 한국사·세계사 2열 동시 배치, 시험 필터, 검색, 암기 모드, 상세 모달, 북마크 유지, 시대 점프
- console error / pageerror 0건
- 최종 스크린샷: downloads/k-world-timeline-desktop.png, downloads/k-world-timeline-mobile.png

사용법: python3 tests/e2e_test.py [-v]
"""
from __future__ import annotations

import functools
import http.server
import json
import shutil
import socketserver
import tempfile
import threading
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOWNLOAD_DIR = ROOT.parents[1] / "downloads"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

DESKTOP = {"width": 1280, "height": 800}
MOBILE = {"width": 390, "height": 844}


class Server:
    def __init__(self, root: Path | None = None) -> None:
        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args, **kwargs):  # noqa: D401
                pass

        handler = functools.partial(QuietHandler, directory=str(root or ROOT))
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
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/index.html"


class Base(unittest.TestCase):
    server: Server
    browser = None
    playwright = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.browser = cls.playwright.chromium.launch(headless=True)

    def new_page(self, viewport: dict, mobile: bool = False):
        context = self.browser.new_context(
            viewport=viewport,
            device_scale_factor=2,
            is_mobile=mobile,
            has_touch=mobile,
            locale="ko-KR",
            timezone_id="Asia/Seoul",
        )
        page = context.new_page()
        errors: list[str] = []
        page.on("console", lambda msg: errors.append(f"console.{msg.type}: {msg.text}") if msg.type == "error" else None)
        page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
        page.goto(self.server.url, wait_until="networkidle")
        page.wait_for_selector('html[data-ready="true"]', timeout=15000)
        page.wait_for_selector(".card", timeout=15000)
        return context, page, errors


class DesktopTests(Base):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()

    def setUp(self) -> None:
        if not hasattr(type(self), "_server_started"):
            type(self)._server_started = True  # type: ignore[attr-defined]
        self.context, self.page, self.errors = self.new_page(DESKTOP)

    def tearDown(self) -> None:
        self.assertEqual([], self.errors, "console/page error 가 없어야 한다")
        self.context.close()

    def test_two_column_simultaneous_layout(self):
        page = self.page
        rows = page.eval_on_selector_all(
            ".row",
            """rows => rows.map(r => {
                 const k = r.querySelector('.cell.kr .card');
                 const w = r.querySelector('.cell.world .card');
                 const a = r.querySelector('.axis');
                 const kb = k && k.getBoundingClientRect();
                 const wb = w && w.getBoundingClientRect();
                 const ab = a.getBoundingClientRect();
                 return {kr: !!k, world: !!w, kx: kb && kb.x, kr: kb && (kb.x + kb.width), wx: wb && wb.x, ax: ab.x, aw: ab.width};
               })""",
        )
        paired = [r for r in rows if r["kr"] and r["world"]]
        self.assertGreaterEqual(len(paired), 25, "한국사·세계사가 같은 줄에 놓인 행이 충분해야 한다")
        for r in paired[:40]:
            self.assertLessEqual(r["kr"], r["ax"] + 2, "한국사 카드는 축 왼쪽에 있어야 한다")
            self.assertGreaterEqual(r["wx"], r["ax"] + r["aw"] - 2, "세계사 카드는 축 오른쪽에 있어야 한다")

        # 같은 줄의 두 카드가 같은 높이에서 시작한다 (수평 정렬)
        tops = page.eval_on_selector_all(
            ".row",
            """rows => rows.filter(r => r.querySelector('.cell.kr .card') && r.querySelector('.cell.world .card'))
                 .slice(0, 20)
                 .map(r => Math.abs(r.querySelector('.cell.kr .card').getBoundingClientRect().top -
                                    r.querySelector('.cell.world .card').getBoundingClientRect().top))""",
        )
        for diff in tops:
            self.assertLess(diff, 3, "같은 줄 두 카드의 상단이 맞아야 한다")

        # 축이 화면 가운데 부근에 하나만 존재
        self.assertEqual(page.locator(".era-body").count(), page.locator(".era").count())

    def test_counts_and_filters(self):
        page = self.page
        total = page.locator('[data-count="all"]').inner_text()
        self.assertEqual(total, "266")
        self.assertEqual(page.locator('[data-count="suneung"]').inner_text(), "227")
        self.assertEqual(page.locator('[data-count="gongmuwon"]').inner_text(), "187")
        self.assertEqual(page.locator('[data-count="core"]').inner_text(), "120")

        page.locator('[data-filter="core"]').click()
        page.wait_for_timeout(150)
        self.assertTrue(page.locator('[data-filter="core"]').get_attribute("aria-pressed") == "true")
        tags = page.eval_on_selector_all(
            ".card", "cards => cards.map(c => c.querySelector('.card-tags').innerText)"
        )
        self.assertGreater(len(tags), 20)
        for t in tags:
            self.assertIn("핵심빈출", t, "핵심빈출 필터에는 핵심빈출 사건만 보여야 한다")

        page.locator('[data-filter="gongmuwon"]').click()
        page.wait_for_timeout(150)
        tags = page.eval_on_selector_all(
            ".card", "cards => cards.map(c => c.querySelector('.card-tags').innerText)"
        )
        for t in tags:
            self.assertIn("공무원", t)

        page.locator('[data-filter="all"]').click()
        page.wait_for_timeout(150)
        self.assertGreater(page.locator(".card").count(), 200)

    def test_search_by_keyword_year_person(self):
        page = self.page
        box = page.locator("#search-input")
        box.fill("훈민정음")
        page.wait_for_timeout(350)
        titles = page.eval_on_selector_all(".card-title", "els => els.map(e => e.innerText)")
        self.assertTrue(any("훈민정음" in t for t in titles))
        self.assertLess(len(titles), 30, "검색 결과가 좁혀져야 한다")
        self.assertIn("건", page.locator("#search-count").inner_text())

        box.fill("1592")
        page.wait_for_timeout(350)
        titles = page.eval_on_selector_all(".card-title", "els => els.map(e => e.innerText)")
        self.assertTrue(any("임진왜란" in t or "한산도" in t for t in titles))

        box.fill("이순신")
        page.wait_for_timeout(350)
        titles = page.eval_on_selector_all(".card-title", "els => els.map(e => e.innerText)")
        self.assertTrue(any("이순신" in t or "명량" in t or "노량" in t for t in titles), titles)

        box.fill("없는검색어zzz")
        page.wait_for_timeout(350)
        self.assertTrue(page.locator("#empty-state").is_visible())
        page.locator("#reset-filters").click()
        page.wait_for_timeout(300)
        self.assertGreater(page.locator(".card").count(), 200)

    def test_memorize_mode_and_modal(self):
        page = self.page
        page.locator("#memorize-toggle").click()
        self.assertIn("memorize", page.locator("body").get_attribute("class"))
        blur = page.eval_on_selector(".card-title", "el => getComputedStyle(el).filter")
        self.assertIn("blur", blur)

        card = page.locator(".row .cell.kr .card").first
        card.click()
        page.wait_for_timeout(320)
        self.assertTrue(page.locator("#modal").is_hidden(), "암기 모드 첫 클릭은 카드만 공개한다")
        revealed = card.get_attribute("class")
        self.assertIn("is-revealed", revealed)
        self.assertEqual(page.eval_on_selector(".card-title", "el => getComputedStyle(el).filter"), "none")

        card.click()
        page.wait_for_timeout(200)
        self.assertTrue(page.locator("#modal").is_visible())
        self.assertTrue(page.locator("#modal .modal-block.exam").is_visible())
        self.assertGreater(len(page.locator("#modal .modal-keywords .keyword").all_inner_texts()), 0)
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
        self.assertTrue(page.locator("#modal").is_hidden())
        page.locator("#memorize-toggle").click()

    def test_bookmark_persists_and_era_jump(self):
        page = self.page
        first = page.locator(".card").first
        first_id = first.get_attribute("data-id")
        first.locator('[data-act="bookmark"]').click()
        page.wait_for_timeout(120)
        self.assertEqual(first.locator('[data-act="bookmark"]').get_attribute("aria-pressed"), "true")
        self.assertFalse(page.locator("#bookmark-count").is_hidden())

        page.reload(wait_until="networkidle")
        page.wait_for_selector('html[data-ready="true"]')
        page.wait_for_timeout(200)
        self.assertEqual(page.locator(f'.card[data-id="{first_id}"]').get_attribute("class").find("is-bookmarked") >= 0, True)
        self.assertEqual(page.locator("#bookmark-count").inner_text(), "1")

        page.locator('#era-bar a[data-era="goryeo"]').click()
        page.wait_for_timeout(1600)
        top = page.eval_on_selector("#era-goryeo", "el => el.getBoundingClientRect().top")
        self.assertGreaterEqual(top, -4)
        self.assertLess(top, 300, f"시대 점프 후 고려 섹션이 상단에 와야 한다 (top={top})")


class UnitTests(Base):
    """buildRows() 정렬 함수 자체를 검사한다."""

    def setUp(self) -> None:
        self.context, self.page, self.errors = self.new_page(DESKTOP)

    def tearDown(self) -> None:
        self.assertEqual([], self.errors, "console/page error 가 없어야 한다")
        self.context.close()

    def test_alignment_rules(self):
        page = self.page
        result = page.evaluate(
            """() => {
                 const align = window.__KWT_BUILD_ROWS__;
                 const ev = (id, year) => ({id, year});
                 const cases = {};
                 cases.pair = align([ev('k1', 1443)], [ev('w1', 1450)]).map(r => [r.kr && r.kr.id, r.world && r.world.id]);
                 cases.tooFar = align([ev('k1', 1000)], [ev('w1', 1200)]).map(r => [r.kr && r.kr.id, r.world && r.world.id]);
                 cases.chrono = align([ev('k1', -700000), ev('k2', -8000)], [ev('w1', -3500)])
                     .map(r => [r.kr && r.kr.id, r.world && r.world.id]);
                 cases.onlyWorld = align([], [ev('w1', 10), ev('w2', 20)]).map(r => [r.kr && r.kr.id, r.world && r.world.id]);
                 return cases;
               }"""
        )
        self.assertEqual(result["pair"], [["k1", "w1"]], "80년 이내면 같은 줄에 놓인다")
        self.assertEqual(result["tooFar"], [["k1", None], [None, "w1"]], "멀면 각자 줄을 차지한다")
        self.assertEqual(
            result["chrono"], [["k1", None], ["k2", None], [None, "w1"]], "빈 줄도 연도 순서를 지킨다"
        )
        self.assertEqual(result["onlyWorld"], [[None, "w1"], [None, "w2"]])

    def test_alignment_keeps_real_data_order(self):
        page = self.page
        mismatch = page.evaluate(
            """async () => {
                 const doc = await (await fetch('data/timeline.json')).json();
                 const out = [];
                 for (const era of doc.eras) {
                   const kr = doc.events.filter(e => e.era === era.id && e.side === 'kr');
                   const world = doc.events.filter(e => e.era === era.id && e.side === 'world');
                   const rows = window.__KWT_BUILD_ROWS__(kr, world);
                   const seenKr = rows.filter(r => r.kr).map(r => r.kr.id);
                   const seenWorld = rows.filter(r => r.world).map(r => r.world.id);
                   if (JSON.stringify(seenKr) !== JSON.stringify(kr.map(e => e.id))) out.push(era.id + ':kr');
                   if (JSON.stringify(seenWorld) !== JSON.stringify(world.map(e => e.id))) out.push(era.id + ':world');
                   for (const row of rows) {
                     if (row.kr && row.world && Math.abs(row.kr.year - row.world.year) > 80) out.push(era.id + ':gap');
                   }
                 }
                 return out;
               }"""
        )
        self.assertEqual(mismatch, [], "시대별로 두 열의 순서가 보존되고, 짝은 80년 이내여야 한다")


class MobileTests(Base):
    def setUp(self) -> None:
        self.context, self.page, self.errors = self.new_page(MOBILE, mobile=True)

    def tearDown(self) -> None:
        self.assertEqual([], self.errors, "console/page error 가 없어야 한다")
        self.context.close()

    def test_compact_two_column_view(self):
        page = self.page
        width = page.evaluate("() => document.documentElement.scrollWidth")
        self.assertLessEqual(width, 391, f"가로 스크롤이 없어야 한다 (scrollWidth={width})")

        rows = page.eval_on_selector_all(
            ".row",
            """rows => {
                 const vw = window.innerWidth;
                 return rows.map(r => {
                   const k = r.querySelector('.cell.kr .card');
                   const w = r.querySelector('.cell.world .card');
                   if (!k || !w) return null;
                   const kb = k.getBoundingClientRect();
                   const wb = w.getBoundingClientRect();
                   return {kx: kb.x, kr: kb.x + kb.width, wx: wb.x, wr: wb.x + wb.width, vw,
                           kh: kb.height, wh: wb.height,
                           kTitle: k.querySelector('.card-title').innerText.length,
                           wTitle: w.querySelector('.card-title').innerText.length};
                 }).filter(Boolean);
               }""",
        )
        self.assertGreaterEqual(len(rows), 25, "모바일에서도 동시 비교 행이 충분해야 한다")
        for r in rows[:40]:
            self.assertGreaterEqual(r["kx"], 0)
            self.assertLessEqual(r["wr"], r["vw"] + 0.5)
            self.assertLess(r["kr"], r["wx"], "한국사 카드가 세계사 카드보다 왼쪽")
            self.assertLess(r["kh"], 90, "모바일 카드는 컴팩트해야 한다")
            self.assertGreater(r["kTitle"], 0)
            self.assertGreater(r["wTitle"], 0)

        # 스크린샷 한 화면 안에 한국사·세계사가 함께 보인다
        self.assertGreaterEqual(page.locator(".card").count(), 200)

    def test_mobile_modal_and_filters(self):
        page = self.page
        page.locator(".row .cell.kr .card").first.click()
        page.wait_for_timeout(250)
        self.assertTrue(page.locator("#modal").is_visible())
        self.assertTrue(page.locator("#modal .modal-block.exam").is_visible())
        page.locator("#modal-close").click()
        page.wait_for_timeout(150)
        self.assertTrue(page.locator("#modal").is_hidden())

        page.locator('[data-filter="suneung"]').click()
        page.wait_for_timeout(200)
        self.assertGreater(page.locator(".card").count(), 100)

        # 모바일에서는 보기 전환 버튼이 동시 → 한국사 → 세계사 → 동시 순으로 돈다.
        cycle = page.locator("#view-cycle")
        self.assertTrue(cycle.is_visible())
        self.assertEqual(page.locator("#view-cycle-label").inner_text(), "동시")
        cycle.click()
        page.wait_for_timeout(250)
        self.assertEqual(page.locator("#view-cycle-label").inner_text(), "한국사")
        self.assertEqual(page.locator(".cell.world .card").count(), 0)
        cycle.click()
        page.wait_for_timeout(250)
        self.assertEqual(page.locator("#view-cycle-label").inner_text(), "세계사")
        self.assertEqual(page.locator(".cell.kr .card").count(), 0)
        self.assertGreater(page.locator(".cell.world .card").count(), 0)
        cycle.click()
        page.wait_for_timeout(250)
        self.assertEqual(page.locator("#view-cycle-label").inner_text(), "동시")
        self.assertGreater(page.locator(".cell.world .card").count(), 0)
        self.assertGreater(page.locator(".cell.kr .card").count(), 0)


def capture_screenshots(url: str) -> None:
    """테스트가 끝난 뒤 깨끗한 상태에서 최종 스크린샷을 남긴다."""
    browser = Base.playwright.chromium.launch(headless=True)
    desktop = browser.new_context(viewport=DESKTOP, device_scale_factor=2, locale="ko-KR")
    page = desktop.new_page()
    page.goto(url, wait_until="networkidle")
    page.wait_for_selector('html[data-ready="true"]')
    # 조선 구간은 두 흐름이 실제로 짝지어 보이는 대표 화면이다.
    page.evaluate(
        "() => { const r = document.querySelector('[data-id=\"kr-hunminjeongeum\"]').getBoundingClientRect();"
        " window.scrollTo({top: r.top + window.scrollY - 250, behavior: 'instant'}); }"
    )
    page.wait_for_timeout(400)
    page.screenshot(path=str(DOWNLOAD_DIR / "k-world-timeline-desktop.png"))
    desktop.close()

    mobile = browser.new_context(
        viewport=MOBILE, device_scale_factor=2, is_mobile=True, has_touch=True, locale="ko-KR"
    )
    page = mobile.new_page()
    page.goto(url, wait_until="networkidle")
    page.wait_for_selector('html[data-ready="true"]')
    page.evaluate(
        "() => { const r = document.querySelector('[data-id=\"kr-hunminjeongeum\"]').getBoundingClientRect();"
        " window.scrollTo({top: r.top + window.scrollY - 200, behavior: 'instant'}); }"
    )
    page.wait_for_timeout(400)
    page.screenshot(path=str(DOWNLOAD_DIR / "k-world-timeline-mobile.png"))
    mobile.close()
    browser.close()
    print("screenshots:", DOWNLOAD_DIR / "k-world-timeline-desktop.png", DOWNLOAD_DIR / "k-world-timeline-mobile.png")


class DegradedDataTests(unittest.TestCase):
    """data/timeline.json 일부가 빠지거나 어긋나도 앱 전체가 죽지 않아야 한다.

    (예전에는 counts 가 없으면 paintCounts 가 TypeError 로 죽어
     화면이 '연대기를 불러오지 못했습니다' 로 통째로 바뀌었다.)
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.browser = Base.playwright.chromium.launch(headless=True)
        cls.root = Path(tempfile.mkdtemp(prefix="kwt-degraded-"))
        for name in ("index.html", "app.js", "styles.css", "manifest.webmanifest",
                     "sw.js", "robots.txt", "sitemap.xml", "icon.svg"):
            src = ROOT / name
            if src.exists():
                shutil.copy2(src, cls.root / name)
        if (ROOT / "icons").is_dir():
            shutil.copytree(ROOT / "icons", cls.root / "icons", dirs_exist_ok=True)
        (cls.root / "data").mkdir(exist_ok=True)
        cls.doc = json.loads((ROOT / "data" / "timeline.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        shutil.rmtree(cls.root, ignore_errors=True)

    def _load(self, doc: dict):
        (self.root / "data" / "timeline.json").write_text(
            json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        with Server(self.root) as server:
            page = self.browser.new_context(viewport=DESKTOP, locale="ko-KR").new_page()
            errors: list[str] = []
            page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
            page.goto(server.url, wait_until="networkidle")
            page.wait_for_selector('html[data-ready="true"]', timeout=15000)
            cards = page.locator(".card").count()
            stats = page.inner_text("#intro-stats")
            page.context.close()
        return cards, stats, errors

    def test_missing_counts_still_loads(self) -> None:
        doc = json.loads(json.dumps(self.doc))
        doc.pop("counts", None)
        cards, stats, errors = self._load(doc)
        self.assertGreater(cards, 0, "counts 가 없어도 사건은 그려져야 한다")
        self.assertIn("한국사", stats)
        self.assertEqual([], errors)

    def test_partial_counts_filled_from_events(self) -> None:
        doc = json.loads(json.dumps(self.doc))
        doc["counts"] = {"events": len(doc["events"])}
        cards, stats, errors = self._load(doc)
        self.assertGreater(cards, 0)
        self.assertNotIn("수능 0", stats, "빠진 counts 는 사건 목록에서 다시 세야 한다")
        self.assertEqual([], errors)

    def test_missing_eras_still_loads(self) -> None:
        doc = json.loads(json.dumps(self.doc))
        doc.pop("eras", None)
        _, stats, errors = self._load(doc)
        self.assertIn("한국사", stats)
        self.assertEqual([], errors)

    def test_unknown_era_is_not_dropped(self) -> None:
        doc = json.loads(json.dumps(self.doc))
        doc["events"][0]["era"] = "no-such-era"
        cards, _, errors = self._load(doc)
        self.assertGreater(cards, 0)
        self.assertEqual([], errors)

    def test_bad_side_does_not_break_page(self) -> None:
        doc = json.loads(json.dumps(self.doc))
        doc["events"][0]["side"] = "asia"
        cards, _, errors = self._load(doc)
        self.assertGreater(cards, 0)
        self.assertEqual([], errors)


def main() -> int:
    with Server() as server:
        Base.server = server  # type: ignore[attr-defined]
        with sync_playwright() as pw:
            Base.playwright = pw
            suite = unittest.TestSuite()
            loader = unittest.TestLoader()
            suite.addTests(loader.loadTestsFromTestCase(UnitTests))
            suite.addTests(loader.loadTestsFromTestCase(DesktopTests))
            suite.addTests(loader.loadTestsFromTestCase(MobileTests))
            suite.addTests(loader.loadTestsFromTestCase(DegradedDataTests))
            result = unittest.TextTestRunner(verbosity=2).run(suite)
            if result.wasSuccessful():
                capture_screenshots(server.url)
                return 0
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
