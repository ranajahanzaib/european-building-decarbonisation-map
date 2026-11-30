use axum::{
    Json, Router,
    extract::{Path, State},
    http::{HeaderValue, StatusCode, header},
    response::{IntoResponse, Response},
    routing::get,
};
use serde::Serialize;
use serde_json::{Value, json};
use std::{env, net::SocketAddr, sync::Arc, time::Duration};
use tower_http::{compression::CompressionLayer, timeout::TimeoutLayer, trace::TraceLayer};

#[derive(Clone)]
struct AppState {
    dataset: Arc<Value>,
    stock: Arc<Value>,
    stock_catalog: Arc<Value>,
}

#[derive(Serialize)]
struct ApiError {
    error: ErrorBody,
}

#[derive(Serialize)]
struct ErrorBody {
    code: &'static str,
    message: &'static str,
    available: bool,
    reason: &'static str,
}

fn unavailable(message: &'static str, reason: &'static str) -> Response {
    let body = ApiError {
        error: ErrorBody {
            code: "data_unavailable",
            message,
            available: false,
            reason,
        },
    };
    (StatusCode::NOT_FOUND, Json(body)).into_response()
}

async fn health() -> Json<Value> {
    Json(json!({"status":"ok","service":"carbon-atlas-api"}))
}

async fn openapi() -> Json<Value> {
    Json(json!({
        "openapi":"3.1.0",
        "info":{"title":"European Building Stock Carbon Atlas API","version":"0.1.0"},
        "paths":{
            "/api/v1/health":{"get":{"summary":"Check service health","responses":{"200":{"description":"Service is running"}}}},
            "/api/v1/sources":{"get":{"summary":"List ingested data sources","responses":{"200":{"description":"Source attribution and releases"}}}},
            "/api/v1/datasets":{"get":{"summary":"List locally available datasets","responses":{"200":{"description":"Dataset metadata and geographic coverage"}}}},
            "/api/v1/coverage":{"get":{"summary":"List metric coverage by pilot","responses":{"200":{"description":"Availability at the supported regional resolution"}}}},
            "/api/v1/regions":{"get":{"summary":"List PLANtoACT pilot summaries","responses":{"200":{"description":"Five documented pilot summaries"}}}},
            "/api/v1/regions/{id}/statistics":{"get":{"summary":"Get supported regional energy summary","parameters":[{"name":"id","in":"path","required":true,"schema":{"type":"string"}}],"responses":{"200":{"description":"PLANtoACT regional final-energy summary"},"404":{"description":"No supported pilot summary"}}}},
            "/api/v1/regions/{id}/building-stock":{"get":{"summary":"Get JRC regional building-stock aggregate","parameters":[{"name":"id","in":"path","required":true,"schema":{"type":"string"}}],"responses":{"200":{"description":"Source-reported NUTS aggregate"},"404":{"description":"No verified NUTS aggregate for this region"}}}},
            "/api/v1/regions/{id}/building-stock-tables":{"get":{"summary":"Get PLANtoACT building-stock table metadata for a pilot","parameters":[{"name":"id","in":"path","required":true,"schema":{"type":"string"}}],"responses":{"200":{"description":"Source table row counts, fields, and geometry metadata; no features"},"404":{"description":"No table metadata for this pilot"}}}},
            "/api/v1/buildings/{id}/energy":{"get":{"summary":"Get building-level PLANtoACT energy","parameters":[{"name":"id","in":"path","required":true,"schema":{"type":"string"}}],"responses":{"404":{"description":"Building-level source data are unavailable"}}}}
        }
    }))
}

async fn sources() -> Json<Value> {
    Json(json!({"sources":[
        {"id":"plantoact-task-2.2","name":"PLANtoACT Task 2.2: Building Stock Analysis Data","release":"V2.0.0","doi":"10.5281/zenodo.22671729","license":"ODbL-1.0"},
        {"id":"jrc-dbsm-r2025","name":"JRC Digital Building Stock Model","release":"R2025","url":"https://data.jrc.ec.europa.eu/dataset/a601a4a8-9289-4fc4-983a-25d54f957f3a","license":"ODbL-1.0"}
    ]}))
}

