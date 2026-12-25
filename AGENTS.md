# AGENTS.md

## Project snapshot
- Django 4.2 app (`manage.py`, `europartner/` project package) with domain apps: `main`, `pressforms`, `tpa`, `partners`, `metalworks`, `sensors`.
- Python deps are in `requirements.txt` only (no lint/format/typecheck/CI config found in repo).
- Default DB in `europartner/settings.py` is SQLite (`db.sqlite3`); `settings.py` ends with `from .settings_local import *` (gitignored). Real hosts/credentials/feature flags live there.

## Commands (run from repo root)
- Install deps: `pip install -r requirements.txt` (use the project’s Python env; local `venv/` may exist but is machine-specific). On this machine system `python` lacks deps (`paho`), so run `manage.py` with `.\venv\Scripts\python.exe`.
- Run dev server: `python manage.py runserver`
- Migrations: `python manage.py makemigrations` then `python manage.py migrate`
- Tests (Django test runner; current `tests.py` files are mostly placeholders): `python manage.py test`
- Focused tests: `python manage.py test <app>` or `python manage.py test <app>.tests.<TestClass>.<test_name>`
- Admin/shell as needed: `python manage.py createsuperuser`, `python manage.py shell`

## Architecture / wiring (non-obvious)
- URL mounts (`europartner/urls.py`): `/` -> `main`, `/pressforms/`, `/tpa/`, `/partners/`, `/metalworks/`, `/sensors/`, `/admin/`.
- `europartner/__init__.py` starts MQTT on import (`mqtt.client.loop_start()`); MQTT config comes from `settings_local.py` (`MQTT_SERVER/PORT/KEEPALIVE/USER/PASSWORD`). MQTT handler in `europartner/mqtt.py` forwards projector messages to 1C ERP via `europartner/erp_exchange.py`.
- `django-crontab` is configured in settings (`CRONJOBS` calls `europartner.cron.checking_controllers` every 5 min). Cron is gated by `main.RuntimeSettings` (`pk=1`, singleton pattern in `save()`) and `CRON_IS_ENABLE` from `settings_local.py`; on alert it may notify MAX bot and runs a Linux shell script path (`/home/user/code/restart_raspberry_service/restart_service.sh`).
- `pressforms` and `metalworks` follow the same pattern: models + CRUD/production/history views + templates/static + DRF list/last-modified APIs; `metalworks` also syncs details with 1C by `uuid_1C` (`/metalworks/api/detail/`). `tpa` contains machine/job/cycle/event/status APIs used for ERP/production integration; `partners` and `sensors` are primarily API/data apps.

## Local quirks / cautions
- `europartner/settings_local.py` is required by import and intentionally not tracked; do not commit secrets. It may override DB, email, ERP/MQTT/MAX credentials, and `CRON_IS_ENABLE`.
- Repo root contains local artifacts (`db.sqlite3`, `media/`, `mqtt.log`, `venv/`, `__pycache__/`, `.idea/`) even though most are gitignored; avoid editing/committing generated or environment-specific files.
- Many existing Russian UI/model strings contain mojibake/encoding artifacts in source. Preserve existing file encoding/style and do not “fix” unrelated strings while making targeted changes.
- Check app wiring before editing signals/config: `pressforms.apps.PressformsConfig.ready()` imports `pressforms.signals`; `metalworks.apps.MetalworksConfig.ready()` currently imports `pressforms.signals` even though `metalworks/signals.py` exists.
- Settings currently have development-style defaults in tracked code (`DEBUG=True`, wildcard hosts, CSRF/clickjacking middleware commented out); confirm intended behavior before changing security-sensitive settings.
