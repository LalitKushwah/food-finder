# Food Finder

No login for visitors. Pick country → city → see famous shops and dishes, and search by shop or dish name.
The country and city are preselected (first entry, or the nearest listed shop if the visitor shares their location).

Built with FastAPI. Data lives in one JSON file (`shops.json`).

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

ADMIN_PASSWORD='choose-a-strong-one' python3 server.py   # http://127.0.0.1:3000
python3 seed.py                                          # optional sample data (Indore)
python3 geocode.py [--apply]                             # fill missing lat/lng via OpenStreetMap
```

- Public site: `/`
- Admin console: `/admin` (HTTP Basic auth; user `ADMIN_USER`, default `admin`; password from `ADMIN_PASSWORD`, random per run if unset). Serve it over HTTPS in production.
- Requires Python >= 3.10
- Env: `HOST` (default `127.0.0.1`; use `0.0.0.0` to accept outside connections), `PORT`, `DATA_FILE` (default `shops.json`), `ADMIN_USER`, `ADMIN_PASSWORD`, `ENABLE_DOCS=1` (serves `/docs` for local development only; it is unauthenticated)
- `shops.json` is written atomically. Back it up or keep it in git. The server re-reads it when it changes, so `seed.py` and
  `geocode.py` can run while the server is up. Avoid editing it by hand at the same moment someone saves in `/admin`.
- Admin writes must be `application/json` from the same origin (CSRF protection).
