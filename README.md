# European Building Stock Carbon Atlas

**Mapping the environmental future of Europe's built environment.**

Carbon Atlas is an open-source geospatial research platform and high-performance analytical API for exploring evidence about Europe's building stock and its decarbonisation. The platform synthesizes statistically calibrated **PLANtoACT Task 2.2 (V2.0.0)** final energy summaries across five pilot regions with European Commission **Joint Research Centre (JRC DBSM R2025)** building stock aggregates across verified NUTS geographies.

[![Overview Screenshot](docs/screenshots/overview.png)](docs/screenshots/overview.png)

---

## The Problem & Scientific Scope

Europe's built environment accounts for approximately 40% of the continent's energy consumption and 36% of its energy-related greenhouse gas emissions. However, open building-stock data across EU member states is fragmented across disparate schemas, national registries, and conflicting spatial boundaries.

Carbon Atlas provides a **transparent, scientifically rigorous evidence base** that explicitly distinguishes between source-reported data, modeled summaries, and unavailable indicators:

- **Calibrated Energy Summaries:** Ingests and standardizes PLANtoACT V2.0.0 final energy summaries for 5 European pilot regions (Oberland, Auvergne-Rhône-Alpes, Lombardia, Porto Metropolitan Area, and Alba County).
- **Administrative Building Stock Context:** Publishes JRC Digital Building Stock Model (DBSM R2025) building counts, total footprint area, and median footprint sizes for four verified NUTS administrative regions.
- **GeoParquet Stock Table Catalog:** Checksums, inspects, and catalogs 13 extracted PLANtoACT GeoParquet tables (4.7M+ total source records) with batched WKB polygon geometry validation.
- **Scientific Integrity By Design:** The application and API explicitly decline to serve building-level energy, speculative solar potentials, or synthetic operational carbon when unbacked by empirical measurements.

---

## Platform Architecture

The repository is organized into three decoupled, high-performance tiers:

```
european-building-decarbonisation-map/
├── apps/web/            # Next.js 16 (App Router), React 19, TypeScript, MapLibre GL, D3.js, Tailwind CSS
├── services/api/        # Rust 1.85, Axum, Tokio async HTTP API serving OpenAPI 3.1 & caching layers
├── pipelines/           # Python 3.12, PyArrow, GeoPandas, Shapely pipeline for range extraction & validation
├── datasets/            # Manifests, raw downloads (Zenodo/JRC), and processed JSON datasets
├── tests/               # Python unit test suite for energy calculations and parquet validation
└── docs/                # Scientific methodology, dataset registers, limitations, and screenshots
```

---

## Visual Showcase & Feature Walkthrough

### 1. Interactive Geographic Context & Pilot Coverage

The web application provides an interactive MapLibre GL geospatial platform contextualizing the five European pilot regions. It features territorial highlight circles, glowing pilot markers with live calibrated energy metrics, working layer switchers, and an interactive floating inspection overlay.

[![Geographic Context Overview](docs/screenshots/overview.png)](docs/screenshots/overview.png)

_Continental overview displaying the 5 PLANtoACT pilot territories (Porto, Auvergne-Rhône-Alpes, Oberland, Lombardia, Alba County) with live GWh demand badges and active layer controls._

[![Pilot Inspection Card Overlay](docs/screenshots/pilot-inspection-overlay.png)](docs/screenshots/pilot-inspection-overlay.png)

_Interactive floating inspection card triggered when selecting Lombardia (Italy): displays 96,233.1 GWh final energy demand, 93,856.2 GWh space heating & DHW (97.5%), 2.11M modeled buildings, JRC DBSM benchmarks, and direct deep-links._

[![Building Stock Layer View](docs/screenshots/stock-layer-view.png)](docs/screenshots/stock-layer-view.png)

_Dynamic layer switching: selecting the 'Building stock' layer instantly updates territorial marker badges from energy GWh to modeled building inventory counts (e.g. 2,115k bldgs in Lombardia, 3,525k in Auvergne-Rhône-Alpes)._

[![Regional Map Focus](docs/screenshots/regional-map-focus.png)](docs/screenshots/regional-map-focus.png)

_Regional focus highlighting the Bavarian pilot territory (Oberland, Germany) with 9,376 GWh final energy demand, 286k modeled buildings, and JRC-Zensus calibration metadata._

### 2. Calibrated Energy Evidence Explorer (`/research/pilots`)

Compares heating, domestic hot water (DHW), and space cooling final energy demand across the five documented pilot regions using dynamic D3.js analytical charts and granular regional profile cards.

[![Pilot Energy Explorer](docs/screenshots/pilot-energy-explorer.png)](docs/screenshots/pilot-energy-explorer.png)

### 3. PLANtoACT Building Stock GeoParquet Catalog

Catalogs source rows, column schemas, and geometry validity across 13 extracted GeoParquet files. Correctly isolates global residential from local residential methodologies, and documents geometry validation findings (such as Oberland local polygon errors) without silent modification.

[![Building Stock Catalog](docs/screenshots/building-stock-catalog.png)](docs/screenshots/building-stock-catalog.png)

### 4. JRC DBSM Regional Inventory Statistics

Presents European Commission Joint Research Centre building counts, total footprint areas, and median footprint dimensions across NUTS 1, NUTS 2, and NUTS 3 administrative geographies.

[![JRC Regional Statistics](docs/screenshots/jrc-regional-statistics.png)](docs/screenshots/jrc-regional-statistics.png)

### 5. Research Coverage Matrix (`/research/coverage`)

