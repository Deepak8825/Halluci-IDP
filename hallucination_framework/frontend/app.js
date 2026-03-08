'use strict';

// ── API base (same origin — FastAPI serves both API + static files) ─────────
const API = '';

// ── Tab navigation ──────────────────────────────────────────────────────────
document.querySelectorAll('.nav-btn').forEach(function (btn) {
  btn.addEventListener('click', function () {
    var tabId = btn.dataset.tab;

    document.querySelectorAll('.tab').forEach(function (t) {
      t.classList.remove('active');
    });
    document.getElementById('tab-' + tabId).classList.add('active');

    document.querySelectorAll('.nav-btn').forEach(function (b) {
      b.classList.remove('active');
    });
    btn.classList.add('active');

    if (tabId === 'audit') { loadAuditList(); }
  });
});

// ── Health check ────────────────────────────────────────────────────────────
async function loadHealth() {
  var dot   = document.getElementById('system-dot');
  var label = document.getElementById('system-label');

  dot.className   = 'status-dot dot-unknown';
  label.textContent = 'Checking…';

  try {
    var res  = await fetch(API + '/health');
    var data = await res.json();

    var isOk = data.status === 'ok';

    // Sidebar indicator
    dot.className   = 'status-dot ' + (isOk ? 'dot-ok' : 'dot-degraded');
    label.textContent = isOk ? 'System OK' : 'Degraded';

    // Dashboard cards
    document.getElementById('dash-api-status').innerHTML =
      '<span class="badge badge-' + (isOk ? 'approve' : 'review') + '">' + esc(data.status) + '</span>';

    document.getElementById('dash-ollama').innerHTML = data.ollama_running
      ? '<span class="badge badge-approve">Running</span>'
      : '<span class="badge badge-reject">Offline</span>';

    document.getElementById('dash-model').textContent = data.active_model || '—';

    var models = Array.isArray(data.available_models) ? data.available_models : [];
    document.getElementById('dash-models').textContent = models.length ? models.join(', ') : 'None';

  } catch (err) {
    dot.className   = 'status-dot dot-error';
    label.textContent = 'Unreachable';
    document.getElementById('dash-api-status').innerHTML =
      '<span class="badge badge-reject">Error</span>';
    document.getElementById('dash-ollama').innerHTML =
      '<span class="badge badge-reject">—</span>';
    document.getElementById('dash-model').textContent  = '—';
    document.getElementById('dash-models').textContent = '—';
  }
}

// ═══════════════════════════════════════════════════════════════════════════
var extractDocsFiles      = [];   // [{id, file, docType, fields}]
var extractDocsSummary    = { total: 0, approved: 0, review: 0, rejected: 0 };
var extractProcessingQueue = [];  // [{doc_id, file_name, stage, pct, status}]
var extractResultsMap     = {};   // doc_id → DocumentResult

var FIELD_SUGGESTIONS = {
  invoice: 'invoice_number, vendor_name, total_due, tax_amount, payment_method',
  medical: 'patient_name, patient_id, primary_diagnosis, attending_physician, discharge_condition',
  legal:   'agreement_number, contract_value, service_provider, client_name, jurisdiction',
  generic: ''
};

var DOC_TYPE_COLORS = {
  invoice: 'var(--primary)',
  medical: 'var(--approve)',
  legal:   'var(--review)',
  generic: '#a855f7'
};

// ── Drop zone setup ──────────────────────────────────────────────────────────────
function setupExtractDocsDropZone() {
  var zone     = document.getElementById('extract-docs-drop-zone');
  var input    = document.getElementById('extract-docs-file-input');
  var addBtn   = document.getElementById('extract-docs-add-more-btn');
  var clearBtn = document.getElementById('extract-docs-clear-btn');
  if (!zone) return;

  zone.addEventListener('click', function () { input.click(); });
  zone.addEventListener('dragover', function (e) {
    e.preventDefault();
    zone.classList.add('drag-over');
  });
  zone.addEventListener('dragleave', function () { zone.classList.remove('drag-over'); });
  zone.addEventListener('drop', function (e) {
    e.preventDefault();
    zone.classList.remove('drag-over');
    addExtractDocsFiles(Array.from(e.dataTransfer.files));
  });
  input.addEventListener('change', function () {
    addExtractDocsFiles(Array.from(input.files));
    input.value = '';
  });
  if (addBtn)   addBtn.addEventListener('click',   function (e) { e.stopPropagation(); input.click(); });
  if (clearBtn) clearBtn.addEventListener('click', function ()  { clearExtractDocsFiles(); });
}

function addExtractDocsFiles(newFiles) {
  for (var i = 0; i < newFiles.length; i++) {
    var f   = newFiles[i];
    var ext = f.name.split('.').pop().toLowerCase();
    if (!['pdf', 'png', 'jpg', 'jpeg'].includes(ext)) continue;
    if (f.size > 50 * 1024 * 1024) continue;
    var docType = 'invoice';
    extractDocsFiles.push({
      id:      'entry-' + Date.now() + '-' + i,
      file:    f,
      docType: docType,
      fields:  FIELD_SUGGESTIONS[docType]
    });
  }
  renderExtractDocsFileCards();
  updateExtractDocsRunBtn();
}

function clearExtractDocsFiles() {
  extractDocsFiles = [];
  renderExtractDocsFileCards();
  updateExtractDocsRunBtn();
}

