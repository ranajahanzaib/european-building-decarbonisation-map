import Link from 'next/link';

export const metadata = { title: 'Data quality — Carbon Atlas' };

const checks = [
  { name: 'PLANtoACT source identity', state: 'Passed', detail: 'Release V2.0.0 and Zenodo record are checked before processing.' },
  { name: 'Pilot summary structure', state: 'Passed', detail: 'Each of five summary files must contain 28 unique building-type and construction-period rows.' },
  { name: 'Energy arithmetic', state: 'Passed', detail: 'Heating plus hot water, cooling, and total final energy are reconciled to the source floor area and intensities.' },
  { name: 'Calibration provenance', state: 'Passed', detail: 'Each pilot retains the residential calibration method documented in its source README.' },
  { name: 'PLANtoACT archive integrity', state: 'Passed', detail: 'The 1,656,273,569-byte V2.0.0 archive matches the MD5 published by Zenodo.' },
  { name: 'Source member integrity', state: 'Passed', detail: 'Extracted ZIP members pass CRC32 checks and their SHA-256 digests are recorded.' },
  { name: 'Parquet schema and CRS inspection', state: 'Passed', detail: 'Thirteen source Parquet tables were inspected without loading their rows; all contain WKB geometry metadata in EPSG:3035.' },
  { name: 'JRC regional identity', state: 'Passed', detail: 'The API response country, NUTS identifier, and NUTS level must match the requested geography.' },
  { name: 'Building geometry validity', state: 'Issues found', detail: 'Twelve of thirteen tables passed batched validity and bounds checks. All 245,797 geometries in Oberland local_buildings.parquet are invalid; 242,300 report too few points in a polygon component. The source has not been repaired.' },
  { name: 'PLANtoACT global-to-local matching', state: 'Not run', detail: 'Source notes identify different base layers; geometries have not been spatially matched or reconciled.' },
  { name: 'Pilot boundary membership', state: 'Not run', detail: 'No building-level result is exposed until pilot geometry checks are implemented.' },
];

export default function QualityPage() {
  return <main className="method-page quality-page">
    <Link href="/" className="method-back">← RETURN TO ATLAS</Link>
    <p className="drawer-kicker">CARBON ATLAS · DATA QUALITY</p>
    <h1>Checks with<br />clear limits.</h1>
    <p className="method-lede">These checks validate source identity, processing arithmetic, and provenance. They do not certify the underlying modeled estimates as measurements.</p>
    <div className="quality-check-list">{checks.map(check => <article className="quality-check" key={check.name}>
      <div><h2>{check.name}</h2><p>{check.detail}</p></div>
      <span className={check.state === 'Passed' ? 'quality-passed' : check.state === 'Issues found' ? 'quality-issues-found' : 'quality-not-run'}>{check.state}</span>
    </article>)}</div>
    <section><h2>Interpretation</h2><p>Passing processing checks means that source files match their recorded provenance and published transformations satisfy their documented rules. Geometry validation found an unusable source table; no geometry repair is applied. These checks do not establish inventory completeness, pilot-boundary membership, or model accuracy. Spatial matching between alternative residential inventories and pilot-boundary validation remain open.</p><p>Read the <Link href="/research/datasets">dataset register</Link>, <Link href="/research/coverage">coverage matrix</Link>, and <Link href="/research/methodology">methodology</Link>.</p></section>
  </main>;
}
