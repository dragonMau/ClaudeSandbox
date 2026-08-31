# hoyomap

Выгрузка данных интерактивной карты Genshin Impact (HoYoLab) без браузера.

Карта на `act.hoyolab.com/ys/app/interactive-map/index.html` рисуется на JS,
но данные тянутся обычными JSON-запросами, так что headless-браузер не нужен.

## Запуск

```bash
pip install requests
python fetch_map.py --map-id 2 --lang ru-ru --out data/
```

## Что откуда берётся

Хост (overseas): `https://sg-public-api-static.hoyoverse.com/common/map_user/ys_obc/v1/map`
(китайская версия — `https://api-static.mihoyo.com/...`, другой набор данных).

| endpoint | что отдаёт |
|---|---|
| `/info` | тайлы карты, `origin`, `total_size` — нужно для перевода пиксельных координат в игровые |
| `/label/tree` | дерево категорий пинов |
| `/point/list` | все пины карты одним ответом |
| `/spot_kind/get_spot_kinds` | типы точек |

Параметры у всех одинаковые: `map_id`, `app_sn=ys_obc`, `lang`.
`map_id=2` — Тейват, остальные id — подземелья и ивентовые карты.

## Замечания

- Авторизация не нужна для общих пинов. Личные отметки («собрано»)
  привязаны к аккаунту и требуют cookies `ltoken`/`ltuid`.
- Ответ `/point/list` большой (десятки тысяч точек) — кэшируйте его,
  не дёргайте в цикле.
- Ошибки приходят с HTTP 200 и `retcode != 0` внутри тела.
