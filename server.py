import base64
import hashlib
import hmac
import math
import mimetypes
import os
import secrets
import traceback
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field, field_validator, model_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

import store as store_mod

PUBLIC_DIR = os.path.join(store_mod.BASE_DIR, "public")
HOST = os.environ.get("HOST") or "127.0.0.1"
PORT = int(os.environ.get("PORT") or 3000)
MAX_BODY = 256 * 1024
LOCATE_MAX_KM = 100  # visitor must be within this distance of a listed shop to auto-select its city

# ---------- Admin credentials (HTTP Basic, no login/logout UI) ----------
ADMIN_USER = os.environ.get("ADMIN_USER") or "admin"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
if not ADMIN_PASSWORD:
    ADMIN_PASSWORD = secrets.token_urlsafe(9)
    print(f"ADMIN_PASSWORD not set. Temporary admin password for this run: {ADMIN_PASSWORD}")


def safe_equal(a, b):
    return hmac.compare_digest(hashlib.sha256(a.encode()).digest(), hashlib.sha256(b.encode()).digest())


def is_admin(header):
    if not header.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(header[6:], validate=True).decode("utf-8")
    except ValueError:
        return False
    user, sep, password = decoded.partition(":")
    if not sep:
        return False
    user_ok = safe_equal(user, ADMIN_USER)
    pass_ok = safe_equal(password, ADMIN_PASSWORD)
    return user_ok and pass_ok


# ---------- Data ----------
store = store_mod.Store()


def haversine_km(lat1, lng1, lat2, lng2):
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


# ---------- Validation (request models) ----------
def clean_text(v, field, required=False, max_len=200):
    if v is None:
        s = ""
    elif isinstance(v, str):
        s = v.strip()
    else:
        raise ValueError(f"{field} must be text")
    if required and not s:
        raise ValueError(f"{field} is required")
    if len(s) > max_len:
        raise ValueError(f"{field} is too long (max {max_len})")
    return s


def clean_coord(v, field, lo, hi):
    if v is None or v == "":
        return None
    try:
        if isinstance(v, bool):
            raise ValueError
        n = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be between {lo} and {hi}")
    if not math.isfinite(n) or n < lo or n > hi:
        raise ValueError(f"{field} must be between {lo} and {hi}")
    return n


class DishIn(BaseModel):
    name: str = Field("", validate_default=True)
    description: str = Field("", validate_default=True)
    price: str = Field("", validate_default=True)

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, v):
        return clean_text(v, "Dish name", max_len=120)

    @field_validator("description", mode="before")
    @classmethod
    def _description(cls, v):
        return clean_text(v, "Dish description", max_len=500)

    @field_validator("price", mode="before")
    @classmethod
    def _price(cls, v):
        return clean_text(v, "Dish price", max_len=30)


class ShopIn(BaseModel):
    name: str = Field("", validate_default=True)
    country: str = Field("", validate_default=True)
    city: str = Field("", validate_default=True)
    address: str = Field("", validate_default=True)
    area: str = Field("", validate_default=True)
    description: str = Field("", validate_default=True)
    lat: float | None = None
    lng: float | None = None
    dishes: list[DishIn] = []

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, v):
        return clean_text(v, "Shop name", required=True, max_len=120)

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v):
        return clean_text(v, "Country", required=True, max_len=80)

    @field_validator("city", mode="before")
    @classmethod
    def _city(cls, v):
        return clean_text(v, "City", required=True, max_len=80)

    @field_validator("address", mode="before")
    @classmethod
    def _address(cls, v):
        return clean_text(v, "Address", max_len=250)

    @field_validator("area", mode="before")
    @classmethod
    def _area(cls, v):
        return clean_text(v, "Area", max_len=80)

    @field_validator("description", mode="before")
    @classmethod
    def _description(cls, v):
        return clean_text(v, "Description", max_len=1000)

    @field_validator("lat", mode="before")
    @classmethod
    def _lat(cls, v):
        return clean_coord(v, "Latitude", -90, 90)

    @field_validator("lng", mode="before")
    @classmethod
    def _lng(cls, v):
        return clean_coord(v, "Longitude", -180, 180)

    @field_validator("dishes", mode="before")
    @classmethod
    def _dishes_in(cls, v):
        if not isinstance(v, list):
            return []
        if len(v) > 50:
            raise ValueError("Too many dishes (max 50)")
        return [d if isinstance(d, dict) else {} for d in v]

    @field_validator("dishes", mode="after")
    @classmethod
    def _dishes_out(cls, v):
        return [d for d in v if d.name]  # blank rows from the admin form are dropped

    @model_validator(mode="after")
    def _coords_pair(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both latitude and longitude, or neither")
        return self


# ---------- App ----------
# The interactive docs would publish the admin API schema, so they are off unless explicitly enabled (local use).
DOCS = os.environ.get("ENABLE_DOCS") == "1"
app = FastAPI(
    title="Food Finder",
    docs_url="/docs" if DOCS else None,
    redoc_url=None,
    openapi_url="/openapi.json" if DOCS else None,
)

STATIC_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'",
}
MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


