const startButton = document.querySelector('#start');
const resumeButton = document.querySelector('#resume');
const safety = document.querySelector('#safety');
let currentJob = null;

function text(id, value) {
  const node = document.querySelector(id);
  if (node) node.textContent = value;
}

function render(data) {
  if (!data.job) return;
  currentJob = data.job;
  const job = data.job;
  const suspended = ['blocked', 'paused'].includes(job.status);
  text('#job-status', job.status);
  document.querySelector('#job-status').className = `pill ${job.status}`;
  text('#percent', `${job.percent} %`);
  document.querySelector('.progress i').style.width = `${job.percent}%`;
  text('#processed', job.processed);
  text('#verified', data.catalog.verified);
  text('#review', data.catalog.review);
  text('#failed', data.catalog.failed);
  text('#remaining', data.catalog.remaining);

  startButton.disabled = ['pending', 'queued', 'running', 'blocked', 'paused'].includes(job.status);
  resumeButton.hidden = !suspended;
  resumeButton.disabled = !job.can_resume;
  safety.hidden = !suspended;
  if (suspended) {
    text('#safety-message', job.last_error || 'Aucune nouvelle requête ne sera envoyée avant une reprise manuelle.');
    const details = [];
    if (job.block_reason) details.push(`Motif : ${job.block_reason}`);
    if (job.blocked_at) details.push(`Suspension : ${job.blocked_at}`);
    if (job.resume_not_before) details.push(`Reprise impossible avant : ${job.resume_not_before}`);
    text('#safety-meta', details.join(' · '));
  }
  const delay = ['pending', 'queued', 'running'].includes(job.status) ? 2500 : (suspended && !job.can_resume ? 10000 : 30000);
  window.setTimeout(refresh, delay);
}

async function refresh() {
  try {
    const response = await fetch('/api/enrich/jobs/current');
    render(await response.json());
  } catch (error) {
    console.error('Actualisation impossible', error);
    window.setTimeout(refresh, 10000);
  }
}

async function post(url, body) {
  const response = await fetch(url, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body || {})
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Action impossible');
  render({job: data.job, catalog: data.job.catalog});
}

if (startButton) startButton.addEventListener('click', async () => {
  startButton.disabled = true;
  try { await post('/api/enrich/jobs', {retry_failed: true}); }
  catch (error) { alert(error.message); startButton.disabled = false; }
});

if (resumeButton) resumeButton.addEventListener('click', async () => {
  if (!currentJob) return;
  resumeButton.disabled = true;
  try { await post(`/api/enrich/jobs/${currentJob.id}/resume`); }
  catch (error) { alert(error.message); resumeButton.disabled = false; }
});

refresh();
