"use client";

import { useQuery } from "@tanstack/react-query";

type Region = {
  pilot_region_id: string;
  pilot_name: string;
  country_code: string;
  nuts_id: string;
  nuts_level: number;
  source_calculated_at: string;
  source_statistics: {
    building_count: number;
    total_building_area_m2: number;
    median_building_area_m2: number;
  };
};
type Dataset = {
  dataset: string;
  source_url: string;
  regions: Region[];
  limitations: string[];
};

async function loadStats(): Promise<Dataset> {
  const response = await fetch("/data/jrc-dbsm-r2025-pilot-region-stats.json");
  if (!response.ok)
    throw new Error(
      `JRC regional building statistics unavailable (HTTP ${response.status})`,
    );
  const data = (await response.json()) as Dataset;
  if (!Array.isArray(data.regions) || data.regions.length !== 4)
    throw new Error(
      "JRC regional statistics failed the expected coverage check",
    );
  return data;
}

function number(value: number, digits = 0) {
  return new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(
    value,
  );
}

export default function JrcRegionStats() {
  const { data, isPending, error } = useQuery({
    queryKey: ["jrc-dbsm-r2025-pilot-region-statistics"],
    queryFn: loadStats,
  });
  return (
    <section className="jrc-stock-section" aria-labelledby="jrc-stock-title">
      <div className="jrc-stock-heading">
        <div>
          <span className="drawer-kicker">
            BUILDING STOCK · SOURCE REPORTED
          </span>
          <h2 id="jrc-stock-title">Regional inventory context</h2>
        </div>
        <a
          href="https://data.jrc.ec.europa.eu/dataset/a601a4a8-9289-4fc4-983a-25d54f957f3a"
          target="_blank"
          rel="noreferrer"
        >
          JRC DBSM R2025 ↗
        </a>
      </div>
      {isPending ? (
        <div className="pilot-state" role="status">
          Loading JRC regional statistics…
        </div>
      ) : error || !data ? (
        <div className="pilot-state" role="alert">
          {error instanceof Error
            ? error.message
            : "JRC regional statistics are unavailable."}
        </div>
      ) : (
        <>
          <div
            className="jrc-region-table"
            role="table"
            aria-label="JRC building stock statistics for four pilot geographies"
          >
            <div className="jrc-region-row jrc-region-header" role="row">
              <span role="columnheader">Geography</span>
              <span role="columnheader">Building records</span>
              <span role="columnheader">Total footprint area</span>
              <span role="columnheader">Median footprint</span>
              <span role="columnheader">Source calculation date</span>
            </div>
            {data.regions.map((region) => (
              <div className="jrc-region-row" role="row" key={region.nuts_id}>
                <span role="cell">
                  <b>{region.pilot_name}</b>
                  <small>
                    {region.nuts_id} · NUTS {region.nuts_level} ·{" "}
                    {region.country_code}
                  </small>
                </span>
                <b role="cell">
                  {number(region.source_statistics.building_count)}
                </b>
                <b role="cell">
                  {number(
                    region.source_statistics.total_building_area_m2 / 1_000_000,
                    1,
                  )}{" "}
                  <i>million m²</i>
                </b>
                <b role="cell">
                  {number(region.source_statistics.median_building_area_m2)}{" "}
                  <i>m²</i>
                </b>
                <span className="jrc-date" role="cell">
                  {region.source_calculated_at.slice(0, 10)}
                </span>
              </div>
            ))}
            <div className="jrc-region-row jrc-region-unavailable" role="row">
              <span role="cell">
                <b>Oberland</b>
                <small>
                  Germany · pilot boundary not mapped to a verified NUTS area
                </small>
              </span>
              <span role="cell">Unavailable</span>
              <span role="cell">Unavailable</span>
              <span role="cell">Unavailable</span>
              <span role="cell">Unavailable</span>
            </div>
          </div>
          <p className="jrc-stock-caveat">
            These are source-reported aggregates for administrative NUTS
            regions. NUTS levels and geographic extents differ, so values are
            not directly comparable as regional performance scores. JRC API
            calculation dates are retained in the data file; they are not
            observation years. The Oberland pilot is omitted because its
            boundary has not been established from a verified source.
          </p>
          <a
            className="jrc-source-link"
            href={data.source_url}
            target="_blank"
            rel="noreferrer"
          >
            Open JRC dataset and license details ↗
          </a>
        </>
      )}
    </section>
  );
}
