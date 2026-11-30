import Link from "next/link";

export default function MethodologyPage() {
  return (
    <main className="method-page">
      <Link href="/" className="method-back">← Return to atlas</Link>
      <p className="drawer-kicker">CARBON ATLAS · EVIDENCE</p>
      <h1>Methodology and evidence</h1>
      <p className="method-lede">
        Carbon Atlas distinguishes source observations, remote estimates, derived geometry,
        calibrated results, archetype models, and hypothetical scenarios. Each evidence type
        has different coverage and uncertainty.
      </p>

      <section>
        <h2>Available results</h2>
        <p>
          This release presents PLANtoACT V2.0.0 regional energy summaries for five pilot
          areas. They are calibrated model aggregates, not metered use or building-specific
          measurements. The summaries do not specify a reference period, so the atlas does
          not describe these values as annual.
        </p>
        <p><Link href="/research/pilots">Explore the pilot summary results →</Link></p>
      </section>

      <section>
        <h2>Geographic boundary</h2>
        <p>
          PLANtoACT energy summaries cover Oberland (Germany), Auvergne-Rhône-Alpes
          (France), Lombardia (Italy), Porto Metropolitan Area (Portugal), and Alba County
          (Romania). The application provides no PLANtoACT energy estimate outside these
          pilot areas. Regional summaries are not assigned to individual buildings.
        </p>
      </section>

      <section>
        <h2>Coverage in this release</h2>
        <p>
          The map provides geographic context only. A catalog records metadata for 13
          extracted PLANtoACT building-stock tables; their individual geometries are not
          rendered or served. Batched validity checks pass for 12 of 13 tables; every
          geometry in Oberland&apos;s local residential table is invalid and remains unchanged.
          Pilot boundary membership and matching between alternative residential inventories remain unvalidated. The tables contain
          no building-level energy estimates. Solar potential, operational and embodied
          carbon, renovation savings, and scenario results are unavailable. JRC building
          geometries, EU Building Stock Observatory indicators, KU Leuven lifecycle
          archetypes, and EcoDynElec profiles are not included in this release.
        </p>
      </section>

      <p className="method-foot"><Link href="/research/pilots">Open source details and pilot results →</Link></p>
    </main>
  );
}
