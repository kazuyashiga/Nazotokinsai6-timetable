# 広島オフィスセンター 2号館 会場マップ

タイムテーブルの移動ルート用（屋内のみ。屋外・エントランス案内は含まない）。

## 中身

- `2f.png`〜`7f.png` … 各階平面図
- `venue_map.json` … 部屋・廊下・エレベーター・階段の点とつなぎ

## 作り直し

```bash
python3 -m venv .venv && .venv/bin/pip install pymupdf pillow
.venv/bin/python tools/building2/build_venue_map.py ~/Downloads/2号館.pdf
```

設定の `会場マップURL` は `./venues/building2/venue_map.json`。
