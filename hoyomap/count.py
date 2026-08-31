"""Подсчёт одноразовых подбираемых объектов (сундуки, окулусы, головоломки, ...)
по данным, выкачанным fetch_map.py.

    python fetch_map.py --map-id probe --lang ru-ru --out data/
    python count.py --data data/

Классификация двухступенчатая:

1. По группе верхнего уровня из label/tree («Сокровища», «Противники», «Руда»…) —
   она у HoYoLab довольно честная и закрывает ~90% пинов одним правилом.
2. Для смешанных групп («Опыт» — это на деле свалка из всего подряд,
   «Сокровища с загадкой», «Исследование») — по ключевым словам в названии
   категории.

Всё, что не попало ни в одно правило, печатается блоком «НЕ РАЗОБРАНО»:
смотрите его и дополняйте LABEL_RULES. Итог даётся вилкой (минимум —
только уверенно опознанное, максимум — плюс всё неразобранное).
"""

from __future__ import annotations

import argparse
import csv
import pathlib
import re
from collections import Counter, defaultdict

# --- классы -----------------------------------------------------------------
# chest    — сундуки
# collect  — прочее одноразовое, что физически подбирается (окулусы, кристаллы,
#            знаки-ключи, оружие/книги/рецепты из мира)
# puzzle   — одноразовые взаимодействия: головоломки, испытания, механизмы.
#            Награду за них (сундук) сообщество отдельным пином обычно НЕ
#            ставит — проверено по координатам, см. RESULTS.md, — так что
#            puzzle складывается с chest без двойного счёта.
# respawn  — восстанавливается: руда, растения, монстры, рыба, животные
# static   — не подбирается вообще: телепорты, метки, NPC, ориентиры
# unknown  — не опознано

CHEST, COLLECT, PUZZLE, RESPAWN, STATIC, UNKNOWN = (
    "chest", "collect", "puzzle", "respawn", "static", "unknown"
)

# Группа верхнего уровня -> класс. None = группа смешанная, решают LABEL_RULES.
GROUP_RULES: dict[str, str | None] = {
    "Сокровища": CHEST,
    "Ценные предметы": COLLECT,      # окулусы, багровые агаты, знаки-ключи и т.п.
    "Сокровища с загадкой": PUZZLE,
    "Противники": RESPAWN,
    "Древесина": RESPAWN,
    "Животные": RESPAWN,
    "Руда": RESPAWN,
    "Рыбалка": RESPAWN,
    "Местная диковинка": RESPAWN,
    "Инвентарь / ресурсы": RESPAWN,
    "Телепорт": STATIC,
    "Метки": STATIC,
    "Ориентиры": STATIC,
    "Опыт": None,                    # каша: сундуки, руда, лор, механизмы
    "Исследование": None,
}

# Правила по названию категории. Проверяются ДО группы, поэтому сюда попадают
# и исключения внутри однозначных групп («Руда» внутри группы «Опыт»).
# Порядок важен: первое совпадение выигрывает.
LABEL_RULES: list[tuple[str, str]] = [
    # --- сундуки, где бы они ни лежали
    (r"сундук|chest", CHEST),
    (r"^\d+ сундука", CHEST),

    # --- одноразовые предметы
    (r"окул|oculus|oculi", COLLECT),
    (r"сигил|sigil|знак-ключ", COLLECT),
    (r"люмоспар|lumenspar|светоносн.*кристалл", COLLECT),
    (r"кресников.*кристал|жемчужина древних лун|единица флогистона", COLLECT),
    (r"^мора$|^оружие$|^книга$|^рецепт$|^ключ$|^гримуар$|^янтарь$", COLLECT),
    (r"карта сокровищ|скрытые сокровища|сокровищница|хранилище реликвий", COLLECT),
    (r"осколок нефрита|фрагмент нефрита|странная железная монета|жетон заказа", COLLECT),
    (r"реликвии сигурда|ключ-карта|значок безмятежности|затерянный древний цветок", COLLECT),
    (r"пропуска|хроники доблести|великое собрание книг|записка в бутылке", COLLECT),
    (r"фрагмент надписи|расколотый камень с граффити|радужная надпись", COLLECT),
    (r"каменн\w* табличк|8 каменных табличек|шар с краской", COLLECT),
    (r"знак мудреца|иссохшая раковина|предмет с узором в виде раковин", COLLECT),
    (r"ветвь туманного леса|болт крумкаке", COLLECT),

    # --- одноразовые взаимодействия
    (r"механизм|mechanism|головоломк|puzzle|загадк", PUZZLE),
    (r"испытан|challenge|time trial", PUZZLE),
    (r"область печати|печать гео|фейский сад|тайное место племени", PUZZLE),
    (r"тайны в обмен|прогулка на колеснице|таинственные изваяния", PUZZLE),
    # зажигаемое один раз: факелы/фонари/свечи/лампы Натлана и руин
    (r"^факел |фонарь клятвы|свечи руин|светоносная лампа", PUZZLE),
    (r"разломы сферы теней|тайный зал миров|элементальный куб", PUZZLE),
    (r"^фея|^фея |seelie|^сили\b", PUZZLE),   # Сили: доводишь до постамента — один раз

    # --- исключения-респавн внутри смешанных групп
    (r"^руда$|^кристальное ядро|^прыгучий гриб|^кухонный ингредиент$", RESPAWN),
    (r"^артефакт$|дендрогранум|электрогранум|дендро (коряга|камень)", RESPAWN),
    (r"громовой камень|бутоны соцветия|мандрагора|хлопчатник|шпилецвет", RESPAWN),
    (r"звездофрукт|сияющий фрукт|цветки артерий земли|гора песка", RESPAWN),
    (r"ксенохром|куувяки|куухенки|аранары|бакэ-дануки|ленивая овечка", RESPAWN),
    (r"растения для сбора|порхающая помидорка|крот-нюхач|большая цветорыба", RESPAWN),
    (r"враг \(уникальный\)|^маниту$|^фантом$|^призрак$|^робот$", RESPAWN),
    (r"странный хиличурл|странные существа", RESPAWN),

    # --- декорации и служебное
    (r"интерактивный текст|задания мира|^осмотреть$|награда взаимодействия", STATIC),
    (r"^торговец$|^терминал$|^котелок$|костёр|точки лечения|баночка для лекарств", STATIC),
    (r"врата фазы|фазовые врата|^мост$|телепорт|waypoint|статуя|подземел|domain", STATIC),
    (r"^учётная запись$|^симфония$|места поклонения", STATIC),
]

