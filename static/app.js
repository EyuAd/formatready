"use strict";
function requiredElement(selector) {
    const element = document.querySelector(selector);
    if (!element)
        throw new Error(`Missing interface element: ${selector}`);
    return element;
}
const fileInput = document.querySelector('#document-input');
const dropzone = document.getElementById('dropzone');
if (fileInput && dropzone) {
    const form = requiredElement('#upload-form');
    const button = requiredElement('#upload-submit');
    const error = requiredElement('#file-error');
    const fileButton = requiredElement('.file-button');
    const fileHeading = requiredElement('#file-heading');
    const fileDescription = requiredElement('#file-description');
    const templateSelect = requiredElement('#id_template');
    const submissionKey = requiredElement('[name=submission_key]');
    const input = fileInput;
    let pendingIntent = null;
    function resetUpload() {
        pendingIntent = null;
        submissionKey.value = crypto.randomUUID();
    }
    function showFile() {
        const file = input.files?.[0];
        const valid = !!file && /\.docx$/i.test(file.name) && file.size <= 20 * 1024 * 1024 && file.size > 100;
        error.classList.toggle('hidden', !file || valid);
        error.textContent = valid ? '' : 'Choose a .docx file up to 20 MB.';
        button.disabled = !valid;
        fileButton.textContent = valid ? 'Choose another file' : 'Browse files';
        fileButton.classList.toggle('secondary', valid);
        fileHeading.textContent = valid ? file.name : 'Upload your Word document';
        fileDescription.textContent = valid ? `${(file.size / 1024).toFixed(0)} KB · Ready to upload` : 'Drag and drop a .docx file · Up to 20 MB';
        fileButton.classList.remove('hidden');
    }
    input.addEventListener('change', showFile);
    for (const type of ['dragenter', 'dragover']) {
        dropzone.addEventListener(type, event => { event.preventDefault(); dropzone.classList.add('dragover'); });
    }
    for (const type of ['dragleave', 'drop']) {
        dropzone.addEventListener(type, event => { event.preventDefault(); dropzone.classList.remove('dragover'); });
    }
    dropzone.addEventListener('drop', event => {
        if (event.dataTransfer?.files.length === 1) {
            input.files = event.dataTransfer.files;
            resetUpload();
            showFile();
        }
        else {
            error.classList.remove('hidden');
            error.textContent = 'Please choose one document at a time.';
        }
    });
    input.addEventListener('change', resetUpload);
    fileButton.addEventListener('keydown', event => {
        if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            input.click();
        }
    });
    form.addEventListener('submit', async (event) => {
        if (event.submitter?.getAttribute('name') === 'sample') {
            input.disabled = true;
            return;
        }
        const file = input.files?.[0];
        if (!file) {
            event.preventDefault();
            error.classList.remove('hidden');
            error.textContent = 'Choose a document first.';
            return;
        }
        button.disabled = true;
        button.textContent = 'Uploading your document…';
        if (!form.dataset.directUpload)
            return;
        event.preventDefault();
        const csrf = requiredElement('#upload-form [name=csrfmiddlewaretoken]').value;
        const post = async (url, data) => {
            const response = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf }, body: JSON.stringify(data) });
            const result = await response.json();
            if (!response.ok) {
                const message = typeof result === 'object' && result !== null && 'error' in result && typeof result.error === 'string' ? result.error : 'The upload could not finish. Please try again.';
                throw new Error(message);
            }
            // These response contracts are provided by our Django and file-access endpoints.
            return result;
        };
        try {
            if (!pendingIntent) {
                const prepared = await post('/uploads/prepare/', { name: file.name, size: file.size, template: templateSelect.value, submission_key: submissionKey.value });
                if ('redirect' in prepared) {
                    location.assign(prepared.redirect);
                    return;
                }
                const access = await post('/api/files', { capability: prepared.capability });
                const uploaded = await fetch(access.url, { method: 'PUT', headers: { 'Content-Type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' }, body: file });
                if (!uploaded.ok && uploaded.status !== 409)
                    throw new Error('Upload interrupted. Please try again.');
                pendingIntent = prepared.intent;
            }
            button.textContent = 'Checking your document…';
            const finished = await post('/uploads/finish/', { intent: pendingIntent });
            location.assign(finished.redirect);
        }
        catch (failure) {
            error.textContent = failure instanceof Error && failure.message ? failure.message : 'Connection interrupted. Please try again.';
            error.classList.remove('hidden');
            button.disabled = false;
            button.textContent = 'Try upload again';
        }
    });
    const templates = JSON.parse(requiredElement('#template-data').textContent || '{}');
    templateSelect.addEventListener('change', () => {
        resetUpload();
        const selected = templates[templateSelect.value];
        if (!selected)
            return;
        requiredElement('#template-label').textContent = selected.label;
        requiredElement('#rules-link').href = selected.url;
        const title = document.getElementById('selected-template-name');
        if (title)
            title.textContent = selected.name;
    });
}
// Responsive navigation keeps focus inside the open mobile menu.
const sidebar = document.getElementById('workspace-nav');
const navOpen = document.querySelector('[data-nav-open]');
const scrim = document.querySelector('.scrim');
function closeNavigation() {
    sidebar?.classList.remove('sidebar-open');
    navOpen?.setAttribute('aria-expanded', 'false');
    if (scrim)
        scrim.hidden = true;
    document.body.classList.remove('navigation-open');
}
navOpen?.addEventListener('click', () => {
    sidebar?.classList.add('sidebar-open');
    navOpen.setAttribute('aria-expanded', 'true');
    if (scrim)
        scrim.hidden = false;
    document.body.classList.add('navigation-open');
    sidebar?.querySelector('[data-nav-close]')?.focus();
});
document.querySelectorAll('[data-nav-close]').forEach(button => button.addEventListener('click', () => { closeNavigation(); navOpen?.focus(); }));
document.addEventListener('keydown', event => {
    if (!sidebar?.classList.contains('sidebar-open'))
        return;
    if (event.key === 'Escape') {
        closeNavigation();
        navOpen?.focus();
    }
    if (event.key === 'Tab') {
        const items = Array.from(sidebar.querySelectorAll('a,button')).filter(item => item.getClientRects().length > 0);
        const first = items[0], last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last?.focus();
        }
        else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first?.focus();
        }
    }
});
matchMedia('(min-width: 761px)').addEventListener('change', event => { if (event.matches)
    closeNavigation(); });