function renderExtractDocsFileCards() {
  var section   = document.getElementById('extract-docs-files-section');
  var container = document.getElementById('extract-docs-file-cards');
  if (!section) return;

  if (extractDocsFiles.length === 0) {
    section.classList.add('hidden');
    return;
  }
  section.classList.remove('hidden');

  var html = '';
  for (var i = 0; i < extractDocsFiles.length; i++) {
    var f           = extractDocsFiles[i];
    var accentColor = DOC_TYPE_COLORS[f.docType] || DOC_TYPE_COLORS.generic;
    html +=
      '<div class="file-card" style="border-left:3px solid ' + accentColor + '">' +
        '<div style="display:flex;justify-content:space-between;align-items:flex-start">' +
          '<div style="flex:1">' +
            '<div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">' +
              '<span style="font-weight:600">\uD83D\uDCC4 ' + esc(f.file.name) + '</span>' +
              '<span style="color:var(--text-muted);font-size:11px">' + (f.file.size / 1024).toFixed(1) + ' KB</span>' +
            '</div>' +
            '<div style="display:grid;grid-template-columns:150px 1fr;gap:10px">' +
              '<div>' +
                '<div style="font-size:11px;color:var(--text-muted);margin-bottom:4px">DOCUMENT TYPE</div>' +
                '<select data-idx="' + i + '" class="edoc-select" style="width:100%;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:4px;padding:6px 8px;font-size:12px">' +
                  '<option value="invoice"' + (f.docType === 'invoice' ? ' selected' : '') + '>Invoice</option>' +
                  '<option value="medical"' + (f.docType === 'medical' ? ' selected' : '') + '>Medical</option>' +
                  '<option value="legal"'   + (f.docType === 'legal'   ? ' selected' : '') + '>Legal</option>' +
                  '<option value="generic"' + (f.docType === 'generic' ? ' selected' : '') + '>Generic</option>' +
                '</select>' +
              '</div>' +
              '<div>' +
                '<div style="font-size:11px;color:var(--text-muted);margin-bottom:4px">FIELDS TO EXTRACT</div>' +
                '<input type="text" value="' + esc(f.fields) + '" data-idx="' + i + '" class="edoc-input"' +
                  ' placeholder="comma-separated field names"' +
                  ' style="width:100%;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:4px;padding:6px 8px;font-size:12px">' +
              '</div>' +
            '</div>' +
          '</div>' +
          '<button data-idx="' + i + '" class="edoc-remove-btn"' +
            ' style="background:none;border:none;color:var(--text-muted);cursor:pointer;font-size:22px;padding:0 0 0 12px;line-height:1">\xd7</button>' +
        '</div>' +
      '</div>';
  }
  container.innerHTML = html;

  container.querySelectorAll('.edoc-select').forEach(function (sel) {
    sel.addEventListener('change', function () {
      var idx = parseInt(sel.dataset.idx, 10);
      extractDocsFiles[idx].docType = sel.value;
      extractDocsFiles[idx].fields  = FIELD_SUGGESTIONS[sel.value] || '';
      renderExtractDocsFileCards();
      updateExtractDocsRunBtn();
    });
  });
  container.querySelectorAll('.edoc-input').forEach(function (inp) {
    inp.addEventListener('input', function () {
      extractDocsFiles[parseInt(inp.dataset.idx, 10)].fields = inp.value;
      updateExtractDocsRunBtn();
    });
  });
  container.querySelectorAll('.edoc-remove-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      extractDocsFiles.splice(parseInt(btn.dataset.idx, 10), 1);
      renderExtractDocsFileCards();
      updateExtractDocsRunBtn();
    });
  });
}

function updateExtractDocsRunBtn() {
  var btn = document.getElementById('extract-docs-run-btn');
  if (!btn) return;
  var ok = extractDocsFiles.length > 0 &&
           extractDocsFiles.every(function (f) { return f.fields.trim().length > 0; });
  btn.disabled = !ok;
}

// ── Phase management ─────────────────────────────────────────────────────────
// 'upload' | 'processing' | 'complete'
function showExtractPhase(phase) {
  var upload   = document.getElementById('extract-phase-upload');
  var results  = document.getElementById('extract-phase-results');
  var complete = document.getElementById('extract-phase-complete');
  if (upload)   upload.classList.toggle('hidden',  phase !== 'upload');
  if (results)  results.classList.toggle('hidden', phase === 'upload');
  if (complete) complete.classList.toggle('hidden', phase !== 'complete');
}

function updateSummaryBar() {
  document.getElementById('sum-total').textContent    = extractDocsSummary.total;
  document.getElementById('sum-approved').textContent = extractDocsSummary.approved;
  document.getElementById('sum-review').textContent   = extractDocsSummary.review;
  document.getElementById('sum-rejected').textContent = extractDocsSummary.rejected;
}

function renderProcessingQueue() {
  var container = document.getElementById('extract-processing-queue');
  if (!container) return;
  if (extractProcessingQueue.length === 0) { container.innerHTML = ''; return; }

  var html =
    '<div style="margin-bottom:20px">' +
    '<div style="font-size:11px;text-transform:uppercase;letter-spacing:0.12em;color:var(--text-muted);margin-bottom:12px">PROCESSING</div>';

  extractProcessingQueue.forEach(function (item) {
    var barColor = item.status === 'error' ? 'var(--reject)' : 'var(--primary)';
    html +=
      '<div class="processing-queue-card">' +
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">' +
          '<span style="font-size:12px">&#9881;&#65039; ' + esc(item.file_name) + '</span>' +
          '<span style="font-size:11px;color:var(--text-muted)">' + esc(item.stage) + '</span>' +
        '</div>' +
        '<div class="progress-track">' +
          '<div class="progress-fill" style="width:' + (item.pct || 0) + '%;background:' + barColor + '"></div>' +
        '</div>' +
        '<div style="text-align:right;color:var(--text-muted);font-size:10px;margin-top:4px">' + (item.pct || 0) + '%</div>' +
      '</div>';
  });
  html += '</div>';
  container.innerHTML = html;
}

