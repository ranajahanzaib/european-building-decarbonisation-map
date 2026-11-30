"use client";

import { useQuery } from "@tanstack/react-query";
import { scaleBand, scaleLinear } from "d3";
import { useMemo, useState } from "react";

type Pilot = {
  pilot_region_id: string;
  name: string;
  country: string;
  source_region_code: string;
  source_method: string;
  source_rows: number;
  reference_period: string;
  evidence: string;
  totals: Record<string, number>;
};
type PilotData = {
  dataset: string;
  release: string;
  doi: string;
  license: string;
  attribution: string;
  pilots: Pilot[];
};

const metrics = [
  {
    key: "total_fec_heating_GWh",
    label: "Heating + hot water",
    sublabel: "space heat and DHW",
  },
  {
    key: "total_fec_cooling_GWh",
    label: "Space cooling",
    sublabel: "final energy",
  },
  {
    key: "total_fec_GWh",
    label: "Total final energy",
    sublabel: "heating + cooling",
  },
] as const;

async function loadPilotData(): Promise<PilotData> {
  const response = await fetch("/data/plantoact-v2.0.0-pilot-summaries.json");
  if (!response.ok)
    throw new Error(
      `Pilot source summaries unavailable (HTTP ${response.status})`,
    );
  const data = (await response.json()) as PilotData;
  if (
    data.release !== "V2.0.0" ||
    !Array.isArray(data.pilots) ||
    data.pilots.length !== 5
  ) {
    throw new Error(
      "Pilot source summary manifest did not pass release and coverage checks",
    );
  }
  return data;
}

function number(value: number, digits = 1) {
  return new Intl.NumberFormat("en", { maximumFractionDigits: digits }).format(
    value,
  );
}

