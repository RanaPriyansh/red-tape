<svelte:head>
  <title>Project Red Tape — Grants Dashboard</title>
</svelte:head>

<script>
  const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8001';

  let businessForm = {
    name: '',
    revenue: '',
    employee_count: '',
    province: ''
  };
  let businessId = '';
  let grantId = '';
  let applicationId = '';
  let packageUrl = '';
  let statusMessage = '';
  let matchResults = [];
  let auditReport = null;

  async function createBusiness() {
    statusMessage = '';
    const payload = {
      name: businessForm.name,
      revenue: businessForm.revenue ? Number(businessForm.revenue) : null,
      employee_count: businessForm.employee_count ? Number(businessForm.employee_count) : null,
      province: businessForm.province || null
    };
    const res = await fetch(`${apiBase}/businesses`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Failed to create business';
      return;
    }
    businessId = data.id;
    statusMessage = `Business created: ${businessId}`;
  }

  async function refreshProfile() {
    statusMessage = '';
    if (!businessId) {
      statusMessage = 'Create a business first.';
      return;
    }
    const res = await fetch(`${apiBase}/businesses/${businessId}/profile/refresh`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Profile refresh failed';
      return;
    }
    statusMessage = 'Profile refreshed from documents.';
  }

  async function uploadDocument(event) {
    statusMessage = '';
    const file = event.target.files[0];
    if (!businessId || !file) {
      statusMessage = 'Business ID and file are required.';
      return;
    }
    const form = new FormData();
    form.append('business_id', businessId);
    form.append('file', file);
    const res = await fetch(`${apiBase}/documents/upload`, {
      method: 'POST',
      body: form
    });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Upload failed';
      return;
    }
    statusMessage = `Uploaded document: ${data.filename}`;
  }

  async function importGrants(event) {
    statusMessage = '';
    const file = event.target.files[0];
    if (!file) {
      statusMessage = 'Select a grants JSON/CSV file.';
      return;
    }
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(`${apiBase}/grants/import`, {
      method: 'POST',
      body: form
    });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Grant import failed';
      return;
    }
    statusMessage = `Imported ${data.length} grants.`;
  }

  async function runMatching() {
    statusMessage = '';
    if (!businessId) {
      statusMessage = 'Create a business first.';
      return;
    }
    const res = await fetch(`${apiBase}/matching/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ business_id: businessId })
    });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Matching failed';
      return;
    }
    matchResults = data.matches || [];
    statusMessage = `Matching complete: ${matchResults.length} grants scored.`;
  }

  async function createApplication() {
    statusMessage = '';
    if (!businessId || !grantId) {
      statusMessage = 'Business ID and Grant ID are required.';
      return;
    }
    const res = await fetch(`${apiBase}/applications`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ business_id: businessId, grant_id: grantId })
    });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Application creation failed';
      return;
    }
    applicationId = data.id;
    statusMessage = `Application created: ${applicationId}`;
  }

  async function createFromMatch(matchId) {
    statusMessage = '';
    if (!matchId) {
      statusMessage = 'Match ID required.';
      return;
    }
    const res = await fetch(`${apiBase}/applications/from-match`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ match_id: matchId })
    });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Failed to create from match';
      return;
    }
    applicationId = data.application_id;
    statusMessage = `Application created from match: ${applicationId}`;
  }

  async function draftApplication() {
    statusMessage = '';
    if (!applicationId) {
      statusMessage = 'Create an application first.';
      return;
    }
    const res = await fetch(`${apiBase}/applications/${applicationId}/draft`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Draft failed';
      return;
    }
    statusMessage = `Draft created: ${data.draft_id}`;
  }

  async function runAudit() {
    statusMessage = '';
    auditReport = null;
    if (!applicationId) {
      statusMessage = 'Create an application first.';
      return;
    }
    const res = await fetch(`${apiBase}/applications/${applicationId}/audit`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) {
      statusMessage = data.detail || 'Audit failed';
      return;
    }
    auditReport = data.report;
    statusMessage = `Audit completed: ${data.audit_id}`;
  }

  function downloadPackage() {
    if (!applicationId) {
      statusMessage = 'Create an application first.';
      return;
    }
    packageUrl = `${apiBase}/applications/${applicationId}/package`;
    statusMessage = 'Package ready to download.';
  }
</script>

<section class="hero card stagger">
  <div>
    <p class="eyebrow">Sovereign Treasury</p>
    <h1>Grant automation for Canadian SMEs.</h1>
    <p class="subtle">
      Upload your docs, map eligibility, draft applications, and track outcomes in one place.
    </p>
  </div>
  <div class="actions">
    <button class="button" on:click={runMatching}>Run Matching</button>
    <button class="button secondary" on:click={draftApplication}>Generate Draft</button>
    <button class="button secondary" on:click={runAudit}>Run Audit</button>
  </div>
</section>

<section class="card">
  <h3>MVP Console</h3>
  <p class="subtle">Quick actions to validate the full pipeline.</p>

  <div class="grid">
    <div class="panel">
      <h4>1) Business</h4>
      <label>
        Name
        <input bind:value={businessForm.name} placeholder="Acme Manufacturing" />
      </label>
      <label>
        Revenue (CAD)
        <input bind:value={businessForm.revenue} placeholder="500000" />
      </label>
      <label>
        Employees
        <input bind:value={businessForm.employee_count} placeholder="12" />
      </label>
      <label>
        Province
        <input bind:value={businessForm.province} placeholder="ON" />
      </label>
      <button class="button" on:click={createBusiness}>Create Business</button>
      <button class="button secondary" on:click={refreshProfile}>Refresh Profile</button>
      <p class="subtle">ID: {businessId || '—'}</p>
    </div>

    <div class="panel">
      <h4>2) Documents</h4>
      <label class="file">
        Upload file
        <input type="file" on:change={uploadDocument} />
      </label>
      <p class="subtle">Uploads to `/documents/upload`.</p>
    </div>

    <div class="panel">
      <h4>3) Grants</h4>
      <label class="file">
        Import JSON/CSV
        <input type="file" on:change={importGrants} />
      </label>
      <p class="subtle">Imports via `/grants/import`.</p>
    </div>

    <div class="panel">
      <h4>4) Application</h4>
      <label>
        Grant ID
        <input bind:value={grantId} placeholder="Paste grant ID" />
      </label>
      <button class="button secondary" on:click={createApplication}>Create Application</button>
      <button class="button secondary" on:click={draftApplication}>Create Draft</button>
      <button class="button secondary" on:click={runAudit}>Run Audit</button>
      <button class="button" on:click={downloadPackage}>Download Package</button>
      {#if packageUrl}
        <a class="download" href={packageUrl} target="_blank" rel="noreferrer">Open Package</a>
      {/if}
      <p class="subtle">Application ID: {applicationId || '—'}</p>
    </div>
  </div>

  {#if statusMessage}
    <p class="status">{statusMessage}</p>
  {/if}
  {#if auditReport}
    <div class="audit card">
      <h4>Audit Summary</h4>
      <p class="subtle">Evidence status: {auditReport.evidence_status}</p>
      <p class="subtle">Missing fields: {auditReport.missing_fields?.length || 0}</p>
    </div>
  {/if}
</section>

{#if matchResults.length}
  <section class="card">
    <h3>Match Results</h3>
    <p class="subtle">Top eligibility scores from the latest run.</p>
    <ul class="match-list">
      {#each matchResults as match}
        <li>
          <div>
            <p>Grant {match.grant_id}</p>
            <span class="subtle">Score: {match.score?.toFixed?.(2) || match.score}</span>
          </div>
          <div class="match-actions">
            <span class="tag">{match.eligible ? 'Eligible' : 'Ineligible'}</span>
            {#if match.match_id}
              <button class="button secondary" on:click={() => createFromMatch(match.match_id)}>
                Create Application
              </button>
            {/if}
          </div>
        </li>
      {/each}
    </ul>
  </section>
{/if}

<section class="grid">
  <div class="card">
    <h3>Pipeline Snapshot</h3>
    <p class="subtle">Live view of your applications in motion.</p>
    <div class="stats">
      <div>
        <span class="label">Matched</span>
        <strong>{matchResults.length}</strong>
      </div>
      <div>
        <span class="label">Drafting</span>
        <strong>{applicationId ? 1 : 0}</strong>
      </div>
      <div>
        <span class="label">Ready to Submit</span>
        <strong>{packageUrl ? 1 : 0}</strong>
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

  h4 {
    margin: 0 0 10px;
  }

  label {
    display: grid;
    gap: 6px;
    font-size: 0.85rem;
    color: var(--muted);
  }

  input {
    border-radius: 12px;
    border: 1px solid var(--line);
    padding: 10px 12px;
    font-size: 0.9rem;
  }

  .file input {
    padding: 6px;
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

  .panel {
    display: grid;
    gap: 10px;
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 16px;
    background: #fffdfa;
  }

  .status {
    margin-top: 16px;
    font-weight: 600;
    color: var(--accent);
  }

  .audit {
    margin-top: 18px;
    background: #f7f3ee;
    border: 1px solid var(--line);
  }

  .download {
    margin-top: 8px;
    display: inline-block;
    font-size: 0.85rem;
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

  .match-list {
    list-style: none;
    padding: 0;
    margin: 16px 0 0;
    display: grid;
    gap: 12px;
  }

  .match-list li {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px dashed var(--line);
    padding-bottom: 10px;
  }

  .match-list li:last-child {
    border-bottom: none;
    padding-bottom: 0;
  }

  .match-actions {
    display: flex;
    align-items: center;
    gap: 10px;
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
