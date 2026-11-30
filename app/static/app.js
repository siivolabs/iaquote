document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-log-toggle]').forEach(toggle => toggle.addEventListener('click', () => {
    const log = document.getElementById(toggle.dataset.logTarget);
    if (!log) return;
    log.classList.toggle('hidden');
    toggle.textContent = log.classList.contains('hidden') ? 'Afficher les détails techniques' : 'Masquer les détails techniques';
  }));
  function renderTechnicalLog(data, targetId) {
    const target = document.getElementById(targetId);
    if (!target || !Array.isArray(data.events)) return;
    target.textContent = data.events.map(event => {
      const time = event.created_at ? new Date(event.created_at).toLocaleTimeString('fr-FR') : '--:--:--';
      const detail = event.detail || {};
      const metrics = [];
      if (detail.candidate_count) metrics.push(`${detail.candidate_count} candidats`);
      if (detail.attempt) metrics.push(`tentative ${detail.attempt}`);
      if (detail.prompt_tokens) metrics.push(`${detail.prompt_tokens} tokens entrée`);
      if (detail.completion_tokens) metrics.push(`${detail.completion_tokens} tokens sortie`);
      return `[${time}] ${String(event.level || 'info').toUpperCase()} · ${event.stage} · ${event.progress} %\n${event.message}${metrics.length ? `\n${metrics.join(' · ')}` : ''}`;
    }).join('\n\n');
    target.scrollTop = target.scrollHeight;
  }
  const form = document.querySelector('#generation-form');
  if (form) form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const progress = document.querySelector('#generation-progress');
    const button = form.querySelector('button[type=submit]');
    progress.classList.remove('hidden'); button.disabled = true; button.textContent = 'Génération en cours…';
    const payload = Object.fromEntries(new FormData(form).entries());
    try {
      const response = await fetch('/api/generations', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Impossible de démarrer la génération.');
      poll(data.id);
    } catch (error) { fail(error.message); button.disabled=false; button.textContent='Analyser et générer'; }
  });
  async function poll(id) {
    try {
      const response = await fetch(`/api/generations/${id}`, {cache:'no-store'}); const data = await response.json();
      if (!response.ok) throw new Error('Suivi de génération indisponible.');
      const names = {preparation:'Préparation',analyse:'Analyse de la demande',preselection:'Présélection intelligente',generation:'Génération par Qwen3',correction:'Correction automatique',validation:'Validation technique et commerciale',enregistrement:'Enregistrement sécurisé',termine:'Proposition validée',echec:'Génération interrompue'};
      document.querySelector('#progress-title').textContent = names[data.stage] || data.stage;
      document.querySelector('#progress-percent').textContent = `${data.progress} %`; document.querySelector('#progress-bar').style.width=`${data.progress}%`;
      const tokens = data.prompt_tokens ? ` · ${data.prompt_tokens} tokens d’entrée mesurés` : '';
      document.querySelector('#progress-detail').textContent = `${data.message || (data.stage === 'correction' ? `Tentative de correction ${data.attempts || ''} : seuls les choix problématiques sont réexaminés.` : data.candidate_count ? `${data.candidate_count} articles pertinents analysés.` : 'Traitement en cours…')}${tokens}`;
      renderTechnicalLog(data, 'technical-log');
      if (data.status === 'completed') { document.querySelector('#progress-status').textContent='TERMINÉ'; document.querySelector('#progress-status').className='badge success'; location.assign(data.result_url); return; }
      if (data.status === 'failed') { fail(data.error_message || 'La proposition n’a pas pu être fiabilisée.'); return; }
      setTimeout(() => poll(id), 900);
    } catch (error) { fail(error.message); }
  }
  function fail(message) { const box=document.querySelector('#progress-error'); if(box){box.textContent=message;box.classList.remove('hidden');document.querySelector('#progress-status').textContent='ÉCHEC EXPLICITE';document.querySelector('#progress-status').className='badge error';} }
  const copy = document.querySelector('[data-copy-codes]'); if(copy) copy.addEventListener('click', async () => { const codes=[...document.querySelectorAll('#proposal-lines code')].map(x=>x.textContent).join('\n'); await navigator.clipboard.writeText(codes); copy.textContent='Codes copiés'; });
  document.querySelectorAll('[data-variant]').forEach(button => button.addEventListener('click', async () => {
    const message=document.querySelector('#variant-message'); button.disabled=true; message.textContent='Génération de la variante en cours…';
    try{const r=await fetch(`/api/propositions/${button.dataset.proposal}/variantes`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({variant:button.dataset.variant})});const d=await r.json();if(!r.ok)throw new Error(d.error||'Erreur');await pollVariant(d.id,button,message);}catch(e){message.textContent=e.message;button.disabled=false;}
  }));
  async function pollVariant(id,button,message){
    const response=await fetch(`/api/generations/${id}`,{cache:'no-store'});const data=await response.json();
    if(!response.ok)throw new Error(data.error||'Suivi de la variante indisponible.');
    renderTechnicalLog(data, 'variant-technical-log');
    if(data.status==='completed'){message.textContent='Variante générée. Ouverture du niveau de validation…';location.assign(data.result_url);return;}
    if(data.status==='failed')throw new Error(data.error_message||'La variante n’a pas pu être validée.');
    const label={preparation:'préparation',analyse:'analyse',preselection:'présélection',generation:'génération',correction:'correction ciblée',validation:'validation',enregistrement:'enregistrement'}[data.stage]||data.stage;
    message.textContent=data.message || `Variante en cours : ${label} (${data.progress} %).`;
    await new Promise(resolve=>setTimeout(resolve,900));return pollVariant(id,button,message);
  }
  const enrichmentJob = document.querySelector('[data-enrichment-job]');
  if (enrichmentJob && ['queued','running'].includes(document.querySelector('#enrichment-job-status')?.textContent.trim())) {
    const jobId = enrichmentJob.dataset.enrichmentJob;
    const pollEnrichment = async () => {
      try {
        const response = await fetch(`/api/admin/enrichissements/${jobId}`, {cache:'no-store'});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Suivi indisponible.');
        const ratio = data.total_items ? Math.round(data.processed_items / data.total_items * 100) : 100;
        document.querySelector('#enrichment-job-status').textContent = data.status;
        document.querySelector('#enrichment-job-bar').style.width = `${ratio}%`;
        document.querySelector('#enrichment-job-detail').textContent = `${data.processed_items} / ${data.total_items} articles traités`;
        if (['completed','suspended'].includes(data.status)) { setTimeout(() => location.reload(), 700); return; }
        setTimeout(pollEnrichment, 1200);
      } catch (error) {
        document.querySelector('#enrichment-job-detail').textContent = error.message;
      }
    };
    pollEnrichment();
  }
});