// ── Result card rendering ────────────────────────────────────────────────
function addStreamResult(fileInfo, result) {
  var container = document.getElementById('extract-results-container');
  if (!container) return;

  extractResultsMap[result.doc_id] = result;

  var conf     = typeof result.document_confidence === 'number' ? result.document_confidence : 0;
  var confPct  = Math.round(conf * 100);
  var color    = confColor(conf);
  var decision = result.overall_decision || '';
  var docId    = result.doc_id || '\u2014';
  var docType  = result.document_type || '';
  var dtLabel  = docType.charAt(0).toUpperCase() + docType.slice(1);

  var gaugeR     = 22;
  var gaugeCir   = 2 * Math.PI * gaugeR;
  var gaugeFill  = (conf * gaugeCir).toFixed(1);
  var gaugeEmpty = ((1 - conf) * gaugeCir).toFixed(1);
  var gaugeOff   = (gaugeCir / 4).toFixed(1);

  var rowsHtml = '';
  (result.field_scores || []).forEach(function (f) {
    var isReject = f.routing_decision === 'REJECT';
    var isReview = f.routing_decision === 'HUMAN_REVIEW';
    var rowStyle = isReject ? 'border-left:3px solid var(--reject);background:rgba(239,68,68,0.05)' :
                   isReview ? 'border-left:3px solid var(--review);background:rgba(245,158,11,0.05)' : '';
    var rowIcon  = isReject ? '<span style="color:var(--reject)">&#10007;</span>' :
                   isReview ? '<span style="color:var(--review)">&#9888;</span>' :
                              '<span style="color:var(--approve)">&#10003;</span>';
    var crossPct  = Math.round((f.cross_model_score     || 0) * 100);
    var ocrPct    = Math.round((f.ocr_agreement_score   || 0) * 100);
    var tokenPct  = Math.round((f.token_confidence_score|| 0) * 100);
    var composite = typeof f.composite_score === 'number' ? f.composite_score.toFixed(2) : '\u2014';
    var compColor = confColor(f.composite_score || 0);

    var flagsStr = '';
    if (Array.isArray(f.flags) && f.flags.length > 0) {
      flagsStr = '<div style="display:flex;flex-wrap:wrap;gap:3px;margin-top:4px">' +
        f.flags.map(function (flag) {
          var isRed = flag === 'fabricated_value' || flag === 'numeric_mismatch';
          return '<span style="display:inline-block;padding:1px 6px;border-radius:9999px;font-size:10px;' +
            'background:' + (isRed ? 'rgba(239,68,68,0.14)' : 'rgba(245,158,11,0.14)') + ';' +
            'color:'      + (isRed ? '#fca5a5'              : '#fcd34d')              + '">' +
            esc(flag) + '</span>';
        }).join('') + '</div>';
    }

    rowsHtml +=
      '<tr style="' + rowStyle + '">' +
        '<td><span class="field-name" style="font-size:12px">' + esc(f.field_name) + '</span></td>' +
        '<td><span title="' + esc(f.value) + '" style="display:block;max-width:160px;overflow:hidden;' +
          'text-overflow:ellipsis;white-space:nowrap;font-size:12px">' + esc(f.value || '\u2014') + '</span>' +
          flagsStr + '</td>' +
        '<td><div class="score-bar-cell"><div class="score-bar-mini" style="width:' + crossPct  + '%;background:' + confColor(f.cross_model_score      || 0) + '"></div></div></td>' +
        '<td><div class="score-bar-cell"><div class="score-bar-mini" style="width:' + ocrPct    + '%;background:' + confColor(f.ocr_agreement_score    || 0) + '"></div></div></td>' +
        '<td><div class="score-bar-cell"><div class="score-bar-mini" style="width:' + tokenPct  + '%;background:' + confColor(f.token_confidence_score  || 0) + '"></div></div></td>' +
        '<td style="color:' + compColor + ';font-weight:700;font-size:13px">' + composite + '</td>' +
        '<td>' + rowIcon + '</td>' +
      '</tr>';
  });

  var card = document.createElement('div');
  card.className = 'result-stream-card';
  card.innerHTML =
    '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px">' +
      '<div style="display:flex;align-items:center;gap:12px">' +
        '<span style="font-size:22px">\uD83D\uDCC4</span>' +
        '<div>' +
          '<div style="font-weight:600;font-size:14px">' + esc(fileInfo ? fileInfo.name : docId) + '</div>' +
          '<span style="font-size:11px;text-transform:uppercase;letter-spacing:0.06em;padding:2px 8px;' +
            'border-radius:9999px;background:rgba(99,102,241,0.15);color:var(--primary-hi)">' + esc(dtLabel) + '</span>' +
          '<div style="margin-top:6px;display:flex;align-items:center;gap:6px;flex-wrap:wrap">' +
            '<span style="font-size:11px;color:var(--text-muted)">doc_id:</span>' +
            '<code style="font-family:monospace;font-size:11px;color:var(--primary-hi);' +
              'background:rgba(99,102,241,0.1);padding:1px 6px;border-radius:4px">' + esc(docId) + '</code>' +
            '<button class="btn-copy-docid" data-docid="' + esc(docId) + '"' +
              ' style="background:none;border:1px solid var(--border);border-radius:4px;' +
              'padding:1px 7px;cursor:pointer;color:var(--text-muted);font-size:10px;' +
              'letter-spacing:0.04em;line-height:1.6">\u2398 COPY</button>' +
          '</div>' +
        '</div>' +
      '</div>' +
      '<div style="display:flex;align-items:center;gap:16px">' +
        '<svg width="56" height="56" viewBox="0 0 56 56">' +
          '<circle cx="28" cy="28" r="' + gaugeR + '" fill="none" stroke="var(--border)" stroke-width="5"/>' +
          '<circle cx="28" cy="28" r="' + gaugeR + '" fill="none" stroke="' + color + '" stroke-width="5"' +
            ' stroke-dasharray="' + gaugeFill + ' ' + gaugeEmpty + '"' +
            ' stroke-dashoffset="' + gaugeOff + '" stroke-linecap="round"/>' +
          '<text x="28" y="33" text-anchor="middle" fill="' + color + '" font-size="12" font-weight="700">' + confPct + '%</text>' +
        '</svg>' +
        decisionBadge(decision) +
      '</div>' +
    '</div>' +
    '<div class="table-wrap">' +
      '<table class="scores-table" style="font-size:12px">' +
        '<thead><tr>' +
          '<th>FIELD</th><th>VALUE</th>' +
          '<th style="min-width:76px">CROSS</th>' +
          '<th style="min-width:76px">OCR</th>' +
          '<th style="min-width:76px">TOKEN</th>' +
          '<th>SCORE</th><th></th>' +
        '</tr></thead>' +
        '<tbody>' + rowsHtml + '</tbody>' +
      '</table>' +
    '</div>' +
    '<div style="display:flex;gap:10px;margin-top:14px">' +
      '<button class="btn btn-ghost result-audit-btn" style="font-size:12px;padding:6px 14px">VIEW AUDIT TRAIL</button>' +
      '<button class="btn btn-ghost result-export-btn" style="font-size:12px;padding:6px 14px">EXPORT RESULTS</button>' +
    '</div>';

  (function (cDocId, cResult, cFileName) {
    card.querySelector('.result-audit-btn').addEventListener('click', function () {
      viewAudit(cDocId);
    });
    card.querySelector('.result-export-btn').addEventListener('click', function () {
      exportResultData(cResult, cFileName);
    });
    var copyBtn = card.querySelector('.btn-copy-docid');
    if (copyBtn) {
      copyBtn.addEventListener('click', function () {
        navigator.clipboard.writeText(cDocId).then(function () {
          copyBtn.textContent = '\u2713 COPIED';
          setTimeout(function () { copyBtn.innerHTML = '\u2398 COPY'; }, 1500);
        }).catch(function () {});
      });
    }
  })(docId, result, fileInfo ? fileInfo.name : docId);

  container.insertBefore(card, container.firstChild);
  requestAnimationFrame(function () {
    requestAnimationFrame(function () {
      card.classList.add('result-stream-card-visible');
    });
  });
}

