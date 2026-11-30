import Link from 'next/link';

export const metadata = { title: 'Research — Carbon Atlas' };

const sections = [
  { href: '/research/datasets', number: '01', title: 'Datasets', description: 'Source releases, reuse terms, geographic scope, and interpretation.' },
  { href: '/research/coverage', number: '02', title: 'Coverage', description: 'See which metrics are supported for each documented pilot region.' },
  { href: '/research/quality', number: '03', title: 'Quality checks', description: 'Review validation steps and checks that await building geometry.' },
  { href: '/research/methodology', number: '04', title: 'Methodology', description: 'Read how regional energy values are processed and bounded.' },
  { href: '/research/pilots', number: '05', title: 'Pilot results', description: 'Explore calibrated energy summaries and JRC stock context.' },
];

export default function ResearchPage() {
  return <main className="method-page research-index-page">
    <Link href="/" className="method-back">← RETURN TO ATLAS</Link>
    <p className="drawer-kicker">CARBON ATLAS · RESEARCH</p>
    <h1>Evidence, scope<br />and method.</h1>
    <p className="method-lede">Explore the sources and processing behind this release, including where the available evidence does not support a building-level result.</p>
    <nav className="research-index-list" aria-label="Research resources">{sections.map(section => <Link href={section.href} className="research-index-item" key={section.href}>
      <span>{section.number}</span><div><h2>{section.title}</h2><p>{section.description}</p></div><b aria-hidden="true">↗</b>
    </Link>)}</nav>
  </main>;
}