export default function PilotSummaryExplorer() {
  const [metricKey, setMetricKey] =
    useState<(typeof metrics)[number]["key"]>("total_fec_GWh");
  const [selectedId, setSelectedId] = useState("oberland-de");
  const { data, isPending, error } = useQuery({
    queryKey: ["plantoact-pilot-summaries", "V2.0.0"],
    queryFn: loadPilotData,
  });
  const selected =
    data?.pilots.find((pilot) => pilot.pilot_region_id === selectedId) ??
    data?.pilots[0];
  const metric = metrics.find((item) => item.key === metricKey) ?? metrics[2];
  const chart = useMemo(() => {
    if (!data) return null;
    const width = 760;
    const height = 280;
    const margin = { top: 18, right: 102, bottom: 12, left: 205 };
    const values = data.pilots.map((pilot) => pilot.totals[metricKey] ?? 0);
    const x = scaleLinear()
      .domain([0, Math.max(...values) * 1.12 || 1])
      .range([margin.left, width - margin.right])
      .nice();
    const y = scaleBand<string>()
      .domain(data.pilots.map((pilot) => pilot.pilot_region_id))
      .range([margin.top, height - margin.bottom])
      .padding(0.34);
    return { width, height, margin, x, y, ticks: x.ticks(5), values };
  }, [data, metricKey]);

  if (isPending)
    return (
      <div className="pilot-state" role="status">
        Loading validated pilot summaries…
      </div>
    );
  if (error || !data || !selected || !chart)
    return (
      <div className="pilot-state" role="alert">
        {error instanceof Error
          ? error.message
          : "Pilot summaries are unavailable."}
      </div>
    );

  return (
    <div className="pilot-explorer">
      <div
        className="pilot-metric-tabs"
        role="group"
        aria-label="Choose final energy metric"
      >
        {metrics.map((item) => (
          <button
            key={item.key}
            className={metricKey === item.key ? "active" : ""}
            aria-pressed={metricKey === item.key}
            onClick={() => setMetricKey(item.key)}
          >
            <b>{item.label}</b>
            <small>{item.sublabel}</small>
          </button>
        ))}
      </div>

      <section className="pilot-chart-card" aria-labelledby="pilot-chart-title">
        <div className="pilot-chart-heading">
          <div>
            <span className="drawer-kicker">MODELLED FINAL ENERGY · GWh</span>
            <h2 id="pilot-chart-title">{metric.label} by pilot region</h2>
          </div>
          <span className="pilot-release">PLANtoACT · V2.0.0</span>
        </div>
        <div className="pilot-chart-scroll">
          <svg
            viewBox={`0 0 ${chart.width} ${chart.height}`}
            role="img"
            aria-label={`${metric.label} source totals for five PLANtoACT pilot regions`}
          >
            {chart.ticks.map((tick) => (
              <g key={tick} className="chart-tick">
                <line
                  x1={chart.x(tick)}
                  x2={chart.x(tick)}
                  y1={chart.margin.top - 2}
                  y2={chart.height - chart.margin.bottom}
                />
                <text x={chart.x(tick)} y={chart.height - 1}>
                  {number(tick, 0)}
                </text>
              </g>
            ))}
            {data.pilots.map((pilot) => {
              const value = pilot.totals[metricKey] ?? 0;
              const y = chart.y(pilot.pilot_region_id) ?? 0;
              const barHeight = chart.y.bandwidth();
              return (
                <g
                  key={pilot.pilot_region_id}
                  className={`pilot-bar ${pilot.pilot_region_id === selectedId ? "chosen" : ""}`}
                  onClick={() => setSelectedId(pilot.pilot_region_id)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ")
                      setSelectedId(pilot.pilot_region_id);
                  }}
                  role="button"
                  tabIndex={0}
                  aria-label={`${pilot.name}, ${number(value)} GWh`}
                >
                  <text
                    className="pilot-bar-label"
                    x={chart.margin.left - 12}
                    y={y + barHeight / 2 + 4}
                    textAnchor="end"
                  >
                    {pilot.name}
                  </text>
                  <rect
                    x={chart.margin.left}
                    y={y}
                    width={Math.max(1, chart.x(value) - chart.margin.left)}
                    height={barHeight}
                    rx={2}
                  />
                  <text
                    className="pilot-bar-value"
                    x={chart.x(value) + 8}
                    y={y + barHeight / 2 + 4}
                  >
                    {number(value)} <tspan>GWh</tspan>
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
        <p className="pilot-chart-caveat">
          Absolute regional totals describe different pilot area sizes and
          modeled stock. They are not a ranking of building performance.
        </p>
      </section>

      <div className="pilot-region-grid">
        <section className="pilot-picker" aria-label="Choose pilot region">
          <span className="drawer-kicker">SUPPORTED PILOTS · 05</span>
          {data.pilots.map((pilot) => (
            <button
              key={pilot.pilot_region_id}
              className={selectedId === pilot.pilot_region_id ? "active" : ""}
              aria-pressed={selectedId === pilot.pilot_region_id}
              onClick={() => setSelectedId(pilot.pilot_region_id)}
            >
              <span className="pilot-country">
                {pilot.source_region_code.toUpperCase()}
              </span>
              <span className="pilot-name">
                <b>{pilot.name}</b>
                <small>{pilot.country}</small>
              </span>
              <span className="pilot-select-arrow">↗</span>
            </button>
          ))}
        </section>
        <section className="pilot-detail" aria-live="polite">
          <span className="drawer-kicker">
            PILOT PROFILE · {selected.source_region_code.toUpperCase()}
          </span>
          <h2>{selected.name}</h2>
          <p className="pilot-country-line">
            {selected.country} <span>·</span> {selected.source_method}
          </p>
          <div className="pilot-stat-grid">
            <div>
              <span>HEATING + HOT WATER</span>
              <b>
                {number(selected.totals.total_fec_heating_GWh)} <i>GWh</i>
              </b>
            </div>
            <div>
              <span>SPACE COOLING</span>
              <b>
                {number(selected.totals.total_fec_cooling_GWh)} <i>GWh</i>
              </b>
            </div>
            <div>
              <span>TOTAL FINAL ENERGY</span>
              <b>
                {number(selected.totals.total_fec_GWh)} <i>GWh</i>
              </b>
            </div>
            <div>
              <span>FLOOR AREA IN SUMMARY</span>
              <b>
                {number(selected.totals.floor_area_m2 / 1_000_000, 2)}{" "}
                <i>million m²</i>
              </b>
            </div>
          </div>
          <dl className="pilot-provenance">
            <div>
              <dt>Evidence</dt>
              <dd>Statistically calibrated source result</dd>
            </div>
            <div>
              <dt>Method</dt>
              <dd>{selected.source_method}</dd>
            </div>
            <div>
              <dt>Reference period</dt>
              <dd>Not specified in source summary</dd>
            </div>
            <div>
              <dt>Coverage</dt>
              <dd>PLANtoACT pilot region only</dd>
            </div>
            <div>
              <dt>Source rows aggregated</dt>
              <dd>{selected.source_rows} type × construction-period groups</dd>
            </div>
          </dl>
        </section>
      </div>

      <details className="pilot-provenance-details">
        <summary>Source, processing and limitations</summary>
        <p>
          {data.attribution ??
            "PLANtoACT Task 2.2, Eurac Research; Zenodo record 22671729, version V2.0.0."}{" "}
          The chart aggregates the region’s recommended{" "}
          <code>summary-final.csv</code>; heating and hot water include domestic
          hot water, and total energy is heating plus cooling. Residential and
          service-sector values are combined. The summary does not state a
          reference period. No emission factor is applied.
        </p>
        <p>
          Each consumed archive member passed the ZIP CRC32 check, and its
          SHA-256 digest is recorded with the ingestion metadata. The optional
          full-archive workflow verifies Zenodo’s published MD5 before
          extraction. Redistribution of the derived database is under{" "}
          <a
            href="https://opendatacommons.org/licenses/odbl/1-0/"
            target="_blank"
            rel="noreferrer"
          >
            ODbL 1.0
          </a>
          .
        </p>
        <a
          href="https://zenodo.org/records/22671729"
          target="_blank"
          rel="noreferrer"
        >
          Open Zenodo source ↗
        </a>
      </details>
    </div>
  );
}
