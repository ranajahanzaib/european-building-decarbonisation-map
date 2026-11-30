import Link from 'next/link';

export const metadata = { title: 'Datasets — Carbon Atlas' };

const sources = [
  { name: 'JRC Digital Building Stock Model R2025', href: 'https://data.jrc.ec.europa.eu/dataset/a601a4a8-9289-4fc4-983a-25d54f957f3a', status: 'Regional aggregates included', detail: 'Four NUTS geographies; no building geometries in the application. Source calculation timestamps are preserved and are not interpreted as observation years.', license: 'ODbL 1.0' },
  { name: 'PLANtoACT V2.0.0 · Task 2.2', href: 'https://zenodo.org/records/22671729', status: 'Pilot summaries and stock-table catalog included', detail: 'Five calibrated regional energy summaries and metadata for 13 extracted building-stock tables. The catalog reports source rows, schemas, and CRS; geometry is not served in the application, and building-level energy is unavailable.', license: 'ODbL 1.0' },
  { name: 'EU Building Stock Observatory', href: 'https://energy.ec.europa.eu/topics/energy-efficiency/energy-performance-buildings/eu-building-stock-observatory_en', status: 'Not included', detail: 'National and European indicators have not been ingested. They will remain at their published geography and reference period.', license: 'See source terms' },
  { name: 'KU Leuven building archetype lifecycle database', href: 'https://doi.org/10.48804/VXJUEW', status: 'Not included', detail: 'Archetype matching and renovation-specific lifecycle impacts are not yet assessed.', license: 'See source record' },
  { name: 'EcoDynElec', href: 'https://ecodynelec.readthedocs.io/en/latest/', status: 'Not included', detail: 'No electricity impact factors are used. Energy carrier, geography, time period and lifecycle boundaries require compatible inputs.', license: 'See source terms' },
];

export default function DatasetsPage() {
  return <main className="method-page datasets-page">
    <Link href="/" className="method-back">← RETURN TO ATLAS</Link>
    <p className="drawer-kicker">CARBON ATLAS · DATASET REGISTER</p>
    <h1>Sources, scope<br />and reuse.</h1>
    <p className="method-lede">A source is listed as included only where the application uses reviewed data from it. A citation alone does not establish coverage or support a metric.</p>
    <div className="dataset-cards">{sources.map(source => <article className="dataset-card" key={source.name}>
      <div><span className="drawer-kicker">{source.status}</span><h2><a href={source.href} target="_blank" rel="noreferrer">{source.name} ↗</a></h2></div>
      <p>{source.detail}</p><div className="dataset-license"><span>REUSE</span><b>{source.license}</b></div>
    </article>)}</div>
    <section><h2>Data workflow</h2><p>See the <Link href="/research/coverage">coverage matrix</Link>, <Link href="/research/quality">quality checks</Link>, <Link href="/research/methodology">scientific methodology</Link>, and <Link href="/research/pilots">pilot results</Link> for source-level detail and interpretation.</p></section>
  </main>;
}
