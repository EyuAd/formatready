'use strict';
const fileInput = document.getElementById('document-input');
const dropzone = document.getElementById('dropzone');
if (fileInput && dropzone) {
  const form = document.getElementById('upload-form');
  const button = document.getElementById('upload-submit');
  const error = document.getElementById('file-error');
  function showFile() {
    const file = fileInput.files[0];
    const valid = file && /\.docx$/i.test(file.name) && file.size <= 20 * 1024 * 1024 && file.size > 100;
    error.classList.toggle('hidden', !file || valid);
    error.textContent = valid ? '' : 'Choose a .docx file up to 20 MB.';
    button.classList.toggle('hidden', !valid);
    document.querySelector('.file-button').textContent = valid ? 'Choose another file' : 'Choose document';
    document.querySelector('.file-button').classList.toggle('secondary', !!valid);
    document.getElementById('file-heading').textContent = valid ? file.name : 'Upload your Word document';
    document.getElementById('file-description').textContent = valid ? `${(file.size / 1024).toFixed(0)} KB · Ready to upload` : 'Drag and drop a .docx file · Up to 20 MB';
    document.querySelector('.file-button').classList.remove('hidden');
  }
  fileInput.addEventListener('change', showFile);
  for (const type of ['dragenter','dragover']) dropzone.addEventListener(type, event => {event.preventDefault();dropzone.classList.add('dragover');});
  for (const type of ['dragleave','drop']) dropzone.addEventListener(type, event => {event.preventDefault();dropzone.classList.remove('dragover');});
  dropzone.addEventListener('drop', event => {
    if (event.dataTransfer.files.length === 1) {fileInput.files = event.dataTransfer.files;showFile();}
    else {error.classList.remove('hidden');error.textContent='Please choose one document at a time.';}
  });
  let pendingIntent = null;
  fileInput.addEventListener('change', () => {pendingIntent = null;});
  form.addEventListener('submit', async event => {
    if (event.submitter?.name === 'sample') {fileInput.disabled = true; return;}
    if (!fileInput.files.length) {event.preventDefault();error.classList.remove('hidden');error.textContent='Choose a document first.';return;}
    button.disabled=true;button.textContent='Uploading your document…';
    if (!form.dataset.directUpload) return;
    event.preventDefault();
    const csrf = form.querySelector('[name=csrfmiddlewaretoken]').value;
    const file = fileInput.files[0];
    const post = async (url, data) => {
      const response = await fetch(url, {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json','X-CSRFToken':csrf}, body:JSON.stringify(data)});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'The upload could not finish. Please try again.');
      return result;
    };
    try {
      if (!pendingIntent) {
        const prepared = await post('/uploads/prepare/', {name:file.name, size:file.size, template:form.template.value, submission_key:form.submission_key.value});
        if (prepared.redirect) {location.assign(prepared.redirect);return;}
        const access = await post('/api/files', {capability:prepared.capability});
        const uploaded = await fetch(access.url, {method:'PUT', headers:{'Content-Type':'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}, body:file});
        if (!uploaded.ok && uploaded.status !== 409) throw new Error('Upload interrupted. Please try again.');
        pendingIntent = prepared.intent;
      }
      button.textContent = 'Checking your document…';
      const finished = await post('/uploads/finish/', {intent:pendingIntent});
      location.assign(finished.redirect);
    } catch (failure) {
      error.textContent = failure.message || 'Connection interrupted. Please try again.';
      error.classList.remove('hidden');
      button.disabled = false; button.textContent = 'Try upload again';
    }
  });
  const templates = JSON.parse(document.getElementById('template-data').textContent);
  document.getElementById('id_template').addEventListener('change', event => {
    const selected = templates[event.target.value];
    if (!selected) return;
    document.getElementById('template-label').textContent = selected.sample ? 'Sample template — not university approved.' : 'Reviewed from administrator-supplied guidelines.';
    document.getElementById('rules-link').href = selected.url;
  });
}
const polling = document.querySelector('[data-poll], [data-payment-poll]');
if (polling) {
  let failures=0;
  async function checkStatus() {
    if (document.hidden) {setTimeout(checkStatus, 5000);return;}
    try {
      const response=await fetch(polling.dataset.poll || polling.dataset.paymentPoll,{headers:{'Accept':'application/json'},cache:'no-store'});
      if (!response.ok) throw new Error('Status unavailable');
      const state=await response.json(); failures=0;
      if (polling.dataset.poll && state.status !== polling.dataset.state || polling.dataset.paymentPoll && state.payment !== 'pending') {location.reload();return;}
    } catch (_) {
      failures++;
      if (failures>=3) document.getElementById('poll-error')?.classList.remove('hidden');
    }
    setTimeout(checkStatus, failures>2 ? 10000 : 3000);
  }
  setTimeout(checkStatus, 2500);
}
