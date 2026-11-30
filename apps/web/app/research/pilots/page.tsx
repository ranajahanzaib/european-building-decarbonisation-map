import Link from 'next/link';
import PilotSummaryExplorer from '@/components/PilotSummaryExplorer';
import JrcRegionStats from '@/components/JrcRegionStats';
import BuildingStockCatalog from '@/components/BuildingStockCatalog';

export const metadata = { title: 'PLANtoACT pilot summaries — Carbon Atlas' };

export default function PilotSummaryPage() {
  return <main className="method-page pilot-page">
    <Link href="/" className="method-back">← RETURN TO ATLAS</Link>
    <p className="drawer-kicker">CARBON ATLAS · PILOT REGION RESULTS</p>
    <h1>Energy evidence,<br />inside its boundary.</h1>
    <p className="method-lede">PLANtoACT V2.0.0 calibrated final energy summaries for five pilot regions. These are regional model outputs, not metered use or building-specific measurements.</p>
    <PilotSummaryExplorer />
    <BuildingStockCatalog />
    <JrcRegionStats />
    <section className="pilot-method-note"><h2>How to read these values</h2><p>The selected PLANtoACT `summary-final.csv` file contains results grouped by building type and construction epoch. Atlas aggregates those 28 rows for each pilot. Reported GWh includes both the residential and service sectors. “Heating” includes space heating and domestic hot water. The source summary does not state a reference period, so the page does not label the totals as annual.</p><p>The residential calibration method differs by region and is shown with each pilot. The reported building count can be fractional because it is calibrated. Values cannot be generalized outside their pilot areas, and this page does not calculate operational carbon.</p><p>Source: <a href="https://zenodo.org/records/22671729" target="_blank" rel="noreferrer">PLANtoACT Task 2.2, Zenodo record 22671729, V2.0.0</a>. Source database license: <a href="https://opendatacommons.org/licenses/odbl/1-0/" target="_blank" rel="noreferrer">ODbL 1.0</a>. See <Link href="/research/datasets">dataset register</Link>, <Link href="/research/coverage">coverage matrix</Link>, and <Link href="/research/methodology">methodology</Link>.</p></section>
  </main>;
}
