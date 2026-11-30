"use client";

import { useQuery } from "@tanstack/react-query";

type StockTable = {
  filename: string;
  role:
    | "residential_global_method"
    | "residential_local_method"
    | "service_sector";
  available: boolean;
  reason?: string;
  source_records?: number;
  geometry?: { crs: string; epsg: number; encoding: string };
  geometry_validation?: {
    status: string;
    invalid_geometries?: number;
    null_geometries?: number;
    empty_geometries?: number;
    non_polygon_geometries?: number;
    invalid_reasons?: Record<string, number>;
  };
  attributes?: string[];
  classification_fields?: {
    building_type: string[];
    construction_period: string[];
  };
  columns?: string[];
};
type StockRegion = {
  pilot_region_id: string;
  name: string;
  country: string;
  datasets: StockTable[];
};
type StockCatalog = {
  release: string;
  doi: string;
  archive_integrity: string;
  member_integrity: string;
  limitations: string[];
  regions: StockRegion[];
};

const tables = [
  { role: "residential_global_method", label: "Residential · global method" },
  { role: "residential_local_method", label: "Residential · local method" },
  { role: "service_sector", label: "Service sector" },
] as const;

async function loadCatalog(): Promise<StockCatalog> {
  const response = await fetch(
    "/data/plantoact-v2.0.0-building-stock-catalog.json",
  );
  if (!response.ok)
    throw new Error(
      `Building stock catalog unavailable (HTTP ${response.status})`,
    );
  const data = (await response.json()) as StockCatalog;
  if (
    data.release !== "V2.0.0" ||
    data.archive_integrity !== "full_archive_md5_verified" ||
    data.regions.length !== 5
  ) {
    throw new Error(
      "Building stock catalog provenance or pilot coverage is incomplete",
    );
  }
  return data;
}

function number(value: number) {
  return new Intl.NumberFormat("en").format(value);
}

export default function BuildingStockCatalog() {
  const { data, isPending, error } = useQuery({
    queryKey: ["plantoact-building-stock-catalog", "V2.0.0"],
    queryFn: loadCatalog,
  });

  if (isPending)
    return (
      <div className="stock-catalog-state" role="status">
        Loading inspected source table metadata…
      </div>
    );
  if (!data || error)
    return (
      <div className="stock-catalog-state" role="alert">
        {error instanceof Error
          ? error.message
          : "Building stock table metadata is unavailable."}
      </div>
    );

  return (
    <section
      id="stock-catalog"
      className="stock-catalog"
      aria-labelledby="stock-catalog-title"
    >
      <div className="stock-catalog-heading">
        <div>
          <span className="drawer-kicker">BUILDING STOCK · SOURCE TABLES</span>
          <h2 id="stock-catalog-title">What the pilot files contain.</h2>
        </div>
        <span className="pilot-release">13 TABLES · {data.release}</span>
      </div>
      <p className="stock-catalog-lede">
        Source row counts from the extracted GeoParquet tables. Global and local
        residential files are alternative methods; their counts must not be
        added together. These are inventory records, not building-specific
        energy results.
      </p>
      <div className="stock-catalog-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Pilot region</th>
              {tables.map((table) => (
                <th scope="col" key={table.role}>
                  {table.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.regions.map((region) => (
              <tr key={region.pilot_region_id}>
                <th scope="row">
                  {region.name}
                  <small>{region.country}</small>
                </th>
                {tables.map((table) => {
                  const source = region.datasets.find(
                    (item) => item.role === table.role,
                  );
                  return (
                    <td key={table.role}>
                      {source?.available &&
                      source.source_records !== undefined ? (
                        <>
                          <b>{number(source.source_records)}</b>
                          <small>source records</small>
                        </>
                      ) : (
                        <>
                          <b className="stock-not-published">Not published</b>
                          <small>
                            {source?.reason ?? "No table in this release"}
                          </small>
                        </>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details className="stock-catalog-details">
        <summary>Inspect table fields and provenance</summary>
        <div className="stock-source-list">
          {data.regions.flatMap((region) =>
            region.datasets
              .filter((table) => table.available)
              .map((table) => {
                const reasonSummary = Object.entries(
                  table.geometry_validation?.invalid_reasons ?? {},
                )
                  .map(
                    ([reason, count]) =>
                      `${number(count)} ${reason.toLowerCase()}`,
                  )
                  .join(", ");
                return (
                  <article key={`${region.pilot_region_id}-${table.filename}`}>
                    <h3>
                      {region.name} ·{" "}
                      {table.filename
                        .replace(".parquet", "")
                        .replaceAll("_", " ")}
                    </h3>
                    <p>
                      {number(table.source_records ?? 0)} source rows ·{" "}
                      {table.geometry?.encoding} · EPSG:{table.geometry?.epsg} (
                      {table.geometry?.crs})
                    </p>
                    <p>
                      Geometry check:{" "}
                      {table.geometry_validation?.status === "passed"
                        ? "passed"
                        : table.geometry_validation?.status === "issues_found"
                          ? "issues found"
                          : "not run"}
                      {table.geometry_validation?.invalid_geometries
                        ? ` · ${number(table.geometry_validation.invalid_geometries)} invalid polygons (${reasonSummary})`
                        : ""}
                    </p>
                    <p>
                      Type fields:{" "}
                      {table.classification_fields?.building_type.join(", ") ||
                        "not provided"}{" "}
                      · Construction-period fields:{" "}
                      {table.classification_fields?.construction_period.join(
                        ", ",
                      ) || "not provided"}
                    </p>
                    <p>
                      Available attributes:{" "}
                      {table.attributes?.join(", ") || "none listed"}
                    </p>
                  </article>
                );
              }),
          )}
        </div>
      </details>
      <ul className="stock-catalog-limitations">
        {data.limitations.map((limitation) => (
          <li key={limitation}>{limitation}</li>
        ))}
      </ul>
      <p className="stock-catalog-attribution">
        Source:{" "}
        <a
          href={`https://doi.org/${data.doi}`}
          target="_blank"
          rel="noreferrer"
        >
          PLANtoACT Task 2.2, V2.0.0
        </a>
        . Archive MD5 and member CRC32 passed before extraction.
      </p>
    </section>
  );
}