function viewAudit(docId) {
  document.querySelectorAll('.tab').forEach(function (t) { t.classList.remove('active'); });
  document.getElementById('tab-audit').classList.add('active');
  document.querySelectorAll('.nav-btn').forEach(function (b) { b.classList.remove('active'); });
  document.querySelector('[data-tab="audit"]').classList.add('active');
  loadAuditList();
  document.getElementById('audit-doc-id').value = docId;
  handleAudit();
}

function exportResultData(result, fileName) {
  var blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' });
  var url  = URL.createObjectURL(blob);
  var a    = document.createElement('a');
  a.href     = url;
  a.download = (fileName || 'result') + '.json';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// ── Streaming extraction ──────────────────────────────────────────────
async function handleExtractDocs() {
  if (extractDocsFiles.length === 0) return;

  var errorEl = document.getElementById('extract-docs-error');
  errorEl.classList.add('hidden');

  var now    = Date.now();
  var docIds = extractDocsFiles.map(function (f, i) { return 'doc-' + now + '-' + i; });

  extractProcessingQueue = extractDocsFiles.map(function (f, i) {
    return { doc_id: docIds[i], file_name: f.file.name, stage: 'Waiting\u2026', pct: 0, status: 'waiting' };
  });
  extractResultsMap  = {};
  extractDocsSummary = { total: extractDocsFiles.length, approved: 0, review: 0, rejected: 0 };

  showExtractPhase('processing');
  updateSummaryBar();
  renderProcessingQueue();

  var rc = document.getElementById('extract-results-container');
  if (rc) rc.innerHTML = '';

  var formData = new FormData();
  extractDocsFiles.forEach(function (entry) {
    formData.append('files', entry.file, entry.file.name);
  });
  formData.append('document_types', extractDocsFiles.map(function (f) { return f.docType; }).join(','));
  formData.append('fields_list', JSON.stringify(
    extractDocsFiles.map(function (f) {
      return f.fields.split(',').map(function (s) { return s.trim(); }).filter(Boolean);
    })
  ));
  formData.append('doc_ids', docIds.join(','));

  var fileInfoMap = {};
  extractDocsFiles.forEach(function (f, i) {
    fileInfoMap[docIds[i]] = { name: f.file.name };
  });

  try {
    var response = await fetch(API + '/extract/stream', { method: 'POST', body: formData });
    if (!response.ok) throw new Error('HTTP ' + response.status);

    var reader  = response.body.getReader();
    var decoder = new TextDecoder();
    var buffer  = '';

    while (true) {
      var chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true });
      var lines = buffer.split('\n');
      buffer = lines.pop();

      var currentEvent = null;
      for (var j = 0; j < lines.length; j++) {
        var line = lines[j];
        if (line.startsWith('event: ')) {
          currentEvent = line.slice(7).trim();
        } else if (line.startsWith('data: ')) {
          var data;
          try { data = JSON.parse(line.slice(6)); } catch (e) { continue; }

          if (currentEvent === 'progress') {
            extractProcessingQueue = extractProcessingQueue.map(function (item) {
              return item.doc_id === data.doc_id
                ? Object.assign({}, item, { stage: data.stage, pct: data.pct, status: 'processing' })
                : item;
            });
            renderProcessingQueue();

          } else if (currentEvent === 'result') {
            var resultData = data.result || data;
            addStreamResult(fileInfoMap[data.doc_id] || { name: data.file || data.doc_id }, resultData);
            var dec = (resultData.overall_decision || '').toUpperCase();
            if      (dec === 'AUTO_APPROVE') extractDocsSummary.approved++;
            else if (dec === 'HUMAN_REVIEW') extractDocsSummary.review++;
            else if (dec === 'REJECT')       extractDocsSummary.rejected++;
            updateSummaryBar();
            (function (dId) {
              setTimeout(function () {
                extractProcessingQueue = extractProcessingQueue.filter(function (item) { return item.doc_id !== dId; });
                renderProcessingQueue();
              }, 800);
            })(data.doc_id);

          } else if (currentEvent === 'error') {
            extractProcessingQueue = extractProcessingQueue.map(function (item) {
              return item.doc_id === data.doc_id
                ? Object.assign({}, item, { stage: 'Error: ' + (data.error || 'failed'), status: 'error', pct: 0 })
                : item;
            });
            renderProcessingQueue();
            (function (dId) {
              setTimeout(function () {
                extractProcessingQueue = extractProcessingQueue.filter(function (i) { return i.doc_id !== dId; });
                renderProcessingQueue();
              }, 2500);
            })(data.doc_id);

          } else if (currentEvent === 'done') {
            showExtractPhase('complete');
          }
          currentEvent = null;
        }
      }
    }
    var completeEl = document.getElementById('extract-phase-complete');
    if (completeEl && completeEl.classList.contains('hidden')) showExtractPhase('complete');

  } catch (err) {
    showExtractPhase('upload');
    errorEl.textContent = 'Extraction failed: ' + err.message;
    errorEl.classList.remove('hidden');
  }
}