An interactive matrix mapping the availability of regional energy, inventory statistics, rooftop solar, and lifecycle embodied carbon across all five pilot regions.

[![Coverage Matrix](docs/screenshots/coverage-matrix.png)](docs/screenshots/coverage-matrix.png)

### 6. High-Performance Axum API & Automated Test Suite

A Rust-powered backend providing sub-millisecond responses for pilot statistics, OpenAPI specifications, and strict 404 integrity enforcement when requesting unavailable building-level data.

[![API & Terminal Demo](docs/screenshots/api-terminal-demo.png)](docs/screenshots/api-terminal-demo.png)

---

## Quick Start

### Prerequisites

- **Node.js**: `20.9+` (Node 22 recommended)
- **pnpm**: `9+` / `10+` / `12+`
- **Rust & Cargo**: `1.80+` (optional, for backend API)
- **Python**: `3.12+` and `uv` (optional, for data processing & ingestion)

### 1. Web Application

```bash
# Install dependencies
pnpm install

# Start development server
pnpm dev
```

The web application starts at `http://localhost:3000` (or `http://localhost:3005` if port 3000 is occupied).

To create and run an optimized production build:

```bash
pnpm build
pnpm --dir apps/web start
```

### 2. Rust / Axum API

In a separate terminal, start the Axum API server:

```bash
make api-dev
```

By default, the API binds to `http://127.0.0.1:8080` (configurable via `API_ADDR=127.0.0.1:8085`).

#### Key API Endpoints

| Method | Endpoint                                     | Description                                                    |
| :----- | :------------------------------------------- | :------------------------------------------------------------- |
| `GET`  | `/api/v1/health`                             | Service health status and runtime check                        |
| `GET`  | `/api/v1/openapi.json`                       | Full OpenAPI 3.1 schema specification                          |
| `GET`  | `/api/v1/sources`                            | Ingested source datasets, releases, and licenses               |
| `GET`  | `/api/v1/datasets`                           | Metadata and geographic resolution of locally available data   |
| `GET`  | `/api/v1/coverage`                           | Metric availability matrix across all five pilot regions       |
| `GET`  | `/api/v1/regions`                            | List of all 5 PLANtoACT pilot summaries                        |
| `GET`  | `/api/v1/regions/{id}/statistics`            | Calibrated energy totals for a specific pilot region           |
| `GET`  | `/api/v1/regions/{id}/building-stock`        | JRC DBSM building stock aggregates for supported NUTS regions  |
| `GET`  | `/api/v1/regions/{id}/building-stock-tables` | Table row counts and schemas for extracted GeoParquet files    |
| `GET`  | `/api/v1/buildings/{id}/energy`              | Explicit 404 response with scientific non-extrapolation reason |

Example request:

```bash
curl -s http://127.0.0.1:8080/api/v1/regions/oberland-de/statistics | jq .
```

---

## Data Pipeline & Geometry Validation

Python scripts under `pipelines/` handle fetching, range-request extraction, inspection, and geometry validation.

```bash
# Discover published Zenodo archive metadata
make data-discover

# Download lightweight regional summary CSVs (5 pilots)
make data-download

# Process and calibrate pilot summaries into public web JSON
make data-process

# Download full 4.7M record archive (resumable byte ranges, MD5 verified)
make data-download-archive

# Extract GeoParquet member tables
make data-extract-archive

# Inspect Parquet row groups and schemas
make data-inspect

# Run batched WKB geometry validity checks across all tables
make data-validate-geometries

# Refresh European Commission JRC NUTS regional statistics
make data-fetch-jrc
```

---

## Verification & Automated Checks

The project includes unit tests, API integration tests, TypeScript type checking, and ESLint checks:

```bash
# Run Python pipeline and data validation tests (24 tests)
make test

# Run Rust Axum API integration test suite (10 tests)
make api-test

# Run ESLint across web application
pnpm lint

# Run TypeScript typecheck
pnpm typecheck

# Build web application
pnpm build
```

---

## Documentation Links

- [Dataset Register](docs/DATASETS.md) — Comprehensive inventory of ingested sources, Zenodo DOIs, and licensing terms.
- [Energy Methodology](docs/ENERGY-MODELING.md) — Statistical calibration approach and spatial boundary definitions.
- [Scientific Methodology](docs/SCIENTIFIC-METHODOLOGY.md) — Rules governing empirical data separation from model inferences.
- [Data Limitations](docs/DATA-LIMITATIONS.md) — Explicit disclosure of unmodeled metrics and boundary constraints.
- [Data Provenance](apps/web/public/data/README.md) — Public dataset derivation notes.

---

## License & Custom Work

[![Hire me](https://img.shields.io/badge/Open%20to%20work-work%40withrana.com-brightgreen)](mailto:work@withrana.com) [![LinkedIn](https://img.shields.io/badge/LinkedIn-workwithrana-0A66C2?style=flat&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/workwithrana)
[![Upwork](https://img.shields.io/badge/Upwork-Hire%20Me-14A800?style=flat&logo=upwork&logoColor=white)](https://www.upwork.com/freelancers/~01bbcf6edb91a8df5f)
[![Contra](https://img.shields.io/badge/Contra-Hire%20Me-000000?style=flat)](https://contra.com/ranajahanzaib/)

**License:** MIT, see [LICENSE](LICENSE). Free for personal, academic, and commercial use. The derived PLANtoACT data retain the source database's ODbL 1.0 terms and attribution. Other datasets retain their own licenses; see the [dataset register](docs/DATASETS.md) before reuse.

**Author:** Rana Jahanzaib

**Need this built for your stack?** Email me what you're working on: work@withrana.com
