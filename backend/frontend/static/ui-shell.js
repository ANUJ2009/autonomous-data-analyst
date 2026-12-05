(() => {
  const main = document.querySelector('main.container');
  const nav = document.querySelector('.dashboard-nav');
  const results = document.getElementById('results');
  if (!main || !nav || !results || document.getElementById('appSidebar')) return;

  const pages = [
    ['overview','Overview','layout-dashboard','Your workspace, datasets and quick actions'],
    ['ask-analyst','Ask Analyst','message-square','Ask questions and explore your data'],
    ['insights','Insights','lightbulb','Evidence-backed findings and recommendations'],
    ['analysis','Analysis','chart-no-axes-combined','Charts, data quality and analytical methods'],
    ['health','Health & Alerts','activity','Health scores, monitoring and anomalies'],
    ['data-intelligence','Data Intelligence','brain-circuit','Business semantics and entity intelligence'],
    ['sources','Sources & Fusion','network','Connectors, source registry and data fusion'],
    ['history','History','history','Previous datasets, runs and comparisons'],
    ['governance','Governance','shield-check','Policies, audit and system readiness']
  ];
  const shell = document.createElement('div'); shell.className='app-shell';
  const sidebar = document.createElement('aside'); sidebar.className='app-sidebar'; sidebar.id='appSidebar';
  sidebar.innerHTML = `<div class="brand-lockup"><div class="brand-mark">✦</div><div><strong>Autonomous</strong><small>DATA ANALYST</small></div></div><div class="sidebar-label">WORKSPACE</div><nav class="side-nav" aria-label="Main navigation">${pages.map(([id,label,icon])=>`<button type="button" class="side-link" data-page="${id}"><span class="side-icon" aria-hidden="true">${({overview:'▦','ask-analyst':'✧',insights:'✦',analysis:'▥',health:'◉','data-intelligence':'◇',sources:'⌘',history:'◷',governance:'⬡'})[id]}</span><span>${label}</span><span class="side-arrow">›</span></button>`).join('')}</nav><div class="sidebar-foot"><span class="online-dot"></span><span>Analyst workspace</span><small>Local environment</small></div>`;
  const content = document.createElement('div'); content.className='app-content';
  const pageOverview = document.createElement('section'); pageOverview.className='ui-page overview-page'; pageOverview.dataset.page='overview';
  const pageHeading = (title, desc) => { const h=document.createElement('div'); h.className='page-heading'; h.innerHTML=`<div><div class="page-kicker">WORKSPACE</div><h2>${title}</h2><p>${desc}</p></div><span class="page-live"><i></i> Live workspace</span>`; return h; };
  pageOverview.appendChild(pageHeading('Overview','Your data, connected sources and latest analysis at a glance.'));
  const hub=document.getElementById('data-hub'), upload=document.getElementById('upload-section');
  if(hub) pageOverview.appendChild(hub); if(upload) pageOverview.appendChild(upload);
  content.appendChild(pageOverview);

  const resultChildren=[...results.children];
  const groups={
    overview:[0,1,2,3,4],
    'ask-analyst':[5],
    insights:[6],
    analysis:[7,8,43],
    health:[9,10,11,12,13,14,15,38,39],
    governance:[16,17,18,19,44,35],
    history:[20,21,36,37],
    sources:[22,23,24,25,26,27,28,29,30,31,32,33,34],
    'data-intelligence':[40,41,42]
  };
  const used=new Set();
  pages.forEach(([id,label,icon,desc])=>{
    const panel=document.createElement('section'); panel.className='ui-page result-page'; panel.dataset.page=id;
    panel.appendChild(pageHeading(label,desc));
    (groups[id]||[]).forEach(index=>{ const node=resultChildren[index]; if(node){panel.appendChild(node);used.add(index);} });
    content.appendChild(panel);
  });
  // Preserve any future/unknown result sections rather than dropping them.
  resultChildren.forEach((node,index)=>{if(!used.has(index)){const fallback=content.querySelector('[data-page="data-intelligence"]');fallback.appendChild(node);}});
  // Put the existing result container around the page panels without changing any result IDs.
  results.replaceChildren(...[...content.querySelectorAll('.result-page')]);
  content.appendChild(results);
  const empty=document.createElement('div'); empty.className='page-empty hidden'; empty.id='pageEmpty'; empty.innerHTML='<div class="empty-icon">✦</div><h3>No analysis loaded yet</h3><p>Connect a source or upload a dataset from Overview, then run analysis to unlock this workspace page.</p><button type="button" id="emptyGoOverview">Go to Overview</button>';
  content.appendChild(empty);
  // Sidebar + content layout; keep the original top hero above the application shell.
  shell.appendChild(sidebar); shell.appendChild(content);
  nav.replaceWith(shell);
  main.replaceWith(shell);
  const topbar=document.querySelector('.topbar'); if(topbar) topbar.insertAdjacentElement('afterend',shell);

  let current='overview';
  function activate(id, updateHash=true){
    if(!pages.some(p=>p[0]===id)) id='overview'; current=id;
    shell.querySelectorAll('.ui-page').forEach(p=>p.classList.toggle('active',p.dataset.page===id));
    sidebar.querySelectorAll('.side-link').forEach(b=>b.classList.toggle('active',b.dataset.page===id));
    const hasResults=!results.classList.contains('hidden');
    const isOverview=id==='overview';
    pageOverview.classList.toggle('active',isOverview);
    results.classList.toggle('hidden',isOverview ? !hasResults : !hasResults);
    const emptyVisible=!isOverview&&!hasResults;
    empty.classList.toggle('hidden',!emptyVisible);
    if(updateHash) history.replaceState(null,'',`#${id}`);
    window.scrollTo({top:0,behavior:'smooth'});
  }
  window.activateAppPage = activate;
  sidebar.addEventListener('click',e=>{const b=e.target.closest('[data-page]');if(b)activate(b.dataset.page);});
  empty.querySelector('#emptyGoOverview').addEventListener('click',()=>activate('overview'));
  document.addEventListener('click',e=>{const target=e.target.closest('#hubConnectBtn');if(target){setTimeout(()=>activate('sources'),0);}});
  window.addEventListener('hashchange',()=>activate(location.hash.slice(1),false));
  const requested=location.hash.slice(1); activate(pages.some(p=>p[0]===requested)?requested:'overview',false);
  window.addEventListener('analysis:complete',()=>{if(current!=='overview')activate(current,false);});
})();
