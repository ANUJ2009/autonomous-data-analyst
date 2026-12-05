const $ = (id) => document.getElementById(id);
const fileInput = $('fileInput');
const fileLabel = $('fileLabel');
const form = $('uploadForm');
const btn = $('analyzeBtn');
const browseBtn = $('browseBtn');
const progress = $('progress');
const errorBox = $('error');
const results = $('results');

function showSelectedFile(file){
  fileLabel.textContent = file ? `Selected: ${file.name}` : 'No file chosen';
  if(file) { dropzone.classList.add('has-file'); errorBox.classList.add('hidden'); }
  else dropzone.classList.remove('has-file');
}
fileInput.addEventListener('change', () => showSelectedFile(fileInput.files[0]));
if (browseBtn) browseBtn.addEventListener('click', (e) => {
  e.preventDefault();
  fileInput.click();
});

// Make the dropzone robust across Windows browsers/file-dialog quirks.
const dropzone = $('dropzone');
['dragenter','dragover'].forEach(type => dropzone.addEventListener(type, e => { e.preventDefault(); dropzone.classList.add('dragover'); }));
['dragleave','drop'].forEach(type => dropzone.addEventListener(type, e => { e.preventDefault(); dropzone.classList.remove('dragover'); }));
dropzone.addEventListener('drop', e => {
  const file = e.dataTransfer.files?.[0];
  if (!file) return;
  const name = file.name.toLowerCase();
  if (!name.endsWith('.csv') && !name.endsWith('.xlsx') && !name.endsWith('.xls')) {
    return showError('Please choose a CSV or Excel file (.csv, .xlsx, .xls).');
  }
  try {
    const dt = new DataTransfer();
    dt.items.add(file);
    fileInput.files = dt.files;
    showSelectedFile(file);
    errorBox.classList.add('hidden');
  } catch (_) {
    fileLabel.textContent = `Selected: ${file.name}`;
  }
});

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const file = fileInput.files[0];
  if (!file) return showError('Please select a CSV or Excel file first.');
  errorBox.classList.add('hidden');
  results.classList.add('hidden');
  progress.classList.remove('hidden');
  btn.disabled = true;
  const data = new FormData();
  data.append('file', file);
  try {
    const response = await fetch('/api/analyze', { method:'POST', body:data });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || 'Analysis failed.');
    render(payload);
  } catch (err) { showError(err.message); }
  finally { progress.classList.add('hidden'); btn.disabled = false; }
});

function showError(message){ errorBox.textContent = message; errorBox.classList.remove('hidden'); }

// UI-4: keep Plotly/HTML evidence frames from creating a second scrollbar.
function fitEvidenceFrames(root=document){
  root.querySelectorAll('iframe').forEach(frame => {
    frame.addEventListener('load', () => {
      try {
        const doc = frame.contentDocument;
        if (!doc) return;
        const h = Math.max(doc.documentElement?.scrollHeight || 0, doc.body?.scrollHeight || 0);
        if (h >= 280 && h <= 900) frame.style.height = `${Math.min(h + 8, 560)}px`;
      } catch (_) { /* cross-origin frames keep the CSS fallback height */ }
    }, {once:false});
  });
}
function money(v){ return v == null ? '—' : '₹' + Number(v).toLocaleString('en-IN',{maximumFractionDigits:0}); }
function num(v){ return v == null ? '—' : Number(v).toLocaleString('en-IN',{maximumFractionDigits:2}); }
async function loadReliability(){
  const el = $('reliabilitySummary');
  if (!el) return;
  try {
    const r = await fetch('/api/reliability/runs?limit=10');
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'Could not load reliability.');
    const runs = d.runs || [];
    const failed = runs.filter(x => x.status === 'failed').length;
    const running = runs.filter(x => x.status === 'running').length;
    const completed = runs.filter(x => x.status === 'completed').length;
    el.innerHTML = `<b>${completed}</b> completed · <b>${failed}</b> failed · <b>${running}</b> running`;
  } catch (e) { el.textContent = e.message; }
}

function render(d){
  window.currentRunId = d.run_id;
  results.classList.remove('hidden');
  if (window.activateAppPage) window.activateAppPage('analysis');
  loadReliability();
  $('runMeta').textContent = `${d.dataset.filename} • ${num(d.dataset.rows)} rows • ${num(d.dataset.columns)} columns • Run ${d.run_id}`;
  $('reportHtml').href=`/api/report/${encodeURIComponent(d.run_id)}?format=html`; $('reportPdf').href=`/api/report/${encodeURIComponent(d.run_id)}?format=pdf`; $('reportJson').href=`/api/report/${encodeURIComponent(d.run_id)}?format=json`;
  const k=d.kpis;
  renderSemanticIntelligence(d.semantic_intelligence || {});
  renderSemanticPlan(d);
  renderAnomalies(d.anomalies || {});
  renderAlerts(d.alerts || {});
  renderBusinessHealth(d.business_health || {}, d.executive_summary || {});
  $('overview').innerHTML = [
    ['Revenue',money(k.revenue)],['Profit',money(k.profit)],['Orders',num(k.orders)],['Margin',k.margin_percent==null?'—':num(k.margin_percent)+'%']
  ].map(x=>`<div class="kpi"><div class="label">${x[0]}</div><div class="value">${x[1]}</div></div>`).join('');
  const insightItems = d.key_insights || [];
  $('insights').innerHTML=insightItems.map((i,idx)=>{
    const sev=(i.severity||'info').toLowerCase();
    const label=sev==='negative'||sev==='critical'||sev==='important'?'Attention':sev==='positive'?'Positive signal':'Insight';
    const evidence=i.evidence || i.source || '';
    return `<article class="insight insight-premium ${escapeHtml(sev)}"><div class="insight-top"><span class="insight-index">${String(idx+1).padStart(2,'0')}</span><span class="insight-severity ${escapeHtml(sev)}">${label}</span>${evidence?`<span class="insight-evidence">Evidence-backed</span>`:''}</div><div class="title">${escapeHtml(i.title||'Finding')}</div><div class="message">${escapeHtml(i.message||'')}</div>${evidence?`<div class="evidence-line"><span>Evidence</span>${escapeHtml(typeof evidence==='string'?evidence:JSON.stringify(evidence))}</div>`:''}</article>`;
  }).join('') || '<div class="message">No major insights found.</div>';
  $('recommendations').innerHTML=(d.recommendations||[]).map((r,idx)=>`<article class="recommendation recommendation-premium"><div class="recommendation-top"><span class="recommendation-index">${String(idx+1).padStart(2,'0')}</span><span class="recommendation-label">Recommended action</span></div><div class="title">${escapeHtml(r.title||r.action||'Recommendation')}</div><div class="message">${escapeHtml(r.message||r.reason||r.action||'')}</div></article>`).join('') || '<div class="message">No recommendations generated.</div>';
  $('chartCount').textContent=`${(d.charts||[]).length} charts`;
  $('charts').innerHTML=(d.charts||[]).map((c,idx)=>`<article class="chart-card"><header><span>${escapeHtml(c.title)}</span><span class="chart-count">Chart ${idx+1}</span></header><iframe loading="lazy" title="${escapeHtml(c.title||'Analysis chart')}" src="${escapeHtml(c.url)}"></iframe></article>`).join('') || '<p>No charts generated.</p>';
  fitEvidenceFrames($('charts'));
  const q=d.quality?.quality_score||{};
  $('qualityBadge').textContent=`${q.score ?? '—'} / 100`;
  $('quality').innerHTML=`<div class="quality-score">${q.score ?? '—'} <span style="font-size:14px;color:#687386">${q.grade||''}</span></div><div class="quality-row"><span>Missing cells</span><b>${Object.values(d.quality?.missing_values||{}).reduce((a,x)=>a+(x.missing_count||0),0)}</b></div><div class="quality-row"><span>Duplicate rows</span><b>${d.quality?.duplicate_rows?.duplicate_rows ?? 0}</b></div>`;
  const c=d.cleaning||{}; const cs=c.summary||{};
  $('cleaningActions').innerHTML=`<div class="cleaning-summary"><b>Data Cleaning Intelligence</b><span>${cs.total_suggestions??0} suggestions • ${cs.safe_fixes??0} safe • ${cs.review_items??0} review</span></div><div class="cleaning-buttons"><button type="button" class="report-btn" id="previewCleaningBtn">Preview safe cleaning</button><button type="button" class="report-btn" id="downloadCleaningBtn">Download safe-cleaned CSV</button></div></div>`;
  $('previewCleaningBtn').onclick=()=>previewCleaning(d.dataset.filename);
  $('downloadCleaningBtn').onclick=()=>downloadSafeCleaning(d.dataset.filename);
  const s=d.plan_summary||{};
  $('runSummary').innerHTML=`<div class="summary-line"><span>Total tasks</span><b>${s.total_tasks??0}</b></div><div class="summary-line"><span>Completed</span><b>${s.completed_tasks??0}</b></div><div class="summary-line"><span>Failed</span><b>${s.failed_tasks??0}</b></div><div class="summary-line"><span>LLM</span><b>${d.llm?.provider||'mock'}</b></div>`;
  const n=d.llm?.narrative;
  $('llmNarrative').innerHTML=n?.summary?`<strong>AI Narrative</strong><p>${n.summary}</p>`:'';
}
async function previewCleaning(filename){
  if(!fileInput.files[0]) return;
  const fd=new FormData(); fd.append('file',fileInput.files[0]);
  const box=$('cleaningPreview'); box.classList.remove('hidden'); box.innerHTML='<p>Generating conservative cleaning preview…</p>';
  try{
    const r=await fetch('/api/clean-preview',{method:'POST',body:fd}); const d=await r.json();
    if(!r.ok) throw new Error(d.detail||'Cleaning preview failed.');
    const changes=(d.safe_cleaning?.changes||[]).map(x=>`<li>${escapeHtml(x.column)} — ${escapeHtml(x.action)} (${x.rows} rows)</li>`).join('')||'<li>No safe formatting changes detected.</li>';
    box.innerHTML=`<div class="cleaning-preview-head"><strong>Safe cleaning preview</strong><span>Only reversible representation fixes are applied.</span></div><ul>${changes}</ul><details><summary>Before / after sample</summary><pre>${escapeHtml(JSON.stringify(d.preview,null,2))}</pre></details>`;
  }catch(e){ box.innerHTML=`<div class="error">${escapeHtml(e.message)}</div>`; }
}
function downloadSafeCleaning(){
  if(!fileInput.files[0]) return;
  const fd=new FormData(); fd.append('file',fileInput.files[0]);
  fetch('/api/clean-download',{method:'POST',body:fd}).then(async r=>{ if(!r.ok){const x=await r.json(); throw new Error(x.detail||'Download failed.');} return r.blob(); }).then(blob=>{ const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download='cleaned_dataset.csv'; a.click(); URL.revokeObjectURL(a.href); }).catch(e=>showError(e.message));
}

function renderBusinessHealth(h, summary){
  const score=Number(h.score);
  const status=h.status||'watch';
  const label=status.replaceAll('_',' ');
  $('healthBadge').textContent=`${Number.isFinite(score)?score.toFixed(1):'—'} / 100`;
  $('healthBadge').className=`badge health-${status}`;
  $('healthScore').innerHTML=`<div class="health-score-value">${Number.isFinite(score)?score.toFixed(1):'—'}</div><div class="health-score-label">${escapeHtml(label)}</div>`;
  $('healthHeadline').textContent=h.headline||'';
  $('healthComponents').innerHTML=(h.components||[]).map(c=>`<div class="health-component"><div><strong>${escapeHtml(c.name)}</strong><span>${escapeHtml(c.reason||'')}</span></div><b>${Number(c.score).toFixed(0)}</b></div>`).join('')||'<div class="message">Business health details unavailable.</div>';
  $('executiveSummary').innerHTML=summary.summary?`<strong>Executive Summary</strong><p>${escapeHtml(summary.summary)}</p><div class="health-priorities"><b>Priorities</b><span>${(summary.priorities||[]).map(escapeHtml).join(' • ')||'None flagged'}</span></div>`:'';
}

async function fetchJson(url, options){
  const r=await fetch(url, options);
  const text=await r.text();
  let d={};
  try { d=text ? JSON.parse(text) : {}; }
  catch (_) { throw new Error(text || `Request failed (${r.status})`); }
  if(!r.ok) throw new Error(d.detail || d.message || `Request failed (${r.status})`);
  return d;
}

function escapeHtml(s){return String(s).replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));}
function renderAgentProvenance(p){
  const box=$('agentProvenance'); if(!box) return;
  if(!p){box.innerHTML='';return;}
  const ds=p.dataset||{};
  const sources=(p.sources||[]).map(x=>`<li><b>${escapeHtml(x.name||x.source_id||'source')}</b> · ${escapeHtml(x.type||'unknown')} · ${x.last_status?escapeHtml(x.last_status):'not tested'}</li>`).join('')||'<li>Direct uploaded dataset snapshot</li>';
  const transforms=(p.transformations||[]).map(x=>`<li>${escapeHtml(x.type||'transformation')} · ${escapeHtml(x.left_key||'')} ${x.right_key?'↔ '+escapeHtml(x.right_key):''} ${x.how?'· '+escapeHtml(x.how):''}</li>`).join('');
  box.innerHTML=`<div class="message provenance-box"><strong>Data lineage & provenance</strong><p>Origin: ${escapeHtml(p.origin||'unknown')} · Run: ${escapeHtml(p.run_id||'')} · Rows: ${escapeHtml(ds.rows??'—')} · Columns: ${escapeHtml(ds.columns??'—')}</p><p><b>Schema fingerprint:</b> <code>${escapeHtml(String(ds.schema_fingerprint||'—').slice(0,20))}</code> · <b>Content fingerprint:</b> <code>${escapeHtml(String(ds.content_fingerprint||'—').slice(0,20))}</code></p><details><summary>Evidence source & transformation trail</summary><ul>${sources}${transforms}</ul><p>Secrets stored: <b>${p.audit?.secrets_stored?'yes':'no'}</b> · Reproducible snapshot: <b>${p.audit?.reproducible_input_snapshot?'yes':'no'}</b></p></details></div>`;
}

let activeRunId = null;
const questionInput = $('questionInput');
const askBtn = $('askBtn');
const askResult = $('askResult');
const askError = $('askError');

askBtn.addEventListener('click', askAnalyst);
questionInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') askAnalyst(); });

