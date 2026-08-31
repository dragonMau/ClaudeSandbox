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

# Без этих трёх карта бесполезна.
ENDPOINTS = {
    "info": "/info",                      # метаданные карты: тайлы, origin, размеры
    "label_tree": "/label/tree",          # дерево категорий пинов
    "points": "/point/list",              # сами пины
}

# А это с какого-то момента отдаётся только авторизованным (retcode -2004),
# на подсчёт не влияет — если не пустили, просто пропускаем.
OPTIONAL_ENDPOINTS = {
    "spot_kinds": "/spot_kind/get_spot_kinds",
}

MAP_NOT_FOUND = -2010   # «Содержимое не существует» — несуществующий map_id


class ApiError(RuntimeError):
    """retcode != 0 в теле ответа."""

    def __init__(self, url: str, retcode: int, message: str) -> None:
        super().__init__(f"{url}: retcode={retcode} {message!r}")
        self.retcode = retcode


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
                raise ApiError(url, payload.get("retcode"), payload.get("message"))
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


def dump_map(session: requests.Session, map_id: str, args) -> int:
    """Скачивает одну карту в out/map_<id>/. Возвращает число пинов, -1 если карты нет."""
    params = {"map_id": map_id, "app_sn": args.app_sn, "lang": args.lang}
    out = args.out / f"map_{map_id}"
    raw: dict[str, dict] = {}
    for name, path in ENDPOINTS.items():
        try:
            raw[name] = get(session, path, params)
        except ApiError as exc:
            print(f"  map_id={map_id}: {exc}", file=sys.stderr)
            # -2010 = карты нет, это норма при probe; всё остальное — реальная
            # поломка, о ней надо кричать, а не тихо пропускать.
            return -1 if exc.retcode == MAP_NOT_FOUND else -2
        time.sleep(args.sleep)

    for name, path in OPTIONAL_ENDPOINTS.items():
        try:
            raw[name] = get(session, path, params)
        except ApiError as exc:
            print(f"  map_id={map_id}: {name} пропущен ({exc})", file=sys.stderr)
        time.sleep(args.sleep)

    out.mkdir(parents=True, exist_ok=True)
    for name, data in raw.items():
        (out / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    labels = flatten_labels(raw["label_tree"])
    points = raw["points"].get("point_list", [])
    with (out / "points.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["map_id", "id", "label_id", "group", "label", "x", "y", "author", "ctime"])
        for pt in points:
            meta = labels.get(pt.get("label_id"), {})
            w.writerow([
                map_id,
                pt.get("id"),
                pt.get("label_id"),
                meta.get("group", ""),
                meta.get("label", ""),
                pt.get("x_pos"),
                pt.get("y_pos"),
                pt.get("author_name", ""),
                pt.get("ctime", ""),
            ])
    return len(points)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map-id", default="2",
                    help="id через запятую (2 = Тейват), либо 'probe' — перебрать 1..40")
    ap.add_argument("--app-sn", default="ys_obc")
    ap.add_argument("--lang", default="ru-ru")
    ap.add_argument("--out", default="data", type=pathlib.Path)
    ap.add_argument("--sleep", type=float, default=1.0, help="пауза между запросами, сек")
    args = ap.parse_args()

    ids = [str(i) for i in range(1, 41)] if args.map_id == "probe" \
        else [s.strip() for s in args.map_id.split(",") if s.strip()]

    session = requests.Session()
    total = 0
    failed: list[str] = []
    for map_id in ids:
        print(f"-> map_id={map_id}")
        n = dump_map(session, map_id, args)
        if n == -2:
            failed.append(map_id)
            continue
        if n < 0:
            continue
        print(f"   пинов: {n}")
        total += n

    print(f"\nВсего пинов: {total}. Дальше: python count.py --data {args.out}")
    if failed:
        print(f"Карты с ошибками (не -2010): {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