TITLES = {
    CHEST: "СУНДУКИ",
    COLLECT: "ПРОЧЕЕ ОДНОРАЗОВОЕ (окулусы, кристаллы, знаки-ключи, предметы)",
    PUZZLE: "ОДНОРАЗОВЫЕ ВЗАИМОДЕЙСТВИЯ (головоломки, испытания, механизмы)",
    RESPAWN: "ВОССТАНАВЛИВАЕТСЯ (не в счёте)",
    STATIC: "НЕ ПОДБИРАЕТСЯ (телепорты, метки, NPC)",
    UNKNOWN: "НЕ РАЗОБРАНО (проверьте и дополните LABEL_RULES)",
}

_COMPILED = [(re.compile(pat), cls) for pat, cls in LABEL_RULES]


def classify(group: str, label: str) -> str:
    # В названиях с HoYoLab попадается неразрывный пробел (\xa0) — без этого
    # «Фейский\xa0сад» не совпадёт ни с одним правилом и уедет в unknown.
    low = " ".join((label or group).split()).lower()
    for rx, cls in _COMPILED:
        if rx.search(low):
            return cls
    by_group = GROUP_RULES.get(group)
    if by_group is not None:
        return by_group
    return UNKNOWN


def load(data: pathlib.Path) -> list[dict]:
    rows: list[dict] = []
    for csv_path in sorted(data.glob("map_*/points.csv")):
        with csv_path.open(encoding="utf-8") as fh:
            rows.extend(csv.DictReader(fh))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", type=pathlib.Path)
    ap.add_argument("--min-show", type=int, default=1, help="не печатать категории мельче N")
    ap.add_argument("--show", default="chest,collect,puzzle,unknown",
                    help="какие блоки печатать подробно (через запятую, или 'all')")
    ap.add_argument("--by-map", action="store_true", help="разбивка одноразового по картам")
    args = ap.parse_args()

    rows = load(args.data)
    if not rows:
        print(f"Нет данных в {args.data}/map_*/points.csv — сначала запустите fetch_map.py")
        return 1

    buckets: dict[str, Counter] = defaultdict(Counter)
    per_map: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        cls = classify(r["group"], r["label"])
        buckets[cls][f'{r["group"]} / {r["label"] or r["group"]}'] += 1
        per_map[r["map_id"]][cls] += 1

    show = list(TITLES) if args.show == "all" else \
        [s.strip() for s in args.show.split(",") if s.strip()]
    for cls in show:
        c = buckets.get(cls, Counter())
        print(f"\n=== {TITLES.get(cls, cls)}: {sum(c.values())} пинов, {len(c)} категорий ===")
        for name, n in c.most_common():
            if n >= args.min_show:
                print(f"{n:7d}  {name}")

    n = {cls: sum(buckets[cls].values()) for cls in TITLES}
    if args.by_map:
        print("\n=== По картам (сундуки / прочее одноразовое / головоломки) ===")
        for map_id, c in sorted(per_map.items(), key=lambda kv: -sum(kv[1].values())):
            print(f"  map_{map_id:<3} {c[CHEST]:6d} {c[COLLECT]:6d} {c[PUZZLE]:6d}")

    print("\n" + "=" * 60)
    print(f"Всего пинов на всех картах: {len(rows)}")
    for cls in (CHEST, COLLECT, PUZZLE, RESPAWN, STATIC, UNKNOWN):
        print(f"  {TITLES[cls].split(' (')[0]:<40} {n[cls]:7d}")
    core = n[CHEST] + n[COLLECT]
    print(f"\nПодбираемых одноразовых (сундуки + предметы):   {core}")
    print(f"ВСЕГО ОДНОРАЗОВОГО (плюс взаимодействия):      {core + n[PUZZLE]}")
    if n[UNKNOWN]:
        print(f"  + если «не разобрано» тоже одноразовое:      "
              f"{core + n[PUZZLE] + n[UNKNOWN]}")
    print("\nСкладывать chest и puzzle можно: сундук-награду за головоломку")
    print("сообщество отдельным пином почти не ставит (проверка по координатам")
    print("в RESULTS.md — избытка сундуков рядом с головоломками нет).")
    print("Но это «сколько отмечено сообществом», а не «сколько есть в игре».")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
