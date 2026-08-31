"""Выгрузка данных интерактивной карты HoYoLab (Genshin Impact) в JSON/CSV.

Карта рисуется в браузере на JS, но сами данные приходят обычным JSON-API,
поэтому Selenium/Playwright не нужен — хватает requests.

Пример:
    python fetch_map.py --map-id 2 --lang ru-ru --out data/
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
import time

import requests

# Глобальный (overseas) хост. Китайский аналог: https://api-static.mihoyo.com
BASE = "https://sg-public-api-static.hoyoverse.com/common/map_user/ys_obc/v1/map"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": "https://act.hoyolab.com/",
    "Origin": "https://act.hoyolab.com",
    "Accept": "application/json, text/plain, */*",
}

ENDPOINTS = {
    "info": "/info",                      # метаданные карты: тайлы, origin, размеры
    "label_tree": "/label/tree",          # дерево категорий пинов
    "points": "/point/list",              # сами пины
    "spot_kinds": "/spot_kind/get_spot_kinds",
}


def get(session: requests.Session, path: str, params: dict, retries: int = 4) -> dict:
    url = BASE + path
    delay = 2.0
    for attempt in range(retries + 1):
        try:
            r = session.get(url, params=params, headers=HEADERS, timeout=30)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            payload = r.json()
            # API всегда отдаёт 200 + {"retcode": N}; ошибка живёт внутри тела.
            if payload.get("retcode") != 0:
                raise RuntimeError(f"{url}: retcode={payload.get('retcode')} {payload.get('message')!r}")
            return payload["data"]
        except (requests.RequestException, ValueError) as exc:
            if attempt == retries:
                raise
            print(f"  ! {exc}; повтор через {delay:.0f}s", file=sys.stderr)
            time.sleep(delay)
            delay *= 2
    raise AssertionError("unreachable")


def flatten_labels(tree: dict) -> dict[int, dict]:
    """label_id -> {name, parent} из дерева категорий."""
    out: dict[int, dict] = {}
    for group in tree.get("tree", []):
        parent = group.get("name", "")
        for child in group.get("children", []) or []:
            out[child["id"]] = {"label": child.get("name", ""), "group": parent}
        if group.get("id") is not None and group["id"] not in out:
            out[group["id"]] = {"label": parent, "group": parent}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map-id", default="2", help="2 = Тейват, другие id — подземелья/ивентовые карты")
    ap.add_argument("--app-sn", default="ys_obc")
    ap.add_argument("--lang", default="ru-ru")
    ap.add_argument("--out", default="data", type=pathlib.Path)
    ap.add_argument("--sleep", type=float, default=1.0, help="пауза между запросами, сек")
    args = ap.parse_args()

    params = {"map_id": args.map_id, "app_sn": args.app_sn, "lang": args.lang}
    args.out.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    raw: dict[str, dict] = {}
    for name, path in ENDPOINTS.items():
        print(f"-> {name}")
        raw[name] = get(session, path, params)
        (args.out / f"{name}.json").write_text(
            json.dumps(raw[name], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        time.sleep(args.sleep)

    labels = flatten_labels(raw["label_tree"])
    points = raw["points"].get("point_list", [])
    csv_path = args.out / "points.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "label_id", "group", "label", "x", "y", "author", "ctime"])
        for p in points:
            meta = labels.get(p.get("label_id"), {})
            w.writerow([
                p.get("id"),
                p.get("label_id"),
                meta.get("group", ""),
                meta.get("label", ""),
                p.get("x_pos"),
                p.get("y_pos"),
                p.get("author_name", ""),
                p.get("ctime", ""),
            ])

    print(f"\nПинов: {len(points)}; категорий: {len(labels)}")
    print(f"CSV: {csv_path}")
    print("Координаты — в пикселях карты; для игровых нужен origin/total_size из info.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
