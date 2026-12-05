#!/usr/bin/env python3
"""2号館PDFから会場マップ（PNG + venue_map.json）を作る。

使い方:
  python3 tools/building2/build_venue_map.py /path/to/2号館.pdf

依存: pymupdf, pillow

階の移動に使う階段は左下の本階段のみ（北側の非常階段は階またぎに使わない）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import fitz
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "public" / "venues" / "building2"
ZOOM = 3
PAGES = {0: "2F", 1: "3F", 2: "4F", 3: "5F", 4: "6F", 5: "7F"}
FLOOR_LABEL = {"2F": "2階", "3F": "3階", "4F": "4階", "5F": "5階", "6F": "6階", "7F": "7階"}
# 図面の見た目からおおまかに（右半分の部屋幅 ≈ 8m / 450px）
MPP = 0.018


def building_rect(page: fitz.Page) -> fitz.Rect:
    drawings = page.get_drawings()
    rects = [d["rect"] for d in drawings if d.get("rect") and d["rect"].width > 50 and d["rect"].height > 50]
    tall = [r for r in rects if r.height > r.width * 1.2 and r.width > 80]
    return max(tall, key=lambda r: r.width * r.height)


def main_stairs_rect(page: fitz.Page, br: fitz.Rect) -> fitz.Rect | None:
    """左下に見切れている本階段の外接矩形（PDF座標）。"""
    drawings = page.get_drawings()
    rects = [d["rect"] for d in drawings if d.get("rect")]
    # 建物の左〜下に食い込む図形を集める
    parts = [
        r
        for r in rects
        if r.x0 < br.x0 + 5
        and r.x1 > br.x0 - 80
        and r.y0 > br.y1 - 220
        and r.y1 > br.y1 - 40
        and r.width > 5
    ]
    if not parts:
        return None
    x0 = min(r.x0 for r in parts)
    y0 = min(r.y0 for r in parts)
    x1 = max(r.x1 for r in parts)
    y1 = max(r.y1 for r in parts)
    return fitz.Rect(x0, y0, x1, y1)


def clip_for(page: fitz.Page) -> fitz.Rect:
    br = building_rect(page)
    stairs = main_stairs_rect(page, br)
    # 左下の本階段が切れないよう余白を広げる
    left = min(br.x0 - 18, stairs.x0 - 12 if stairs else br.x0 - 60)
    top = br.y0 - 58
    right = br.x1 + 18
    bottom = max(br.y1 + 30, stairs.y1 + 16 if stairs else br.y1 + 30)
    return fitz.Rect(left, top, right, bottom) & page.rect


def to_img(clip: fitz.Rect, x: float, y: float) -> tuple[int, int]:
    return (round((x - clip.x0) * ZOOM), round((y - clip.y0) * ZOOM))


def extract_floor(page: fitz.Page, fid: str) -> dict:
    br = building_rect(page)
    stairs_pdf = main_stairs_rect(page, br)
    clip = clip_for(page)
    pix = page.get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM), clip=clip, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    img_path = OUT / f"{fid.lower()}.png"
    img.save(img_path, optimize=True)

    words = page.get_text("words")
    tokens = [{"t": w[4], "x0": w[0], "y0": w[1], "x1": w[2], "y1": w[3]} for w in words]

    rooms: dict[str, tuple[int, int]] = {}
    elev = None
    emerg = None
    for idx, tok in enumerate(tokens):
        t = tok["t"]
        if t.startswith("第") and any(ch.isdigit() for ch in t):
            for j in range(idx + 1, min(idx + 4, len(tokens))):
                if tokens[j]["t"] == "会議室":
                    name = f"{t}会議室"
                    cx = (tok["x0"] + tokens[j]["x1"]) / 2
                    cy = (tok["y0"] + tokens[j]["y1"]) / 2
                    rooms[name] = to_img(clip, cx, cy)
                    break
        if t == "エレベーター":
            elev = to_img(clip, (tok["x0"] + tok["x1"]) / 2, (tok["y0"] + tok["y1"]) / 2)
        if t == "非常階段":
            pos = to_img(clip, (tok["x0"] + tok["x1"]) / 2, (tok["y0"] + tok["y1"]) / 2)
            if emerg is None or pos[1] < emerg[1]:
                emerg = pos

    stairs_img = None
    approach_img = None
    if stairs_pdf:
        # 階段本体の中心（見切れていた部分を含む）
        stairs_img = to_img(clip, (stairs_pdf.x0 + stairs_pdf.x1) / 2, (stairs_pdf.y0 + stairs_pdf.y1) / 2)
        # 手前＝建物左端と階段の接点（これまで階段だと思っていた位置）
        approach_img = to_img(clip, br.x0 + 8, (stairs_pdf.y0 + min(stairs_pdf.y1, br.y1)) / 2)

    return {
        "width": img.width,
        "height": img.height,
        "rooms": rooms,
        "elev_label": elev,
        "emerg_label": emerg,
        "stairs": stairs_img,
        "approach": approach_img,
        "building_left_img": to_img(clip, br.x0, br.y1 - 40),
    }


def build(pdf_path: Path) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    pdf = fitz.open(pdf_path)
    floor_data = {fid: extract_floor(pdf[i], fid) for i, fid in PAGES.items()}

    nodes: list[dict] = []
    edges: list = []
    floors: list[dict] = []

    for fid in ["2F", "3F", "4F", "5F", "6F", "7F"]:
        d = floor_data[fid]
        w, h = d["width"], d["height"]
        corridor_x = d["emerg_label"][0] if d["emerg_label"] else w // 2
        # エレベーター表記は図の下端寄りなので、シャフトは少し上へ
        elev_y = min(int(h * 0.86), (d["elev_label"][1] - 180) if d["elev_label"] else int(h * 0.86))
        elev_x = corridor_x
        emerg_x, emerg_y = d["emerg_label"] if d["emerg_label"] else (corridor_x, int(h * 0.06))
        emerg_y = max(emerg_y + 40, int(h * 0.08))

        if d["stairs"]:
            stairs_x, stairs_y = d["stairs"]
        else:
            stairs_x, stairs_y = 70, elev_y + 40
        if d["approach"]:
            approach_x, approach_y = d["approach"]
        else:
            approach_x, approach_y = d["building_left_img"][0], elev_y

        floors.append(
            {
                "id": fid,
                "label": FLOOR_LABEL[fid],
                "level": int(fid[0]),
                "image": f"./{fid.lower()}.png",
                "width": w,
                "height": h,
                "metersPerPx": MPP,
            }
        )

        elev_id = f"{fid.lower()}-elev"
        emerg_id = f"{fid.lower()}-emerg"
        stairs_id = f"{fid.lower()}-stairs"
        approach_id = f"{fid.lower()}-stairs-approach"

        nodes.append(
            {
                "id": elev_id,
                "floor": fid,
                "x": elev_x,
                "y": elev_y,
                "kind": "elevator",
                "name": "2号館エレベーター",
                "link": "b2-elevator",
            }
        )
        # 非常階段は地図上の目印のみ（階またぎの link は付けない）
        nodes.append(
            {
                "id": emerg_id,
                "floor": fid,
                "x": emerg_x,
                "y": emerg_y,
                "kind": "path",
                "name": "非常階段",
            }
        )
        # 左下の本階段だけを階またぎに使う
        nodes.append(
            {
                "id": stairs_id,
                "floor": fid,
                "x": stairs_x,
                "y": stairs_y,
                "kind": "stairs",
                "name": "階段",
                "link": "b2-stairs",
            }
        )
        nodes.append(
            {
                "id": approach_id,
                "floor": fid,
                "x": approach_x,
                "y": approach_y,
                "kind": "path",
                "name": "階段前",
            }
        )

        spine = []
        n_spine = 8
        for k in range(n_spine):
            t = k / (n_spine - 1)
            y = round(emerg_y + (elev_y - emerg_y) * t)
            sid = f"{fid.lower()}-c{k}"
            nodes.append({"id": sid, "floor": fid, "x": corridor_x, "y": y, "kind": "path"})
            spine.append(sid)
        for a, b in zip(spine, spine[1:]):
            edges.append([a, b])
        edges.append([elev_id, spine[-1]])
        edges.append([emerg_id, spine[0]])
        # 廊下南端 → 階段前 → 階段
        edges.append([approach_id, spine[-1]])
        edges.append([approach_id, stairs_id])
        south = f"{fid.lower()}-south"
        nodes.append({"id": south, "floor": fid, "x": (approach_x + elev_x) // 2, "y": elev_y, "kind": "path"})
        edges.append([approach_id, south])
        edges.append([south, elev_id])

        def nearest_spine(y: int) -> str:
            best = spine[0]
            best_d = 1e9
            for sid in spine:
                n = next(nn for nn in nodes if nn["id"] == sid)
                dy = abs(n["y"] - y)
                if dy < best_d:
                    best_d = dy
                    best = sid
            return best

        for room_name, (lx, ly) in d["rooms"].items():
            dx = corridor_x - 55 if lx < corridor_x else corridor_x + 55
            digits = "".join(ch for ch in room_name if ch.isdigit())
            rid = f"{fid.lower()}-r{digits}"
            nodes.append({"id": rid, "floor": fid, "x": dx, "y": ly, "room": room_name})
            jid = f"{rid}-j"
            nodes.append({"id": jid, "floor": fid, "x": corridor_x, "y": ly, "kind": "path"})
            edges.append([rid, jid])
            edges.append([jid, nearest_spine(ly)])

    return {
        "name": "広島オフィスセンター 2号館",
        "floors": floors,
        "nodes": nodes,
        "edges": edges,
    }


def main() -> int:
    pdf_path = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "Downloads" / "2号館.pdf")
    if not pdf_path.exists():
        print(f"PDF が見つかりません: {pdf_path}", file=sys.stderr)
        return 1
    venue = build(pdf_path)
    out_json = OUT / "venue_map.json"
    out_json.write_text(json.dumps(venue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rooms = sorted({n["room"] for n in venue["nodes"] if n.get("room")})
    print(f"wrote {out_json}")
    print(f"floors={len(venue['floors'])} nodes={len(venue['nodes'])} edges={len(venue['edges'])}")
    print("rooms:", ", ".join(rooms))
    for n in venue["nodes"]:
        if n["floor"] == "2F" and ("stairs" in n["id"] or n["id"].endswith("-elev")):
            print("2F node", n["id"], n["x"], n["y"], n.get("kind"), n.get("link"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
