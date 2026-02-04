<svelte:head>
  <title>Project Red Tape — Grants Dashboard</title>
</svelte:head>

<section class="hero card stagger">
  <div>
    <p class="eyebrow">Sovereign Treasury</p>
    <h1>Grant automation for Canadian SMEs.</h1>
    <p class="subtle">
      Upload your docs, map eligibility, draft applications, and track outcomes in one place.
    </p>
  </div>
  <div class="actions">
    <button class="button">Upload Documents</button>
    <button class="button secondary">Add Business Profile</button>
  </div>
</section>

<section class="grid">
  <div class="card">
    <h3>Pipeline Snapshot</h3>
    <p class="subtle">Live view of your applications in motion.</p>
    <div class="stats">
      <div>
        <span class="label">Matched</span>
        <strong>12</strong>
      </div>
      <div>
        <span class="label">Drafting</span>
        <strong>4</strong>
      </div>
      <div>
        <span class="label">Ready to Submit</span>
        <strong>2</strong>
      </div>
    </div>
  </div>

  <div class="card">
    <h3>Next Deadlines</h3>
    <ul class="deadline-list">
      <li>
        <div>
          <p>Ontario Innovation Grant</p>
          <span class="subtle">Feb 28</span>
        </div>
        <span class="tag">Docs 80%</span>
      </li>
      <li>
        <div>
          <p>Canada Growth Fund</p>
          <span class="subtle">Mar 12</span>
        </div>
        <span class="tag">Review</span>
      </li>
      <li>
        <div>
          <p>Clean Energy Voucher</p>
          <span class="subtle">Mar 22</span>
        </div>
        <span class="tag">Drafting</span>
      </li>
    </ul>
  </div>

  <div class="card">
    <h3>Grant Match Engine</h3>
    <p class="subtle">Eligibility rules are parsed and scored nightly.</p>
    <div class="bar">
      <span style="width: 72%"></span>
    </div>
    <div class="split">
      <p class="subtle">Coverage</p>
      <strong>72%</strong>
    </div>
  </div>
</section>

<section class="card">
  <h3>Evidence Vault</h3>
  <p class="subtle">Every claim is backed by a traceable source.</p>
  <div class="evidence">
    <div>
      <span class="label">Bank Statements</span>
      <strong>4 files</strong>
    </div>
    <div>
      <span class="label">Payroll</span>
      <strong>2 files</strong>
    </div>
    <div>
      <span class="label">Incorporation</span>
      <strong>1 file</strong>
    </div>
  </div>
</section>

<style>
  .hero {
    display: grid;
    gap: 20px;
    align-items: center;
  }

  .eyebrow {
    text-transform: uppercase;
    letter-spacing: 0.2em;
    font-size: 0.7rem;
    color: var(--accent);
    font-weight: 700;
    margin-bottom: 6px;
  }

  h1 {
    font-size: clamp(2rem, 3.5vw, 3.2rem);
    margin: 0 0 12px;
  }

  h3 {
    margin: 0 0 8px;
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
  }

  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 20px;
  }

  .stats {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-top: 16px;
  }

  .stats strong {
    display: block;
    font-size: 1.4rem;
  }

  .label {
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--muted);
  }

  .deadline-list {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 14px;
  }

  .deadline-list li {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px dashed var(--line);
    padding-bottom: 10px;
  }

  .deadline-list li:last-child {
    border-bottom: none;
    padding-bottom: 0;
  }

  .tag {
    background: #f3eee8;
    border-radius: 999px;
    padding: 6px 10px;
    font-size: 0.75rem;
  }

  .bar {
    height: 10px;
    border-radius: 999px;
    background: #f3eee8;
    overflow: hidden;
    margin-top: 16px;
  }

  .bar span {
    display: block;
    height: 100%;
    background: linear-gradient(90deg, var(--accent), var(--accent-2));
  }

  .split {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 10px;
  }

  .evidence {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 16px;
    margin-top: 16px;
  }

  .evidence strong {
    display: block;
    font-size: 1.1rem;
    margin-top: 4px;
  }

  @media (min-width: 900px) {
    .hero {
      grid-template-columns: 2fr 1fr;
    }
  }
</style>