def error(status, message, headers=None):
    return JSONResponse({"error": message}, status_code=status, headers=headers)


@app.middleware("http")
async def guard(request: Request, call_next):
    path, method = request.url.path, request.method
    unsafe = method not in ("GET", "HEAD", "OPTIONS")

    # Cross-origin state changes are rejected outright (defence in depth on top of the JSON content-type rule).
    origin = request.headers.get("origin")
    if unsafe and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return error(403, "Cross-origin request blocked")

    # Admin page and API are behind HTTP Basic auth
    if path in ("/admin", "/admin.html") or path.startswith("/api/admin"):
        if not is_admin(request.headers.get("authorization", "")):
            return Response(
                "Authentication required",
                status_code=401,
                media_type="text/plain",
                headers={"WWW-Authenticate": 'Basic realm="Admin console", charset="UTF-8"'},
            )

    if unsafe:
        # Browsers cannot send application/json cross-site without a CORS preflight (which we never allow),
        # so requiring it blocks CSRF against the Basic-auth admin API.
        if method in ("POST", "PUT") and not request.headers.get("content-type", "").lower().startswith("application/json"):
            return error(415, "Content-Type must be application/json")
        length = request.headers.get("content-length")
        if length is None and method in ("POST", "PUT"):
            return error(411, "Content-Length required")
        if length is not None and (not length.isdigit() or int(length) > MAX_BODY):
            return error(413, "Body too large")

    response = await call_next(request)
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return error(exc.status_code, str(exc.detail), exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    err = exc.errors()[0]
    if err["type"] == "json_invalid":
        msg = "Invalid JSON"
    elif err["type"] == "model_attributes_type":
        msg = "Invalid body"
    elif err["loc"][0] == "query":
        msg = "lat and lng are required numbers within range"
    else:
        msg = err["msg"].removeprefix("Value error, ")
    return error(400, msg)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    traceback.print_exception(exc)
    return error(500, "Internal server error")


# ---------- Public API ----------
@app.get("/api/countries")
def list_countries():
    return store.countries()


@app.get("/api/cities")
def list_cities(country: str = ""):
    return store.cities(country)


@app.get("/api/locate")
def locate(lat: float = Query(ge=-90, le=90), lng: float = Query(ge=-180, le=180)):
    # Nearest listed shop decides the country/city; no third-party geocoder involved.
    best = None
    for country, city, s_lat, s_lng in store.located():
        d = haversine_km(lat, lng, s_lat, s_lng)
        if best is None or d < best[0]:
            best = (d, country, city)
    if best is None or best[0] > LOCATE_MAX_KM:
        return None
    return {"country": best[1], "city": best[2], "distanceKm": round(best[0], 1)}


@app.get("/api/shops")
def list_shops(country: str = "", city: str = "", lat: str | None = None, lng: str | None = None):
    shops = store.shops_in(country, city)
    try:
        here = (float(lat), float(lng))
    except (TypeError, ValueError):
        here = None
    if here and all(math.isfinite(x) for x in here):
        for s in shops:
            s["distanceKm"] = round(haversine_km(*here, s["lat"], s["lng"]), 1) if s["lat"] is not None else None
        shops.sort(key=lambda s: math.inf if s["distanceKm"] is None else s["distanceKm"])
    return shops


# ---------- Admin API (auth enforced in the guard middleware) ----------
@app.get("/api/admin/shops")
def admin_list_shops():
    return store.all_shops()


@app.post("/api/admin/shops", status_code=201)
def admin_create_shop(shop: ShopIn):
    return store.create(shop.model_dump())


@app.put("/api/admin/shops/{shop_id:int}")
def admin_update_shop(shop_id: int, shop: ShopIn):
    updated = store.update(shop_id, shop.model_dump())
    if updated is None:
        raise HTTPException(404, "Shop not found")
    return updated


@app.delete("/api/admin/shops/{shop_id:int}")
def admin_delete_shop(shop_id: int):
    if not store.delete(shop_id):
        raise HTTPException(404, "Shop not found")
    return {"ok": True}


# ---------- Static frontend ----------
@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def static(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Not found")
    rel = {"": "index.html", "admin": "admin.html"}.get(path, path)
    file = os.path.normpath(os.path.join(PUBLIC_DIR, rel))
    if not file.startswith(PUBLIC_DIR + os.sep):
        raise HTTPException(403, "Forbidden")
    if not os.path.isfile(file):
        raise HTTPException(404, "Not found")
    ext = os.path.splitext(file)[1]
    return FileResponse(file, media_type=MIME.get(ext) or mimetypes.types_map.get(ext) or "application/octet-stream", headers=STATIC_HEADERS)


if __name__ == "__main__":
    import uvicorn

    print(f'Food finder running on http://{HOST}:{PORT}  (admin: /admin, user "{ADMIN_USER}")')
    uvicorn.run(app, host=HOST, port=PORT, access_log=False)