async function askAnalyst(){
  const question = questionInput.value.trim();
  const selectedRunId = window.currentRunId || activeRunId;
  if (!selectedRunId) return showAskError('Run an analysis first.');
  if (!question) return showAskError('Please enter a question.');
  askError.classList.add('hidden');
  askResult.classList.add('hidden');
  askBtn.disabled = true;
  askBtn.textContent = 'Analyzing…';
  try {
    const response = await fetch('/api/ask', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({run_id: selectedRunId, question})
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || 'Question analysis failed.');
    renderAsk(payload);
    questionInput.value = '';
  } catch(err) { showAskError(err.message); }
  finally { askBtn.disabled = false; askBtn.textContent = 'Ask Analyst'; }
}
function showAskError(message){ askError.textContent = message; askError.classList.remove('hidden'); }
function renderAsk(d){
  askResult.classList.remove('hidden');
  const charts = d.charts || (d.chart ? [d.chart] : []);
  const steps = d.steps || [];
  const recs = d.recommendations || [];
  const ev = d.evidence || {};
  const drivers = ev.drivers || [];
  const investigationHtml = drivers.length ? `<div class="investigation"><strong>Observed contribution drivers</strong>${drivers.map(x=>{const s=x.strongest_segment||{};return `<div class="driver"><b>${escapeHtml(x.dimension||'dimension')}</b><span>${escapeHtml(s.segment||'segment')} · change ${Number(s.delta||0).toLocaleString(undefined,{maximumFractionDigits:2})}</span></div>`}).join('')}<small>These are observed contribution patterns, not proof of causation.</small></div>` : '';
  const ctx=d.dataset_context||{};
  const contextLine=ctx.run_id?`<div class="ask-context"><span class="ask-context-pulse"></span><span>Using <b>${escapeHtml(ctx.filename||'active dataset')}</b> · ${Number(ctx.rows||0).toLocaleString()} rows × ${Number(ctx.columns||0).toLocaleString()} columns · Run <code>${escapeHtml(ctx.run_id)}</code></span></div>`:'';
  askResult.innerHTML = `<div class="ask-answer ask-answer-premium"><div class="answer-header"><div><span class="ai-dot"></span><span class="ask-intent">${escapeHtml(d.intent || 'analysis')}</span></div><span class="grounded-badge">✓ Grounded analysis</span></div>${contextLine}<h3>${escapeHtml(d.answer || '')}</h3>${d.ai_explanation ? `<p class=\"ai-explanation\">${escapeHtml(d.ai_explanation)}</p>` : ''}${d.ai_next_step ? `<p class=\"ai-next-step\"><b>Suggested next step:</b> ${escapeHtml(d.ai_next_step)}</p>` : ''}<p>${escapeHtml(d.note || '')}</p>
    ${investigationHtml}
    ${steps.length ? `<div class="ask-plan"><div class="subhead"><strong>How I reached this</strong><span>${steps.length} step${steps.length===1?'':'s'}</span></div>${steps.map(s=>`<div class="ask-step"><span>${s.step}</span><div><b>${escapeHtml(s.intent || 'analysis')}</b><small>${escapeHtml(s.question || '')}</small></div></div>`).join('')}</div>` : ''}
    ${recs.length ? `<div class="ask-recs"><div class="subhead"><strong>What to do next</strong><span>Actionable</span></div>${recs.map(r=>`<div>→ ${escapeHtml(r)}</div>`).join('')}</div>` : ''}
    ${charts.length ? `<div class="answer-evidence"><div class="subhead"><strong>Supporting visualization</strong><span>${charts.length} chart${charts.length===1?'':'s'}</span></div>${charts.map(c=>c.url ? `<iframe loading="lazy" src="${escapeHtml(c.url)}"></iframe>` : '').join('')}</div>` : ''}
  </div>`;
  fitEvidenceFrames(askResult);
}

// Keep the active run available for follow-up questions.
const originalRender = render;
render = function(d){
  activeRunId = d.run_id; window.currentRunId = d.run_id;
  originalRender(d);
  loadConversation(activeRunId);
};


const conversation = $('conversation');
document.querySelectorAll('.chip').forEach(chip => chip.addEventListener('click', () => {
  // Fill the input only; never auto-submit. This prevents accidental
  // concatenation/race conditions when several follow-up chips are clicked.
  questionInput.value = chip.dataset.q || '';
  questionInput.focus();
}));

async function loadConversation(runId){
  if(!runId) return;
  try {
    const r = await fetch(`/api/history/${encodeURIComponent(runId)}`);
    if(!r.ok) return;
    const data = await r.json();
    conversation.innerHTML = (data.turns||[]).map(t => `
      <div class="turn"><div class="turn-q">You: ${escapeHtml(t.question)}</div><div class="turn-a"><span>${escapeHtml(t.intent||'analysis')}</span>${escapeHtml(t.answer||'')}</div></div>
    `).join('');
  } catch (_) {}
}

const originalRenderAsk = renderAsk;
renderAsk = function(d){
  originalRenderAsk(d);
  loadConversation(activeRunId);
};

function renderSemanticIntelligence(s){
  const summary=s.summary||{};
  const bucket=s.role_buckets||{};
  const labels=[['kpis','KPIs'],['measures','Measures'],['dimensions','Dimensions'],['time_fields','Time'],['identifiers','Identifiers'],['entities','Entities']];
  $('semanticSummary').innerHTML=labels.map(([k,l])=>`<div class="semantic-stat"><b>${summary[k] ?? 0}</b><span>${l}</span></div>`).join('');
  const keys=['kpi','measure','customer','product','category','geography','channel','time','identifier'];
  $('semanticRoles').innerHTML=keys.filter(k=>(bucket[k]||[]).length).map(k=>`<div class="semantic-role"><strong>${k.replace('_',' ')}</strong><span>${(bucket[k]||[]).map(escapeHtml).join(', ')}</span></div>`).join('') || '<div class="message">No semantic roles detected.</div>';
}

function renderSemanticPlan(d){
  const focus=d.business_focus||{};
  const mode=d.planning_mode||'semantic_driven';
  $('planModeBadge').textContent=mode.replaceAll('_',' ');
  const pairs=[['Primary metric',focus.primary_metric],['Revenue',focus.revenue],['Profit',focus.profit],['Cost',focus.cost],['Discount',focus.discount]];
  $('businessFocus').innerHTML=pairs.filter(x=>x[1]).map(x=>`<div class="focus-item"><span>${x[0]}</span><b>${escapeHtml(x[1])}</b></div>`).join('') || '<div class="message">No primary business metric detected.</div>';
  const tasks=d.semantic_plan_tasks||[];
  $('semanticPlan').innerHTML=tasks.slice(0,12).map((t,i)=>`<div class="plan-item"><span class="plan-num">${i+1}</span><div><b>${escapeHtml(t.question||'Analysis task')}</b><small>${escapeHtml(t.semantic_reason||'Selected from semantic roles.')}</small></div><em>${escapeHtml(t.priority||'medium')}</em></div>`).join('') || '<div class="message">Semantic plan details unavailable.</div>';
}


function renderAnomalies(a){
  const status=a.status||'normal';
  const labels={critical:'Critical alerts',warning:'Warnings',normal:'No significant alerts'};
  const badge=$('anomalyBadge');
  badge.textContent=`${a.alert_count??0} alert${(a.alert_count??0)===1?'':'s'}`;
  badge.className=`badge anomaly-${status}`;
  $('anomalySummary').innerHTML=`<div class="anomaly-stat"><b>${a.critical_count??0}</b><span>Critical</span></div><div class="anomaly-stat"><b>${a.warning_count??0}</b><span>Warning</span></div><div class="anomaly-stat"><b>${a.info_count??0}</b><span>Info</span></div><div class="anomaly-stat"><b>${escapeHtml(a.primary_metric||'—')}</b><span>Primary metric</span></div>`;
  const alerts=a.alerts||[];
  $('anomalyAlerts').innerHTML=alerts.length ? alerts.map(x=>`<div class="anomaly-item ${escapeHtml(x.severity||'info')}"><div><strong>${escapeHtml(x.type||'alert').replaceAll('_',' ')}</strong><span>${escapeHtml(x.message||'')}</span></div><small>${escapeHtml(x.method||'automatic detection')}</small></div>`).join('') : `<div class="message">${labels[status]||'No significant alerts detected.'}</div>`;
}


function renderAlerts(a){
  const status=a.status||'normal';
  const badge=$('alertBadge');
  badge.textContent=`${a.alert_count??0} alert${(a.alert_count??0)===1?'':'s'}`;
  badge.className=`badge anomaly-${status}`;
  $('alertSummary').innerHTML=`<div class="anomaly-stat"><b>${a.critical_count??0}</b><span>Critical</span></div><div class="anomaly-stat"><b>${a.warning_count??0}</b><span>Warning</span></div><div class="anomaly-stat"><b>${a.info_count??0}</b><span>Info</span></div>`;
  const alerts=a.alerts||[];
  $('alertItems').innerHTML=alerts.length ? alerts.map(x=>`<div class="anomaly-item ${escapeHtml(x.severity||'info')}"><div><strong>${escapeHtml(x.title||x.type||'Alert')}</strong><span>${escapeHtml(x.message||'')}</span></div><small>${escapeHtml(x.severity||'info')}</small></div>`).join('') : '<div class="message">No alerts require attention.</div>';
}

function renderHistoricalComparison(c){
  const badge = $('historyBadge');
  if(!c || !c.available){
    badge.textContent = 'First run';
    $('historySummary').innerHTML = `<div class="message">${escapeHtml((c&&c.message)||'No previous completed run is available yet.')}</div>`;
    $('historyKpis').innerHTML = '';
    $('historyNotes').innerHTML = '';
    return;
  }
  badge.textContent = `vs ${escapeHtml(c.previous_run_id || 'previous')}`;
  const h=c.business_health||{};
  $('historySummary').innerHTML = [
    `<div class="history-stat"><b>${escapeHtml(String(c.previous_run_id||'—'))}</b><span>Previous run</span></div>`,
    `<div class="history-stat"><b>${h.current==null?'—':Number(h.current).toFixed(1)}</b><span>Current health</span></div>`,
    `<div class="history-stat"><b>${h.delta==null?'—':(h.delta>=0?'+':'')+Number(h.delta).toFixed(1)}</b><span>Health change</span></div>`,
    `<div class="history-stat"><b>${c.anomaly_alerts?.current??0}</b><span>Current anomalies</span></div>`,
    `<div class="history-stat"><b>${c.alerts?.new?.length??0}</b><span>New alerts</span></div>`,
    `<div class="history-stat"><b>${c.alerts?.resolved?.length??0}</b><span>Resolved alerts</span></div>`
  ].join('');
  const labels={revenue:'Revenue',profit:'Profit',orders:'Orders',margin_percent:'Margin',cost:'Cost',quantity:'Quantity'};
  $('historyKpis').innerHTML=Object.entries(c.kpis||{}).filter(([k])=>labels[k]).map(([k,x])=>{
    const pct=x.percent_change; const cls=pct==null?'history-flat':pct>0?'history-up':'history-down';
    const movement=pct==null?'No comparison':`${pct>=0?'+':''}${Number(pct).toFixed(1)}%`;
    return `<div class="history-kpi"><div class="label">${labels[k]}</div><div class="movement ${cls}">${movement}</div><small>Current: ${formatNumber(x.current)} · Previous: ${formatNumber(x.previous)}</small></div>`;
  }).join('');
  $('historyNotes').innerHTML=(c.summary||[]).map(x=>`<div class="message">${escapeHtml(x)}</div>`).join('');
}
function formatNumber(v){
  if(v==null) return '—';
  return Number(v).toLocaleString(undefined,{maximumFractionDigits:2});
}

const previousOriginalRender = render;
render = function(d){
  previousOriginalRender(d);
  renderHistoricalComparison(d.historical_comparison || {});
};

function renderDatasetVersion(v){
  const badge=$('versionBadge');
  if(!v || !v.version_number){ badge.textContent='Versioning'; $('versionSummary').innerHTML=''; $('versionChanges').innerHTML=''; return; }
  badge.textContent=`Version ${v.version_number}`;
  const c=v.change_detection||{};
  const rows=c.rows||{}; const cols=c.columns||{};
  $('versionSummary').innerHTML=[
    `<div class="history-stat"><b>${escapeHtml(String(v.version_number))}</b><span>Dataset version</span></div>`,
    `<div class="history-stat"><b>${escapeHtml(String(rows.current??'—'))}</b><span>Current rows</span></div>`,
    `<div class="history-stat"><b>${escapeHtml(String(rows.delta??'—'))}</b><span>Row change</span></div>`,
    `<div class="history-stat"><b>${escapeHtml(String(c.change_count??0))}</b><span>Detected changes</span></div>`
  ].join('');
  if(!c.available){ $('versionChanges').innerHTML='<div class="message">First version — no earlier snapshot to compare.</div>'; return; }
  const items=[];
  if((cols.added||[]).length) items.push(`<div class="message"><strong>Added columns:</strong> ${cols.added.map(escapeHtml).join(', ')}</div>`);
  if((cols.removed||[]).length) items.push(`<div class="message"><strong>Removed columns:</strong> ${cols.removed.map(escapeHtml).join(', ')}</div>`);
  (c.changed_columns||[]).slice(0,12).forEach(x=>{
    const label=x.type==='numeric_total_changed' ? `${x.column}: total ${x.percent_change==null?'changed':(x.percent_change>=0?'+':'')+Number(x.percent_change).toFixed(1)+'%'}` : `${x.column}: ${x.type.replaceAll('_',' ')}`;
    items.push(`<div class="message"><strong>${escapeHtml(label)}</strong><br><small>Previous: ${escapeHtml(String(x.previous??x.from??'—'))} · Current: ${escapeHtml(String(x.current??x.to??'—'))}</small></div>`);
  });
  $('versionChanges').innerHTML=items.join('') || '<div class="message">No material schema/value changes detected.</div>';
}

async function loadRegistry(){
  const summary=$('registrySummary'), box=$('registryDatasets');
  if(!summary || !box) return;
  try{
    const r=await fetch('/api/datasets?limit=10');
    const d=await r.json();
    if(!r.ok) throw new Error(d.detail||'Registry unavailable.');
    const items=d.datasets||[];
    summary.innerHTML=`<div class="history-stat"><b>${items.length}</b><span>Registered datasets</span></div><div class="history-stat"><b>${items.reduce((n,x)=>n+Number(x.run_count||0),0)}</b><span>Total runs</span></div>`;
    box.innerHTML=items.length ? items.map(x=>`<div class="message"><strong>${escapeHtml(x.filename||x.dataset_id)}</strong><br><small>${num(x.rows)} rows · ${num(x.columns)} columns · ${Number(x.run_count||0)} runs · ${escapeHtml(x.dataset_id)}</small></div>`).join('') : '<div class="message">No persistent datasets registered yet.</div>';
  }catch(e){
    summary.innerHTML=''; box.innerHTML=`<div class="message">${escapeHtml(e.message)}</div>`;
  }
}
const _renderWithRegistry = render;
render = function(d){ _renderWithRegistry(d); renderDatasetVersion(d.dataset_version || {}); loadRegistry(); };
loadRegistry();

// Step 25: incremental data refresh
(function(){
  const btn = document.getElementById('refreshBtn');
  const input = document.getElementById('refreshFile');
  if(!btn || !input) return;
  btn.addEventListener('click', async ()=>{
    if(!input.files.length){ alert('Choose an updated CSV or Excel file first.'); return; }
    const data = new FormData(); data.append('file', input.files[0]);
    const currentRun = window.currentRunId || window.runId || null;
    if(currentRun) data.append('previous_run_id', currentRun);
    btn.disabled=true; btn.textContent='Refreshing…';
    try{
      const r=await fetch('/api/refresh',{method:'POST',body:data});
      const payload=await r.json();
      if(!r.ok) throw new Error(payload.detail || 'Refresh failed');
      const rr=payload.refresh||{};
      const changes=(rr.summary?.changed_metrics||[]).map(x=>
        `<div class="message"><b>${escapeHtml(x.metric)}</b>: ${x.percent_change==null?'—':(Number(x.percent_change)>=0?'+':'')+Number(x.percent_change).toFixed(1)+'%'}</div>`).join('');
      document.getElementById('refreshResult').innerHTML=
        `<div class="history-stat"><b>${escapeHtml(String(rr.current_run_id||payload.run_id))}</b><span>New run</span></div>`+
        `<div class="history-stat"><b>${escapeHtml(String(rr.previous_run_id||'—'))}</b><span>Previous run</span></div>`+
        `<div class="message">${escapeHtml(rr.summary?.message||'Refresh completed.')}</div>${changes}`;
    }catch(e){ document.getElementById('refreshResult').innerHTML=`<div class="message error">${escapeHtml(e.message)}</div>`; }
    finally{ btn.disabled=false; btn.textContent='Refresh & Analyze Changes'; }
  });
})();


// Step 26: autonomous local-file monitoring
(function(){
  const createBtn=document.getElementById('monitorCreateBtn');
  const jobsBox=document.getElementById('monitorJobs');
  const eventsBox=document.getElementById('monitorEvents');
  if(!createBtn||!jobsBox||!eventsBox) return;
  async function loadMonitor(){
    try{
      const jr=await fetch('/api/monitor/jobs'); const jd=await jr.json();
      if(!jr.ok) throw new Error(jd.detail||'Monitoring unavailable.');
      const jobs=jd.jobs||[];
      jobsBox.innerHTML=jobs.length?jobs.map(j=>`<div class="message"><strong>${escapeHtml(j.name)}</strong><br><small>${escapeHtml(j.source_path)} · every ${Number(j.interval_seconds)}s · ${j.enabled?'enabled':'paused'} · ${escapeHtml(j.last_status||'waiting')}</small><br><button type="button" class="chip monitor-check" data-id="${escapeHtml(j.job_id)}">Check now</button> <button type="button" class="chip monitor-toggle" data-id="${escapeHtml(j.job_id)}" data-enabled="${j.enabled}">${j.enabled?'Pause':'Resume'}</button></div>`).join(''):'<div class="message">No monitoring jobs configured.</div>';
      const er=await fetch('/api/monitor/events?limit=10'); const ed=await er.json();
      const events=ed.events||[];
      eventsBox.innerHTML=events.length?events.map(e=>`<div class="message"><strong>${escapeHtml(e.status)}</strong> · ${escapeHtml(e.event_type)} · ${escapeHtml(e.message||'')}<br><small>${escapeHtml(e.created_at||'')} · ${escapeHtml(e.current_run_id||'')}</small></div>`).join(''):'<div class="message">No monitoring events yet.</div>';
      document.querySelectorAll('.monitor-check').forEach(b=>b.onclick=async()=>{b.disabled=true; try{await fetch('/api/monitor/jobs/'+encodeURIComponent(b.dataset.id)+'/check',{method:'POST'});}finally{b.disabled=false; await loadMonitor();}});
      document.querySelectorAll('.monitor-toggle').forEach(b=>b.onclick=async()=>{const enabled=b.dataset.enabled!=='true'; await fetch('/api/monitor/jobs/'+encodeURIComponent(b.dataset.id)+'/enable?enabled='+enabled,{method:'POST'}); await loadMonitor();});
    }catch(e){jobsBox.innerHTML=`<div class="message error">${escapeHtml(e.message)}</div>`;}
  }
  const pathInput=document.getElementById('monitorPath');
  const savedPath=localStorage.getItem('autonomous_monitor_source_path');
  if(savedPath && !pathInput.value) pathInput.value=savedPath;
  pathInput.addEventListener('change',()=>localStorage.setItem('autonomous_monitor_source_path',pathInput.value.trim()));
  createBtn.addEventListener('click',async()=>{
    const source=pathInput.value.trim();
    if(!source){alert('Enter the actual full local CSV/Excel file path. Do not enter a folder path. Example: E:\\data\\sales.csv');pathInput.focus();return;}
     if(!/\.(csv|xlsx|xls)$/i.test(source)){alert('Monitoring needs the actual CSV/Excel file, not a folder. Example: E:\\data\\sales.csv');pathInput.focus();return;}
    localStorage.setItem('autonomous_monitor_source_path',source);
    createBtn.disabled=true; createBtn.textContent='Starting…';
    try{
      const r=await fetch('/api/monitor/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source_path:source,name:document.getElementById('monitorName').value.trim()||null,interval_seconds:Number(document.getElementById('monitorInterval').value||300)})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Could not create monitoring job.');
      await loadMonitor();
    }catch(e){alert(e.message);}finally{createBtn.disabled=false;createBtn.textContent='Start Monitoring';}
  });
  loadMonitor(); setInterval(loadMonitor,30000);
})();

// Step 75 — top-level Data Hub. This is a presentation layer over the existing source registry.
(function(){
  const hub=$('hubSources');
  if(!hub) return;
  const esc=escapeHtml;
  function icon(type){
    const t=String(type||'').toLowerCase();
    return t==='sql'?'🗄️':t==='sqlite'?'🧩':t==='http'?'🌐':t==='s3'?'☁️':t==='file'?'📄':'🔌';
  }
  async function loadHubSources(){
    try{
      const r=await fetch('/api/sources'); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Sources unavailable.');
      const list=d.sources||[];
      const count=$('hubSourceCount'); if(count) count.textContent=`${list.length} connected`;
      const selected=$('fileInput')?.files?.[0];
      const current=selected ? `<div class="hub-source hub-current"><span class="hub-source-icon">📁</span><div class="hub-source-main"><strong>${esc(selected.name)}</strong><small>Current upload · ready to analyze</small></div><span class="hub-status ok">FILE READY</span></div>` : '';
      const cards=list.slice(0,8).map(x=>{
        const status=String(x.last_status||'').toLowerCase();
        const cls=status==='ok'?'ok':status==='error'?'error':'pending';
        const label=status==='ok'?'CONNECTED':status==='error'?'ERROR':'SAVED';
        const cfg=x.config||{};
        const detail=cfg.path||cfg.url||cfg.query||x.type||'registered source';
        return `<div class="hub-source"><span class="hub-source-icon">${icon(x.type)}</span><div class="hub-source-main"><strong>${esc(x.name||'Unnamed source')}</strong><small>${esc(String(x.type||'source').toUpperCase())} · ${esc(String(detail).slice(0,90))}</small></div><span class="hub-status ${cls}">${label}</span><div class="hub-source-actions"><button type="button" class="chip hub-test" data-id="${esc(x.source_id)}">Test</button><button type="button" class="chip hub-analyze" data-id="${esc(x.source_id)}" ${x.enabled?'':'disabled'}>Analyze</button></div></div>`;
      }).join('');
      hub.innerHTML=(current+cards) || '<div class="hub-empty">No connected sources yet. Click <b>Connect Data</b> to add a reusable company data source.</div>';
      document.querySelectorAll('.hub-test').forEach(b=>b.onclick=async()=>{const r=await fetch('/api/sources/'+encodeURIComponent(b.dataset.id)+'/test',{method:'POST'}); const d=await r.json(); if($('sourceStatus')) $('sourceStatus').textContent=r.ok?`Test passed: ${d.rows} rows × ${d.columns} columns`:(d.detail||'Test failed'); await loadHubSources();});
      document.querySelectorAll('.hub-analyze').forEach(b=>b.onclick=async()=>{b.disabled=true; try{const r=await fetch('/api/sources/'+encodeURIComponent(b.dataset.id)+'/analyze',{method:'POST'}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Analysis failed.'); if(typeof render==='function') render(d); document.getElementById('results')?.scrollIntoView({behavior:'smooth',block:'start'});}catch(e){if($('sourceStatus')) $('sourceStatus').textContent=e.message;}finally{b.disabled=false; await loadHubSources();}});
    }catch(e){
      if($('hubSourceCount')) $('hubSourceCount').textContent='unavailable';
      hub.innerHTML=`<div class="hub-empty">Could not load connected sources: ${esc(e.message)}</div>`;
    }
  }
  window.refreshSourceHub=loadHubSources;
  $('hubUploadBtn')?.addEventListener('click',()=>{ document.getElementById('upload-section')?.scrollIntoView({behavior:'smooth',block:'center'}); document.getElementById('fileInput')?.click(); });
  $('hubConnectBtn')?.addEventListener('click',()=>{ const target=document.getElementById('sources-fusion'); target?.scrollIntoView({behavior:'smooth',block:'start'}); setTimeout(()=>document.getElementById('connectorType')?.focus({preventScroll:true}),350); });
  $('hubRefreshBtn')?.addEventListener('click',loadHubSources);
  $('fileInput')?.addEventListener('change',loadHubSources);
  loadHubSources();
})();

// Step 27 — external connector ingestion
const connectorType = $('connectorType');
if (connectorType) {
  const connectorPath = $('connectorPath'), connectorQuery = $('connectorQuery'), connectorRecords = $('connectorRecords');
  const connectorDsnEnv = $('connectorDsnEnv'), connectorBucket = $('connectorBucket'), connectorKey = $('connectorKey');
  function connectorPayload(){
    const type = connectorType.value;
    return {type,
      path: ['file','sqlite'].includes(type) ? connectorPath.value : null,
      url: type === 'http' ? connectorPath.value : null,
      query: ['sqlite','sql'].includes(type) ? connectorQuery.value : null,
      records_key: type === 'http' ? connectorRecords.value || null : null,
      dsn_env: type === 'sql' ? connectorDsnEnv.value || null : null,
      bucket: type === 's3' ? connectorBucket.value || null : null,
      key: type === 's3' ? connectorKey.value || null : null,
      format: 'auto', timeout_seconds: 20, max_rows: 1000000};
  }
  function connectorUi(){
    const type=connectorType.value;
    connectorQuery.style.display = ['sqlite','sql'].includes(type) ? '' : 'none';
    connectorRecords.style.display = type === 'http' ? '' : 'none';
    connectorDsnEnv.style.display = type === 'sql' ? '' : 'none';
    connectorBucket.style.display = type === 's3' ? '' : 'none';
    connectorKey.style.display = type === 's3' ? '' : 'none';
    connectorPath.style.display = type === 's3' || type === 'sql' ? 'none' : '';
    connectorPath.placeholder = type==='file' ? 'E:\\data\\sales.csv' : type==='sqlite' ? 'E:\\data\\sales.db' : 'https://example.com/data.csv';
    if(type==='sql') connectorQuery.placeholder='SELECT * FROM sales';
  }
  connectorType.onchange=connectorUi; connectorUi();
  $('connectorTestBtn').onclick=async()=>{ const box=$('connectorStatus'); box.textContent='Testing connector…'; try{const r=await fetch('/api/connectors/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(connectorPayload())});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Connection test failed.');box.innerHTML=`<b>Connected:</b> ${escapeHtml(d.source_name)} • ${d.rows} rows • ${d.columns} columns`; }catch(e){box.innerHTML=`<span class="error">${escapeHtml(e.message)}</span>`;} };
  $('connectorAnalyzeBtn').onclick=async()=>{ const box=$('connectorStatus'); box.textContent='Running autonomous analysis from connector…'; try{const r=await fetch('/api/connectors/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(connectorPayload())});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Connector analysis failed.');box.innerHTML=`<b>Analysis complete:</b> ${escapeHtml(d.source?.source_name||'source')} • Run ${escapeHtml(d.run_id)}`; render(d); }catch(e){box.innerHTML=`<span class="error">${escapeHtml(e.message)}</span>`;} };
}

// Step 28 — persistent source registry
(function(){
  const type=$('sourceType'); if(!type) return;
  const path=$('sourcePath'), query=$('sourceQuery'), records=$('sourceRecords');
  function ui(){ const t=type.value; query.style.display=t==='sqlite'?'':'none'; records.style.display=t==='http'?'':'none'; path.placeholder=t==='file'?'E:\\data\\sales.csv':t==='sqlite'?'E:\\data\\sales.db':'https://example.com/data.csv'; }
  type.onchange=ui; ui();
  async function loadSources(){
    try{ const r=await fetch('/api/sources'); const d=await r.json(); const list=d.sources||[];
      $('sourceList').innerHTML=list.length?list.map(x=>`<div class="message"><strong>${escapeHtml(x.name)}</strong><br><small>${escapeHtml(x.type)} · ${escapeHtml(x.source_id)} · ${x.last_status||'not tested'} · ${x.enabled?'enabled':'disabled'}</small><br><button class="chip source-test" data-id="${escapeHtml(x.source_id)}">Test</button> <button class="chip source-analyze" data-id="${escapeHtml(x.source_id)}" ${x.enabled?'':'disabled'}>Analyze</button> <button class="chip source-monitor" data-id="${escapeHtml(x.source_id)}">Monitor every 5m</button> <button class="chip source-toggle" data-id="${escapeHtml(x.source_id)}" data-enabled="${x.enabled}">${x.enabled?'Disable':'Enable'}</button></div>`).join(''):'<div class="message">No registered sources yet.</div>';
      // Keep the Fusion selector synchronized with the exact same source list.
      // This avoids a second async loader racing or failing independently.
      const fusionBox=$('fusionSources');
      if(fusionBox){
        fusionBox.innerHTML='';
        list.forEach(x=>{
          const o=document.createElement('option');
          o.value=String(x.source_id||'');
          o.textContent=`${x.name||'Unnamed source'} · ${x.source_id||''}`;
          o.selected=list.length<=2 || list.indexOf(x)<2;
          fusionBox.appendChild(o);
        });
        if($('fusionStatus')) $('fusionStatus').textContent=list.length?`Registered sources loaded: ${list.length}`:'No registered sources found. Save at least two sources first.';
      window.refreshSourceHub?.();
      }
      document.querySelectorAll('.source-test').forEach(b=>b.onclick=async()=>{const r=await fetch('/api/sources/'+encodeURIComponent(b.dataset.id)+'/test',{method:'POST'}); const d=await r.json(); $('sourceStatus').textContent=r.ok?`Test passed: ${d.rows} rows × ${d.columns} columns`:(d.detail||'Test failed'); await loadSources();});
      document.querySelectorAll('.source-analyze').forEach(b=>b.onclick=async()=>{b.disabled=true; $('sourceStatus').textContent='Running autonomous analysis on registered source…'; try{const r=await fetch('/api/sources/'+encodeURIComponent(b.dataset.id)+'/analyze',{method:'POST'}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Analysis failed.'); $('sourceStatus').textContent=`Analysis complete: ${d.dataset?.rows ?? '—'} rows × ${d.dataset?.columns ?? '—'} columns · Run ${d.run_id}`; if(typeof render==='function') render(d); document.getElementById('results')?.scrollIntoView({behavior:'smooth',block:'start'}); }catch(e){$('sourceStatus').textContent=e.message;}finally{b.disabled=false; await loadSources();}});
      document.querySelectorAll('.source-monitor').forEach(b=>b.onclick=async()=>{const r=await fetch('/api/monitor/source-jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source_id:b.dataset.id,interval_seconds:300})}); const d=await r.json(); $('sourceStatus').textContent=r.ok?`Monitoring job created: ${d.job_id}`:(d.detail||'Could not create monitoring job');});
      document.querySelectorAll('.source-toggle').forEach(b=>b.onclick=async()=>{await fetch('/api/sources/'+encodeURIComponent(b.dataset.id)+'/enable?enabled='+(b.dataset.enabled!=='true'),{method:'POST'}); await loadSources();});
    }catch(e){ $('sourceStatus').textContent=e.message; }
  }
  $('sourceSaveBtn').onclick=async()=>{ const t=type.value; const body={name:$('sourceName').value.trim(),type:t,path:t==='file'||t==='sqlite'?path.value.trim():null,url:t==='http'?path.value.trim():null,query:t==='sqlite'?query.value.trim():null,records_key:t==='http'?(records.value.trim()||null):null,format:'auto',timeout_seconds:20}; if(!body.name||!path.value.trim()) return $('sourceStatus').textContent='Enter a source name and path/URL.'; $('sourceSaveBtn').disabled=true; try{const r=await fetch('/api/sources',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Could not save source.');$('sourceStatus').textContent=`Saved source ${d.source_id}`;await loadSources();}catch(e){$('sourceStatus').textContent=e.message;}finally{$('sourceSaveBtn').disabled=false;} };
  loadSources();
})();

// Step 29 — multi-source data fusion
(function(){
  const sourcesBox=$('fusionSources');
  if(!sourcesBox) return;
  const candidate=$('fusionCandidate'), leftKey=$('fusionLeftKey'), rightKey=$('fusionRightKey');
  let profile=null, candidateRows=[];
  function selected(){ return Array.from(sourcesBox.selectedOptions).map(o=>o.value); }
  // Source Registry (Step 28) owns loading the registered source list and
  // synchronizes this selector. We intentionally do not issue a second fetch.
  function setKeys(leftCols,rightCols){
    leftKey.innerHTML='<option value="">Left key</option>'+leftCols.map(c=>`<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join('');
    rightKey.innerHTML='<option value="">Right key</option>'+rightCols.map(c=>`<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join('');
  }
  function renderCandidates(){
    candidateRows=[]; candidate.innerHTML='<option value="">Choose a detected relationship</option>';
    (profile?.join_candidates||[]).forEach(pair=>{
      (pair.candidates||[]).forEach(c=>{
        const row={...c,left_source_id:pair.left_source_id,right_source_id:pair.right_source_id}; candidateRows.push(row);
        const opt=document.createElement('option'); opt.value=String(candidateRows.length-1); opt.textContent=`${pair.left_source_id} [${c.left_key}] ↔ ${pair.right_source_id} [${c.right_key}] · score ${c.score}`; candidate.appendChild(opt);
      });
    });
    const first=profile?.join_candidates?.[0];
    if(first?.candidates?.[0]){
      const firstRow={...first.candidates[0],left_source_id:first.left_source_id,right_source_id:first.right_source_id};
      // Key dropdowns are populated after candidates are rendered. Re-apply the
      // detected candidate afterwards so the right key is not reset to the
      // first column (e.g. title instead of userId).
      setKeys(
        profile.sources.find(x=>x.source_id===first.left_source_id)?.columns||[],
        profile.sources.find(x=>x.source_id===first.right_source_id)?.columns||[]
      );
      applyCandidate(firstRow);
      candidate.value='0';
    }
  }
  function applyCandidate(row){
    leftKey.value=row.left_key; rightKey.value=row.right_key;
    const l=sourcesBox.querySelector(`option[value="${CSS.escape(row.left_source_id)}"]`); const rr=sourcesBox.querySelector(`option[value="${CSS.escape(row.right_source_id)}"]`);
    if(l) l.selected=true; if(rr) rr.selected=true;
  }
  candidate.onchange=()=>{const row=candidateRows[Number(candidate.value)]; if(row) applyCandidate(row);};
  async function readResponse(r){
    const text=await r.text();
    try{return text?JSON.parse(text):{};}catch(_){throw new Error(text.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim().slice(0,300)||`HTTP ${r.status}`);}
  }
  $('fusionProfileBtn').onclick=async()=>{
    const ids=selected(); const box=$('fusionStatus');
    if(ids.length<2){box.textContent='Select at least two registered sources.';return;}
    box.textContent='Discovering compatible keys…';
    try{const r=await fetch('/api/fusion/profile',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source_ids:ids})}); const d=await readResponse(r); if(!r.ok) throw new Error(d.detail||'Fusion profile failed.'); profile=d; renderCandidates();
      const pair=profile.join_candidates?.[0];
      // renderCandidates already populated and applied the first candidate.
      // Keep the selected detected keys intact here.
      if(pair?.candidates?.[0]) candidate.value='0';
      const total=(profile.join_candidates||[]).reduce((n,p)=>n+(p.candidates||[]).length,0); box.innerHTML=`<b>Sources:</b> ${profile.sources.length} • <b>Join candidates:</b> ${total}`;
    }catch(e){box.innerHTML=`<span class="error">${escapeHtml(e.message)}</span>`;}
  };
  sourcesBox.onchange=()=>{ const ids=selected(); if(ids.length>=2 && profile){ const a=profile.sources.find(x=>x.source_id===ids[0]); const b=profile.sources.find(x=>x.source_id===ids[1]); setKeys(a?.columns||[],b?.columns||[]); } };
  function payload(){
    const ids=selected(); let row=candidateRows[Number(candidate.value)];
    if(!row){ const a=ids[0], b=ids[1]; row={left_source_id:a,right_source_id:b,left_key:leftKey.value,right_key:rightKey.value}; }
    row.how=$('fusionHow').value; return {source_ids:ids,joins:[row],approve_risky_join:!!$('fusionApproveRisky')?.checked};
  }
  $('fusionPreviewBtn').onclick=async()=>{
    const box=$('fusionStatus'); const ids=selected();
    if(ids.length<2){box.textContent='Select at least two sources.';return;}
    if(!leftKey.value||!rightKey.value){box.textContent='Discover/select join keys first.';return;}
    box.textContent='Validating join…';
    try{const r=await fetch('/api/fusion/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload())});const d=await readResponse(r);if(!r.ok)throw new Error(d.detail||'Preview failed.');
      const s=d.steps?.[0]?.validation||{}; const g=d.steps?.[0]?.guardrail||{}; const risk=g.requires_approval?` • <b>⚠ ${escapeHtml(g.severity||'risk')} approval required</b>`:` • <b>✓ ${escapeHtml(g.status||'safe')}</b>`; box.innerHTML=`<b>Preview:</b> ${d.rows} rows × ${d.columns} columns • ${escapeHtml(s.relationship||'relationship')} • overlap keys ${s.overlap_keys} • unmatched left ${s.unmatched_left_keys} • unmatched right ${s.unmatched_right_keys}${risk}<br><small>${escapeHtml(g.recommendation||'')}</small>`;
      $('fusionSteps').innerHTML=(d.steps||[]).map(x=>`<div class="fusion-step"><strong>${escapeHtml(x.left_key)} ↔ ${escapeHtml(x.right_key)} · ${escapeHtml(x.how)}</strong><small>${escapeHtml(x.rows_before)} → ${escapeHtml(x.rows_after)} rows · ${escapeHtml(x.columns_after)} columns · ${escapeHtml(x.validation?.relationship||'')}</small></div>`).join('');
      const sample=d.sample||[]; const cols=d.column_names||[]; $('fusionSample').innerHTML=sample.length?`<table class="fusion-table"><thead><tr>${cols.map(c=>`<th>${escapeHtml(c)}</th>`).join('')}</tr></thead><tbody>${sample.map(row=>`<tr>${cols.map(c=>`<td>${escapeHtml(row[c]==null?'':String(row[c]))}</td>`).join('')}</tr>`).join('')}</tbody></table>`:'';
    }catch(e){box.innerHTML=`<span class="error">${escapeHtml(e.message)}</span>`;}
  };
  $('fusionAnalyzeBtn').onclick=async()=>{
    const box=$('fusionStatus'); const ids=selected();
    if(ids.length<2||!leftKey.value||!rightKey.value){box.textContent='Select two or more sources and valid join keys first.';return;}
    box.textContent='Fusing sources and running autonomous analysis…';
    try{const r=await fetch('/api/fusion/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload())});const d=await readResponse(r);if(!r.ok)throw new Error(d.detail||'Fusion analysis failed.'); box.innerHTML=`<b>Fusion analysis complete:</b> ${d.fusion?.rows||'—'} rows • Run ${escapeHtml(d.run_id)}`; if(typeof render==='function') render(d); }catch(e){box.innerHTML=`<span class="error">${escapeHtml(e.message)}</span>`;}
  };
})();

// Step 65 — provenance-aware fusion integrity and metric-grain validation.
// IMPORTANT: this block is intentionally self-contained. The Step 29 fusion
// controls live inside another IIFE, so their local helpers are not visible here.
(function(){
  const btn=$('fusionIntegrityBtn'); if(!btn) return;
  const status=$('fusionIntegrityStatus'), details=$('fusionIntegrityDetails');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  const selectedIds=()=>Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
  const parseResponse=async(r)=>{const text=await r.text();try{return text?JSON.parse(text):{};}catch(_){throw new Error(text.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim().slice(0,300)||`HTTP ${r.status}`);}};
  const buildPayload=()=>{
    const ids=selectedIds();
    const candidate=$('fusionCandidate');
    const left=$('fusionLeftKey');
    const right=$('fusionRightKey');
    let row=null;
    try{
      const options=window.__fusionCandidateRows;
      if(Array.isArray(options)) row=options[Number(candidate?.value)];
    }catch(_){ row=null; }
    if(!row){
      row={left_source_id:ids[0],right_source_id:ids[1],left_key:left?.value||'',right_key:right?.value||''};
    }else{
      row={...row};
    }
    row.how=$('fusionHow')?.value||'left';
    return {source_ids:ids,joins:[row],approve_risky_join:!!$('fusionApproveRisky')?.checked};
  };
  btn.onclick=async()=>{
    const ids=selectedIds();
    const left=$('fusionLeftKey'), right=$('fusionRightKey');
    if(ids.length<2||!left?.value||!right?.value){
      status.innerHTML='<span class="error">Select two or more sources and valid join keys first.</span>'; return;
    }
    btn.disabled=true; status.textContent='Checking metric grain, row multiplication, and provenance…'; details.innerHTML='';
    try{
      const r=await fetch('/api/fusion/integrity',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify(buildPayload())});
      const d=await parseResponse(r); if(!r.ok) throw new Error(d.detail||'Fusion integrity check failed.');
      const sev=d.severity||'unknown';
      status.innerHTML='<b>Integrity:</b> '+esc(sev.toUpperCase())+' • direct metric aggregation '+(d.safe_for_direct_metric_aggregation?'✓ allowed':'⚠ not recommended')+' • final rows '+esc(d.final_rows)+' • metric risks '+esc(d.metric_risks?.length||0);
      const stepHtml=(d.steps||[]).map((x,i)=>'<div class="message"><b>Join '+(i+1)+'</b> · '+esc(x.left_key)+' ↔ '+esc(x.right_key)+'<br>'+esc(x.relationship)+' · rows '+esc(x.rows_before)+' → '+esc(x.rows_after)+' · multiplier '+esc(x.row_multiplier)+'×<br><small>Metric columns at this grain: '+esc((x.left_metric_columns||[]).join(', ')||'none')+'</small></div>').join('');
      const riskHtml=(d.metric_risks||[]).slice(0,20).map(x=>'<div class="message"><b>'+esc(x.risk.toUpperCase())+'</b> · '+esc(x.source_name)+' · '+esc(x.metric)+'<br>'+esc(x.reason)+'</div>').join('');
      details.innerHTML='<div class="message"><b>Recommendation:</b> '+esc(d.recommendation||'')+'</div>'+stepHtml+(riskHtml?'<div class="stack"><b>Metric risks</b>'+riskHtml+'</div>':'');
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>';}
    finally{btn.disabled=false;}
  };
})();

// Step 66 — safe pre-aggregation planning for risky fusion joins.
(function(){
  const btn=$('fusionAggregationPlanBtn'); if(!btn) return;
  const status=$('fusionAggregationStatus'), details=$('fusionAggregationDetails');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  const ids=()=>Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
  const response=async r=>{const t=await r.text();try{return t?JSON.parse(t):{};}catch(_){throw new Error(t.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim().slice(0,300)||`HTTP ${r.status}`);}};
  const payload=()=>{
    const sourceIds=ids();
    const candidate=$('fusionCandidate'); let row=null;
    try{const rows=window.__fusionCandidateRows; if(Array.isArray(rows)) row=rows[Number(candidate?.value)];}catch(_){row=null;}
    if(!row) row={left_source_id:sourceIds[0],right_source_id:sourceIds[1],left_key:$('fusionLeftKey')?.value||'',right_key:$('fusionRightKey')?.value||''};
    row={...row,how:$('fusionHow')?.value||'left'};
    return {source_ids:sourceIds,joins:[row]};
  };
  btn.onclick=async()=>{
    const sourceIds=ids();
    if(sourceIds.length<2){status.innerHTML='<span class="error">Select two or more registered sources first.</span>';return;}
    if(!$('fusionLeftKey')?.value||!$('fusionRightKey')?.value){status.innerHTML='<span class="error">Discover/select join keys first.</span>';return;}
    btn.disabled=true; status.textContent='Planning grain-safe pre-aggregation…'; details.innerHTML='';
    try{
      const r=await fetch('/api/fusion/aggregation-plan',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify(payload())});
      const d=await response(r); if(!r.ok) throw new Error(d.detail||'Aggregation planning failed.');
      status.innerHTML='<b>Plan:</b> '+esc((d.severity||'safe').toUpperCase())+' • '+esc(d.proposal_count||0)+' pre-aggregation proposal(s)';
      const items=(d.proposals||[]).map(x=>`<div class="message"><b>${esc(x.source_name)} · ${esc(x.side)} side</b><br>Group by: ${esc((x.group_by||[]).join(', '))}<br>Metrics: ${esc((x.metrics||[]).join(', '))}<br>Rows ${esc(x.current_rows)} → ~${esc(x.expected_rows_after_grouping)} after grouping<br><small>${esc(x.reason)} ${esc(x.aggregation)}</small></div>`).join('');
      details.innerHTML='<div class="message"><b>Recommendation:</b> '+esc(d.recommendation||'')+'<br><small>'+esc(d.guardrail||'')+'</small></div>'+(items||'<div class="message">No pre-aggregation proposal is structurally required.</div>');
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>';}finally{btn.disabled=false;}
  };
})();

// Step 67 — governed fusion execution.
(function(){
  const btn=$('fusionGovernedBtn'); if(!btn) return;
  const status=$('fusionGovernedStatus'), details=$('fusionGovernedDetails');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  const ids=()=>Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
  const read=async r=>{const t=await r.text();try{return t?JSON.parse(t):{};}catch(_){throw new Error(t.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim().slice(0,400)||`HTTP ${r.status}`);}};
  const payload=()=>{
    const sourceIds=ids(), candidate=$('fusionCandidate'); let row=null;
    try{const rows=window.__fusionCandidateRows; if(Array.isArray(rows)) row=rows[Number(candidate?.value)];}catch(_){row=null;}
    if(!row) row={left_source_id:sourceIds[0],right_source_id:sourceIds[1],left_key:$('fusionLeftKey')?.value||'',right_key:$('fusionRightKey')?.value||''};
    row={...row,how:$('fusionHow')?.value||'left'};
    return {source_ids:sourceIds,joins:[row],approve_execution:!!$('fusionGovernedApprove')?.checked,acknowledge_grain_risk:!!$('fusionGovernedGrainAck')?.checked,approve_risky_join:!!$('fusionApproveRisky')?.checked};
  };
  btn.onclick=async()=>{
    const p=payload();
    if(p.source_ids.length<2||!p.joins[0].left_key||!p.joins[0].right_key){status.innerHTML='<span class="error">Select two sources and valid join keys first.</span>';return;}
    if(!p.approve_execution){status.innerHTML='<span class="error">Explicitly approve governed execution first.</span>';return;}
    btn.disabled=true; status.textContent='Running integrity gate, grain plan, and governed fusion…'; details.innerHTML='';
    try{
      const r=await fetch('/api/fusion/governed-execute',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify(p)});
      const d=await read(r); if(!r.ok) throw new Error(d.detail||'Governed fusion execution failed.');
      const g=d.governance||{};
      status.innerHTML='<b>Governed fusion executed:</b> '+esc(d.fusion?.rows||'—')+' rows • Run '+esc(d.run_id||'—');
      const postRun=$('fusionPostRunId'); if(postRun) postRun.value=d.run_id||''; window.__lastFusionRunId=d.run_id||'';
      details.innerHTML='<div class="message"><b>Safety gate:</b> '+esc(g.integrity_severity||'unknown').toUpperCase()+' • execution approved ✓ • grain risk acknowledged '+(g.grain_risk_acknowledged?'✓':'—')+'<br><small>'+esc(g.warning||'No grain warning.')+'</small></div>';
      if(typeof render==='function') render(d);
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>';}finally{btn.disabled=false;}
  };
})();

// Step 68 — post-fusion reconciliation and metric provenance validation.
(function(){
  const btn=$('fusionPostValidateBtn'); if(!btn) return;
  const status=$('fusionPostValidateStatus'), details=$('fusionPostValidateDetails');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    const input=$('fusionPostRunId'); const runId=(input?.value||window.__lastFusionRunId||'').trim();
    if(!runId){status.innerHTML='<span class="error">Execute a governed fusion first or enter its run ID.</span>';return;}
    btn.disabled=true; status.textContent='Reconciling fused snapshot and provenance…'; details.innerHTML='';
    try{
      const r=await fetch('/api/fusion/post-validate',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({run_id:runId})});
      const t=await r.text(); let d={}; try{d=t?JSON.parse(t):{};}catch(_){throw new Error(t.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim().slice(0,400)||`HTTP ${r.status}`);}
      if(!r.ok) throw new Error(d.detail||'Post-fusion validation failed.');
      status.innerHTML='<b>Validation:</b> '+esc((d.severity||'safe').toUpperCase())+' • '+esc(d.actual_rows)+' rows • '+esc(d.warning_checks||0)+' warning(s) • '+esc(d.failed_checks||0)+' failure(s)';
      const checks=(d.checks||[]).map(x=>'<div class="message"><b>'+esc(x.status)+' · '+esc(x.name)+'</b><br>'+esc(x.detail)+'</div>').join('');
      const risks=(d.risky_joins||[]).map(x=>'<div class="message"><b>'+esc(x.relationship||'risky')+'</b> · '+esc(x.join||'')+'<br>Rows '+esc(x.rows_before)+' → '+esc(x.rows_after)+' · multiplier '+esc(x.row_multiplier)+'×</div>').join('');
      details.innerHTML='<div class="message"><b>Recommendation:</b> '+esc(d.recommendation||'')+'<br><small>'+esc(d.guardrail||'')+'</small></div>'+checks+(risks?'<div class="stack"><b>Risky joins</b>'+risks+'</div>':'');
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>';}finally{btn.disabled=false;}
  };
})();

// Step 30 — semantic relationship graph
(function(){
  const btn=$('relationshipBuildBtn'); if(!btn) return;
  const status=$('relationshipStatus'), summary=$('relationshipSummary'), graph=$('relationshipGraph'), edgesBox=$('relationshipEdges');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    btn.disabled=true; status.textContent='Building semantic relationship graph…'; graph.innerHTML=''; edgesBox.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const r=await fetch('/api/relationships/graph',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({source_ids:selected.length?selected:null})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Relationship graph failed.');
      const s=d.summary||{};
      status.innerHTML='<b>Graph built:</b> '+esc(s.sources||0)+' sources • '+esc(s.relationships||0)+' relationships';
      summary.innerHTML='<b>Strong relationships:</b> '+esc(s.strong_relationships||0)+' • <b>Orphan sources:</b> '+esc((s.orphan_sources||[]).join(', ')||'None');
      graph.innerHTML=(d.nodes||[]).map(n=>{
        const pills=(n.column_semantics||[]).map(c=>`<span class="relationship-pill">${esc(c.column)} · ${esc(c.role)}</span>`).join('');
        return `<div class="relationship-node"><h3>${esc(n.name)}</h3><div class="node-meta">${esc(n.connector_type)} · ${esc(n.rows)} rows · ${esc(n.columns)} columns</div><div class="relationship-cols">${pills}</div></div>`;
      }).join('');
      edgesBox.innerHTML=(d.edges||[]).map(e=>`<div class="message relationship-edge"><strong>${esc(e.left_name)}.${esc(e.left_key)} ↔ ${esc(e.right_name)}.${esc(e.right_key)}</strong><br><small>Confidence ${esc(e.confidence)} · ${esc(e.relationship)} · ${esc(e.overlap_keys)} overlapping keys · ${esc(e.reason)}</small></div>`).join('') || '<div class="message">No strong relationships detected.</div>';
    }catch(e){status.innerHTML=`<span class="error">${esc(e.message)}</span>`;}finally{btn.disabled=false;}
  };
})();

// Step 31 — autonomous entity model
(function(){
  const btn=$('entityBuildBtn'); if(!btn) return;
  const status=$('entityStatus'), summary=$('entitySummary'), model=$('entityModel'), rels=$('entityRelationships');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    btn.disabled=true; status.textContent='Building autonomous entity model…'; model.innerHTML=''; rels.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const r=await fetch('/api/entities/model',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({source_ids:selected.length?selected:null})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Entity model failed.');
      const s=d.summary||{};
      status.innerHTML='<b>Entity model built:</b> '+esc(s.entities||0)+' entities • '+esc(s.relationships||0)+' relationships';
      summary.innerHTML='<b>Strong relationships:</b> '+esc(s.strong_relationships||0)+' • <b>Orphan entities:</b> '+esc((s.orphan_entities||[]).join(', ')||'None');
      model.innerHTML=(d.entities||[]).map(e=>{
        const attrs=(e.attributes||[]).map(a=>`<span class="relationship-pill">${esc(a)}</span>`).join('');
        return `<div class="relationship-node"><h3>${esc(e.name)}</h3><div class="node-meta">${esc(e.rows)} rows • primary key: <b>${esc(e.primary_key||'Not detected')}</b></div><div class="relationship-cols">${attrs}</div></div>`;
      }).join('');
      rels.innerHTML=(d.relationships||[]).map(e=>`<div class="message relationship-edge"><strong>${esc(e.left_entity)}.${esc(e.left_key)} ↔ ${esc(e.right_entity)}.${esc(e.right_key)}</strong><br><small>Confidence ${esc(e.confidence)} · ${esc(e.relationship)} · ${esc(e.direction)} · ${esc(e.overlap_keys)} overlapping keys · ${esc(e.evidence)}</small></div>`).join('') || '<div class="message">No evidence-backed relationships detected.</div>';
    }catch(e){status.innerHTML=`<span class="error">${esc(e.message)}</span>`;}finally{btn.disabled=false;}
  };
})();

// Step 32 — entity-aware question answering
(function(){
  const btn=$('entityAskBtn'); if(!btn) return;
  const input=$('entityQuestionInput'), status=$('entityAskStatus'), result=$('entityAskResult');
  btn.onclick=async()=>{
    const question=input.value.trim();
    if(!question){ status.innerHTML='<span class="error">Please enter an entity question.</span>'; return; }
    btn.disabled=true; status.textContent='Reasoning across connected entities…'; result.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const runId=window.currentRunId||window.runId||activeRunId||null;
      const r=await fetch('/api/entity-ask',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({question,source_ids:selected.length?selected:null,run_id:runId})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Entity question failed.');
      const c=d.entity_context||{};
      status.innerHTML='<b>Entity reasoning:</b> '+escapeHtml(c.child_entity||'Child')+' → '+escapeHtml(c.parent_entity||'Parent')+' • '+escapeHtml(c.foreign_key||'FK')+' → '+escapeHtml(c.primary_key||'PK')+' • confidence '+escapeHtml(c.relationship_confidence??'—');
      const rows=(d.evidence||[]).map(x=>'<tr>'+Object.values(x).map(v=>'<td>'+escapeHtml(v)+'</td>').join('')+'</tr>').join('');
      const headers=(d.evidence&&d.evidence[0])?Object.keys(d.evidence[0]).map(k=>'<th>'+escapeHtml(k)+'</th>').join(''):'';
      result.innerHTML='<div class="message"><strong>'+escapeHtml(d.answer||'')+'</strong><p>'+escapeHtml(d.note||'')+'</p></div>'+(headers?'<div class="fusion-sample"><table class="fusion-table"><thead><tr>'+headers+'</tr></thead><tbody>'+rows+'</tbody></table></div>':'')+(d.chart?.url?'<div class="chart-card"><header>'+escapeHtml(d.chart.title||'Entity activity')+'</header><iframe loading="lazy" src="'+d.chart.url+'"></iframe></div>':'');
    }catch(e){ status.innerHTML='<span class="error">'+escapeHtml(e.message)+'</span>'; }
    finally{btn.disabled=false;}
  };
})();

// Step 33 — autonomous natural-language analytics agent
(function(){
  const btn=$('agentAskBtn'); if(!btn) return;
  const input=$('agentQuestionInput'), status=$('agentStatus'), result=$('agentResult');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    const question=input.value.trim();
    if(!question){status.innerHTML='<span class="error">Please enter a question.</span>';return;}
    btn.disabled=true; status.textContent='Understanding question and selecting analysis…'; result.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const runId=window.currentRunId||window.runId||activeRunId||null;
      const r=await fetch('/api/agent-ask',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({question,source_ids:selected.length?selected:null,run_id:runId})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Analytics agent failed.');
      const a=d.agent||{};
      status.innerHTML='<b>Agent:</b> intent '+esc(a.intent||'analysis')+' • confidence '+esc(a.confidence??'—')+' • '+esc(a.routing||'');
      let evidence='';
      if(Array.isArray(d.evidence) && d.evidence.length){
        const headers=Object.keys(d.evidence[0]).map(k=>'<th>'+esc(k)+'</th>').join('');
        const rows=d.evidence.slice(0,25).map(x=>'<tr>'+Object.values(x).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('');
        evidence='<div class="fusion-sample"><table class="fusion-table"><thead><tr>'+headers+'</tr></thead><tbody>'+rows+'</tbody></table></div>';
      } else if(d.evidence){ evidence='<pre class="message">'+esc(JSON.stringify(d.evidence,null,2))+'</pre>'; }
      const c=d.confidence||{};
      const uncertainty=(c.uncertainty||[]).map(x=>'<li>'+esc(x)+'</li>').join('');
      const dims=c.dimensions||{};
      const labels={evidence_strength:'Evidence strength',sample_coverage:'Sample coverage',data_quality:'Data quality',statistical_strength:'Statistical strength',source_reliability:'Source reliability'};
      const order=['evidence_strength','sample_coverage','data_quality','statistical_strength','source_reliability'];
      const breakdown=order.filter(k=>dims[k]).map(k=>{const d0=dims[k],pct=Math.round((Number(d0.score)||0)*100);return '<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:12px"><b>'+esc(labels[k])+'</b><span>'+esc(d0.score)+' ('+pct+'%)</span></div><div style="height:8px;background:#e5e7eb;border-radius:999px;overflow:hidden;margin:4px 0"><div style="width:'+pct+'%;height:100%;background:#5b5bd6"></div></div><small>'+esc(d0.explanation||'')+'</small></div>';}).join('');
      const cal=c.calibration||{}; const calAdj=(cal.adjustments||[]).map(x=>'<li>'+esc(x)+'</li>').join(''); const nextEv=(cal.recommended_next_evidence||[]).map(x=>'<li>'+esc(x)+'</li>').join('');
      const confHtml='<div class="message confidence-box"><strong>Confidence: '+esc(c.score??'—')+' / 1 ('+esc(c.level||'unknown')+')</strong>'+(cal.raw_score!=null?'<p><b>Raw score:</b> '+esc(cal.raw_score)+' → <b>Calibrated:</b> '+esc(cal.calibrated_score)+'</p>':'')+'<p>'+esc(c.method||'')+'</p>'+(breakdown?'<hr><b>Why this confidence?</b>'+breakdown:'')+(calAdj?'<hr><b>Calibration adjustments:</b><ul>'+calAdj+'</ul>':'')+(uncertainty?'<p><b>Uncertainty:</b></p><ul>'+uncertainty+'</ul>':'')+(nextEv?'<p><b>Best next evidence:</b></p><ul>'+nextEv+'</ul>':'')+'</div>';
      result.innerHTML='<div class="message"><strong>'+esc(d.answer||'')+'</strong><p>'+esc(d.note||'')+'</p></div>'+confHtml+evidence+(d.chart?.url?'<div class="chart-card"><header>'+esc(d.chart.title||'Analysis chart')+'</header><iframe loading="lazy" src="'+esc(d.chart.url)+'"></iframe></div>':'');
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>';}
    finally{btn.disabled=false;}
  };
})();

// Step 34 — show autonomous analytical reasoning plan
(function(){
  const btn=$('agentAskBtn'); if(!btn) return;
  const input=$('agentQuestionInput'), planBox=$('agentPlan');
  const oldHandlerMarker='__step34_wrapped';
  if(btn[oldHandlerMarker]) return;
  // The Step 33 handler remains the execution path; this listener displays the plan first.
  btn.addEventListener('click', async()=>{
    if(!planBox) return;
    const question=input.value.trim(); if(!question) return;
    planBox.innerHTML='<div class="message">Building analytical plan…</div>';
    try{
      const runId=window.currentRunId||window.runId||activeRunId||null;
      const r=await fetch('/api/agent-plan',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({question,run_id:runId})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Planning failed.');
      const p=d.plan||{};
      const steps=(p.steps||[]).map(x=>'<li><b>Step '+x.step+': '+escapeHtml(x.action)+'</b> — '+escapeHtml(x.reason)+'</li>').join('');
      planBox.innerHTML='<div class="message"><strong>Autonomous plan: '+escapeHtml(p.intent||'analysis')+'</strong><ol>'+steps+'</ol><p><b>Validation:</b> '+escapeHtml((p.validation||[]).join(' • '))+'</p></div>';
    }catch(e){ planBox.innerHTML='<div class="message"><span class="error">Planning preview failed: '+escapeHtml(e.message)+'</span></div>'; }
  }, {capture:false});
  btn[oldHandlerMarker]=true;
})();

// Step 35 — plan, execute, validate, and recover with a visible execution trace
(function(){
  const btn=$('agentExecuteBtn'); if(!btn) return;
  const input=$('agentQuestionInput'), status=$('agentStatus'), planBox=$('agentPlan'), result=$('agentResult');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    const question=input.value.trim();
    if(!question){status.innerHTML='<span class="error">Please enter a question.</span>';return;}
    btn.disabled=true; status.textContent='Executing plan, validating evidence, and preparing recovery…'; result.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const runId=window.currentRunId||window.runId||activeRunId||null;
      const r=await fetch('/api/agent-execute',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({question,source_ids:selected.length?selected:null,run_id:runId})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Agent execution failed.');
      const a=d.agent||{}, ex=d.agent_execution||{};
      const conf=d.confidence||{};
      status.innerHTML='<b>Agent execution:</b> '+esc(ex.status||'completed')+' • intent '+esc(a.plan?.intent||a.intent||'analysis')+' • attempts '+esc(ex.execution_attempts?.length||1)+(ex.recovery_used?' • recovery used':'')+' • memory turns '+esc(a.memory_turns??0)+(a.memory_used?' • context used':'')+' • tools '+esc((a.plan?.tool_selection?.tool_order||[]).length)+' • confidence '+esc(conf.score??'—')+' ('+esc(conf.level||'unknown')+')';
      const steps=(ex.trace||[]).map(t=>'<li><b>'+esc(t.action)+'</b> — <span>'+esc(t.status)+'</span> — '+esc(t.detail)+'</li>').join('');
      planBox.innerHTML='<div class="message"><strong>Execution trace</strong><ol>'+steps+'</ol><p><b>Validation:</b> grounded='+esc(ex.validation?.grounded)+' • evidence='+esc(ex.validation?.evidence_present)+'</p></div>';
      let evidence='';
      if(Array.isArray(d.evidence) && d.evidence.length){
        const headers=Object.keys(d.evidence[0]).map(k=>'<th>'+esc(k)+'</th>').join('');
        const rows=d.evidence.slice(0,25).map(x=>'<tr>'+Object.values(x).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('');
        evidence='<div class="fusion-sample"><table class="fusion-table"><thead><tr>'+headers+'</tr></thead><tbody>'+rows+'</tbody></table></div>';
      } else if(d.evidence){ evidence='<pre class="message">'+esc(JSON.stringify(d.evidence,null,2))+'</pre>'; }
      result.innerHTML='<div class="message"><strong>'+esc(d.answer||'')+'</strong><p>'+esc(d.note||'')+'</p></div>'+evidence+(d.chart?.url?'<div class="chart-card"><header>'+esc(d.chart.title||'Analysis chart')+'</header><iframe loading="lazy" src="'+esc(d.chart.url)+'"></iframe></div>':'');
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>'; planBox.innerHTML='';}
    finally{btn.disabled=false;}
  };
})();

// Step 35 persistence — resume the latest completed analysis after an application restart.
(async function(){
  const box=$('resumeStatus');
  if(!box) return;
  try{
    const r=await fetch('/api/runs/latest',{cache:'no-store'});
    if(r.ok){
      const d=await r.json();
      render(d);
      box.innerHTML='<span class="message">Resumed latest saved analysis: <b>'+escapeHtml(d.dataset?.filename||'dataset')+'</b> • Run '+escapeHtml(d.run_id||'')+'</span>';
    } else if(r.status!==404){
      const d=await r.json().catch(()=>({}));
      box.innerHTML='<span class="error">Could not resume saved analysis: '+escapeHtml(d.detail||'Unknown error')+'</span>';
    }
  }catch(e){
    box.innerHTML='<span class="error">Could not resume saved analysis: '+escapeHtml(e.message)+'</span>';
  }
})();


// Step 44 — autonomously select registered sources and relationship for cross-source questions.
(function(){
  const btn=$('agentCrossBtn'); if(!btn) return;
  const input=$('agentQuestionInput'), status=$('agentStatus'), planBox=$('agentPlan'), result=$('agentResult');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    const question=input.value.trim();
    if(!question){status.innerHTML='<span class="error">Please enter a question.</span>';return;}
    btn.disabled=true; status.textContent='Discovering sources, relationships, and executing cross-source analysis…'; planBox.innerHTML=''; result.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const runId=window.currentRunId||window.runId||activeRunId||null;
      const r=await fetch('/api/agent-cross-source-auto',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({question,source_ids:selected.length?selected:null,run_id:runId})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Cross-source agent failed.');
      const x=d.cross_source||{};
      const decision=d.autonomous_cross_source?.decision||{}; const routed=decision.mode==='multi_hop'?'multi-hop':'direct'; status.innerHTML='<b>Cross-source agent:</b> autonomous • route '+esc(routed)+' • sources '+esc((x.selected_sources||[]).join(' ↔ '))+' • confidence '+esc(x.selected_relationship?.confidence??x.relationship_confidence??'—');
      const chain=(x.tool_chain||[]).map(v=>'<li>'+esc(v)+'</li>').join('');
      planBox.innerHTML='<div class="message"><strong>Autonomous source plan</strong><ol>'+chain+'</ol><p><b>Routing decision:</b> '+esc(decision.reason||'Automatic source/path selection')+'</p><p><b>Join:</b> '+esc(x.selected_relationship?.left_key||'')+' ↔ '+esc(x.selected_relationship?.right_key||'')+'</p><p><b>Reason:</b> '+esc(x.selected_relationship?.reason||'')+'</p></div>';
      let evidence='';
      if(Array.isArray(d.evidence)&&d.evidence.length){ const headers=Object.keys(d.evidence[0]).map(k=>'<th>'+esc(k)+'</th>').join(''); const rows=d.evidence.slice(0,25).map(x=>'<tr>'+Object.values(x).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join(''); evidence='<div class="fusion-sample"><table class="fusion-table"><thead><tr>'+headers+'</tr></thead><tbody>'+rows+'</tbody></table></div>'; }
      const chart=d.chart?.url?'<div class="chart-card"><header>'+esc(d.chart.title||'Cross-source analysis')+'</header><iframe loading="lazy" src="'+d.chart.url+'"></iframe></div>':'';
      result.innerHTML='<div class="message"><strong>'+esc(d.answer||'')+'</strong><p>'+esc(d.note||'')+'</p></div>'+evidence+chart;
    }catch(e){ status.innerHTML='<span class="error">'+esc(e.message)+'</span>'; }
    finally{btn.disabled=false;}
  };
})();

// Step 45 — autonomous cross-source multi-step path planning and chained joins.
(function(){
  const btn=$('agentCrossMultiBtn'); if(!btn) return;
  const input=$('agentQuestionInput'), status=$('agentStatus'), planBox=$('agentPlan'), result=$('agentResult');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    const question=input.value.trim();
    if(!question){status.innerHTML='<span class="error">Please enter a question.</span>';return;}
    btn.disabled=true; status.textContent='Planning multi-source relationship path and executing chained joins…'; planBox.innerHTML=''; result.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const runId=window.currentRunId||window.runId||activeRunId||null;
      const r=await fetch('/api/agent-cross-source-multi',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({question,source_ids:selected.length?selected:null,run_id:runId})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Cross-source multi-step execution failed.');
      const x=d.cross_source_multi_step||{};
      status.innerHTML='<b>Cross-source multi-step:</b> autonomous • sources '+esc((x.selected_sources||[]).join(' → '))+' • path '+esc(x.path_length??0)+' joins • confidence '+esc(x.relationship_confidence??'—')+' • rows '+esc(x.rows_after_joins??'—');
      const chain=(x.tool_chain||[]).map(v=>'<li>'+esc(v)+'</li>').join('');
      const joins=(x.join_steps||[]).map((j,i)=>'<li><b>Join '+(i+1)+'</b>: '+esc(j.from_key)+' ↔ '+esc(j.to_key)+' • '+esc(j.relationship||'')+' • rows '+esc(j.rows_before)+' → '+esc(j.rows_after)+'</li>').join('');
      const jq=x.join_quality||{}; const safety='<p><b>Join safety:</b> '+(jq.safe===false?'<span class="error">BLOCKED — many-to-many inflation risk</span>':'<span>safe for activity aggregation</span>')+' • max row multiplier '+esc(jq.max_row_multiplier??'—')+'</p>'; planBox.innerHTML='<div class="message"><strong>Autonomous cross-source multi-step plan</strong><ol>'+chain+'</ol><p><b>Join path</b></p><ol>'+joins+'</ol><p><b>Target entity:</b> '+esc(x.target_entity||'')+' • <b>Activity source:</b> '+esc(x.activity_entity||'')+'</p><p><b>Dimension:</b> '+esc(x.dimension||'')+'</p>'+safety+'</div>';
      let evidence='';
      if(Array.isArray(d.evidence)&&d.evidence.length){const headers=Object.keys(d.evidence[0]).map(k=>'<th>'+esc(k)+'</th>').join('');const rows=d.evidence.slice(0,25).map(row=>'<tr>'+Object.values(row).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('');evidence='<div class="fusion-sample"><table class="fusion-table"><thead><tr>'+headers+'</tr></thead><tbody>'+rows+'</tbody></table></div>';}
      result.innerHTML='<div class="message"><strong>'+esc(d.answer||'')+'</strong><p>'+esc(d.note||'')+'</p></div>'+evidence;
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>';}
    finally{btn.disabled=false;}
  };
})();

// Step 48 — combine cross-source evidence with the normal KPI/health context.
(function(){
  const btn=$('agentCrossInsightBtn'); if(!btn) return;
  const input=$('agentQuestionInput'), status=$('agentStatus'), planBox=$('agentPlan'), result=$('agentResult');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    const question=input.value.trim();
    if(!question){status.innerHTML='<span class="error">Please enter a question.</span>';return;}
    btn.disabled=true; status.textContent='Routing sources and synthesizing business context…'; planBox.innerHTML=''; result.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const runId=window.currentRunId||window.runId||activeRunId||null;
      const r=await fetch('/api/agent-cross-source-insight',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({question,source_ids:selected.length?selected:null,run_id:runId})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Unified insight failed.');
      const u=d.unified_business_insight||{}; const ctx=u.business_context||{}; const dec=d.autonomous_cross_source?.decision||{};
      status.innerHTML='<b>Unified cross-source insight:</b> '+esc(dec.mode==='multi_hop'?'multi-hop':'direct')+' • context '+(ctx.available?'available':'not available');
      const chain=(u.tool_chain||[]).map(v=>'<li>'+esc(v)+'</li>').join('');
      const k=ctx.kpis||{}; const h=ctx.business_health||{};
      const contextHtml=ctx.available?'<div class="message"><strong>Business context</strong><p>Revenue: '+esc(k.revenue??'—')+' • Profit: '+esc(k.profit??'—')+' • Margin: '+esc(k.margin_pct??'—')+'% • Health: '+esc(h.score??'—')+'/100</p></div>':'<div class="message"><strong>Business context</strong><p>No persisted base analysis run was available; cross-source evidence is still valid.</p></div>';
      planBox.innerHTML='<div class="message"><strong>Unified insight plan</strong><ol>'+chain+'</ol>'+contextHtml+'</div>';
      const recs=(u.recommendations||[]).map(x=>'<li><b>'+esc(x.priority||'medium')+'</b>: '+esc(x.action||'')+'</li>').join('');
      result.innerHTML='<div class="message"><strong>'+esc(u.answer||d.answer||'')+'</strong><p>'+esc(u.evidence_boundary||'')+'</p></div>'+(recs?'<div class="message"><strong>Recommendations</strong><ul>'+recs+'</ul></div>':'');
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>';}
    finally{btn.disabled=false;}
  };
})();

// Step 39 — execute compound questions as independent analytical steps, then synthesize evidence.
(function(){
  const btn=$('agentMultiBtn'); if(!btn) return;
  const input=$('agentQuestionInput'), status=$('agentStatus'), planBox=$('agentPlan'), result=$('agentResult');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    const question=input.value.trim();
    if(!question){status.innerHTML='<span class="error">Please enter a question.</span>';return;}
    btn.disabled=true; status.textContent='Decomposing question and executing multi-step analysis…'; planBox.innerHTML=''; result.innerHTML='';
    try{
      const selected=Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
      const runId=window.currentRunId||window.runId||activeRunId||null;
      const r=await fetch('/api/agent-multi-execute',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({question,source_ids:selected.length?selected:null,run_id:runId})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Multi-step execution failed.');
      const a=d.agent||{}, ex=d.agent_execution||{};
      const completed=ex.validation?.steps_completed??0;
      const conf=d.confidence||{};
      status.innerHTML='<b>Multi-step agent:</b> '+esc(ex.status||'completed')+' • steps '+esc(completed)+' • memory turns '+esc(a.memory_turns??0)+(a.memory_used?' • context used':'')+' • confidence '+esc(conf.score??'—')+' ('+esc(conf.level||'unknown')+')';
      const steps=(ex.trace||[]).map(t=>'<li><b>'+esc(t.action)+'</b> — <span>'+esc(t.status)+'</span> — '+esc(t.detail)+'</li>').join('');
      planBox.innerHTML='<div class="message"><strong>Multi-step execution trace</strong><ol>'+steps+'</ol><p><b>Validation:</b> grounded='+esc(ex.validation?.grounded)+' • evidence='+esc(ex.validation?.evidence_present)+'</p></div>';
      const c=d.confidence||{};
      const uncertainty=(c.uncertainty||[]).map(x=>'<li>'+esc(x)+'</li>').join('');
      const dims=c.dimensions||{};
      const labels={evidence_strength:'Evidence strength',sample_coverage:'Sample coverage',data_quality:'Data quality',statistical_strength:'Statistical strength',source_reliability:'Source reliability'};
      const order=['evidence_strength','sample_coverage','data_quality','statistical_strength','source_reliability'];
      const breakdown=order.filter(k=>dims[k]).map(k=>{const d0=dims[k],pct=Math.round((Number(d0.score)||0)*100);return '<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:12px"><b>'+esc(labels[k])+'</b><span>'+esc(d0.score)+' ('+pct+'%)</span></div><div style="height:8px;background:#e5e7eb;border-radius:999px;overflow:hidden;margin:4px 0"><div style="width:'+pct+'%;height:100%;background:#5b5bd6"></div></div><small>'+esc(d0.explanation||'')+'</small></div>';}).join('');
      const cal=c.calibration||{}; const calAdj=(cal.adjustments||[]).map(x=>'<li>'+esc(x)+'</li>').join(''); const nextEv=(cal.recommended_next_evidence||[]).map(x=>'<li>'+esc(x)+'</li>').join('');
      const confHtml='<div class="message confidence-box"><strong>Confidence: '+esc(c.score??'—')+' / 1 ('+esc(c.level||'unknown')+')</strong>'+(cal.raw_score!=null?'<p><b>Raw score:</b> '+esc(cal.raw_score)+' → <b>Calibrated:</b> '+esc(cal.calibrated_score)+'</p>':'')+'<p>'+esc(c.method||'')+'</p>'+(breakdown?'<hr><b>Why this confidence?</b>'+breakdown:'')+(calAdj?'<hr><b>Calibration adjustments:</b><ul>'+calAdj+'</ul>':'')+(uncertainty?'<p><b>Uncertainty:</b></p><ul>'+uncertainty+'</ul>':'')+(nextEv?'<p><b>Best next evidence:</b></p><ul>'+nextEv+'</ul>':'')+'</div>';
      result.innerHTML='<div class="message"><strong>'+esc(d.answer||'')+'</strong><p>'+esc(d.note||'')+'</p></div>'+confHtml+'<pre class="message">'+esc(JSON.stringify(d.evidence||{},null,2))+'</pre>';
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>'; planBox.innerHTML='';}
    finally{btn.disabled=false;}
  };
})();


// Step 43 — render auditable data lineage/provenance for agent responses.
(function(){
  const box=$('agentProvenance'); if(!box) return;
  const input=$('agentQuestionInput');
  async function waitForProvenance(){
    // Agent handlers update the result asynchronously; give them a short head start,
    // then fetch the persisted run provenance so the UI is independent of response shape.
    const runId=window.currentRunId||window.runId||activeRunId||null;
    if(!runId) return;
    await new Promise(r=>setTimeout(r,80));
    try{ const r=await fetch('/api/provenance/'+encodeURIComponent(runId),{cache:'no-store'}); if(r.ok) renderAgentProvenance(await r.json()); }catch(e){}
  }
  ['agentAskBtn','agentExecuteBtn','agentMultiBtn'].forEach(id=>{ const b=$(id); if(b) b.addEventListener('click',()=>waitForProvenance()); });
})();

// Step 50 — persistent autonomous notification / incident center
(function(){
  const box=document.getElementById('notifications'), summary=document.getElementById('notificationSummary');
  if(!box||!summary) return;
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  async function loadNotifications(){
    try{
      const r=await fetch('/api/notifications/prioritized?limit=20',{cache:'no-store'}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Notification center unavailable.');
      const ns=d.notifications||[], fresh=ns.filter(x=>x.status==='new').length, critical=ns.filter(x=>x.severity==='critical'&&x.status!=='resolved').length;
      summary.innerHTML=`<div class="history-stat"><b>${fresh}</b><span>New</span></div><div class="history-stat"><b>${critical}</b><span>Critical open</span></div><div class="history-stat"><b>${ns.length}</b><span>Recent</span></div>`;
      box.innerHTML=ns.length?ns.map(n=>`<div class="message"><strong>${esc(n.priority_level||n.severity.toUpperCase())}</strong> · ${esc(n.title)} <small>priority ${esc(n.priority_score??0)}</small><br><span>${esc(n.message)}</span><br><small>${esc(n.created_at||'')} · ${esc(n.status)}</small><br>${n.status==='new'?`<button class="chip ntf-ack" data-id="${esc(n.notification_id)}">Acknowledge</button>`:''}${n.status!=='resolved'?` <button class="chip ntf-resolve" data-id="${esc(n.notification_id)}">Resolve</button>`:''}</div>`).join(''):'<div class="message">No notifications yet.</div>';
      document.querySelectorAll('.ntf-ack').forEach(b=>b.onclick=async()=>{await fetch('/api/notifications/'+encodeURIComponent(b.dataset.id)+'/acknowledge',{method:'POST'});loadNotifications();});
      document.querySelectorAll('.ntf-resolve').forEach(b=>b.onclick=async()=>{await fetch('/api/notifications/'+encodeURIComponent(b.dataset.id)+'/resolve',{method:'POST'});loadNotifications();});
    }catch(e){box.innerHTML=`<div class="message error">${esc(e.message)}</div>`;}
  }
  loadNotifications(); setInterval(loadNotifications,30000);
})();

// Step 52 — correlate related notifications into incident-level work items.
(function(){
  const box=document.getElementById('incidents'), summary=document.getElementById('incidentSummary');
  if(!box||!summary) return;
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  async function loadIncidents(){
    try{
      const d=await fetchJson('/api/incidents?limit=20',{cache:'no-store'});
      const xs=d.incidents||[], open=xs.filter(x=>x.status==='open').length, urgent=xs.filter(x=>x.severity==='critical'&&x.status!=='resolved').length;
      summary.innerHTML=`<div class="history-stat"><b>${open}</b><span>Open</span></div><div class="history-stat"><b>${urgent}</b><span>Critical open</span></div><div class="history-stat"><b>${xs.length}</b><span>Recent</span></div>`;
      box.innerHTML=xs.length?xs.map(x=>{const ev=(x.evidence||{}).incident_context||{}; const top=(ev.changed_metrics||[])[0]; const rc=ev.root_cause_investigation||{}; const rec=(ev.recommendations||[])[0]; const level=Number(x.escalation_level||0); const owner=x.owner_queue||'—'; const sla=x.sla_due_at||'—'; return `<div class="message"><strong>${esc(x.severity)}</strong> · ${esc(x.title)} <small>priority ${esc(x.priority_score)}</small><br><span>${esc(x.summary)}</span><br><small>${esc(x.notification_count)} related notification(s) · ${esc(x.status)} · ${esc(x.last_seen)}</small>${level>0?`<br><b>Escalation:</b> level ${esc(level)} · owner ${esc(owner)} · SLA due ${esc(sla)}`:`<br><b>SLA owner:</b> ${esc(owner)} · due ${esc(sla)}`}${top?`<hr><b>Observed change:</b> ${esc(top.label)} ${esc(top.percent_change)}% (${esc(top.previous)} → ${esc(top.current)})`:''}${rc&&rc.drivers&&rc.drivers[0]?`<br><b>Strongest observed segment:</b> ${esc(rc.drivers[0].strongest_segment?.segment)} within ${esc(rc.drivers[0].dimension)}`:''}${ev.business_health&&ev.business_health.score!=null?`<br><b>Business health:</b> ${esc(ev.business_health.score)}/100`:''}${rec?`<br><b>Suggested action:</b> ${esc(rec)}`:''}<br>${x.status==='open'?`<button class="chip inc-ack" data-id="${esc(x.incident_id)}">Acknowledge</button>`:''}${x.status!=='resolved'?` <button class="chip inc-resolve" data-id="${esc(x.incident_id)}">Resolve</button>`:''}${x.status==='resolved'?` <button class="chip inc-history" data-id="${esc(x.incident_id)}">Lifecycle History</button>`:''}<div class="incident-lifecycle-note"><b>Lifecycle:</b> linked notifications drive automatic resolve/reopen; transitions are audited.</div></div>`}).join(''):'<div class="message">No correlated incidents yet.</div>';
      document.querySelectorAll('.inc-ack').forEach(b=>b.onclick=async()=>{await fetch('/api/incidents/'+encodeURIComponent(b.dataset.id)+'/acknowledge',{method:'POST'});loadIncidents();});
      document.querySelectorAll('.inc-resolve').forEach(b=>b.onclick=async()=>{await fetch('/api/incidents/'+encodeURIComponent(b.dataset.id)+'/resolve',{method:'POST'});loadIncidents();});
      document.querySelectorAll('.inc-history').forEach(b=>b.onclick=async()=>{try{const r=await fetch('/api/incidents/'+encodeURIComponent(b.dataset.id)+'/lifecycle',{cache:'no-store'});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Lifecycle history unavailable.');alert((d.events||[]).map(e=>`${e.from_status||'—'} → ${e.to_status} | ${e.reason}`).join('\n')||'No lifecycle transitions recorded.');}catch(e){alert(e.message);}});
    }catch(e){box.innerHTML=`<div class="message error">${esc(e.message)}</div>`;}
  }
  loadIncidents(); setInterval(loadIncidents,30000);
})();


// Step 59 — descriptive response-learning and playbook effectiveness.
(function(){
  const box=document.getElementById('responseLearning');
  if(!box) return;
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  async function loadResponseLearning(){
    try{
      const d=await fetchJson('/api/response-learning/effectiveness?limit=500',{cache:'no-store'});
      const rows=d.by_action||[];
      box.innerHTML=`<div class="history-summary"><div class="history-stat"><b>${esc(d.total_feedback||0)}</b><span>Feedback</span></div><div class="history-stat"><b>${d.verified_rate==null?'—':esc(d.verified_rate)+'%'}</b><span>Verified rate</span></div><div class="history-stat"><b>${d.average_rating==null?'—':esc(d.average_rating)+'/5'}</b><span>Avg rating</span></div></div>`;
      box.innerHTML+=rows.length?rows.map(r=>`<div class="message"><b>${esc(r.action_key)}</b> · ${esc(r.feedback_count)} feedback · <b>${esc(r.verified_rate)}% verified</b>${r.average_rating!=null?` · ${esc(r.average_rating)}/5`:''}<br><small>${esc(r.needs_review)} needs review</small></div>`).join(''):'<div class="message">No response feedback yet.</div>';
    }catch(e){box.innerHTML=`<div class="message error">${esc(e.message)}</div>`;}
  }
  loadResponseLearning(); setInterval(loadResponseLearning,30000);
})();

// Step 56 — evidence-backed response playbooks with an explicit approval gate.
(function(){
  const box=document.getElementById('responseActions'), summary=document.getElementById('responseSummary'), feedbackBox=document.getElementById('responseFeedback');
  if(!box||!summary) return;
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  async function loadResponses(){
    try{
      const id=await fetchJson('/api/incidents?limit=20',{cache:'no-store'});
      const incidents=(id.incidents||[]).filter(x=>x.status!=='resolved');
      if(!incidents.length){
        summary.innerHTML='<div class="message">No open incidents available for a response plan.</div>';
        box.innerHTML=''; return;
      }
      let all=[];
      for(const inc of incidents.slice(0,10)){
        const d=await fetchJson('/api/incidents/'+encodeURIComponent(inc.incident_id)+'/response-plan',{method:'POST'});
        all=all.concat((d.actions||[]).map(a=>({...a,incident_title:inc.title})));
      }
      const proposed=all.filter(x=>x.status==='proposed').length, approved=all.filter(x=>x.status==='approved').length, done=all.filter(x=>x.status==='completed').length;
      summary.innerHTML=`<div class="history-stat"><b>${proposed}</b><span>Proposed</span></div><div class="history-stat"><b>${approved}</b><span>Approved</span></div><div class="history-stat"><b>${done}</b><span>Completed</span></div>`;
      box.innerHTML=all.length?all.map(a=>`<div class="message"><strong>${esc(a.priority)}</strong> · ${esc(a.title)} <small>(${esc(a.status)})</small><br>${esc(a.description)}<br><small>Owner: ${esc(a.owner_queue)} · Incident: ${esc(a.incident_title||a.incident_id)}</small><br>${a.status==='proposed'?`<button class="chip resp-approve" data-id="${esc(a.action_id)}">Approve</button> <button class="chip resp-reject" data-id="${esc(a.action_id)}">Reject</button>`:''}${a.status==='approved'?`<button class="chip resp-execute" data-id="${esc(a.action_id)}">Execute Approved Action</button> <button class="chip resp-complete" data-id="${esc(a.action_id)}">Mark Complete</button>`:''}</div>`).join(''):'<div class="message">No response actions yet.</div>';
      document.querySelectorAll('.resp-approve').forEach(b=>b.onclick=async()=>{await fetch('/api/response-actions/'+encodeURIComponent(b.dataset.id)+'/approve',{method:'POST'});loadResponses();});
      document.querySelectorAll('.resp-reject').forEach(b=>b.onclick=async()=>{await fetch('/api/response-actions/'+encodeURIComponent(b.dataset.id)+'/reject',{method:'POST'});loadResponses();});
      document.querySelectorAll('.resp-execute').forEach(b=>b.onclick=async()=>{b.disabled=true;try{const r=await fetchJson('/api/response-actions/'+encodeURIComponent(b.dataset.id)+'/execute',{method:'POST'});alert('Executed successfully: '+(r.result?.result||'Internal action completed.'));}catch(e){alert(e.message);}finally{loadResponses();}});
      document.querySelectorAll('.resp-complete').forEach(b=>b.onclick=async()=>{await fetch('/api/response-actions/'+encodeURIComponent(b.dataset.id)+'/complete',{method:'POST'});loadResponses();});
      if(feedbackBox){
        const f=await fetchJson('/api/response-feedback/summary?limit=50',{cache:'no-store'});
        feedbackBox.innerHTML=`<div class="message"><b>Outcome Feedback</b> · ${esc(f.verified||0)} verified · ${esc(f.needs_review||0)} needs review${f.average_rating!=null?` · avg rating ${esc(f.average_rating)}/5`:''}<br><small>Feedback is stored as learning evidence and never triggers an external side effect.</small></div>`;
        const completedData=await fetchJson('/api/response-actions?limit=100',{cache:'no-store'});
        const completed=(completedData.actions||[]).filter(x=>x.status==='completed');
        if(completed.length) feedbackBox.innerHTML+=completed.slice(0,10).map(a=>`<div class="message"><b>${esc(a.title)}</b> · completed<br><button class="chip resp-feedback-ok" data-id="${esc(a.action_id)}">Verify Outcome</button> <button class="chip resp-feedback-review" data-id="${esc(a.action_id)}">Needs Review</button></div>`).join('');
        document.querySelectorAll('.resp-feedback-ok').forEach(b=>b.onclick=()=>submitFeedback(b.dataset.id,'verified'));
        document.querySelectorAll('.resp-feedback-review').forEach(b=>b.onclick=()=>submitFeedback(b.dataset.id,'needs_review'));
      }
    }catch(e){box.innerHTML=`<div class="message error">${esc(e.message)}</div>`;}
  }
  async function submitFeedback(id,outcome){try{const note=prompt('Optional note:',''); const r=await fetchJson('/api/response-actions/'+encodeURIComponent(id)+'/feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({outcome,rating:null,note:note||''})}); alert('Feedback recorded: '+r.outcome); loadResponses();}catch(e){alert(e.message);}}
  loadResponses(); setInterval(loadResponses,30000);
})();

// Step 60 — governed response-policy learning recommendations.
async function loadResponsePolicyLearning(){
  const box=document.getElementById('responsePolicy');
  const summary=document.getElementById('responsePolicySummary');
  if(!box||!summary) return;
  try{
    const [s,r]=await Promise.all([
      fetchJson('/api/response-learning/policy-summary?limit=500',{cache:'no-store'}),
      fetchJson('/api/response-learning/policy-recommendations?limit=100',{cache:'no-store'})
    ]);
    summary.innerHTML=`<div class="kpi-grid"><div class="kpi"><strong>${s.proposed}</strong><span>Proposed</span></div><div class="kpi"><strong>${s.approved}</strong><span>Approved</span></div><div class="kpi"><strong>${s.rejected}</strong><span>Rejected</span></div></div><p class="muted">${escapeHtml(s.guardrail||'')}</p>`;
    if(!r.recommendations?.length){ box.innerHTML='<div class="message">No policy recommendations yet. Generate them after collecting outcome feedback.</div>'; return; }
    box.innerHTML=r.recommendations.map(x=>`<div class="stack-item"><div><b>${escapeHtml(x.recommendation_type)}</b> · ${escapeHtml(x.title)} <span class="badge">${escapeHtml(x.status)}</span></div><div>${escapeHtml(x.rationale)}</div><div class="muted">Action: ${escapeHtml(x.action_key)} · Evidence feedback: ${escapeHtml(String(x.evidence?.feedback_count ?? '—'))} · verified ${escapeHtml(String(x.evidence?.verified_rate ?? '—'))}%</div>${x.status==='proposed'?`<div class="button-row"><button type="button" onclick="decideResponsePolicy('${x.recommendation_id}','approve')">Approve</button><button type="button" onclick="decideResponsePolicy('${x.recommendation_id}','reject')">Reject</button></div>`:''}</div>`).join('');
  }catch(e){ box.innerHTML=`<div class="error">${escapeHtml(e.message)}</div>`; }
}
async function decideResponsePolicy(id, decision){
  const note=prompt('Optional governance note:','');
  if(note===null) return;
  try{
    await fetchJson(`/api/response-learning/policy-recommendations/${id}/decision`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({decision,operator:'operator',note})});
    await loadResponsePolicyLearning();
  }catch(e){ alert(e.message); }
}
const generatePolicyBtn=document.getElementById('generatePolicyBtn');
if(generatePolicyBtn) generatePolicyBtn.addEventListener('click',async()=>{
  try{ await fetchJson('/api/response-learning/policy-recommendations/generate',{method:'POST'}); await loadResponsePolicyLearning(); }
  catch(e){ alert(e.message); }
});
loadResponsePolicyLearning();

loadReliability();

// Step 63 — batch multi-dataset workspace: register uploads, discover relationships, never auto-join.
(() => {
  const input = $('workspaceFiles'), btn = $('workspaceBuildBtn');
  if (!input || !btn) return;
  const status = $('workspaceStatus'), datasets = $('workspaceDatasets'), relationships = $('workspaceRelationships');
  btn.onclick = async () => {
    const files = Array.from(input.files || []);
    if (files.length < 2) { status.innerHTML = '<span class="error">Select at least two CSV/Excel files.</span>'; return; }
    if (files.length > 8) { status.innerHTML = '<span class="error">Select at most 8 datasets.</span>'; return; }
    btn.disabled = true; status.textContent = 'Building multi-dataset workspace…'; datasets.innerHTML=''; relationships.innerHTML='';
    try {
      const fd = new FormData(); files.forEach(f => fd.append('files', f));
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 100000);
      let r;
      try {
        r = await fetch('/api/fusion/workspace', {method:'POST', body:fd, cache:'no-store', signal:controller.signal});
      } catch (err) {
        if (err?.name === 'AbortError') throw new Error('Workspace build timed out. Check the server terminal for the exact error.');
        throw err;
      } finally { clearTimeout(timeout); }
      const d = await r.json(); if (!r.ok) throw new Error(d.detail || 'Workspace creation failed.');
      const w = d.workspace || {};
      status.innerHTML = `<b>Workspace ready:</b> ${esc(w.dataset_count)} datasets • ${esc(w.relationship_count)} strong relationships`;
      datasets.innerHTML = (w.datasets || []).map(x => `<div class="message"><b>${esc(x.name)}</b> • ${esc(x.rows)} rows • ${esc(x.columns)} columns</div>`).join('');
      const edges = d.relationship_graph?.edges || [];
      relationships.innerHTML = edges.length ? edges.map(e => `<div class="message"><b>${esc(e.left_name)} ↔ ${esc(e.right_name)}</b><br>${esc(e.left_key)} ↔ ${esc(e.right_key)} • confidence ${esc(e.confidence)} • ${esc(e.relationship)} • overlap ${esc(e.overlap_keys)}</div>`).join('') : '<div class="message">No strong evidence-backed relationships found. Sources are still registered and can be reviewed manually.</div>';
    } catch(e) { status.innerHTML = `<span class="error">${esc(e.message)}</span>`; }
    finally { btn.disabled=false; }
  };
})();

// Step 69 — unified fusion governance audit.
(function(){
  const btn=$('fusionGovernanceAuditBtn'); if(!btn) return;
  const status=$('fusionGovernanceAuditStatus'), details=$('fusionGovernanceAuditDetails');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  const ids=()=>Array.from($('fusionSources')?.selectedOptions||[]).map(o=>o.value).filter(Boolean);
  const read=async r=>{const t=await r.text();try{return t?JSON.parse(t):{};}catch(_){throw new Error(t.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim().slice(0,400)||`HTTP ${r.status}`);}};
  const joinPayload=()=>{
    const sourceIds=ids(), candidate=$('fusionCandidate'); let row=null;
    try{const rows=window.__fusionCandidateRows; if(Array.isArray(rows)) row=rows[Number(candidate?.value)];}catch(_){row=null;}
    if(!row) row={left_source_id:sourceIds[0],right_source_id:sourceIds[1],left_key:$('fusionLeftKey')?.value||'',right_key:$('fusionRightKey')?.value||''};
    return {...row,how:$('fusionHow')?.value||'left'};
  };
  btn.onclick=async()=>{
    const sourceIds=ids(), join=joinPayload();
    if(sourceIds.length<2||!join.left_key||!join.right_key){status.innerHTML='<span class="error">Select two sources and valid join keys first.</span>';return;}
    btn.disabled=true; status.textContent='Building unified governance audit…'; details.innerHTML='';
    try{
      // Re-run the advisory checks so the audit is self-contained and does not trust stale UI state.
      const base={source_ids:sourceIds,joins:[join]};
      const [ir,ar]=await Promise.all([
        fetch('/api/fusion/integrity',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify(base)}),
        fetch('/api/fusion/aggregation-plan',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify(base)})
      ]);
      const integrity=await read(ir), aggregation=await read(ar);
      if(!ir.ok) throw new Error(integrity.detail||'Integrity assessment failed.');
      if(!ar.ok) throw new Error(aggregation.detail||'Aggregation planning failed.');
      const runId=($('fusionPostRunId')?.value||window.__lastFusionRunId||'').trim();
      let post=null;
      if(runId){
        const pr=await fetch('/api/fusion/post-validate',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify({run_id:runId})});
        post=await read(pr); if(!pr.ok) throw new Error(post.detail||'Post-validation failed.');
      }
      const payload={source_ids:sourceIds,joins:[join],integrity,aggregation_plan:aggregation,run_id:runId||null,post_validation:post};
      const r=await fetch('/api/fusion/governance-audit',{method:'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:JSON.stringify(payload)});
      const d=await read(r); if(!r.ok) throw new Error(d.detail||'Governance audit failed.');
      status.innerHTML='<b>Decision:</b> '+esc((d.decision||'unknown').replaceAll('_',' ').toUpperCase())+' • Audit '+esc(d.audit_id||'—');
      const controls=(d.controls||[]).map(x=>'<div class="message"><b>'+esc(x.status)+' · '+esc(x.control)+'</b><br>'+esc(x.detail)+'</div>').join('');
      details.innerHTML='<div class="message"><b>Integrity:</b> '+esc((d.integrity?.severity||'unknown').toUpperCase())+' • metric risks '+esc(d.integrity?.metric_risk_count||0)+'<br><b>Pre-aggregation proposals:</b> '+esc(d.aggregation?.proposal_count||0)+'<br><b>Post-validation:</b> '+esc(d.post_validation?.status||'not_run')+'</div>'+controls+'<div class="message"><b>Guardrail:</b> '+esc((d.guardrails||[])[0]||'Audit is advisory.')+'</div>';
    }catch(e){status.innerHTML='<span class="error">'+esc(e.message)+'</span>';}finally{btn.disabled=false;}
  };
})();


// Step 70 — final system readiness smoke check.
(function(){
  const btn=$('readinessBtn'); if(!btn) return;
  const status=$('readinessStatus'), checks=$('readinessChecks'), badge=$('readinessBadge');
  const esc=window.escapeHtml||function(v){return String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));};
  btn.onclick=async()=>{
    btn.disabled=true; status.textContent='Running final readiness checks…'; checks.innerHTML='';
    try{
      const r=await fetch('/api/readiness',{cache:'no-store'});
      const d=await r.json();
      if(!r.ok) throw new Error(d.detail||'Readiness check failed.');
      const ready=(d.status||'ATTENTION_REQUIRED')==='READY';
      badge.textContent=ready?'READY':'Attention required';
      status.innerHTML='<b>System status:</b> '+esc((d.status||'unknown').replaceAll('_',' '));
      checks.innerHTML=(d.checks||[]).map(x=>'<div class="message"><b>'+esc(x.status)+' · '+esc(x.name)+'</b><br>'+esc(x.detail)+'</div>').join('');
    }catch(e){ status.innerHTML='<span class="error">'+esc(e.message)+'</span>'; badge.textContent='Check failed'; }
    finally{ btn.disabled=false; }
  };
})();
/* STEP 83A.10 - Dynamic header height */

(function () {
    function initializeStickyLayout() {
        const header = document.querySelector("header.topbar");

        if (!header) return;

        function updateHeaderHeight() {
            const height = Math.ceil(
                header.getBoundingClientRect().height
            );

            document.documentElement.style.setProperty(
                "--header-height",
                `${height}px`
            );
        }

        updateHeaderHeight();

        window.addEventListener("resize", updateHeaderHeight);

        if ("ResizeObserver" in window) {
            const observer = new ResizeObserver(updateHeaderHeight);
            observer.observe(header);
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded",
            initializeStickyLayout
        );
    } else {
        initializeStickyLayout();
    }
})();


/* STEP 83A.12 - Enhanced animated data network background */

(function () {
    function initAnalyticsBackground() {
        if (document.getElementById("analytics-background")) {
            return;
        }

        if (window.matchMedia(
            "(prefers-reduced-motion: reduce)"
        ).matches) {
            return;
        }

        const canvas = document.createElement("canvas");
        canvas.id = "analytics-background";
        canvas.setAttribute("aria-hidden", "true");

        document.body.prepend(canvas);

        const ctx = canvas.getContext("2d");
        if (!ctx) return;

        let width;
        let height;
        let particles = [];

        const particleCount = 110;
        const connectionDistance = 180;

        function resize() {
            width = canvas.clientWidth;
            height = canvas.clientHeight;

            const dpr = Math.min(
                window.devicePixelRatio || 1, 2
            );

            canvas.width = width * dpr;
            canvas.height = height * dpr;

            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

            particles = Array.from(
                { length: particleCount },
                () => ({
                    x: Math.random() * width,
                    y: Math.random() * height,
                    vx: (Math.random() - 0.5) * 0.35,
                    vy: (Math.random() - 0.5) * 0.35,
                    radius: Math.random() * 2 + 1.5
                })
            );
        }

        function drawGrid() {
            ctx.strokeStyle = "rgba(99, 102, 241, 0.08)";
            ctx.lineWidth = 1;

            const spacing = 50;

            ctx.beginPath();

            for (let x = 0; x < width; x += spacing) {
                ctx.moveTo(x, 0);
                ctx.lineTo(x, height);
            }

            for (let y = 0; y < height; y += spacing) {
                ctx.moveTo(0, y);
                ctx.lineTo(width, y);
            }

            ctx.stroke();
        }

        function drawParticles() {
            particles.forEach(p => {
                p.x += p.vx;
                p.y += p.vy;

                if (p.x < 0 || p.x > width) {
                    p.vx *= -1;
                    p.x = Math.max(0, Math.min(width, p.x));
                }

                if (p.y < 0 || p.y > height) {
                    p.vy *= -1;
                    p.y = Math.max(0, Math.min(height, p.y));
                }

                ctx.beginPath();

                ctx.arc(
                    p.x, p.y, p.radius,
                    0, Math.PI * 2
                );

                ctx.fillStyle = "rgba(99, 102, 241, 0.65)";
                ctx.fill();
            });

            for (let i = 0; i < particles.length; i++) {
                for (
                    let j = i + 1;
                    j < particles.length;
                    j++
                ) {
                    const a = particles[i];
                    const b = particles[j];

                    const distance = Math.hypot(
                        a.x - b.x,
                        a.y - b.y
                    );

                    if (distance < connectionDistance) {
                        const opacity =
                            (1 - distance / connectionDistance)
                            * 0.40;

                        ctx.strokeStyle =
                            `rgba(99, 102, 241, ${opacity})`;

                        ctx.beginPath();
                        ctx.moveTo(a.x, a.y);
                        ctx.lineTo(b.x, b.y);
                        ctx.stroke();
                    }
                }
            }
        }

        function drawDataWave(time) {
            ctx.beginPath();

            for (let x = 0; x <= width; x += 20) {
                const y =
                    height * 0.75 +
                    Math.sin(x * 0.008 + time * 0.0005) * 45 +
                    Math.cos(x * 0.015) * 20;

                if (x === 0) {
                    ctx.moveTo(x, y);
                } else {
                    ctx.lineTo(x, y);
                }
            }

            ctx.strokeStyle = "rgba(99, 102, 241, 0.22)";
            ctx.lineWidth = 1.5;
            ctx.stroke();
        }

        function animate(time) {
            ctx.clearRect(0, 0, width, height);

            drawGrid();
            drawParticles();
            drawDataWave(time);

            requestAnimationFrame(animate);
        }

        resize();

        window.addEventListener("resize", resize);

        if ("ResizeObserver" in window) {
            const observer = new ResizeObserver(resize);
            observer.observe(canvas);
        }

        requestAnimationFrame(animate);
    }

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded",
            initAnalyticsBackground
        );
    } else {
        initAnalyticsBackground();
    }
})();
