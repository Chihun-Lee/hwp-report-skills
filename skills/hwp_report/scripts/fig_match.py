# -*- coding: utf-8 -*-
"""최종 문서에 실제로 들어간 그림 찾기 — hwpx 안 그림을 원본 그림 파일과 맞춰 본다.

    python fig_match.py 최종.hwpx 그림폴더|그림.png ... [-o 표.md] [--min-dpi 200]

- 문서 순서대로 그림마다 위치(구역·문단), 픽셀, 문서 표시 크기(cm), 표시 해상도(dpi),
  가장 비슷한 원본과 차이(0 = 같음)를 적는다. 차이가 크면 「원본 없음」(주관기관·남의 그림)이다.
- 작성자가 PowerPoint에서 복사해 붙인 그림은 배경이 투명하고 해상도가 낮다. 흰 바탕에 얹어 비교하고,
  표시 해상도가 --min-dpi보다 낮으면 「해상도 낮음」으로 알린다.
- 쓰임: 최종본을 보낼 때 「문서에 실제로 쓰인 그림만」 편집용 PPT로 묶기(SKILL.md 6절), 그림 교체 전 확인.
"""
import argparse
import io
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
from lxml import etree
from PIL import Image

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HC = "http://www.hancom.co.kr/hwpml/2011/core"
EXT = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff"}
SAME, NEAR = 4.0, 18.0          # 차이 기준(0~255): 같음 / 같은 그림의 다른 판(글자 몇 개·여백 차이)


def flat(im):
    """투명 배경은 흰 바탕에 얹고, 흰 여백을 잘라 낸 회색조"""
    im = im.convert("RGBA")
    bg = Image.new("RGBA", im.size, "white")
    g = Image.alpha_composite(bg, im).convert("L")
    a = np.asarray(g)
    ys, xs = np.where(a < 245)
    if len(xs):
        g = g.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    return g


def sig(g):
    return np.asarray(g.resize((96, 64), Image.LANCZOS), dtype=float), g.width / max(g.height, 1)


def score(a, b):
    (sa, ra), (sb, rb) = a, b
    d = float(np.abs(sa - sb).mean())
    return d + 60 * abs(np.log(ra / rb))      # 가로세로 비가 다르면 벌점


def candidates(paths):
    out = {}
    for p in map(Path, paths):
        fs = [p] if p.is_file() else sorted(x for x in p.rglob("*") if x.suffix.lower() in EXT)
        for f in fs:
            try:
                out[str(f)] = sig(flat(Image.open(f)))
            except Exception:
                pass
    return out


def pictures(hwpx):
    z = zipfile.ZipFile(hwpx)
    hpf = etree.fromstring(z.read("Contents/content.hpf"))
    href = {it.get("id"): it.get("href") for it in hpf.iter() if (it.get("href") or "").startswith("BinData/")}
    secs = sorted((n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[0]))
    for name in secs:
        s = re.findall(r"\d+", name)[0]
        root = etree.fromstring(z.read(name), etree.XMLParser(huge_tree=True))
        for i, p in enumerate(root.findall("{%s}p" % HP)):
            for pic in p.iter("{%s}pic" % HP):
                img = pic.find(".//{%s}img" % HC)
                cur = pic.find("{%s}curSz" % HP)
                if img is None or img.get("binaryItemIDRef") not in href:
                    continue
                h = href[img.get("binaryItemIDRef")]
                im = Image.open(io.BytesIO(z.read(h)))
                w_cm = int(cur.get("width")) / 7200 * 2.54 if cur is not None else 0
                h_cm = int(cur.get("height")) / 7200 * 2.54 if cur is not None else 0
                yield f"구역{s} 문단{i}", h, im, w_cm, h_cm


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("hwpx")
    ap.add_argument("sources", nargs="+", help="원본 그림 폴더나 파일(png·jpg …)")
    ap.add_argument("-o", "--out", help="md 표로 저장")
    ap.add_argument("--min-dpi", type=float, default=200)
    x = ap.parse_args()
    C = candidates(x.sources)
    if not C:
        sys.exit("원본 그림을 못 찾음")
    L = ["| 순서 | 위치 | 그림 | 픽셀 | 표시(cm) | 표시 dpi | 가장 비슷한 원본 | 차이 | 판정 |", "|---|---|---|---|---|---|---|---|---|"]
    n = 0
    for loc, h, im, w_cm, h_cm in pictures(x.hwpx):
        s = sig(flat(im))
        best = min(C, key=lambda k: score(C[k], s))
        d = score(C[best], s)
        dpi = im.width / (w_cm / 2.54) if w_cm else 0
        if d <= SAME:
            j = "같음"
        elif d <= NEAR:
            j = "같은 그림(다른 판)"
        else:
            j, best = "원본 없음(남의 그림)", "-"
        if dpi and dpi < x.min_dpi and j != "원본 없음(남의 그림)":
            j += " · 해상도 낮음"
        n += 1
        L.append(f"| {n} | {loc} | {Path(h).name} | {im.width}×{im.height} | {w_cm:.1f}×{h_cm:.1f} | {dpi:.0f} | "
                 f"{Path(best).name if best != '-' else '-'} | {d:.1f} | {j} |")
    md = "\n".join(L) + "\n"
    if x.out:
        Path(x.out).write_text(md, encoding="utf-8")
        print(f"그림 {n}개 → {x.out}")
    print(md)


if __name__ == "__main__":
    main()
