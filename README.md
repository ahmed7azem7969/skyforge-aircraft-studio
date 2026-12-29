# SKYFORGE | Aircraft Studio

An Arabic RTL, browser-based concept aircraft editor with editable design parameters, three-view geometry sketches, reference equations, and a simplified virtual-flight canvas. This is an educational concept model, not airworthy engineering, real flight guidance, or flight training.

## Run

Serve this folder over HTTP (the map and service worker require a web origin):

```sh
python3 -m http.server 8000
```

Then open `http://localhost:8000/`.

## Included airport data

The offline map contains 10,460 merged airport records: 8,399 classified civil, 1,666 classified military, and 395 dual. The military class/tag is present in source data for 2,061 records. All packaged records have a country name, country code, and coordinates. 9,545 records include at least one airport code and 9,724 include an elevation value. A simplified country outline includes 177 source country features.

These are not official aeronautical charts. Data may be missing, stale, misclassified, or wrong. Civil coverage uses source-classified airports and OurAirports scheduled-service records, not an exhaustive global airfield register. A military source class/tag does not prove current status, access, or landing permission. The map is not for navigation or operational use.

### Provenance and licenses

- [OurAirports data](https://ourairports.com/data/) and [data dictionary](https://ourairports.com/help/data-dictionary.html), snapshot downloaded 2026-12-29. Public-domain airport names, identifiers, country data, coordinates, elevation, and scheduled-service flags.
- [OpenStreetMap aerodromes via Overture Maps](https://data.source.coop/portolan-mirrors/global-airports-catalog/openstreetmap/osm-aerodromes/README.md), release 2026-11-18.0. Supplementary civil/military classes/tags and aerodrome fields. OpenStreetMap-derived data are under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
- [Natural Earth Admin 0 country outlines](https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/), public domain, simplified for the schematic world map.

The data build script is `data/build-data.py`. Source files under `data/source/` are intentionally not committed; use the source links and the build script to reproduce a fresh dataset. The exact source snapshot and quality caveats are embedded in `data/airports.json` and `data/world-outline.json`.

## Concept model references

The approximate low-speed equations and interaction are informed by the NASA Glenn lift and drag equation pages, FAA Airplane Flying Handbook, Embry-Riddle finite-wing theory, and Virginia Tech's configuration aerodynamics text. Design sliders are assumptions for learning, not measured aircraft properties. No design output is certified, validated for construction, or suitable for real-world decisions.

## Privacy

Saved designs are stored in local browser storage on the current device. The app has no account or server-side design sync.

The airport database reuse terms and attribution are documented in [`data/README.md`](data/README.md). No source-airport CSV or GeoParquet files are included in the public app bundle.
