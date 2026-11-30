# Scientific methodology

## Evidence classes

Every future metric must distinguish source-reported, remotely estimated, statistically calibrated, geometrically derived, archetype modeled, scenario modeled, and unavailable evidence. Evidence class is separate from numerical uncertainty. Confidence percentages must not be invented.

## Geographic and temporal resolution

Each value must retain its source geography, reference period, original field or indicator, original and normalized units, release, assumptions, coverage, and limitations. Aggregates must not be silently downscaled to individual buildings.

## Energy boundary

PLANtoACT-derived energy values are only eligible inside the five documented pilots. Local and global records must not be double-counted. Matching across incompatible identifiers requires documented spatial resolution and retained match-quality metadata. Energy carrier must be explicit before applying electricity impact factors.

## PLANtoACT aggregation in this release

The published PLANtoACT pilot results are produced by summing the 28 building-type and construction-period groups in each region's `summary-final.csv`. The processing pipeline validates the source rows, regional calibration method, energy reconciliation, and source-file checksums before creating the derived summary JSON. These are regional model aggregates; no building-level or carbon calculations are performed. See the [dataset register](DATASETS.md) and [energy modeling boundary](ENERGY-MODELING.md) for provenance and coverage.

## JRC regional stock context

The regional inventory panel uses the official Digital Building Stock Model statistics API for FRK, ITC4, PT11A, and RO121. It preserves each source NUTS identifier, NUTS level, and calculation timestamp. These NUTS regions do not all share the same statistical level and are not asserted to be identical to the PLANtoACT pilot boundaries. The statistics remain separate from PLANtoACT energy summaries and are not assigned to buildings. Oberland is omitted until a verified boundary mapping is available.
