"""Проверка: ставит ли сообщество сундук-награду за головоломку отдельным пином?

Если ставит, то chest и puzzle из count.py складывать нельзя — будет двойной
счёт. Проверяем по координатам: у головоломок должен быть избыток сундуков
на малом радиусе по сравнению с контрольной группой — пинами, которые сундук
точно не выдают (руда, растения, монстры).

    python fetch_map.py --map-id probe --lang ru-ru --out data/
    python proximity.py --data data/

Результат (31.08.2026): избытка нет ни на одной из семи карт, то есть
сундук-награда отдельным пином практически не отмечается и складывать можно.
"""

from __future__ import annotations

import argparse
import math
import pathlib
import random
import statistics
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from count import CHEST, PUZZLE, RESPAWN, classify, load  # noqa: E402

RADII = (5, 10, 20, 30, 50, 100)


def nearest(targets: list[tuple[float, float]],
            queries: list[tuple[float, float]],
            cell: float = 200.0) -> list[float]:
    """Расстояние от каждой точки queries до ближайшей из targets.

    Сетка вместо перебора: на Тейвате это 5.7k x 4.2k пар.
    """
    grid: dict[tuple[int, int], list[tuple[float, float]]] = defaultdict(list)
    for x, y in targets:
        grid[(int(x // cell), int(y // cell))].append((x, y))

    out = []
    for x, y in queries:
        cx, cy = int(x // cell), int(y // cell)
        best = float("inf")
        ring = 1
        while ring <= 40:
            for i in range(cx - ring, cx + ring + 1):
                for j in range(cy - ring, cy + ring + 1):
                    for tx, ty in grid.get((i, j), ()):
                        best = min(best, math.hypot(tx - x, ty - y))
            # кольцо ring гарантированно покрыло всё, что ближе (ring-1)*cell
            if best <= (ring - 1) * cell:
                break
            ring += 1
        out.append(best)
    return out


def second_nearest(pts: list[tuple[float, float]], cell: float) -> list[float]:
    """Расстояние до ближайшего соседа (первый — сама точка)."""
    grid: dict[tuple[int, int], list[tuple[float, float]]] = defaultdict(list)
    for x, y in pts:
        grid[(int(x // cell), int(y // cell))].append((x, y))
    res = []
    for x, y in pts:
        cx, cy = int(x // cell), int(y // cell)
        ds = sorted(
            math.hypot(tx - x, ty - y)
            for i in range(cx - 2, cx + 3)
            for j in range(cy - 2, cy + 3)
            for tx, ty in grid.get((i, j), ())
        )
        if len(ds) > 1:
            res.append(ds[1])
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", type=pathlib.Path)
    ap.add_argument("--seed", type=int, default=0, help="сид выборки контрольной группы")
    args = ap.parse_args()

    rows = []
    for r in load(args.data):
        try:
            r["x"], r["y"] = float(r["x"]), float(r["y"])
        except (TypeError, ValueError):
            continue
        r["cls"] = classify(r["group"], r["label"])
        rows.append(r)
    if not rows:
        print(f"Нет данных в {args.data}/map_*/points.csv — сначала запустите fetch_map.py")
        return 1

    rnd = random.Random(args.seed)
    by_map: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_map[r["map_id"]].append(r)

    for map_id, sub in sorted(by_map.items(), key=lambda kv: -len(kv[1])):
        chests = [(r["x"], r["y"]) for r in sub if r["cls"] == CHEST]
        puzzles = [(r["x"], r["y"]) for r in sub if r["cls"] == PUZZLE]
        pool = [r for r in sub if r["cls"] == RESPAWN]
        if len(chests) < 20 or len(puzzles) < 20 or len(pool) < len(puzzles):
            continue
        control = [(r["x"], r["y"]) for r in rnd.sample(pool, len(puzzles))]

        tps = [(r["x"], r["y"]) for r in sub if r["label"] == "Точка телепортации"]
        scale = statistics.median(second_nearest(tps, 600)) if len(tps) > 5 else None

        print(f"\n=== map_{map_id}: {len(chests)} сундуков, {len(puzzles)} головоломок ===")
        if scale:
            print(f"масштаб: до соседнего телепорта в среднем {scale:.0f} ед. карты")

        d_pz = nearest(chests, puzzles)
        d_ct = nearest(chests, control)
        print(f'{"радиус":>7} | {"головоломки":>12} | {"контроль":>9} | избыток')
        for rad in RADII:
            a = sum(1 for d in d_pz if d <= rad) / len(d_pz) * 100
            b = sum(1 for d in d_ct if d <= rad) / len(d_ct) * 100
            print(f"{rad:>7} | {a:>11.1f}% | {b:>8.1f}% | {a - b:+.1f} п.п.")
        print(f"медиана до ближайшего сундука: головоломки "
              f"{statistics.median(d_pz):.0f}, контроль {statistics.median(d_ct):.0f}")

    print("\nПоложительный «избыток» на малых радиусах означал бы, что награду за")
    print("головоломку отмечают отдельным пином сундука и складывать chest+puzzle")
    print("нельзя. Ноль или минус — двойного счёта нет.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