function resetExtractDocs() {
  extractDocsFiles       = [];
  extractProcessingQueue = [];
  extractResultsMap      = {};
  extractDocsSummary     = { total: 0, approved: 0, review: 0, rejected: 0 };
  renderExtractDocsFileCards();
  updateExtractDocsRunBtn();
  var rc = document.getElementById('extract-results-container'); if (rc) rc.innerHTML = '';
  var qc = document.getElementById('extract-processing-queue'); if (qc) qc.innerHTML = '';
  updateSummaryBar();
  showExtractPhase('upload');
}

// ── Audit Trail ──────────────────────────────────────────────────────────────
async function loadAuditList() {
  var section = document.getElementById('audit-recent-section');
  var list    = document.getElementById('audit-recent-list');
  if (!section || !list) return;
  try {
    var res = await fetch(API + '/audit/list');
    if (!res.ok) { section.classList.add('hidden'); return; }
    var items = await res.json();
    if (!Array.isArray(items) || items.length === 0) {
      section.classList.add('hidden');
      return;
    }
    section.classList.remove('hidden');
    list.innerHTML = items.slice().reverse().map(function (item) {
      var ts = '';
      if (item.timestamp) {
        var d = new Date(typeof item.timestamp === 'number' ? item.timestamp * 1000 : item.timestamp);
        ts = d.toLocaleString();
      }
      return (
        '<div class="audit-recent-card" data-docid="' + esc(item.doc_id) + '"' +
          ' style="display:flex;align-items:center;justify-content:space-between;padding:10px 14px;' +
          'background:var(--surface);border:1px solid var(--border);border-radius:8px;' +
          'cursor:pointer;transition:border-color 0.15s">' +
          '<div style="display:flex;align-items:center;gap:10px">' +
            '<span style="font-size:18px">\uD83D\uDCC4</span>' +
            '<div>' +
              '<div style="font-size:13px;font-weight:600">' + esc(item.filename || item.doc_id) + '</div>' +
              '<div style="font-size:11px;color:var(--text-muted)">' +
                esc(item.doc_id) + (ts ? ' &nbsp;&middot;&nbsp; ' + ts : '') +
              '</div>' +
            '</div>' +
          '</div>' +
          '<span style="color:var(--primary-hi);font-size:18px">&rsaquo;</span>' +
        '</div>'
      );
    }).join('');
    list.querySelectorAll('.audit-recent-card').forEach(function (card) {
      card.addEventListener('mouseenter', function () { card.style.borderColor = 'var(--primary)'; });
      card.addEventListener('mouseleave', function () { card.style.borderColor = 'var(--border)'; });
      card.addEventListener('click', function () {
        document.getElementById('audit-doc-id').value = card.dataset.docid;
        handleAudit();
      });
    });
  } catch (e) {
    section.classList.add('hidden');
  }
}

