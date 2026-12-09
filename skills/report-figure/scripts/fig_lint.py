"""그림 PPTX(hr.py figs 결과, 그림 1개 = 슬라이드 1장)가 '인공지능이 만든 티'를 내는지 숫자로 잰다.

사용: python3 fig_lint.py 그림_편집용.pptx [--slides 1,3] [--skip-top 0.17]
  --skip-top: 발표 슬라이드처럼 위쪽 제목 띠를 빼고 잴 때 슬라이드 높이 비율.

기준(2026-12-08, 제출 그림과 비교해 정함 — SKILL.md 2-4절):
  사진·화면·차트 면적 40% 미만, 회색 글자 20% 초과, 둥근 상자 4개 초과,
  요약 띠 1개 이상, 「·→|」 압축 라벨 2개 이상, 「제목+회색 설명」 상자 3개 이상, 글자 250자 초과.
  경고가 3개 이상인 장은 다시 그린다(제출본 다른 분 그림은 대부분 0~2개).
  글 상자만으로 된 구성도는 문서당 1장까지 허용하므로 그 장의 '면적' 경고는 판단해서 넘긴다.
"""
import argparse, re
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, MSO_AUTO_SHAPE_TYPE


def walk(shapes):
    for sh in shapes:
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk(sh.shapes)
        else:
            yield sh


def is_gray(run):
    try:
        c = run.font.color
        if c is None or c.type is None:
            return False
        r, g, b = c.rgb[0], c.rgb[1], c.rgb[2]
    except Exception:
        return False
    return abs(r - g) < 16 and abs(g - b) < 16 and 0x40 <= r <= 0xC0


def nchar(t):
    return len(re.sub(r"\s", "", t))


def lint_slide(s, top):
    # hr.py figs 의 그림 번호·캡션 머리줄(이름이 ':header')은 보고서 그림에 안 들어가므로 뺀다
    shs = [sh for sh in walk(s.shapes) if sh.top is not None and sh.top >= top and sh.width
           and not sh.name.endswith(":header")]
    if not shs:
        return None
    x0 = min(sh.left for sh in shs); y0 = min(sh.top for sh in shs)
    x1 = max(sh.left + sh.width for sh in shs); y1 = max(sh.top + sh.height for sh in shs)
    fw, fh = x1 - x0, y1 - y0
    m = dict(chars=0, gray=0, pic=0, rounded=0, banner=0, packed=0, titledesc=0)
    for sh in shs:
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE or (getattr(sh, "has_chart", False) and sh.has_chart):
            m["pic"] += sh.width * sh.height
        if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
            try:
                if sh.auto_shape_type == MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE:
                    m["rounded"] += 1
            except Exception:
                pass
        if not sh.has_text_frame or not sh.text_frame.text.strip():
            continue
        t = sh.text_frame.text
        m["chars"] += nchar(t)
        paras = [p for p in sh.text_frame.paragraphs if p.text.strip()]
        grays = [all(is_gray(r) for r in p.runs if r.text.strip()) and any(r.text.strip() for r in p.runs) for p in paras]
        for p in paras:
            for r in p.runs:
                if is_gray(r):
                    m["gray"] += nchar(r.text)
        if len(paras) >= 2 and not grays[0] and any(grays[1:]):
            m["titledesc"] += 1
        if sum(t.count(c) for c in "·→|") >= 2:
            m["packed"] += 1
        try:
            filled = sh.fill.type == 1
        except Exception:
            filled = False
        if filled and sh.width >= 0.8 * fw and sh.height <= 0.12 * fh:
            m["banner"] += 1
    m["pic_pct"] = round(100 * m["pic"] / (fw * fh)) if fw and fh else 0
    m["gray_pct"] = round(100 * m["gray"] / m["chars"]) if m["chars"] else 0
    warn = []
    if m["pic_pct"] < 40: warn.append(f"사진·화면·차트 {m['pic_pct']}% (<40)")
    if m["gray_pct"] > 20: warn.append(f"회색 글자 {m['gray_pct']}% (>20)")
    if m["rounded"] > 4: warn.append(f"둥근 상자 {m['rounded']}개")
    if m["banner"]: warn.append(f"요약 띠 {m['banner']}개")
    if m["packed"] >= 2: warn.append(f"·→| 압축 라벨 {m['packed']}개")
    if m["titledesc"] >= 3: warn.append(f"제목+회색설명 상자 {m['titledesc']}개")
    if m["chars"] > 250: warn.append(f"글자 {m['chars']}자 (>250)")
    return m, warn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pptx")
    ap.add_argument("--slides", default="")
    ap.add_argument("--skip-top", type=float, default=0.0)
    a = ap.parse_args()
    p = Presentation(a.pptx)
    want = {int(x) for x in a.slides.split(",") if x}
    bad = redo = 0
    for i, s in enumerate(p.slides, 1):
        if want and i not in want:
            continue
        r = lint_slide(s, p.slide_height * a.skip_top)
        if r is None:
            continue
        m, warn = r
        bad += bool(warn)
        head = f"[{i:2d}] 글자 {m['chars']:4d} · 사진/차트 {m['pic_pct']:3d}% · 회색 {m['gray_pct']:3d}% · 둥근상자 {m['rounded']:2d}"
        mark = "  ✅" if not warn else ("  ❌ 다시 그림: " if len(warn) >= 3 else "  ⚠️ ")
        print(head + mark + " / ".join(warn))
        redo += len(warn) >= 3
    print(f"경고 있는 장 {bad} · 다시 그릴 장(경고 3개 이상) {redo}")


if __name__ == "__main__":
    main()
