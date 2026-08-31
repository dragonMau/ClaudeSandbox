"""Подсчёт одноразовых подбираемых объектов (сундуки, головоломки, окулусы, ...)
по данным, выкачанным fetch_map.py.

    python fetch_map.py --map-id probe --lang ru-ru --out data/
    python count.py --data data/

Классификация — по ключевым словам в названии категории (ru + en).
Всё, что не попало ни в один список, печатается отдельно как «не разобрано»,
чтобы ничего не потерялось молча: смотрите этот блок и дополняйте правила.
"""

from __future__ import annotations

import argparse
import csv
import pathlib
import re
from collections import Counter

# Одноразовое: подобрал — исчезло навсегда.
ONE_TIME = [
    r"сундук", r"chest",
    r"окул", r"oculus|oculi",           # анемокулус и родня
    r"сигил|sigil",
    r"головоломк|puzzle|механизм|mechanism",
    r"испытан|challenge|time trial",
    r"сили\b|seelie",
    r"люмоспар|lumenspar",
    r"пузыр|bubble",                    # ключи-пузыри Сумеру и т.п.
    r"кристальная бабочк|crystal butterfl",
    r"светящ.*цвет|luminescent spine",
    r"феноменальн|phenomen",            # разовые мировые феномены
    r"засеченн|hidden|тайник|secret",
]

# Респавнится или не подбирается вовсе — в счёт не идёт.
RESPAWN = [
    r"руда|ore|кристал.*ядр|crystal core",
    r"монстр|monster|враг|enemy|босс|boss|элитн|elite",
    r"рыб|fish", r"растен|plant|цвет(ок|ка)|flower|фрукт|fruit|гриб|mushroom",
    r"телепорт|teleport|waypoint|статуя|statue|домен|domain|подземел",
    r"нпс|npc|торгов|merchant|квест|quest",
    r"птиц|bird|животн|animal|мясо|meat",
    r"дерев|wood|бревн", r"специи|specialt|местный продукт|local special",
]


def classify(name: str) -> str:
    low = name.lower()
    for pat in RESPAWN:
        if re.search(pat, low):
            return "respawn"
    for pat in ONE_TIME:
        if re.search(pat, low):
            return "one_time"
    return "unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", type=pathlib.Path)
    ap.add_argument("--min-show", type=int, default=1, help="не печатать категории мельче N")
    args = ap.parse_args()

    rows = []
    for csv_path in sorted(args.data.glob("map_*/points.csv")):
        with csv_path.open(encoding="utf-8") as fh:
            rows.extend(csv.DictReader(fh))
    if not rows:
        print(f"Нет данных в {args.data}/map_*/points.csv — сначала запустите fetch_map.py")
        return 1

    buckets: dict[str, Counter] = {"one_time": Counter(), "respawn": Counter(), "unknown": Counter()}
    for r in rows:
        name = r["label"] or r["group"]
        # классифицируем по группе + названию: у пина "Хиличурл" тип виден
        # только из группы "Монстры"
        buckets[classify(f'{r["group"]} {name}')][f'{r["group"]} / {name}'] += 1

    for bucket, title in (
        ("one_time", "ОДНОРАЗОВЫЕ"),
        ("unknown", "НЕ РАЗОБРАНО (проверьте и дополните правила)"),
    ):
        c = buckets[bucket]
        print(f"\n=== {title}: {sum(c.values())} пинов, {len(c)} категорий ===")
        for name, n in c.most_common():
            if n >= args.min_show:
                print(f"{n:7d}  {name}")

    print(f"\nРеспавнящееся (не в счёте): {sum(buckets['respawn'].values())} пинов")
    print(f"ИТОГО одноразовых: {sum(buckets['one_time'].values())}")
    print(f"Максимум, если 'не разобрано' тоже одноразовое: "
          f"{sum(buckets['one_time'].values()) + sum(buckets['unknown'].values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
