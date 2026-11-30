.PHONY: dev build lint typecheck test api-test api-dev data-discover data-download data-download-archive data-extract-archive data-inspect data-validate-geometries data-publish-stock-catalog data-fetch-jrc data-validate data-process

UV_CACHE_DIR ?= .uv-cache
DEVELOPER_DIR ?= /Library/Developer/CommandLineTools
export DEVELOPER_DIR

dev:
	pnpm dev

build:
	pnpm build

lint:
	pnpm lint

typecheck:
	pnpm typecheck

test:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" uv run --locked python -m unittest discover -s tests -v

api-test:
	cargo test --workspace

api-dev:
	cargo run -p carbon-atlas-api

data-discover:
	python3 -m pipelines.ingestion.extract_plantoact --discover-only

data-download:
	python3 -m pipelines.ingestion.extract_plantoact

data-download-archive:
	python3 -m pipelines.ingestion.extract_plantoact --download-archive

data-extract-archive:
	python3 -m pipelines.ingestion.extract_plantoact --extract-archive

data-inspect:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" uv run --locked python -m pipelines.ingestion.inspect_parquets
	@if test -f datasets/processed/plantoact-v2.0.0-geometry-validation.json; then \
		UV_CACHE_DIR="$(UV_CACHE_DIR)" uv run --locked python -m pipelines.ingestion.publish_inventory_catalog --geometry-validation datasets/processed/plantoact-v2.0.0-geometry-validation.json; \
	else \
		UV_CACHE_DIR="$(UV_CACHE_DIR)" uv run --locked python -m pipelines.ingestion.publish_inventory_catalog; \
	fi

data-validate-geometries:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" uv run --locked python -m pipelines.ingestion.validate_plantoact_geometries

data-publish-stock-catalog:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" uv run --locked python -m pipelines.ingestion.publish_inventory_catalog --geometry-validation datasets/processed/plantoact-v2.0.0-geometry-validation.json

data-fetch-jrc:
	UV_CACHE_DIR="$(UV_CACHE_DIR)" uv run --locked python -m pipelines.ingestion.fetch_jrc_nuts_stats

data-validate:
	python3 -m pipelines.energy.process_summary --output /tmp/carbon-atlas-pilot-validation.json

data-process:
	python3 -m pipelines.energy.process_summary
