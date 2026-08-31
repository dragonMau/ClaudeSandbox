# Что делать в новой сессии

Цель: посчитать, сколько на карте Genshin одноразовых подбираемых объектов
(сундуки, окулусы, сигилы, головоломки и т.п.).

## Перед запуском

Окружение должно иметь сетевой доступ к HoYoLab. На claude.ai/code:
иконка облака над полем ввода → шестерёнка у окружения → **Network access**
→ **Full**, либо **Custom** со списком

```
*.hoyoverse.com
*.hoyolab.com
*.mihoyo.com
```

и галочкой «Also include default list of common package managers»
(иначе отвалится pip). Уровень **Trusted** по умолчанию эти домены не
пускает — прокси отдаёт 403 на CONNECT ещё до TLS, заголовки не помогают.

Проверка:

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://sg-public-api-static.hoyoverse.com/
```

## Запуск

```bash
pip install requests
python hoyomap/fetch_map.py --map-id probe --lang ru-ru --out data/
python hoyomap/count.py --data data/
```

## Что проверить в выводе

1. Блок «НЕ РАЗОБРАНО» в `count.py` — дополнить списки `ONE_TIME`/`RESPAWN`
   реальными названиями категорий.
2. Поля пинов в `data/map_2/points.json`: скрипт ждёт `x_pos`/`y_pos` и
   `label_id`. Если API отдаёт другие имена — поправить в `dump_map()`.
3. `--map-id probe` перебирает id 1..40; свериться, какие карты нашлись.