async function handleAudit() {
  var docId     = document.getElementById('audit-doc-id').value.trim();
  var spinner   = document.getElementById('audit-spinner');
  var errorEl   = document.getElementById('audit-error');
  var resultsEl = document.getElementById('audit-results');

  errorEl.classList.add('hidden');
  resultsEl.classList.add('hidden');

  if (!docId) {
    errorEl.textContent = 'Please enter a Document ID.';
    errorEl.classList.remove('hidden');
    return;
  }

  spinner.classList.remove('hidden');

  try {
    var res  = await fetch(API + '/audit/' + encodeURIComponent(docId));
    var data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || ('HTTP ' + res.status));
    }

    renderAuditTimeline(data);

    var exportBtn = document.getElementById('audit-export-btn');
    if (exportBtn) {
      exportBtn.onclick = function () {
        var blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        var url  = URL.createObjectURL(blob);
        var a    = document.createElement('a');
        a.href     = url;
        a.download = (data.doc_id || 'audit') + '.json';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      };
    }

    resultsEl.classList.remove('hidden');

  } catch (err) {
    errorEl.textContent = 'Audit fetch failed: ' + err.message;
    errorEl.classList.remove('hidden');
  } finally {
    spinner.classList.add('hidden');
  }
}

function renderAuditTimeline(data) {
  var container = document.getElementById('audit-timeline');
  if (!container) return;

  var display = document.getElementById('audit-doc-id-display');
  if (display) {
    display.innerHTML =
      '<span style="color:var(--text-muted)">doc_id: </span>' +
      '<code style="font-family:monospace;font-size:12px;color:var(--primary-hi);' +
        'background:rgba(99,102,241,0.1);padding:2px 8px;border-radius:4px">' + esc(data.doc_id) + '</code>';
  }

  var pipeline = data.pipeline || [];
  var stageMap = {};
  pipeline.forEach(function (entry) { stageMap[entry.stage] = entry; });

  function getFirstData(entry) {
    if (!entry) return {};
    if (entry.entries && entry.entries.length > 0) return entry.entries[0].data || entry.entries[0];
    return entry.data || {};
  }

  function getAllEntries(entry) {
    if (!entry) return [];
    if (entry.entries) return entry.entries;
    return [entry];
  }

  var nodeConfigs = [
    {
      id: 'meta', label: 'META', stages: ['meta'],
      getSummary: function () {
        var d = getFirstData(stageMap['meta']);
        return esc(d.filename || '\u2014') +
          '<span style="color:var(--text-muted)"> &nbsp;&middot;&nbsp; </span>' +
          esc(d.doc_type || '\u2014');
      },
    },
    {
      id: 'ocr', label: 'OCR', stages: ['ocr'],
      getSummary: function () {
        var d = getFirstData(stageMap['ocr']);
        return 'engine: ' + esc(d.engine || '\u2014') +
          '<span style="color:var(--text-muted)"> &nbsp;&middot;&nbsp; </span>' +
          esc(String(d.word_count || 0)) + ' tokens &nbsp;&middot;&nbsp; ' +
          esc(String(d.text_length || 0)) + ' chars';
      },
    },
    {
      id: 'extraction', label: 'EXTRACTION',
      stages: ['llm_primary', 'llm_secondary', 'llm_tertiary'],
      getSummary: function () {
        var d = getFirstData(stageMap['llm_primary']);
        var n = Object.keys(d.extracted_fields || {}).length;
        return 'model: ' + esc(d.model_id || '\u2014') +
          '<span style="color:var(--text-muted)"> &nbsp;&middot;&nbsp; </span>' +
          esc(String(n)) + ' fields &nbsp;&middot;&nbsp; 3 passes';
      },
    },
    {
      id: 'scoring', label: 'SCORING',
      stages: ['cross_model_scoring', 'ocr_agreement_scoring', 'token_confidence_scoring'],
      getSummary: function () {
        var n = getAllEntries(stageMap['cross_model_scoring']).length;
        return '3 methods &nbsp;&middot;&nbsp; ' + esc(String(n)) + ' field' + (n !== 1 ? 's' : '') + ' scored';
      },
    },
    {
      id: 'fusion', label: 'FUSION', stages: ['score_fusion'],
      getSummary: function () {
        var n = getAllEntries(stageMap['score_fusion']).length;
        return esc(String(n)) + ' field' + (n !== 1 ? 's' : '') + ' fused &nbsp;&middot;&nbsp; composite scores computed';
      },
    },
    {
      id: 'routing', label: 'ROUTING', stages: ['routing'],
      getSummary: function () {
        var d = getFirstData(stageMap['routing']);
        var conf = typeof d.document_confidence === 'number'
          ? Math.round(d.document_confidence * 100) + '%' : '\u2014';
        return 'confidence: ' + conf +
          '<span style="color:var(--text-muted)"> &nbsp;&middot;&nbsp; </span>' +
          esc(d.overall_decision || d.decision || '\u2014');
      },
    },
  ];

  var html = '<div style="padding:4px 0">';

  nodeConfigs.forEach(function (cfg, idx) {
    var rawObj = {};
    cfg.stages.forEach(function (s) { if (stageMap[s]) rawObj[s] = stageMap[s]; });
    var hasData    = Object.keys(rawObj).length > 0;
    var rawJson    = JSON.stringify(hasData ? rawObj : null, null, 2);
    var isLast     = idx === nodeConfigs.length - 1;

    html +=
      '<div style="display:flex;gap:14px">' +
        // Dot + connector line
        '<div style="display:flex;flex-direction:column;align-items:center;width:20px;flex-shrink:0">' +
          '<div style="width:12px;height:12px;border-radius:50%;margin-top:10px;flex-shrink:0;' +
            'background:' + (hasData ? 'var(--primary)' : 'var(--border)') + ';' +
            'box-shadow:' + (hasData ? '0 0 0 3px rgba(99,102,241,0.18)' : 'none') + '"></div>' +
          (isLast ? '' :
            '<div style="width:2px;flex:1;background:var(--border);min-height:24px;margin:4px 0"></div>') +
        '</div>' +
        // Node card
        '<div style="flex:1;padding-bottom:' + (isLast ? '4px' : '8px') + '">' +
          '<div class="audit-node-header"' +
            ' data-expandable="' + (hasData ? '1' : '0') + '"' +
            ' style="display:flex;align-items:center;justify-content:space-between;' +
              'padding:8px 12px;border-radius:8px;border:1px solid var(--border);' +
              'background:var(--surface);' +
              (hasData ? 'cursor:pointer;' : 'opacity:0.55;') +
              'transition:border-color 0.15s">' +
            '<div style="display:flex;align-items:center;gap:10px">' +
              '<span style="font-size:11px;font-weight:700;letter-spacing:0.1em;min-width:90px;' +
                'color:' + (hasData ? 'var(--primary-hi)' : 'var(--text-muted)') + '">' + cfg.label + '</span>' +
              '<span style="font-size:12px;color:var(--text)">' + cfg.getSummary() + '</span>' +
            '</div>' +
            (hasData ? '<span class="audit-node-toggle" style="color:var(--text-muted);font-size:13px;' +
              'transition:transform 0.2s;display:inline-block">\u25BC</span>' : '') +
          '</div>' +
          '<div class="audit-node-body" style="display:none;margin-top:2px;padding:12px;' +
            'background:rgba(0,0,0,0.22);border-radius:0 0 8px 8px;' +
            'border:1px solid var(--border);border-top:none">' +
            '<pre style="margin:0;font-size:11px;line-height:1.6;overflow-x:auto;' +
              'white-space:pre-wrap;word-break:break-all;color:var(--text-muted)">' +
              esc(rawJson) + '</pre>' +
          '</div>' +
        '</div>' +
      '</div>';
  });

  html += '</div>';
  container.innerHTML = html;

  container.querySelectorAll('.audit-node-header').forEach(function (header) {
    if (header.dataset.expandable !== '1') return;
    header.addEventListener('mouseenter', function () { header.style.borderColor = 'var(--primary)'; });
    header.addEventListener('mouseleave', function () {
      var body = header.nextElementSibling;
      if (!body || body.style.display === 'none') header.style.borderColor = 'var(--border)';
    });
    header.addEventListener('click', function () {
      var body   = header.nextElementSibling;
      var toggle = header.querySelector('.audit-node-toggle');
      if (!body) return;
      var isOpen = body.style.display !== 'none';
      body.style.display = isOpen ? 'none' : 'block';
      if (toggle) toggle.style.transform = isOpen ? '' : 'rotate(180deg)';
      header.style.borderColor = isOpen ? 'var(--border)' : 'var(--primary)';
      if (isOpen) header.style.borderRadius = '8px';
      else        header.style.borderRadius = '8px 8px 0 0';
    });
  });
}

