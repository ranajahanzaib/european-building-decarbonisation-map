import Link from 'next/link';
import CoverageExplorer from '@/components/CoverageExplorer';

export const metadata = { title: 'Data coverage — Carbon Atlas' };

export default function CoveragePage() {
  return <main className="method-page coverage-page">
    <Link href="/" className="method-back">← RETURN TO ATLAS</Link>
    <p className="drawer-kicker">CARBON ATLAS · RESEARCH COVERAGE</p>
    <h1>Know what the data<br />can support.</h1>
    <p className="method-lede">Select a PLANtoACT pilot to see which evidence is available at its documented geographic scale, and where this release has no supported value.</p>
    <CoverageExplorer />
    <section><h2>Geographic scope</h2><p>PLANtoACT summaries cover five documented pilots. JRC DBSM aggregates are available here for four matching NUTS regions at mixed levels. Oberland remains unavailable in the JRC table until its pilot boundary is mapped to a verified administrative geometry. The NUTS figures are regional context and are not joined to the energy estimates.</p><p>See the <Link href="/research/pilots">pilot results</Link>, <Link href="/research/methodology">methodology</Link>, and <Link href="/research/datasets">dataset register</Link> for source definitions and limitations.</p></section>
  </main>;
}
