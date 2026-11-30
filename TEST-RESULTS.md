# Verification — 30 November 2026

- Python 3.15 local: 7 tests passed.
- Docker Engine 29.7.2, Python 3.13 Alpine, ARM64 Mac: image built; 7 tests passed inside a read-only, non-root container.
- Docker Compose v2: both profiles pass `config --quiet`.
- Actual `compose run` for san-adsb and san-ais: UID 65532 and file-backed secret readability verified.
- Integration: local readsb HTTP fixture → adapter → local mock SAN acceptance; AIS-catcher native JSON POST → adapter → local mock SAN acceptance.
- Validation: stale readsb, age accumulation, MLAT exclusion, invalid hex/NaN/coordinates, stale/unscaled/static AIS, unavailable heading, newest AIS message selection.

Fixtures and dummy keys were used only locally. No synthetic receiver positions were sent to SAN production. A live receiver with a real member key has not been tested as part of this release. Raspberry Pi hardware, every AIS wrapper image, actual RF reception, production quotas and member attribution remain installation-specific checks.
