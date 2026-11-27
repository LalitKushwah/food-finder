# Fills in missing latitude/longitude using OpenStreetMap Nominatim.
#   python3 geocode.py          -> look up and print results (no database changes)
#   python3 geocode.py --apply  -> same, then save coordinates for shops that have none
# Only shops with no coordinates are touched. Results are cached in geocode-cache.json.
# Nominatim policy: max 1 request/second and an identifying User-Agent.
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import store as store_mod

CACHE_FILE = os.path.join(store_mod.BASE_DIR, "geocode-cache.json")
APPLY = "--apply" in sys.argv
CITY_CENTER = (22.7196, 75.8577)  # Indore
MAX_KM = 30

# Clean-up of free-text areas into something the geocoder understands. None = too vague, skip.
AREA_QUERY = {
    "Several branches": None,
    "Annapurna branch": "Annapurna Road",
    "Opposite Greater Kailash Hospital": "Greater Kailash Hospital",
    "Sarafa, near the jalebi stall": "Sarafa Bazar",
    "Sarafa, next to Samosa Corner": "Sarafa Bazar",
    "Sarafa": "Sarafa Bazar",
    "Lane near High Court": "Madhya Pradesh High Court Indore Bench",
    "Itwariya": "Itwariya Bazar",
    "Krishnapura Pul": "Krishnapura Bridge",
}

cache = {}
if os.path.exists(CACHE_FILE):
    with open(CACHE_FILE, encoding="utf-8") as f:
        cache = json.load(f)


def km(lat1, lng1, lat2, lng2):
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def lookup(q):
    if q in cache:
        return cache[q]
    params = urllib.parse.urlencode({"q": q, "format": "jsonv2", "limit": "1", "countrycodes": "in"})
    req = urllib.request.Request(
        f"https://nominatim.openstreetmap.org/search?{params}",
        headers={"User-Agent": "food-finder-local-geocoder/1.0"},
    )
    time.sleep(1.1)
    result = None
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            hits = json.load(res)
        if hits:
            lat, lng = float(hits[0]["lat"]), float(hits[0]["lon"])
            if km(lat, lng, *CITY_CENTER) <= MAX_KM:
                result = {"lat": lat, "lng": lng, "label": hits[0]["display_name"]}
    except (urllib.error.URLError, ValueError, KeyError) as e:
        print(f'  lookup failed for "{q}": {e}')
        return None  # do not cache failures
    cache[q] = result
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)
    return result


def main():
    store = store_mod.Store()
    shops = store.without_coords()
    print(f"{len(shops)} shops without coordinates. {'Applying changes.' if APPLY else 'Dry run (use --apply to save).'}\n")

    found = 0
    for s in shops:
        area = AREA_QUERY[s["address"]] if s["address"] in AREA_QUERY else s["address"]
        how = ""
        # 1) exact shop, 2) the area only (approximate)
        hit = lookup(", ".join(p for p in (s["name"], area, s["city"], s["country"]) if p))
        if hit:
            how = "shop"
        if not hit and area:
            hit = lookup(", ".join((area, s["city"], s["country"])))
            if hit:
                how = "area (approx)"
        if hit:
            found += 1
            print(f"✓ {s['name']} [{how}] {hit['lat']:.5f}, {hit['lng']:.5f}")
            if APPLY:
                store.set_coords(s["id"], hit["lat"], hit["lng"])
        else:
            print(f"✗ {s['name']} ({s['address'] or 'no area'}) - not found, add manually in /admin")
    print(f"\n{found}/{len(shops)} located.{' Saved.' if APPLY else ' Nothing saved yet.'}")


if __name__ == "__main__":
    main()
