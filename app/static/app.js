document.addEventListener('DOMContentLoaded', () => {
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
      document.querySelector('#progress-detail').textContent = data.stage === 'correction' ? `Tentative de correction ${data.attempts || ''} : seuls les choix problématiques sont réexaminés${tokens}.` : data.candidate_count ? `${data.candidate_count} articles pertinents analysés${tokens}.` : 'Traitement en cours…';
      if (data.status === 'completed') { document.querySelector('#progress-status').textContent='VALIDÉ'; document.querySelector('#progress-status').className='badge success'; location.assign(data.result_url); return; }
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
    if(data.status==='completed'){message.textContent='Variante validée. Ouverture…';location.assign(data.result_url);return;}
    if(data.status==='failed')throw new Error(data.error_message||'La variante n’a pas pu être validée.');
    const label={preparation:'préparation',analyse:'analyse',preselection:'présélection',generation:'génération',correction:'correction ciblée',validation:'validation',enregistrement:'enregistrement'}[data.stage]||data.stage;
    message.textContent=`Variante en cours : ${label} (${data.progress} %).`;
    await new Promise(resolve=>setTimeout(resolve,900));return pollVariant(id,button,message);
  }
});
