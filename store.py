import datetime
import json
import os
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.environ.get("DATA_FILE") or os.path.join(BASE_DIR, "shops.json")


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _key(s):
    # Country/city/name comparisons are case-insensitive.
    return s.casefold()


def _copy(shop):
    return {**shop, "dishes": [dict(d) for d in shop["dishes"]]}


def _sort_key(shop):
    return (_key(shop["country"]), _key(shop["city"]), _key(shop["name"]))


class Store:
    """Shops and dishes kept in one JSON file.

    Reads are served from memory; the file is re-read when its modification time changes (so seed.py or
    geocode.py can run while the server is up). Writes are atomic: a temp file is fsynced, then renamed over
    the data file.
    """

    def __init__(self, path=DATA_FILE):
        self.path = path
        self.lock = threading.RLock()
        self.data = None
        self.mtime = None
        self._load()

    # ---------- persistence ----------
    def _load(self):
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.mtime = os.stat(self.path).st_mtime_ns
        else:
            data = {}
            self.mtime = None
        data.setdefault("shops", [])
        for shop in data["shops"]:
            shop.setdefault("area", "")  # files written before areas existed
        max_shop = max((s["id"] for s in data["shops"]), default=0)
        max_dish = max((d["id"] for s in data["shops"] for d in s["dishes"]), default=0)
        data["next_shop_id"] = max(data.get("next_shop_id", 1), max_shop + 1)
        data["next_dish_id"] = max(data.get("next_dish_id", 1), max_dish + 1)
        self.data = data

    def _refresh(self):
        try:
            mtime = os.stat(self.path).st_mtime_ns
        except FileNotFoundError:
            mtime = None
        if mtime != self.mtime:
            self._load()

    def _save(self):
        tmp = f"{self.path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        self.mtime = os.stat(self.path).st_mtime_ns

    def _commit(self):
        # On any failure, drop in-memory changes by reloading what is on disk.
        try:
            self._save()
        except BaseException:
            self._load()
            raise

    # ---------- reads ----------
    def countries(self):
        with self.lock:
            self._refresh()
            seen = {}
            for s in self.data["shops"]:
                seen.setdefault(_key(s["country"]), s["country"])
            return [seen[k] for k in sorted(seen)]

    def cities(self, country):
        with self.lock:
            self._refresh()
            seen = {}
            for s in self.data["shops"]:
                if _key(s["country"]) == _key(country):
                    seen.setdefault(_key(s["city"]), s["city"])
            return [seen[k] for k in sorted(seen)]

    def shops_in(self, country, city):
        with self.lock:
            self._refresh()
            found = [s for s in self.data["shops"] if _key(s["country"]) == _key(country) and _key(s["city"]) == _key(city)]
            return [_copy(s) for s in sorted(found, key=lambda s: _key(s["name"]))]

    def all_shops(self):
        with self.lock:
            self._refresh()
            return [_copy(s) for s in sorted(self.data["shops"], key=_sort_key)]

    def exists(self, name, country, city):
        with self.lock:
            self._refresh()
            return any(
                s["name"] == name and _key(s["country"]) == _key(country) and _key(s["city"]) == _key(city)
                for s in self.data["shops"]
            )

    def without_coords(self):
        with self.lock:
            self._refresh()
            return [_copy(s) for s in sorted(self.data["shops"], key=lambda s: s["name"]) if s["lat"] is None or s["lng"] is None]

    def located(self):
        """(country, city, lat, lng) for every shop that has coordinates."""
        with self.lock:
            self._refresh()
            return [(s["country"], s["city"], s["lat"], s["lng"]) for s in self.data["shops"] if s["lat"] is not None and s["lng"] is not None]

    # ---------- writes ----------
    def _new_dishes(self, dishes):
        out = []
        for d in dishes:
            out.append({"id": self.data["next_dish_id"], "name": d["name"], "description": d["description"], "price": d["price"]})
            self.data["next_dish_id"] += 1
        return out

    def _insert(self, s):
        shop = {
            "id": self.data["next_shop_id"],
            "name": s["name"],
            "country": s["country"],
            "city": s["city"],
            "address": s["address"],
            "area": s.get("area", ""),
            "lat": s["lat"],
            "lng": s["lng"],
            "description": s["description"],
            "created_at": _now(),
            "dishes": self._new_dishes(s["dishes"]),
        }
        self.data["next_shop_id"] += 1
        self.data["shops"].append(shop)
        return shop

    def create(self, s):
        with self.lock:
            self._refresh()
            shop = self._insert(s)
            self._commit()
            return _copy(shop)

    def bulk_create(self, shops):
        with self.lock:
            self._refresh()
            for s in shops:
                self._insert(s)
            self._commit()
            return len(shops)

    def update(self, shop_id, s):
        """Replaces a shop's fields and dishes. Returns the shop, or None if it does not exist."""
        with self.lock:
            self._refresh()
            shop = next((x for x in self.data["shops"] if x["id"] == shop_id), None)
            if shop is None:
                return None
            for k in ("name", "country", "city", "address", "area", "lat", "lng", "description"):
                shop[k] = s[k]
            shop["dishes"] = self._new_dishes(s["dishes"])
            self._commit()
            return _copy(shop)

    def set_coords(self, shop_id, lat, lng):
        with self.lock:
            self._refresh()
            for shop in self.data["shops"]:
                if shop["id"] == shop_id:
                    shop["lat"], shop["lng"] = lat, lng
                    self._commit()
                    return True
            return False

    def delete(self, shop_id):
        with self.lock:
            self._refresh()
            kept = [s for s in self.data["shops"] if s["id"] != shop_id]
            if len(kept) == len(self.data["shops"]):
                return False
            self.data["shops"] = kept
            self._commit()
            return True
