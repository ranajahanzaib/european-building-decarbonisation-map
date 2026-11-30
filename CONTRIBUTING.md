# Contributing

Contributions that improve the atlas, its data provenance, or its scientific clarity are welcome. For substantial changes, open an issue first so the scope and data requirements can be discussed.

## Development setup

1. Fork and clone the repository.
2. Install Node.js 20.9 or newer, pnpm 10, Python 3.12 or newer, uv, and Rust/Cargo.
3. Install the web dependencies with `pnpm install --frozen-lockfile`.
4. Install the Python environment with `uv sync --locked`.
5. Run the web app with `pnpm dev`.

## Before opening a pull request

Run the applicable checks:

```bash
make test
make api-test
pnpm lint
pnpm typecheck
pnpm build
```

For changes to source data or processing, document the source, release, license, transformations, validation, geographic coverage, and known limitations. Do not commit credentials, local `.env` files, or raw and generated geospatial data. Preserve the distinction between source observations, estimates, calibrated outputs, derived values, and unavailable results.

Open a pull request with a concise summary, related issue, and the checks performed. Include screenshots for user-interface changes and explain any scientific or data-model assumptions.

By participating, contributors agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