document.querySelectorAll('[data-filter-form]').forEach(form => {
    form.querySelectorAll('select').forEach(select => select.addEventListener('change', () => form.requestSubmit()));
});
const headingWorkspace = document.querySelector('[data-heading-workspace]');
if (headingWorkspace) {
    const panels = Array.from(headingWorkspace.querySelectorAll('[data-heading-panel]'));
    const controls = headingWorkspace.querySelector('[data-heading-controls]');
    const previous = headingWorkspace.querySelector('[data-heading-prev]');
    const next = headingWorkspace.querySelector('[data-heading-next]');
    const count = headingWorkspace.querySelector('[data-heading-count]');
    let current = 0;
    const selectPanel = (index) => {
        current = Math.max(0, Math.min(index, panels.length - 1));
        panels.forEach((panel, i) => { panel.hidden = i !== current; });
        headingWorkspace.querySelectorAll('[data-heading-index]').forEach(button => {
            const active = Number(button.dataset.headingIndex) === current;
            button.classList.toggle('selected', active);
            button.setAttribute('aria-pressed', String(active));
        });
        if (previous)
            previous.disabled = current === 0;
        if (next)
            next.disabled = current === panels.length - 1;
        if (count)
            count.textContent = current === panels.length - 1 ? 'Cover details' : `Heading ${current + 1} of ${panels.length - 1}`;
    };
    headingWorkspace.querySelectorAll('[data-heading-index]').forEach(button => button.addEventListener('click', () => selectPanel(Number(button.dataset.headingIndex))));
    headingWorkspace.querySelectorAll('select[name^="heading_"]').forEach(select => {
        select.addEventListener('change', () => {
            const index = select.closest('[data-heading-panel]')?.dataset.headingPanel;
            const level = headingWorkspace.querySelector(`[data-heading-index="${index}" ] .level`);
            if (level)
                level.textContent = select.value === '0' ? 'Body' : `H${select.value}`;
        });
    });
    previous?.addEventListener('click', () => selectPanel(current - 1));
    next?.addEventListener('click', () => selectPanel(current + 1));
    headingWorkspace.addEventListener('invalid', event => {
        if (event.target instanceof HTMLElement) {
            const panel = event.target.closest('[data-heading-panel]');
            if (panel)
                selectPanel(Number(panel.dataset.headingPanel));
        }
    }, true);
    if (controls)
        controls.hidden = false;
    const invalidPanel = panels.findIndex(panel => panel.querySelector('.errorlist'));
    selectPanel(invalidPanel >= 0 ? invalidPanel : 0);
}
const previewWorkspace = document.querySelector('[data-preview-workspace]');
if (previewWorkspace) {
    const pages = Array.from(previewWorkspace.querySelectorAll('[data-preview-page]'));
    const previous = previewWorkspace.querySelector('[data-preview-prev]');
    const next = previewWorkspace.querySelector('[data-preview-next]');
    const count = previewWorkspace.querySelector('[data-preview-count]');
    let current = 0;
    const selectPage = (index) => {
        current = Math.max(0, Math.min(index, pages.length - 1));
        pages.forEach((page, i) => { page.hidden = i !== current; });
        previewWorkspace.querySelectorAll('[data-preview-index]').forEach(button => {
            const active = Number(button.dataset.previewIndex) === current;
            button.classList.toggle('active', active);
            button.setAttribute('aria-pressed', String(active));
        });
        if (count)
            count.textContent = `Page ${current + 1} of ${pages.length}`;
        if (previous)
            previous.disabled = current === 0;
        if (next)
            next.disabled = current === pages.length - 1;
    };
    previewWorkspace.querySelectorAll('[data-preview-index]').forEach(button => button.addEventListener('click', () => selectPage(Number(button.dataset.previewIndex))));
    previous?.addEventListener('click', () => selectPage(current - 1));
    next?.addEventListener('click', () => selectPage(current + 1));
    previewWorkspace.querySelector('[data-preview-zoom]')?.addEventListener('change', event => {
        const select = event.currentTarget;
        pages.forEach(page => { page.style.width = `${select.value}%`; page.style.maxWidth = `${560 * Number(select.value) / 100}px`; });
    });
    if (pages.length)
        selectPage(0);
}
const templateBuilder = document.querySelector('[data-template-builder]');
if (templateBuilder) {
    const builder = templateBuilder;
    const paper = builder.querySelector('[data-builder-paper]');
    const logo = builder.querySelector('[data-builder-logo]');
    const logoInput = builder.querySelector('[name="logo"]');
    const logoError = builder.querySelector('[data-logo-error]');
    const savedLogo = logo?.getAttribute('src') || '';
    let logoUrl = '';
    const input = (name) => builder.querySelector(`[name="${name}"]`);
    const checked = (name) => input(name)?.checked || false;
    const optional = (name) => Boolean(builder.querySelector(`[name="optional_cover_fields"][value="${name}"]`)?.checked);
    const presetValues = {
        research: { font: 'Times New Roman', font_size: '12', line_spacing: '1.5', alignment: 'both', first_line: '1', paragraph_spacing: '6', chapter_breaks: false },
        report: { font: 'Arial', font_size: '11', line_spacing: '1.15', alignment: 'left', first_line: '0', paragraph_spacing: '8', chapter_breaks: false },
        thesis: { font: 'Times New Roman', font_size: '12', line_spacing: '2', alignment: 'both', first_line: '1', paragraph_spacing: '0', chapter_breaks: true }
    };
    let previousPreset = null;
    const presetStatus = builder.querySelector('[data-preset-status]');
    const undoPreset = builder.querySelector('[data-preset-undo]');
    function applyValues(values) {
        Object.entries(values).forEach(([name, value]) => {
            const field = input(name);
            if (!field)
                return;
            if (typeof value === 'boolean' && field instanceof HTMLInputElement)
                field.checked = value;
            else
                field.value = String(value);
        });
        updateCover();
    }
    builder.querySelectorAll('[data-preset]').forEach(button => button.addEventListener('click', () => {
        const values = presetValues[button.dataset.preset || ''];
        if (!values)
            return;
        previousPreset = {};
        Object.keys(values).forEach(name => {
            const field = input(name);
            if (field)
                previousPreset[name] = field instanceof HTMLInputElement && field.type === 'checkbox' ? field.checked : field.value;
        });
        applyValues(values);
        if (undoPreset)
            undoPreset.hidden = false;
        if (presetStatus)
            presetStatus.textContent = `${button.querySelector('strong')?.textContent} applied. All settings remain editable.`;
    }));
    undoPreset?.addEventListener('click', () => {
        if (previousPreset)
            applyValues(previousPreset);
        previousPreset = null;
        undoPreset.hidden = true;
        if (presetStatus)
            presetStatus.textContent = 'Your previous formatting settings are restored.';
    });
    builder.querySelectorAll('[data-presets], [data-builder-checklist]').forEach(element => { element.hidden = false; });
    function updateCover() {
        const enabled = checked('cover_enabled');
        if (paper)
            paper.classList.toggle('cover-left', input('cover_layout')?.value === 'left');
        const summary = builder.querySelector('[data-builder-summary]');
        if (summary)
            summary.textContent = `${input('page_size')?.value} · ${input('font')?.value} ${input('font_size')?.value} pt · ${input('line_spacing')?.value} spacing`;
        builder.querySelectorAll('[data-ready]').forEach(item => { item.classList.toggle('is-ready', Boolean(input(item.dataset.ready || '')?.value.trim())); });
        if (paper) {
            paper.hidden = !enabled;
            paper.style.fontFamily = input('font')?.value || 'Times New Roman';
            paper.style.aspectRatio = input('page_size')?.value === 'Letter' ? '8.5 / 11' : '210 / 297';
        }
        const disabled = builder.querySelector('[data-cover-disabled]');
        if (disabled)
            disabled.hidden = enabled;
        builder.querySelectorAll('[data-preview-text]').forEach(element => {
            const name = element.dataset.previewText || '';
            const value = input(name)?.value.trim();
            const fallback = { institution: 'Institution name', document_title: 'Your document title', student_name: 'Student name' };
            element.textContent = value || fallback[name] || '';
            element.hidden = name in fallback ? false : !optional(name) || !value;
        });
        const date = builder.querySelector('[data-preview-date]');
        if (date)
            date.hidden = !optional('submission_date');
        if (logo) {
            const source = logoUrl || (checked('remove_logo') ? '' : savedLogo);
            logo.hidden = !source;
            if (source)
                logo.src = source;
            else
                logo.removeAttribute('src');
        }
    }
    logoInput?.addEventListener('change', () => {
        if (logoUrl)
            URL.revokeObjectURL(logoUrl);
        logoUrl = '';
        const file = logoInput.files?.[0];
        const valid = !file || ['image/png', 'image/jpeg'].includes(file.type) && file.size <= 2 * 1024 * 1024;
        if (logoError) {
            logoError.hidden = valid;
            logoError.textContent = valid ? '' : 'Choose a PNG or JPEG logo up to 2 MB.';
        }
        if (file && valid)
            logoUrl = URL.createObjectURL(file);
        updateCover();
    });
    builder.addEventListener('input', updateCover);
    builder.addEventListener('change', updateCover);
    window.addEventListener('pagehide', () => { if (logoUrl)
        URL.revokeObjectURL(logoUrl); });
    updateCover();
}
const polling = document.querySelector('[data-poll], [data-payment-poll]');
if (polling) {
    const element = polling;
    let failures = 0;
    async function checkStatus() {
        if (document.hidden) {
            setTimeout(checkStatus, 5000);
            return;
        }
        try {
            const url = element.dataset.poll || element.dataset.paymentPoll;
            if (!url)
                throw new Error('Status unavailable');
            const response = await fetch(url, { headers: { 'Accept': 'application/json' }, cache: 'no-store' });
            if (!response.ok)
                throw new Error('Status unavailable');
            const state = await response.json();
            failures = 0;
            if (element.dataset.poll && state.status !== element.dataset.state || element.dataset.paymentPoll && state.payment !== 'pending') {
                location.reload();
                return;
            }
        }
        catch {
            failures++;
            if (failures >= 3)
                document.getElementById('poll-error')?.classList.remove('hidden');
        }
        setTimeout(checkStatus, failures > 2 ? 10000 : 3000);
    }
    setTimeout(checkStatus, 2500);
}