// ── Weight Evaluation ────────────────────────────────────────────────────────
var _evalData = null;  // cached last evaluation result

function _updateWeightBars(crossPct, ocrPct, tokenPct) {
  var barCross  = document.getElementById('weight-bar-cross');
  var barOcr    = document.getElementById('weight-bar-ocr');
  var barToken  = document.getElementById('weight-bar-token');
  var pctCross  = document.getElementById('weight-pct-cross');
  var pctOcr    = document.getElementById('weight-pct-ocr');
  var pctToken  = document.getElementById('weight-pct-token');
  if (barCross)  barCross.style.width  = crossPct  + '%';
  if (barOcr)    barOcr.style.width    = ocrPct    + '%';
  if (barToken)  barToken.style.width  = tokenPct  + '%';
  if (pctCross)  pctCross.textContent  = crossPct  + '%';
  if (pctOcr)    pctOcr.textContent    = ocrPct    + '%';
  if (pctToken)  pctToken.textContent  = tokenPct  + '%';
}

async function handleRunEvaluation() {
  var btn       = document.getElementById('eval-run-btn');
  var spinner   = document.getElementById('eval-spinner');
  var results   = document.getElementById('eval-results');
  var warnEl    = document.getElementById('eval-mismatch-warn');
  var applyBtn  = document.getElementById('eval-apply-btn');
  var tableBody = document.getElementById('eval-table-body');
  var compRow   = document.getElementById('eval-composite-row');

  if (btn)     btn.disabled = true;
  if (spinner) spinner.classList.remove('hidden');
  if (results) results.classList.add('hidden');
  if (warnEl)  warnEl.classList.add('hidden');

  try {
    var res  = await fetch(API + '/evaluate/weights');
    var data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));

    _evalData = data;

    // ── Build method rows ──────────────────────────────────────────────────
    var methodDefs = [
      { key: 'cross_model',      label: 'Cross-Model',     current: 35 },
      { key: 'ocr_agreement',    label: 'OCR Agreement',   current: 40 },
      { key: 'token_confidence', label: 'Token Conf.',     current: 25 },
    ];

    var hasMismatch = false;
    var rowsHtml = '';
    methodDefs.forEach(function (md) {
      var m         = data.methods[md.key];
      var sugPct    = Math.round(m.suggested_weight * 100);
      var diff      = Math.abs(sugPct - md.current);
      if (diff > 5) hasMismatch = true;

      var diffStr = (sugPct > md.current ? '+' : '') + (sugPct - md.current) + '%';
      var diffCol = sugPct > md.current ? 'var(--approve)' : (diff > 5 ? 'var(--review)' : 'var(--text-muted)');
      var sepCol  = m.separation >= 0.7 ? 'var(--approve)' : m.separation >= 0.4 ? 'var(--review)' : 'var(--reject)';

      rowsHtml +=
        '<tr>' +
          '<td style="font-weight:600">' + esc(md.label) + '</td>' +
          '<td style="color:' + sepCol + ';font-weight:700">' + m.separation.toFixed(2) + '</td>' +
          '<td>' + Math.round(m.catch_rate * 100) + '%</td>' +
          '<td>' + Math.round(m.false_positive_rate * 100) + '%</td>' +
          '<td style="font-weight:700;color:var(--primary-hi)">' + sugPct + '%</td>' +
          '<td style="color:' + diffCol + '">' + diffStr + ' vs ' + md.current + '%</td>' +
        '</tr>';
    });
    if (tableBody) tableBody.innerHTML = rowsHtml;

    // ── Composite summary row ──────────────────────────────────────────────
    if (compRow && data.composite) {
      var c = data.composite;
      compRow.innerHTML =
        '<span style="color:var(--approve)">&#9679; Clean avg: <strong>' + c.clean_avg.toFixed(3) + '</strong></span>' +
        '<span style="color:var(--reject)">&#9679; Hallucinated avg: <strong>' + c.hallucinated_avg.toFixed(3) + '</strong></span>' +
        '<span style="color:var(--primary-hi)">&#9679; Separation: <strong>' + c.separation.toFixed(3) + '</strong></span>';
    }

    // ── Wire apply button ──────────────────────────────────────────────────
    if (applyBtn) {
      applyBtn.onclick = function () { handleApplyWeights(); };
    }

    if (hasMismatch && warnEl) warnEl.classList.remove('hidden');
    if (results) results.classList.remove('hidden');

  } catch (err) {
    alert('Evaluation failed: ' + err.message);
  } finally {
    if (btn)     btn.disabled = false;
    if (spinner) spinner.classList.add('hidden');
  }
}

