"use client";

import { useState } from "react";

const regions = [
  { id: "deu", name: "Oberland", country: "Germany" },
  { id: "fra", name: "Auvergne-Rhône-Alpes", country: "France" },
  { id: "ita", name: "Lombardia", country: "Italy" },
  { id: "por", name: "Porto Metropolitan Area", country: "Portugal" },
  { id: "rou", name: "Alba County", country: "Romania" },
] as const;

type CoverageStatus = {
  label: string;
  detail: string;
  status: "Available" | "Not ingested" | "Unavailable" | "Not in app";
  regions: readonly string[];
};

const datasets: CoverageStatus[] = [
  {
    label: "PLANtoACT final energy · regional summary",
    detail: "Statistically calibrated; period not specified",
    status: "Available",
    regions: ["deu", "fra", "ita", "por", "rou"],
  },
  {
    label: "JRC DBSM · NUTS regional stock statistics",
    detail: "Source reported; NUTS level varies by region",
    status: "Available",
    regions: ["fra", "ita", "por", "rou"],
  },
  {
    label: "PLANtoACT building-stock tables · metadata",
    detail:
      "Source row counts and schemas cataloged; residential methods remain separate",
    status: "Available",
    regions: ["deu", "fra", "ita", "por", "rou"],
  },
  {
    label: "Building footprint map layer",
    detail:
      "Geometries are extracted locally but not validated or served by the application",
    status: "Not in app",
    regions: [],
  },
  {
    label: "Building-level PLANtoACT energy",
    detail:
      "The extracted Parquet tables have stock attributes, not building-level energy estimates",
    status: "Unavailable",
    regions: [] as string[],
  },
  {
    label: "Rooftop photovoltaic potential",
    detail: "No compatible building level source in this release",
    status: "Unavailable",
    regions: [] as string[],
  },
  {
    label: "Operational carbon and renovation savings",
    detail: "No carrier-specific factors or supported baseline model",
    status: "Unavailable",
    regions: [] as string[],
  },
  {
    label: "Lifecycle and renovation embodied carbon",
    detail: "Archetype and intervention data not yet assessed",
    status: "Not ingested",
    regions: [],
  },
];

export default function CoverageExplorer() {
  const [regionId, setRegionId] =
    useState<(typeof regions)[number]["id"]>("deu");
  const selected =
    regions.find((region) => region.id === regionId) ?? regions[0];
  return (
    <div className="coverage-explorer">
      <div
        className="coverage-region-tabs"
        role="group"
        aria-label="Select a pilot geography"
      >
        {regions.map((region) => (
          <button
            key={region.id}
            className={regionId === region.id ? "active" : ""}
            aria-pressed={regionId === region.id}
            onClick={() => setRegionId(region.id)}
          >
            {region.name}
          </button>
        ))}
      </div>
      <div
        className="coverage-matrix"
        role="table"
        aria-label={`Data coverage for ${selected.name}`}
      >
        <div className="coverage-matrix-row coverage-matrix-header" role="row">
          <span role="columnheader">Metric or source</span>
          <span role="columnheader">Coverage in {selected.name}</span>
        </div>
        {datasets.map((dataset) => {
          const available = dataset.regions.includes(regionId);
          const status = available
            ? dataset.status
            : dataset.status === "Available"
              ? "Unavailable here"
              : dataset.status;
          const statusClass =
            status === "Available"
              ? "coverage-available"
              : status === "Not ingested" || status === "Not in app"
                ? "coverage-not-ingested"
                : "coverage-unavailable";
          return (
            <div className="coverage-matrix-row" role="row" key={dataset.label}>
              <span role="cell">
                <b>{dataset.label}</b>
                <small>{dataset.detail}</small>
              </span>
              <strong role="cell" className={statusClass}>
                {status}
              </strong>
            </div>
          );
        })}
      </div>
      <p className="coverage-matrix-note">
        “Not in app” means a source file is cataloged but is not served or shown
        as a layer. “Unavailable” means this release has no supported value for
        that region and metric. Regional aggregates are not downscaled to
        buildings.
      </p>
    </div>
  );
}
