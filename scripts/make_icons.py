#!/usr/bin/env python3
"""icon.svg 에서 PWA 설치용 PNG 아이콘을 만든다.

생성물
  icon-192.png            192×192  (any)      — manifest, favicon, apple-touch-icon
  icon-512.png            512×512  (any)      — manifest, 스플래시
  icon-maskable-512.png   512×512  (maskable) — 안드로이드 적응형 아이콘용 안전 여백 포함

SVG 는 svglib 로 PDF 로 옮긴 뒤 4배 해상도로 렌더링하고 LANCZOS 로 줄여
가장자리를 매끄럽게 만든다. maskable 은 배경을 화면 끝까지 채우고
그림 전체를 80% 로 줄여 안전 영역(지름 80% 원) 안에 넣는다.

사용법: python3 scripts/make_icons.py
필요: svglib, reportlab, pymupdf, pillow  (테스트 의존성과 별개, 아이콘 생성 때만)
"""
from __future__ import annotations

import io
from pathlib import Path

import pymupdf
from PIL import Image
from reportlab.graphics import renderPDF
from svglib.svglib import svg2rlg

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "icon.svg"

# maskable: 그림을 가운데로 모으고 80% 로 줄인 사본 + 화면 끝까지 채우는 배경
MASKABLE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="K-World Timeline">
  <defs>
    <linearGradient id="paper" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#fbf7ef" />
      <stop offset="1" stop-color="#efe7d8" />
    </linearGradient>
    <linearGradient id="bar" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#b3543f" />
      <stop offset="0.5" stop-color="#8a6a4f" />
      <stop offset="1" stop-color="#3f6478" />
    </linearGradient>
  </defs>
  <rect width="512" height="512" fill="#221d18" />
  <g transform="translate(51.2 51.2) scale(0.8)">
    <rect x="56" y="56" width="400" height="400" rx="76" fill="url(#paper)" />
    <rect x="116" y="118" width="280" height="38" rx="19" fill="url(#bar)" />
    <rect x="116" y="196" width="188" height="22" rx="11" fill="#b3543f" opacity="0.85" />
    <rect x="212" y="238" width="184" height="22" rx="11" fill="#3f6478" opacity="0.85" />
    <rect x="116" y="280" width="140" height="22" rx="11" fill="#b3543f" opacity="0.6" />
    <rect x="268" y="322" width="128" height="22" rx="11" fill="#3f6478" opacity="0.6" />
    <circle cx="256" cy="404" r="26" fill="none" stroke="#8a6410" stroke-width="12" />
    <path d="M256 378v10" stroke="#8a6410" stroke-width="12" stroke-linecap="round" />
    <path d="M256 420v10" stroke="#8a6410" stroke-width="12" stroke-linecap="round" />
  </g>
</svg>
"""


def render_svg(svg_path: Path, box: int, supersample: int = 4) -> Image.Image:
    """SVG → PDF → 고해상도 PNG → 정확한 정사각 크기로 축소."""
    drawing = svg2rlg(str(svg_path))
    buf = io.BytesIO()
    renderPDF.drawToFile(drawing, buf)
    buf.seek(0)
    pdf = pymupdf.open(stream=buf.read(), filetype="pdf")
    page = pdf[0]
    side = page.rect.width  # SVG 단위(72dpi pt) 기준 한 변
    scale = (box * supersample) / side
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=True)
    img = Image.frombytes("RGBA", (pix.width, pix.height), pix.samples)
    img = img.resize((box * supersample, box * supersample), Image.LANCZOS)
    # 배경이 투명한 곳이 남지 않도록 정확한 크기로 다시 줄인다.
    return img.resize((box, box), Image.LANCZOS)


def main() -> int:
    maskable_path = ROOT / ".icon-maskable.svg"
    maskable_path.write_text(MASKABLE_SVG, encoding="utf-8")
    try:
        targets = [
            (SVG, 192, ROOT / "icon-192.png"),
            (SVG, 512, ROOT / "icon-512.png"),
            (maskable_path, 512, ROOT / "icon-maskable-512.png"),
        ]
        for svg_path, box, out in targets:
            img = render_svg(svg_path, box)
            img.save(out, "PNG", optimize=True)
            print(f"{out.relative_to(ROOT)}  {img.size[0]}×{img.size[1]}  {out.stat().st_size} bytes")
    finally:
        maskable_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
