/* Mosar Admin — no tokens or XLSX content are written to persistent browser storage. */
(() => {
  'use strict';
  const root = document.getElementById('mosar-admin');
  if (!root) return;
  const $ = id => document.getElementById(id);
  const en = root.dataset.lang === 'en';
  const t = (fr, english) => en ? english : fr;
  // Set data-api-url to the actual HTTPS Render origin when deploying the service.
  const api = (root.dataset.apiUrl || '').trim().replace(/\/$/, '');
  const configured = /^https:\/\/[^/]+$/i.test(api);
  const state = {session: null, file: null, encoded: null, previewToken: null, jobToken: null, busy: false};
  // Noms d'affichage uniquement ; les autorisations restent fondées sur le login GitHub.
  const displayNames = Object.freeze({
    nicocoquet: 'Nicolas Coquet (MSH Mondes)',
    ibtiqad: 'Ibtissam Qaddi (MSH Mondes)',
    'gaelle-david': 'Gaëlle David (MSH Mondes)',
  });
  function displayName(login) { return displayNames[String(login || '').toLowerCase()] || login; }
  const MAX_BYTES = 15 * 1024 * 1024;
  const POLL_MS = 8000;
  let pollTimer = null;
  function stopPolling() { if (pollTimer !== null) { clearTimeout(pollTimer); pollTimer = null; } }
  function schedulePolling() {
    stopPolling();
    if (state.session && state.jobToken) pollTimer = setTimeout(refresh, POLL_MS);
  }
  function error(message) { $('admin-error').textContent = message || ''; $('admin-error').hidden = !message; }
  function busy(value) { state.busy = value; sync(); }
  function sync() {
    const connected = !!state.session;
    $('admin-login').disabled = !configured || state.busy || connected;
    $('admin-logout').hidden = !connected;
    $('admin-logout').disabled = state.busy;
    $('admin-file').disabled = !connected || state.busy || !!state.jobToken;
    const drop = $('admin-dropzone');
    drop.setAttribute('aria-disabled', String(!connected || state.busy || !!state.jobToken));
    $('admin-selected-file').textContent = state.file ? state.file.name : '';
    $('admin-drop-status').classList.toggle('is-busy', state.busy && connected);
    $('admin-drop-status').textContent = !connected
      ? t('Connectez-vous avec GitHub pour commencer.', 'Sign in with GitHub to get started.')
      : state.busy ? t('Préparation en cours…', 'Preparing…')
      : state.file ? t('Fichier prêt pour le contrôle.', 'File ready for validation.')
      : t('Sélectionnez un fichier XLSX pour commencer.', 'Select an XLSX file to begin.');
    $('admin-preview').disabled = !connected || !state.file || state.busy || !!state.jobToken;
    $('admin-publish').disabled = !connected || !state.previewToken || !$('admin-confirm').checked || state.busy;
    $('admin-reset').disabled = state.busy;
  }
  function resetPreview() {
    state.previewToken = null; state.encoded = null;
    $('admin-confirm').checked = false;
    $('admin-report-panel').hidden = true;
    $('admin-report').replaceChildren();
    sync();
  }
  async function request(path, options = {}) {
    const headers = {'Authorization': `Bearer ${state.session}`, ...(options.body ? {'Content-Type': 'application/json'} : {})};
    let response;
    try { response = await fetch(api + path, {...options, headers, cache: 'no-store'}); }
    catch { throw new Error(t('Service inaccessible. Réessayez ultérieurement.', 'Service unavailable. Please try again later.')); }
    let payload = {};
    try { payload = await response.json(); } catch { /* empty response */ }
    if (!response.ok) {
      if (response.status === 401) { state.session = null; stopPolling(); resetPreview(); $('admin-user').textContent = ''; sync(); }
      throw new Error(typeof payload.detail === 'string' ? payload.detail : t('Erreur du service.', 'Service error.'));
    }
    return payload;
  }
  function encodeFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error(t('Lecture du fichier impossible.', 'Could not read file.')));
      reader.onload = () => {
        const result = reader.result;
        if (typeof result !== 'string') { reject(new Error('Invalid file data')); return; }
        resolve(result.slice(result.indexOf(',') + 1));
      };
      reader.readAsDataURL(file);
    });
  }
  function renderReport(report) {
    const summary = document.createElement('dl');
    summary.className = 'admin-report-summary';
    const metrics = [
      [t('Revues conservées', 'Journals retained'), report.rows_retained],
      [t('Colonnes conservées', 'Columns retained'), report.columns_retained],
      [t('Onglet conservé', 'Worksheet retained'), 'recensement'],
      [t('Lignes sans ID exclues', 'Rows without ID removed'), report.rows_without_id_removed],
    ];
    for (const [label, value] of metrics) {
      const item = document.createElement('div');
      item.className = 'admin-report-metric';
      const dt = document.createElement('dt'); dt.textContent = label;
      const dd = document.createElement('dd'); dd.textContent = String(value ?? '—');
      item.append(dt, dd); summary.append(item);
    }
    const details = document.createElement('dl');
    details.className = 'admin-report-details';
    const fields = [
      [t('Colonnes confidentielles supprimées', 'Private columns removed'), report.private_columns_removed],
      [t('Autres colonnes supprimées', 'Other columns removed'), report.unknown_columns_removed],
    ];
    for (const [label, value] of fields) {
      const dt = document.createElement('dt'); dt.textContent = label;
      const dd = document.createElement('dd');
      dd.textContent = Array.isArray(value) ? (value.join(', ') || '—') : String(value ?? '—');
      details.append(dt, dd);
    }
    $('admin-report').replaceChildren(summary, details);
  }
  function safeLink(url, label) {
    if (!/^https:\/\//i.test(url || '')) return null;
    const a = document.createElement('a'); a.href = url; a.textContent = label; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a;
  }
  const STAGES = [
    {fr:'Dépôt du fichier', en:'Workbook uploaded', names:[]},
    {fr:'Contrôle du classeur', en:'Workbook validation', names:['Vérifier que le XLSX est expurgé','Tester le moteur statistique sur le corpus fixture','Tester le pipeline Revues sur la fixture']},
    {fr:'Calcul des variables', en:'Compute indicators', names:['Générer les statistiques depuis le XLSX']},
    {fr:'Production des contenus', en:'Generate content', names:['Préparer les graphiques réutilisables','Générer la page Revues']},
    {fr:'Contrôles du site', en:'Site validation', names:['Contrôler la non-régression statistique','Contrôler la structure des données Revues','Contrôler le JavaScript Revues','Contrôler les traductions des données Revues','Vérifier la construction du site']},
    {fr:'Mise en ligne', en:'Publish website', names:['Publier sur GitHub Pages']}
  ];
  function showStages(job) {
    const steps = new Map((job.stages || []).map(step => [step.name, step]));
    const list = $('admin-stages');
    list.replaceChildren();
    STAGES.forEach((stage, index) => {
      const statuses = stage.names.map(name => steps.get(name));
      const failed = statuses.some(s => s?.conclusion === 'failure');
      const done = index === 0 || (statuses.length > 0 && statuses.every(s => s?.conclusion === 'success'));
      const active = !done && !failed && statuses.some(s => s?.status === 'in_progress');
      const item = document.createElement('li');
      item.className = 'admin-stage ' + (failed ? 'is-failed' : done ? 'is-done' : active ? 'is-active' : 'is-pending');
      const dot = document.createElement('span');
      dot.className = 'admin-stage-dot';
      dot.textContent = failed ? '×' : done ? '✓' : String(index + 1);
      const label = document.createElement('span');
      label.textContent = en ? stage.en : stage.fr;
      item.append(dot, label);
      list.append(item);
    });
  }
  function downloadErrorReport(job) {
    const lines = [
      'Mosar — ' + t('rapport d’échec de publication', 'publication failure report'),
      'Statut : ' + job.status,
      'Workflow : ' + (job.workflow_url || '—'),
      '',
      t('Étapes en échec :', 'Failed steps:'),
      ...(job.error_steps?.length ? job.error_steps : [t('Étape non identifiée : consulter le workflow.', 'Unknown step: check the workflow.')])
    ];
    const blob = new Blob([lines.join(String.fromCharCode(10))], {type:'text/plain;charset=utf-8'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = 'mosar-rapport-erreur.txt'; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function statisticsDownload(job) {
    const link = $('admin-statistics-download');
    const status = $('admin-statistics-status');
    link.hidden = true;
    link.removeAttribute('href');
    status.hidden = true;
    if (job.status !== 'completed') return true;
    const run = /^https:\/\/github\.com\/[^/]+\/[^/]+\/actions\/runs\/(\d+)(?:\/.*)?$/.exec(job.workflow_url || '');
    if (!run) {
      status.textContent = t('Archive non identifiable pour ce workflow.', 'Archive could not be identified for this workflow.');
      status.hidden = false;
      return true;
    }
    const url = new URL('downloads/Mosar-statistiques-' + run[1] + '.zip', root.dataset.siteUrl);
    try {
      const response = await fetch(url.href, {method:'HEAD', cache:'no-store'});
      if (response.ok && /zip|octet-stream/i.test(response.headers.get('content-type') || '')) {
        link.href = url.href;
        link.download = 'Mosar-statistiques.zip';
        link.hidden = false;
        return true;
      }
    } catch { /* Publication may still be propagating. */ }
    status.textContent = t('Archive en attente de mise en ligne…', 'Waiting for the archive to become available…');
    status.hidden = false;
    return false;
  }
  async function refresh() {
    if (!state.jobToken) return;
    busy(true); error('');
    try {
      const job = await request('/api/jobs/' + encodeURIComponent(state.jobToken));
      const labels = {queued: t('En attente de GitHub Actions…', 'Waiting for GitHub Actions…'), processing: t('Génération en cours…', 'Building site…'), failed: t('La publication a échoué. Consultez le workflow.', 'Publication failed. Check the workflow.'), completed: t('Workflow terminé avec succès.', 'Workflow completed successfully.')};
      $('admin-job-status').textContent = labels[job.status] || job.status;
      showStages(job);
      $('admin-result-panel').hidden = job.status !== 'completed' && job.status !== 'failed';
      const resultStatus = $('admin-result-status');
      resultStatus.className = job.status === 'completed' ? 'admin-result-success' : job.status === 'failed' ? 'admin-result-failure' : '';
      resultStatus.textContent = job.status === 'completed'
        ? t('Publication terminée avec succès.', 'Publication completed successfully.')
        : job.status === 'failed'
          ? t('Échec de la publication. Consultez le suivi détaillé.', 'Publication failed. See detailed status.')
          : t('Traitement en cours. Résultat en attente…', 'Processing. Outcome pending…');
      const icon = $('admin-result-icon');
      icon.textContent = job.status === 'completed' ? '✓' : job.status === 'failed' ? '×' : '';
      icon.className = 'admin-outcome-icon ' + (job.status === 'completed' ? 'is-success' : 'is-failure');
      const reportButton = $('admin-error-download');
      reportButton.hidden = job.status !== 'failed';
      reportButton.onclick = job.status === 'failed' ? () => downloadErrorReport(job) : null;
      const links = $('admin-job-links'); links.replaceChildren();
      if (job.workflow_url) { const a = safeLink(job.workflow_url, t('Consulter le workflow', 'View workflow')); if (a) links.append(a); }
      if (job.status === 'completed' && job.site_url) {
        const a = safeLink(job.site_url, t('Voir le site Mosar', 'Visit Mosar site'));
        if (a) { if (links.childNodes.length) links.append(' · '); links.append(a); }
      }
      const archiveReady = await statisticsDownload(job);
      if (job.status === 'queued' || job.status === 'processing' || !archiveReady) schedulePolling();
      else stopPolling();
    } catch (e) {
      if (!state.session) {
        error(t('Session expirée. Reconnectez-vous à GitHub. La publication déjà transmise continue sur GitHub Actions ; vous pouvez en consulter le résultat depuis le dépôt.', 'Session expired. Sign in to GitHub again. The submitted publication continues on GitHub Actions; you can check its result in the repository.'));
      } else {
        error(e.message);
        schedulePolling();
      }
    }
    finally { busy(false); }
  }
  $('admin-login').addEventListener('click', () => {
    if (!configured) return;
    const destination = new URL(window.location.href); destination.hash = '';
    window.location.assign(api + '/auth/github?returnTo=' + encodeURIComponent(destination.href));
  });
  $('admin-logout').addEventListener('click', async () => {
    busy(true);
    try { await request('/auth/logout', {method: 'POST'}); } catch { /* local logout still proceeds */ }
    stopPolling(); $('admin-processing-grid').hidden = true; state.session = null; state.file = null; state.jobToken = null; $('admin-file').value = ''; resetPreview(); $('admin-user').textContent = ''; error(''); busy(false);
  });
  const dropzone = $('admin-dropzone');
  function canDrop() { return !($('admin-file').disabled); }
  function acceptDroppedFile(file) {
    if (!canDrop() || !file) return;
    // Un seul fichier, même validation que via le sélecteur natif.
    const transfer = new DataTransfer(); transfer.items.add(file);
    $('admin-file').files = transfer.files;
    $('admin-file').dispatchEvent(new Event('change', {bubbles:true}));
  }
  ['dragenter', 'dragover'].forEach(type => dropzone.addEventListener(type, event => {
    event.preventDefault();
    if (canDrop()) { event.dataTransfer.dropEffect = 'copy'; dropzone.classList.add('is-dragover'); }
    else event.dataTransfer.dropEffect = 'none';
  }));
  ['dragleave', 'drop'].forEach(type => dropzone.addEventListener(type, event => {
    event.preventDefault(); dropzone.classList.remove('is-dragover');
    if (type === 'drop' && canDrop()) {
      const files = event.dataTransfer?.files;
      if (files?.length === 1) acceptDroppedFile(files[0]);
      else error(t('Déposez un seul fichier XLSX.', 'Drop a single XLSX file.'));
    }
  }));
  $('admin-file').addEventListener('change', () => {
    state.file = $('admin-file').files?.[0] || null; resetPreview(); error('');
    if (state.file && (!/\.xlsx$/i.test(state.file.name) || !state.file.size || state.file.size > MAX_BYTES)) {
      error(t('Choisissez un fichier .xlsx non vide de 15 Mo maximum.', 'Choose a non-empty .xlsx file up to 15 MB.'));
      state.file = null;
    }
    sync();
  });
  $('admin-preview').addEventListener('click', async () => {
    if (!state.file) return;
    busy(true); error(''); resetPreview();
    try {
      state.encoded = await encodeFile(state.file);
      const result = await request('/api/preview', {method:'POST', body: JSON.stringify({filename:state.file.name, content:state.encoded})});
      state.previewToken = result.preview_token;
      renderReport(result.report);
      $('admin-report-panel').hidden = false;
    } catch (e) { state.encoded = null; error(e.message); }
    finally { busy(false); }
  });
  $('admin-confirm').addEventListener('change', sync);
  $('admin-reset').addEventListener('click', () => { resetPreview(); state.file = null; $('admin-file').value = ''; error(''); sync(); });
  $('admin-publish').addEventListener('click', async () => {
    if (!state.previewToken || !state.encoded || !$('admin-confirm').checked || !state.file) return;
    busy(true); error('');
    try {
      const result = await request('/api/publish', {method:'POST', body:JSON.stringify({filename:state.file.name, content:state.encoded, preview_token:state.previewToken})});
      state.jobToken = result.job_token; state.encoded = null; state.file = null; resetPreview(); $('admin-file').value = '';
      $('admin-processing-grid').hidden = false;
      $('admin-job-panel').hidden = false;
      $('admin-result-panel').hidden = true;
      showStages({stages:[]});
      $('admin-result-status').className = '';
      $('admin-result-status').textContent = t('Traitement en cours. Résultat en attente…', 'Processing. Outcome pending…');
      $('admin-job-status').textContent = t('Classeur transmis à GitHub. Suivi automatique du déploiement…', 'Workbook submitted to GitHub. Tracking deployment automatically…');
      schedulePolling();
    } catch (e) { error(e.message); }
    finally { busy(false); }
  });
  async function init() {
    if (!configured) { $('admin-config-notice').hidden = false; sync(); return; }
    $('admin-config-notice').hidden = true;
    const hash = new URLSearchParams(window.location.hash.slice(1));
    const candidate = hash.get('session');
    if (candidate) { history.replaceState(null, '', window.location.pathname + window.location.search); state.session = candidate; }
    if (state.session) {
      try { const info = await request('/auth/session'); $('admin-user').textContent = t('Connexion : ', 'Account: ') + displayName(info.user.login); }
      catch (e) { state.session = null; error(e.message); }
    }
    sync();
  }
  init();
})();
