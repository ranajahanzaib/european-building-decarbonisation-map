"use client";

import {
  AttributionControl,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  setWorkerUrl,
} from "maplibre-gl";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

if (typeof window !== "undefined") {
  setWorkerUrl("/maplibre-gl-worker.mjs");
}

const mapTileUrl =
  process.env.NEXT_PUBLIC_MAP_TILE_URL ??
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}";
const mapTileAttribution =
  process.env.NEXT_PUBLIC_MAP_TILE_ATTRIBUTION ??
  "© Esri, HERE, Garmin, USGS, OpenStreetMap contributors";

interface PilotRecord {
  id: string;
  name: string;
  country: string;
  countryCode: string;
  coords: [number, number];
  totalFecGWh: number;
  heatingGWh: number;
  coolingGWh: number;
  buildingCount: number;
  floorAreaM2: number;
  calibrationMethod: string;
  jrcBuildings?: number;
  jrcAreaM2?: number;
}

const PILOTS: PilotRecord[] = [
  {
    id: "oberland-de",
    name: "Oberland",
    country: "Germany",
    countryCode: "DE",
    coords: [11.58, 47.78],
    totalFecGWh: 9375.8,
    heatingGWh: 9364.7,
    coolingGWh: 11.1,
    buildingCount: 286681,
    floorAreaM2: 69045021,
    calibrationMethod: "JRC-Zensus",
  },
  {
    id: "auvergne-rhone-alpes-fr",
    name: "Auvergne-Rhône-Alpes",
    country: "France",
    countryCode: "FR",
    coords: [4.83, 45.76],
    totalFecGWh: 87052.7,
    heatingGWh: 86835.4,
    coolingGWh: 217.3,
    buildingCount: 3524805,
    floorAreaM2: 678450120,
    calibrationMethod: "JRC-BDTOPO",
    jrcBuildings: 6379300,
    jrcAreaM2: 765900000,
  },
  {
    id: "lombardia-it",
    name: "Lombardia",
    country: "Italy",
    countryCode: "IT",
    coords: [9.75, 45.65],
    totalFecGWh: 96233.1,
    heatingGWh: 93856.2,
    coolingGWh: 2376.9,
    buildingCount: 2115332,
    floorAreaM2: 588230100,
    calibrationMethod: "JRC-CENSUARIO",
    jrcBuildings: 3550585,
    jrcAreaM2: 751800000,
  },
  {
    id: "porto-pt",
    name: "Porto Metropolitan Area",
    country: "Portugal",
    countryCode: "PT",
    coords: [-8.62, 41.15],
    totalFecGWh: 10702.2,
    heatingGWh: 9552.1,
    coolingGWh: 1150.1,
    buildingCount: 423653,
    floorAreaM2: 89400200,
    calibrationMethod: "JRC-INE",
    jrcBuildings: 552165,
    jrcAreaM2: 123800000,
  },
  {
    id: "alba-county-ro",
    name: "Alba County",
    country: "Romania",
    countryCode: "RO",
    coords: [23.57, 46.07],
    totalFecGWh: 4686.3,
    heatingGWh: 4672.0,
    coolingGWh: 14.3,
    buildingCount: 160895,
    floorAreaM2: 24150800,
    calibrationMethod: "JRC-INS",
    jrcBuildings: 272915,
    jrcAreaM2: 29100000,
  },
];

const layers = [
  {
    id: "stock",
    name: "Building stock",
    icon: "▦",
    status: "Regional totals (4.7M rows)",
  },
  {
    id: "energy",
    name: "Energy demand",
    icon: "ϟ",
    status: "Calibrated pilot GWh summaries",
  },
  {
    id: "solar",
    name: "Rooftop solar",
    icon: "☼",
    status: "Not in this release",
  },
  {
    id: "lifecycle",
    name: "Lifecycle impact",
    icon: "◌",
    status: "Not in this release",
  },
];