async function handleApplyWeights() {
  if (!_evalData) return;
  var gsw     = _evalData.global_suggested_weights;
  var applyBtn = document.getElementById('eval-apply-btn');

  if (applyBtn) applyBtn.disabled = true;
  try {
    var res = await fetch(API + '/evaluate/apply-weights', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        cross_model:      gsw.cross_model,
        ocr_agreement:    gsw.ocr_agreement,
        token_confidence: gsw.token_confidence,
      }),
    });
    var data = await res.json();
    if (!res.ok) throw new Error(data.detail || ('HTTP ' + res.status));

    var nw = data.new_weights;
    _updateWeightBars(
      Math.round(nw.cross_model      * 100),
      Math.round(nw.ocr_agreement    * 100),
      Math.round(nw.token_confidence * 100),
    );

    if (applyBtn) {
      applyBtn.textContent = '\u2713 WEIGHTS APPLIED';
      applyBtn.style.background = 'var(--approve)';
      setTimeout(function () {
        applyBtn.textContent = 'APPLY SUGGESTED WEIGHTS';
        applyBtn.style.background = '';
        applyBtn.disabled = false;
      }, 2000);
    }
  } catch (err) {
    alert('Apply failed: ' + err.message);
    if (applyBtn) applyBtn.disabled = false;
  }
}

// ── Helpers ──────────────────────────────────────────────────────────────────
function confColor(score) {
  if (score >= 0.85) return 'var(--approve)';
  if (score >= 0.60) return 'var(--review)';
  return 'var(--reject)';
}

function decisionBadge(decision) {
  var map = {
    AUTO_APPROVE: ['badge-approve', 'Auto Approve'],
    HUMAN_REVIEW: ['badge-review',  'Human Review'],
    REJECT:       ['badge-reject',  'Reject'],
  };
  var entry = map[decision];
  if (!entry) return '<span class="badge">' + esc(decision || '—') + '</span>';
  return '<span class="badge ' + entry[0] + '">' + entry[1] + '</span>';
}

function scoreCell(score, bold) {
  var s   = typeof score === 'number' ? score : 0;
  var pct = Math.round(s * 100);
  var col = confColor(s);
  var fontStyle = bold ? 'font-weight:700;font-size:14px;' : '';
  return (
    '<div class="score-cell">' +
      '<span class="score-num" style="color:' + col + ';' + fontStyle + '">' + pct + '%</span>' +
      '<div class="score-bar-wrap">' +
        '<div class="score-bar" style="width:' + pct + '%;background:' + col + '"></div>' +
      '</div>' +
    '</div>'
  );
}

function flagsHtml(flags) {
  if (!Array.isArray(flags) || flags.length === 0) {
    return '<span style="color:var(--text-muted);font-size:12px">—</span>';
  }
  return '<div class="flags-wrap">' +
    flags.map(function (f) {
      return '<span class="flag-chip">' + esc(f) + '</span>';
    }).join('') +
    '</div>';
}

function esc(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

// ── Init ─────────────────────────────────────────────────────────────────────
loadHealth();
setupExtractDocsDropZone();