async fn datasets(State(state): State<AppState>) -> Json<Value> {
    let energy_pilots = state.dataset["pilots"].as_array().map_or(0, Vec::len);
    let stock_regions = state.stock["regions"].as_array().map_or(0, Vec::len);
    let stock_tables = state.stock_catalog["source_tables_available"]
        .as_u64()
        .unwrap_or(0);
    let stock_table_regions = state.stock_catalog["regions"]
        .as_array()
        .map_or(0, Vec::len);
    Json(json!({"datasets":[
        {"id":"plantoact-v2.0.0-pilot-summaries","release":"V2.0.0","available_regions":energy_pilots,"geographic_resolution":"pilot-region summary","building_records":false},
        {"id":"plantoact-v2.0.0-building-stock-table-catalog","release":"V2.0.0","available_regions":stock_table_regions,"source_tables":stock_tables,"geographic_resolution":"pilot-region source tables","building_records_served":false,"geometry_served":false},
        {"id":"jrc-dbsm-r2025-pilot-region-stats","release":"R2025","available_regions":stock_regions,"geographic_resolution":"NUTS regional aggregate","building_records":false}
    ]}))
}

async fn coverage(State(state): State<AppState>) -> Json<Value> {
    let energy = state.dataset["pilots"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    let stock = state.stock["regions"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    let stock_catalog = state.stock_catalog["regions"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    let regions: Vec<Value> = energy
        .iter()
        .map(|pilot| {
            let id = pilot["pilot_region_id"].as_str().unwrap_or_default();
            let has_stock = stock.iter().any(|item| item["pilot_region_id"] == id);
            let has_stock_catalog = stock_catalog.iter().any(|item| item["pilot_region_id"] == id);
            json!({
                "pilot_region_id": id,
                "name": pilot["name"],
                "plantoact_final_energy_summary": "available",
                "jrc_regional_stock_statistics": if has_stock { "available" } else { "unavailable" },
                "plantoact_building_stock_table_metadata": if has_stock_catalog { "available" } else { "unavailable" },
                "individual_building_footprints": "not_served",
                "building_level_energy": "unavailable",
                "building_footprints": "not_served",
                "solar_potential": "unavailable",
                "operational_carbon": "unavailable"
            })
        })
        .collect();
    Json(json!({"geographic_scope":"five PLANtoACT pilots","regions":regions}))
}

async fn pilots(State(state): State<AppState>) -> Response {
    let mut response = Json(state.dataset.as_ref().clone()).into_response();
    response.headers_mut().insert(
        header::CACHE_CONTROL,
        HeaderValue::from_static("public, max-age=300, stale-while-revalidate=3600"),
    );
    response
}

async fn pilot(Path(id): Path<String>, State(state): State<AppState>) -> Response {
    let found = state
        .dataset
        .get("pilots")
        .and_then(Value::as_array)
        .and_then(|items| items.iter().find(|item| item["pilot_region_id"] == id));
    match found {
        Some(item) => Json(item.clone()).into_response(),
        None => unavailable(
            "No PLANtoACT summary is available for this region.",
            "energy_summaries_are_limited_to_five_documented_pilot_regions",
        ),
    }
}

async fn building_stock(Path(id): Path<String>, State(state): State<AppState>) -> Response {
    let found = state
        .stock
        .get("regions")
        .and_then(Value::as_array)
        .and_then(|items| items.iter().find(|item| item["pilot_region_id"] == id));
    match found {
        Some(item) => {
            let mut response = Json(item.clone()).into_response();
            response.headers_mut().insert(
                header::CACHE_CONTROL,
                HeaderValue::from_static("public, max-age=3600, stale-while-revalidate=86400"),
            );
            response
        }
        None => unavailable(
            "No JRC building-stock aggregate is available for this region.",
            "regional_inventory_statistics_are_available_for_four_verified_nuts_geographies",
        ),
    }
}

async fn building_stock_tables(Path(id): Path<String>, State(state): State<AppState>) -> Response {
    let found = state
        .stock_catalog
        .get("regions")
        .and_then(Value::as_array)
        .and_then(|items| items.iter().find(|item| item["pilot_region_id"] == id));
    match found {
        Some(item) => {
            let mut response = Json(item.clone()).into_response();
            response.headers_mut().insert(
                header::CACHE_CONTROL,
                HeaderValue::from_static("public, max-age=3600, stale-while-revalidate=86400"),
            );
            response
        }
        None => unavailable(
            "No PLANtoACT building-stock table metadata is available for this region.",
            "source_table_metadata_is_limited_to_five_documented_pilot_regions",
        ),
    }
}

async fn building_energy(Path(_id): Path<String>) -> Response {
    unavailable(
        "PLANtoACT V2.0.0 building-stock tables do not contain building-level energy estimates.",
        "regional_energy_summaries_cannot_be_assigned_to_individual_building_records",
    )
}

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt()
        .with_env_filter(
            env::var("RUST_LOG").unwrap_or_else(|_| "carbon_atlas_api=info,tower_http=info".into()),
        )
        .init();

    let path = env::var("CARBON_ATLAS_PILOT_DATA")
        .unwrap_or_else(|_| "apps/web/public/data/plantoact-v2.0.0-pilot-summaries.json".into());
    let contents = std::fs::read_to_string(&path)
        .unwrap_or_else(|error| panic!("Cannot read pilot summary data at {path}: {error}"));
    let dataset: Value = serde_json::from_str(&contents)
        .unwrap_or_else(|error| panic!("Invalid pilot summary JSON at {path}: {error}"));
    assert!(
        dataset["pilots"].as_array().is_some(),
        "pilot data must contain a pilots array"
    );

    let stock_path = env::var("CARBON_ATLAS_JRC_DATA")
        .unwrap_or_else(|_| "apps/web/public/data/jrc-dbsm-r2025-pilot-region-stats.json".into());
    let stock_contents = std::fs::read_to_string(&stock_path).unwrap_or_else(|error| {
        panic!("Cannot read JRC regional statistics at {stock_path}: {error}")
    });
    let stock: Value = serde_json::from_str(&stock_contents).unwrap_or_else(|error| {
        panic!("Invalid JRC regional statistics JSON at {stock_path}: {error}")
    });
    assert!(
        stock["regions"].as_array().is_some(),
        "JRC regional statistics must contain a regions array"
    );

    let catalog_path = env::var("CARBON_ATLAS_STOCK_CATALOG").unwrap_or_else(|_| {
        "apps/web/public/data/plantoact-v2.0.0-building-stock-catalog.json".into()
    });
    let catalog_contents = std::fs::read_to_string(&catalog_path).unwrap_or_else(|error| {
        panic!("Cannot read PLANtoACT stock catalog at {catalog_path}: {error}")
    });
    let stock_catalog: Value = serde_json::from_str(&catalog_contents).unwrap_or_else(|error| {
        panic!("Invalid PLANtoACT stock catalog JSON at {catalog_path}: {error}")
    });
    assert!(
        stock_catalog["regions"].as_array().is_some(),
        "PLANtoACT stock catalog must contain a regions array"
    );

    let state = AppState {
        dataset: Arc::new(dataset),
        stock: Arc::new(stock),
        stock_catalog: Arc::new(stock_catalog),
    };
    let app = app_router(state)
        .layer(CompressionLayer::new())
        .layer(TimeoutLayer::with_status_code(
            StatusCode::GATEWAY_TIMEOUT,
            Duration::from_secs(10),
        ))
        .layer(TraceLayer::new_for_http());

    let address: SocketAddr = env::var("API_ADDR")
        .unwrap_or_else(|_| "127.0.0.1:8080".into())
        .parse()
        .expect("API_ADDR must be a socket address");
    let listener = tokio::net::TcpListener::bind(address)
        .await
        .expect("bind API listener");
    tracing::info!(%address, "Carbon Atlas API listening");
    axum::serve(listener, app).await.expect("serve API");
}

fn app_router(state: AppState) -> Router {
    Router::new()
        .route("/api/v1/health", get(health))
        .route("/api/v1/openapi.json", get(openapi))
        .route("/api/v1/sources", get(sources))
        .route("/api/v1/datasets", get(datasets))
        .route("/api/v1/coverage", get(coverage))
        .route("/api/v1/regions", get(pilots))
        .route("/api/v1/regions/{id}/statistics", get(pilot))
        .route("/api/v1/regions/{id}/building-stock", get(building_stock))
        .route(
            "/api/v1/regions/{id}/building-stock-tables",
            get(building_stock_tables),
        )
        .route("/api/v1/buildings/{id}/energy", get(building_energy))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::{body::Body, http::Request};
    use tower::ServiceExt;

    fn test_app() -> Router {
        let data = json!({"pilots":[{"pilot_region_id":"oberland-de","name":"Oberland","totals":{"total_fec_GWh":9375.8}}]});
        let stock = json!({"regions":[{"pilot_region_id":"lombardia-it","nuts_id":"ITC4","source_statistics":{"building_count":3550585}}]});
        let stock_catalog = json!({"source_tables_available":1,"regions":[{"pilot_region_id":"oberland-de","datasets":[{"filename":"global_buildings.parquet","available":true,"source_records":201286}]}]});
        app_router(AppState {
            dataset: Arc::new(data),
            stock: Arc::new(stock),
            stock_catalog: Arc::new(stock_catalog),
        })
    }

    #[tokio::test]
    async fn pilot_summary_is_served_from_the_supported_region_set() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/regions/oberland-de/statistics")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
    }

    #[tokio::test]
    async fn unknown_pilot_is_not_extrapolated() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/regions/de/statistics")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::NOT_FOUND);
    }

    #[tokio::test]
    async fn building_energy_is_unavailable_when_the_source_only_has_stock_records() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/buildings/example/energy")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::NOT_FOUND);
        let body = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let value: Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(value["error"]["available"], false);
    }

    #[tokio::test]
    async fn verified_regional_building_stock_is_served_separately_from_energy() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/regions/lombardia-it/building-stock")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let body = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let value: Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(value["source_statistics"]["building_count"], 3550585);
    }

    #[tokio::test]
    async fn building_stock_is_unavailable_for_unmapped_pilot_regions() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/regions/oberland-de/building-stock")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::NOT_FOUND);
    }

    #[tokio::test]
    async fn pilot_building_stock_route_exposes_catalog_metadata_without_features() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/regions/oberland-de/building-stock-tables")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let body = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let value: Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(value["datasets"][0]["source_records"], 201286);
        assert!(value.get("features").is_none());
    }

    #[tokio::test]
    async fn openapi_lists_only_implemented_data_routes() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/openapi.json")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let body = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let value: Value = serde_json::from_slice(&body).unwrap();
        assert!(value["paths"]["/api/v1/regions/{id}/building-stock"].is_object());
        assert!(value["paths"]["/api/v1/regions/{id}/building-stock-tables"].is_object());
        assert!(value["paths"]["/api/v1/coverage"].is_object());
        assert!(value["paths"]["/api/v1/scenarios"].is_null());
    }

    #[tokio::test]
    async fn coverage_keeps_energy_and_inventory_availability_separate() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/coverage")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let body = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let value: Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(
            value["regions"][0]["plantoact_final_energy_summary"],
            "available"
        );
        assert_eq!(
            value["regions"][0]["jrc_regional_stock_statistics"],
            "unavailable"
        );
        assert_eq!(value["regions"][0]["building_level_energy"], "unavailable");
    }

    #[tokio::test]
    async fn health_endpoint_returns_ok_status() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/health")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let body = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let value: Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(value["status"], "ok");
        assert_eq!(value["service"], "carbon-atlas-api");
    }

    #[tokio::test]
    async fn datasets_endpoint_lists_supported_collections() {
        let response = test_app()
            .oneshot(
                Request::builder()
                    .uri("/api/v1/datasets")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let body = axum::body::to_bytes(response.into_body(), usize::MAX)
            .await
            .unwrap();
        let value: Value = serde_json::from_slice(&body).unwrap();
        let datasets = value["datasets"].as_array().expect("datasets array");
        assert_eq!(datasets.len(), 3);
    }
}