export default function Atlas() {
  const router = useRouter();
  const mapNode = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibreMap | null>(null);
  const markersRef = useRef<Marker[]>([]);

  const [panel, setPanel] = useState<"overview" | "research">("overview");
  const [zoom, setZoom] = useState(3.85);
  const [center, setCenter] = useState<[number, number]>([7.5, 46.2]);
  const [scaleKm, setScaleKm] = useState(500);
  const [webglError, setWebglError] = useState<string | null>(null);
  const [activeLayer, setActiveLayer] = useState<string>("energy");
  const [selectedPilot, setSelectedPilot] = useState<PilotRecord | null>(null);

  const fly = useCallback((location: [number, number], nextZoom: number) => {
    map.current?.flyTo({
      center: location,
      zoom: nextZoom,
      duration: 1400,
      essential: true,
    });
  }, []);

  const selectPilot = useCallback(
    (pilot: PilotRecord) => {
      setSelectedPilot(pilot);
      fly(pilot.coords, 6.2);
    },
    [fly],
  );

  const updateMarkers = useCallback(() => {
    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];
    if (!map.current) return;

    PILOTS.forEach((pilot) => {
      const el = document.createElement("div");
      const isSelected = selectedPilot?.id === pilot.id;
      el.className = `pilot-map-marker ${isSelected ? "active-marker" : ""}`;

      const pin = document.createElement("div");
      pin.className = "marker-pin-wrapper";

      const pulse = document.createElement("div");
      pulse.className = "marker-pulse";

      const dot = document.createElement("div");
      dot.className = "marker-dot";

      pin.appendChild(pulse);
      pin.appendChild(dot);

      const badge = document.createElement("div");
      badge.className = "marker-badge";

      const region = document.createElement("span");
      region.className = "marker-region";
      region.textContent = `${pilot.name} · ${pilot.countryCode}`;

      const stat = document.createElement("span");
      stat.className = "marker-stat";
      if (activeLayer === "stock") {
        stat.textContent = `${(pilot.buildingCount / 1000).toFixed(0)}k bldgs`;
      } else {
        stat.textContent = `${new Intl.NumberFormat("en").format(Math.round(pilot.totalFecGWh))} GWh`;
      }

      badge.appendChild(region);
      badge.appendChild(stat);

      el.appendChild(pin);
      el.appendChild(badge);

      el.addEventListener("click", (e) => {
        e.stopPropagation();
        selectPilot(pilot);
      });

      const marker = new Marker({ element: el })
        .setLngLat(pilot.coords)
        .addTo(map.current!);
      markersRef.current.push(marker);
    });
  }, [activeLayer, selectedPilot, selectPilot]);

  useEffect(() => {
    if (!mapNode.current || map.current) return;
    try {
      const instance = new MapLibreMap({
        container: mapNode.current,
        center: [7.5, 46.2],
        zoom: 3.85,
        minZoom: 2,
        maxZoom: 16,
        pitch: 0,
        attributionControl: false,
        style: {
          version: 8,
          sources: {
            osm: {
              type: "raster",
              tiles: [mapTileUrl],
              tileSize: 256,
              attribution: mapTileAttribution,
            },
          },
          layers: [
            {
              id: "paper-map",
              type: "raster",
              source: "osm",
              paint: {
                "raster-saturation": -0.12,
                "raster-contrast": 0.05,
                "raster-brightness-max": 0.98,
              },
            },
          ],
        },
      });
      map.current = instance;
      instance.addControl(
        new NavigationControl({ showCompass: false }),
        "bottom-right",
      );
      instance.addControl(
        new AttributionControl({ compact: false }),
        "top-right",
      );

      const syncMapReadout = () => {
        const currentZoom = instance.getZoom();
        const currentCenter = instance.getCenter();
        setZoom(currentZoom);
        setCenter([currentCenter.lng, currentCenter.lat]);
        const kmPer100px =
          (156543.03392 * Math.cos((currentCenter.lat * Math.PI) / 180) * 100) /
          2 ** currentZoom /
          1000;
        const magnitude = 10 ** Math.floor(Math.log10(kmPer100px));
        const nice =
          [1, 2, 5, 10]
            .filter((value) => value * magnitude <= kmPer100px)
            .at(-1) ?? 1;
        setScaleKm(nice * magnitude);
      };
      instance.on("move", syncMapReadout);

      instance.on("load", () => {
        try {
          instance.addSource("pilot-territories", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: PILOTS.map((p) => ({
                type: "Feature",
                properties: {
                  id: p.id,
                  name: p.name,
                },
                geometry: {
                  type: "Point",
                  coordinates: p.coords,
                },
              })),
            },
          });

          instance.addLayer({
            id: "pilot-territory-fill",
            type: "circle",
            source: "pilot-territories",
            paint: {
              "circle-radius": [
                "interpolate",
                ["linear"],
                ["zoom"],
                3,
                16,
                5,
                34,
                7,
                68,
                10,
                160,
              ],
              "circle-color": "#2d6a4f",
              "circle-opacity": 0.22,
              "circle-stroke-width": 2,
              "circle-stroke-color": "#1b4332",
              "circle-stroke-opacity": 0.6,
            },
          });
        } catch {
          // ignore layer add if style reloads
        }
        updateMarkers();
      });

      syncMapReadout();
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "WebGL initialization error";
      setTimeout(() => {
        setWebglError(message);
      }, 0);
    }
    return () => {
      map.current?.remove();
      map.current = null;
    };
  }, [updateMarkers]);

  useEffect(() => {
    updateMarkers();
  }, [updateMarkers]);

  return (
    <main className="atlas-shell">
      <header className="topbar">
        <a className="brand" href="#atlas" aria-label="Carbon Atlas home">
          <span className="brand-mark">
            C<span>◦</span>
          </span>
          <span className="brand-name">
            CARBON <b>ATLAS</b>
            <small>EUROPEAN BUILDING STOCK</small>
          </span>
        </a>
        <nav className="topnav" aria-label="Main navigation">
          <button
            className={panel === "overview" ? "nav-active" : ""}
            onClick={() => setPanel("overview")}
          >
            Atlas
          </button>
          <button
            onClick={() => {
              setPanel("research");
              fly([10, 51], 4.1);
            }}
          >
            Research
          </button>
          <button onClick={() => router.push("/research/methodology")}>
            Methodology
          </button>
        </nav>
        <div className="top-status">
          <span className="status-dot" /> RESEARCH PREVIEW <i>·</i> V 0.1
        </div>
      </header>

      <section className="workspace" id="atlas">
        <aside className="side-panel">
          <div className="eyebrow">
            <span>EUROPE</span>
            <span className="eyebrow-line" />
            <span>ATLAS</span>
          </div>
          <h1>
            Buildings
            <br />
            shape our
            <br />
            <em>climate.</em>
          </h1>
          <p className="intro">
            Explore the evidence behind Europe’s building stock and its path to
            decarbonisation.
          </p>
          <div className="rule" />
          <div className="section-heading">
            <span>DATA AVAILABILITY</span>
            <span className="muted-label">01 — 04</span>
          </div>
          <div
            className="layer-list"
            role="list"
            aria-label="Data availability"
          >
            {layers.map((layer, index) => {
              const isSelectable =
                layer.id === "energy" || layer.id === "stock";
              const isLayerActive = activeLayer === layer.id;
              return (
                <div
                  key={layer.id}
                  className={`layer-row ${isSelectable ? "cursor-pointer" : ""}`}
                  role="listitem"
                  style={{
                    cursor: isSelectable ? "pointer" : "default",
                    background: isLayerActive
                      ? "rgba(45, 106, 79, 0.08)"
                      : "transparent",
                  }}
                  onClick={() => {
                    if (isSelectable) setActiveLayer(layer.id);
                  }}
                >
                  <span className="layer-number">0{index + 1}</span>
                  <span className="layer-icon">{layer.icon}</span>
                  <span className="layer-copy">
                    <b
                      style={{
                        color: isLayerActive ? "#1b4332" : "inherit",
                      }}
                    >
                      {layer.name}
                    </b>
                    <small>{layer.status}</small>
                  </span>
                  <span
                    className="layer-state"
                    aria-hidden="true"
                    style={{
                      color: isLayerActive ? "#1b4332" : "#a0a399",
                      fontWeight: isLayerActive ? "bold" : "normal",
                    }}
                  >
                    {isLayerActive ? "●" : "—"}
                  </span>
                </div>
              );
            })}
          </div>
          <div className="unavailable-card">
            <span className="mini-mark">i</span>
            <div>
              <b>Building data unavailable</b>
              <p>
                The five PLANtoACT summaries are regional aggregates, not
                building-level measurements, and are not mapped to individual
                buildings.
              </p>
            </div>
          </div>
          <div className="panel-spacer" />
          <div className="coverage">
            <div className="section-heading">
              <span>ENERGY MODEL COVERAGE</span>
              <span className="muted-label">PLANtoACT</span>
            </div>
            <p>
              Calibrated regional summaries are available for five documented
              pilot regions.
            </p>
            <a href="/research/pilots">
              VIEW PILOT RESULTS <span>↗</span>
            </a>
          </div>
          <div className="sidebar-foot">
            <span>
              DATA: <b>5 PILOT SUMMARIES</b>
            </span>
            <span>PLANtoACT V2.0.0</span>
          </div>
        </aside>

        <section
          className="map-stage"
          aria-label="European geographic context map"
        >
          <div ref={mapNode} className="map-canvas" />
          {webglError && (
            <div
              style={{
                position: "absolute",
                inset: 0,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                background: "#f4f3ef",
                color: "#4a5568",
                padding: "2rem",
                textAlign: "center",
                zIndex: 2,
              }}
            >
              <div>
                <p
                  style={{
                    fontWeight: 600,
                    fontSize: "1.1rem",
                    marginBottom: "0.5rem",
                  }}
                >
                  Interactive Map Canvas
                </p>
                <p style={{ fontSize: "0.9rem", maxWidth: "420px" }}>
                  WebGL2 hardware acceleration is required for the interactive
                  basemap canvas.
                </p>
              </div>
            </div>
          )}
          <div className="map-wash" />

          {/* Interactive Floating Pilot Detail Card */}
          {selectedPilot && (
            <div
              className="pilot-map-card"
              role="region"
              aria-label={`Pilot data for ${selectedPilot.name}`}
            >
              <div className="pilot-card-top">
                <span className="pilot-card-kicker">
                  PILOT TERRITORY · {selectedPilot.country.toUpperCase()}
                </span>
                <button
                  className="pilot-card-close"
                  onClick={() => setSelectedPilot(null)}
                  aria-label="Close pilot card"
                >
                  ×
                </button>
              </div>
              <h2 className="pilot-card-title">{selectedPilot.name}</h2>
              <div className="pilot-card-country">
                {selectedPilot.country} · PLANtoACT V2.0.0 Calibrated Pilot
              </div>

              <div className="pilot-card-metrics">
                <div className="pilot-card-stat">
                  <span className="pilot-card-stat-label">
                    Total Final Energy
                  </span>
                  <span className="pilot-card-stat-value">
                    {new Intl.NumberFormat("en", {
                      maximumFractionDigits: 1,
                    }).format(selectedPilot.totalFecGWh)}{" "}
                    <small style={{ fontSize: "9px", fontWeight: "normal" }}>
                      GWh
                    </small>
                  </span>
                  <span className="pilot-card-stat-detail">
                    Space heating, DHW & cooling
                  </span>
                </div>
                <div className="pilot-card-stat">
                  <span className="pilot-card-stat-label">Heating + DHW</span>
                  <span className="pilot-card-stat-value">
                    {new Intl.NumberFormat("en", {
                      maximumFractionDigits: 1,
                    }).format(selectedPilot.heatingGWh)}{" "}
                    <small style={{ fontSize: "9px", fontWeight: "normal" }}>
                      GWh
                    </small>
                  </span>
                  <span className="pilot-card-stat-detail">
                    {(
                      (selectedPilot.heatingGWh / selectedPilot.totalFecGWh) *
                      100
                    ).toFixed(1)}
                    % of total demand
                  </span>
                </div>
                <div className="pilot-card-stat">
                  <span className="pilot-card-stat-label">
                    Modeled Buildings
                  </span>
                  <span className="pilot-card-stat-value">
                    {new Intl.NumberFormat("en").format(
                      selectedPilot.buildingCount,
                    )}
                  </span>
                  <span className="pilot-card-stat-detail">
                    Calibrated stock rows
                  </span>
                </div>
                <div className="pilot-card-stat">
                  <span className="pilot-card-stat-label">Floor Area</span>
                  <span className="pilot-card-stat-value">
                    {(selectedPilot.floorAreaM2 / 1_000_000).toFixed(1)}M{" "}
                    <small style={{ fontSize: "9px", fontWeight: "normal" }}>
                      m²
                    </small>
                  </span>
                  <span className="pilot-card-stat-detail">
                    Total heated & cooled
                  </span>
                </div>
              </div>

              <div className="pilot-card-meta">
                <div>
                  Calibration Method:{" "}
                  <span>{selectedPilot.calibrationMethod}</span>
                </div>
                {selectedPilot.jrcBuildings && (
                  <div style={{ marginTop: "4px" }}>
                    JRC DBSM Benchmark:{" "}
                    <span>
                      {new Intl.NumberFormat("en").format(
                        selectedPilot.jrcBuildings,
                      )}{" "}
                      bldgs
                    </span>{" "}
                    ({(selectedPilot.jrcAreaM2! / 1_000_000).toFixed(1)}M m²
                    footprint)
                  </div>
                )}
              </div>

              <a href="/research/pilots" className="pilot-card-link">
                EXPLORE FULL REGIONAL RESULTS ↗
              </a>
            </div>
          )}

          <div className="map-topline">
            <div>
              <span className="live-mark" /> GEOGRAPHIC CONTEXT{" "}
              <span className="tiny-sep">/</span> EUROPE
            </div>
            <button
              onClick={() => {
                setSelectedPilot(null);
                fly([7.5, 46.2], 3.85);
              }}
            >
              ⌖ <span>RESET VIEW</span>
            </button>
          </div>
          <div className="map-coord">
            {Math.abs(center[1]).toFixed(2)}°{center[1] >= 0 ? "N" : "S"}{" "}
            <span>·</span> {Math.abs(center[0]).toFixed(2)}°
            {center[0] >= 0 ? "E" : "W"}
          </div>
          <div className="map-bottom">
            <div className="scale">
              <span />
              <i>0</i>
              <i>{scaleKm} km</i>
            </div>
            <div className="zoom-readout">
              ZOOM <b>{zoom.toFixed(1)}</b>
            </div>
          </div>
          <div className="location-shortcuts">
            <button
              onClick={() => {
                const p = PILOTS.find(
                  (item) => item.id === "auvergne-rhone-alpes-fr",
                )!;
                selectPilot(p);
              }}
            >
              FR <span>France</span>
            </button>
            <button
              onClick={() => {
                const p = PILOTS.find((item) => item.id === "oberland-de")!;
                selectPilot(p);
              }}
            >
              DE <span>Germany</span>
            </button>
            <button
              onClick={() => {
                const p = PILOTS.find((item) => item.id === "lombardia-it")!;
                selectPilot(p);
              }}
            >
              IT <span>Italy</span>
            </button>
            <button
              onClick={() => {
                const p = PILOTS.find((item) => item.id === "porto-pt")!;
                selectPilot(p);
              }}
            >
              PT <span>Portugal</span>
            </button>
            <button
              onClick={() => {
                const p = PILOTS.find((item) => item.id === "alba-county-ro")!;
                selectPilot(p);
              }}
            >
              RO <span>Romania</span>
            </button>
          </div>
          <div className="map-notice">
            BASEMAP ONLY <span>·</span> ANALYTICAL DATA UNAVAILABLE
          </div>
          {panel === "research" && (
            <div className="research-drawer">
              <button
                className="drawer-close"
                onClick={() => setPanel("overview")}
                aria-label="Close research panel"
              >
                ×
              </button>
              <span className="drawer-kicker">DATA COVERAGE</span>
              <h2>Evidence before inference.</h2>
              <p>
                The map provides geographic context only. PLANtoACT V2.0.0
                summaries are calibrated regional aggregates. The research pages
                also catalog building-stock table metadata for all five pilots;
                their geometries are not served by the app. JRC contributes
                regional building-stock statistics for four NUTS geographies.
              </p>
              <div className="drawer-links">
                <span>JRC DBSM R2025</span>
                <b>4 NUTS AREAS</b>
              </div>
              <div className="drawer-links">
                <span>PLANtoACT PILOT SUMMARIES</span>
                <b>5 PILOT REGIONS</b>
              </div>
              <div className="drawer-links">
                <span>KU LEUVEN LIFECYCLE DATA</span>
                <b>NOT INCLUDED</b>
              </div>
              <a href="/research">
                OPEN RESEARCH CENTER <span>↗</span>
              </a>
              <br />
              <a href="/research/coverage">
                VIEW COVERAGE MATRIX <span>↗</span>
              </a>
              <br />
              <a href="/research/datasets">
                OPEN DATASET REGISTER <span>↗</span>
              </a>
              <br />
              <a href="/research/quality">
                VIEW QUALITY CHECKS <span>↗</span>
              </a>
              <br />
              <a href="/research/pilots">
                EXPLORE PILOT RESULTS <span>↗</span>
              </a>
              <br />
              <a href="/research/pilots#stock-catalog">
                OPEN STOCK TABLE CATALOG <span>↗</span>
              </a>
              <br />
              <a href="/research/methodology">
                OPEN METHODOLOGY <span>↗</span>
              </a>
            </div>
          )}
        </section>
      </section>
      <footer className="footer">
        <span>
          MAPPING THE ENVIRONMENTAL FUTURE OF EUROPE’S BUILT ENVIRONMENT.
        </span>
        <span>
          DATA ·{" "}
          <a href="/research/pilots">PLANtoACT V2.0.0 SOURCE AND LICENSE</a>{" "}
          <i>·</i> MAP ©{" "}
          <a
            href="https://www.openstreetmap.org/copyright"
            target="_blank"
            rel="noreferrer"
          >
            OPENSTREETMAP CONTRIBUTORS
          </a>
        </span>
      </footer>
    </main>
  );
}
