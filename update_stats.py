"""Забирает статистику игрока с FACEIT и сохраняет её в data.json.

Запуск: python update_stats.py [ник]
Работает только на стандартной библиотеке Python. Если FACEIT не ответил,
data.json не трогается и скрипт завершается с ошибкой.
"""
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta

NICK = sys.argv[1] if len(sys.argv) > 1 else "yanglz"
BASE = "https://www.faceit.com/api"
OUT = "data.json"
MSK = timezone(timedelta(hours=3))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "ru,en;q=0.8",
}


def get(path):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(BASE + path, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # сеть, 403 от Cloudflare и т.п.
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"FACEIT не ответил на {path}: {last}")


def num(v, cast=float, default=0):
    try:
        return cast(float(v))
    except (TypeError, ValueError):
        return default


def map_name(raw):
    n = raw.replace("de_", "")
    return {"dust2": "Dust2"}.get(n, n[:1].upper() + n[1:])


def main():
    user = get(f"/users/v1/nicknames/{NICK}")["payload"]
    pid = user["id"]
    cs2 = user["games"]["cs2"]

    life_all = get(f"/stats/v1/stats/users/{pid}/games/cs2")
    life = life_all["lifetime"]
    segs = {s["_id"]["segmentId"]: s["segments"] for s in life_all.get("segments", [])}

    comp = segs.get("competitions", {}).values()
    triples = sum(num(s.get("m10"), int) for s in comp)
    comp = segs.get("competitions", {}).values()
    quads = sum(num(s.get("m11"), int) for s in comp)
    comp = segs.get("competitions", {}).values()
    aces = sum(num(s.get("m12"), int) for s in comp)

    matches_total = num(life.get("m1"), int)
    kills = num(life.get("m21"), int)
    stats = {
        "elo": cs2["faceit_elo"],
        "level": cs2["skill_level"],
        "region": cs2.get("region", "EU"),
        "matches": matches_total,
        "wins": num(life.get("m2"), int),
        "winrate": num(life.get("k6"), int),
        "kd": num(life.get("k5")),
        "hs": num(life.get("k8"), int),
        "adr": round(num(life.get("k17")), 1),
        "totalKills": kills,
        "avgKills": round(kills / matches_total, 2) if matches_total else 0,
        "rounds": num(life.get("m20"), int),
        "damage": num(life.get("m19"), int),
        "longestStreak": num(life.get("s2"), int),
        "triples": triples, "quads": quads, "aces": aces,
        "memberSince": datetime.fromisoformat(user["created_at"].replace("Z", "+00:00")).astimezone(MSK).strftime("%Y-%m-%d"),
    }

    maps = []
    for raw, s in segs.get("csgo_map", {}).items():
        m = num(s.get("m1"), int)
        if m >= 10:
            maps.append({"name": map_name(raw), "matches": m,
                         "winrate": num(s.get("k6"), int), "kd": num(s.get("k5"))})
    maps.sort(key=lambda x: -x["matches"])

    hist = get(f"/stats/v1/stats/time/users/{pid}/games/cs2?page=0&size=100")
    matches = []
    for h in hist:
        if "elo" not in h:
            continue
        a, b = (int(x) for x in h["i18"].split("/"))
        win = h.get("i10") == "1"
        hi, lo = max(a, b), min(a, b)
        matches.append({
            "date": datetime.fromtimestamp(h["date"] / 1000, MSK).strftime("%Y-%m-%d"),
            "map": map_name(h["i1"]),
            "res": "W" if win else "L",
            "score": f"{hi}:{lo}" if win else f"{lo}:{hi}",
            "k": num(h.get("i6"), int), "d": num(h.get("i8"), int), "a": num(h.get("i7"), int),
            "hs": num(h.get("c4"), int), "adr": num(h.get("c10")),
            "elo": num(h.get("elo"), int), "delta": num(h.get("elo_delta"), int),
            "k3": num(h.get("i14"), int), "k4": num(h.get("i15"), int), "k5": num(h.get("i16"), int),
        })

    if not matches or not maps:
        raise RuntimeError("FACEIT вернул пустые данные, data.json не обновлён")

    data = {
        "updated": datetime.now(MSK).strftime("%d.%m.%Y %H:%M МСК"),
        "stats": stats,
        "maps": maps,
        "matches": matches,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"OK: ELO {stats['elo']}, матчей {stats['matches']}, в истории {len(matches)}")


if __name__ == "__main__":
    main()
