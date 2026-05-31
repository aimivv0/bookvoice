/* BookVoice — Frontend Application Logic */

// ── Element references ──
const uploadZone    = document.getElementById('uploadZone');
const fileInput     = document.getElementById('fileInput');
const fileInfo      = document.getElementById('fileInfo');
const fileName      = document.getElementById('fileName');
const fileSize      = document.getElementById('fileSize');
const removeFile    = document.getElementById('removeFile');
const metaCard      = document.getElementById('metaCard');
const generateBtn   = document.getElementById('generateBtn');
const cancelBtn     = document.getElementById('cancelBtn');
const durationCustom= document.getElementById('durationCustom');
const skillSection  = document.getElementById('skillSection');

const progressSection = document.getElementById('progressSection');
const progressBar     = document.getElementById('progressBar');
const progressPct     = document.getElementById('progressPct');
const progressTimer   = document.getElementById('progressTimer');
const progressDetail  = document.getElementById('progressDetail');

const errorSection  = document.getElementById('errorSection');
const errorMessage  = document.getElementById('errorMessage');
const errorReset    = document.getElementById('errorReset');

const resultSection = document.getElementById('resultSection');
const audioOutput   = document.getElementById('audioOutput');
const audioPlayer   = document.getElementById('audioPlayer');
const notesOutput   = document.getElementById('notesOutput');
const resultElapsed = document.getElementById('resultElapsed');
const resultPathInfo= document.getElementById('resultPathInfo');
const resultReset   = document.getElementById('resultReset');

let selectedFile     = null;
let currentJobId     = null;
let currentEvtSource = null;
let _timerInterval   = null;
let _timerStart      = 0;

// ── Notification Sounds ──
let _audioCtx = null;

function _getAudioCtx() {
  if (!_audioCtx) {
    _audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  }
  if (_audioCtx.state === 'suspended') {
    _audioCtx.resume();
  }
  return _audioCtx;
}

// Initialize AudioContext on first user interaction
document.addEventListener('click', () => { try { _getAudioCtx(); } catch {} }, { once: true });

function _initSoundToggle() {
  const btn = document.getElementById('soundToggle');
  if (!btn) return;
  const refresh = () => {
    const on = _soundEnabled();
    btn.textContent = on ? '🔔' : '🔕';
    btn.setAttribute('title', on ? '提示音已开 · 点击关闭' : '提示音已关 · 点击开启');
  };
  btn.addEventListener('click', () => {
    localStorage.setItem('bookvoice-sound', _soundEnabled() ? 'off' : 'on');
    refresh();
  });
  refresh();
}

function _soundEnabled() {
  return localStorage.getItem('bookvoice-sound') !== 'off';
}

function playSuccessSound() {
  if (!_soundEnabled()) return;
  try {
    const ctx = _getAudioCtx();
    [523.25, 659.25, 783.99].forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain); gain.connect(ctx.destination);
      osc.frequency.value = freq;
      osc.type = 'sine';
      const t = ctx.currentTime + i * 0.18;
      gain.gain.setValueAtTime(0, t);
      gain.gain.linearRampToValueAtTime(0.25, t + 0.05);
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.5);
      osc.start(t); osc.stop(t + 0.5);
    });
  } catch {}
}

function playFailSound() {
  if (!_soundEnabled()) return;
  try {
    const ctx = _getAudioCtx();
    [392, 311.13].forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain); gain.connect(ctx.destination);
      osc.frequency.value = freq;
      osc.type = 'triangle';
      const t = ctx.currentTime + i * 0.25;
      gain.gain.setValueAtTime(0, t);
      gain.gain.linearRampToValueAtTime(0.2, t + 0.05);
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.6);
      osc.start(t); osc.stop(t + 0.6);
    });
  } catch {}
}

// Request browser notification permission for background alerts
function _requestNotifPermission() {
  if ('Notification' in window && Notification.permission === 'default') {
    Notification.requestPermission();
  }
}

function _bgNotify(title, body) {
  if (!_soundEnabled()) return;
  if ('Notification' in window && Notification.permission === 'granted') {
    try { new Notification(title, { body, silent: true }); } catch {}
  }
}

// ── Typewriter ──
function _typewriter(el, text, speed = 38) {
  if (el._twTimer) clearInterval(el._twTimer);
  let i = 0;
  el.textContent = '';
  el._twTimer = setInterval(() => {
    el.textContent += text[i++];
    if (i >= text.length) { clearInterval(el._twTimer); el._twTimer = null; }
  }, speed);
}

// ── Theme Switcher ──
const VALID_THEMES = ['void','slate','aurora','ivory','parchment','moss'];
const savedTheme = VALID_THEMES.includes(localStorage.getItem('bookvoice-theme'))
  ? localStorage.getItem('bookvoice-theme') : 'void';
document.documentElement.setAttribute('data-theme', savedTheme);

document.querySelectorAll('.swatch[data-theme]').forEach(s => {
  s.addEventListener('click', () => {
    const t = s.dataset.theme;
    document.documentElement.setAttribute('data-theme', t);
    localStorage.setItem('bookvoice-theme', t);
  });
});

// ── Tooltip support ──
const tooltipEl = document.getElementById('tooltipPopup');
document.querySelectorAll('.btn-help[data-tooltip]').forEach(btn => {
  btn.addEventListener('mouseenter', e => {
    tooltipEl.textContent = btn.dataset.tooltip;
    tooltipEl.classList.add('visible');
  });
  btn.addEventListener('mousemove', e => {
    const x = e.clientX + 14, y = e.clientY + 10;
    tooltipEl.style.left = Math.min(x, window.innerWidth - 320) + 'px';
    tooltipEl.style.top  = y + 'px';
  });
  btn.addEventListener('mouseleave', () => tooltipEl.classList.remove('visible'));
});

// ── ENV Status: auto-show which fields are pre-set ──
(async () => {
  try {
    const r = await fetch('/api/env-status');
    const env = await r.json();
    const badge = document.getElementById('llmEnvBadge');
    if (env.llm_api_key || env.llm_base_url || env.llm_model) {
      badge.style.display = '';
      const parts = [];
      if (env.llm_base_url) parts.push('URL');
      if (env.llm_model)    parts.push('模型');
      if (env.llm_api_key)  parts.push('Key');
      badge.title = `.env 已配置：${parts.join(' + ')}`;
    }
  } catch {}
})();

// ── Save Path ──
async function loadSavePath() {
  try {
    const r = await fetch('/api/save-path');
    const data = await r.json();
    const display = document.getElementById('savePathDisplay');
    display.textContent = data.path || data.default || '（默认输出目录）';
  } catch {
    document.getElementById('savePathDisplay').textContent = '（无法获取）';
  }
}
loadSavePath();

document.getElementById('browseSavePath').addEventListener('click', async () => {
  try {
    const r = await fetch('/api/folder-dialog', { method: 'POST' });
    const data = await r.json();
    if (data.path) {
      await fetch('/api/save-path', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: data.path }),
      });
      loadSavePath();
    }
  } catch (e) {
    alert('无法打开文件夹对话框：' + e.message);
  }
});

// ── Provider Shortcuts ──
const PROVIDERS = {
  deepseek: { protocol:'openai',    url:'https://api.deepseek.com/v1', model:'deepseek-chat' },
  openai:   { protocol:'openai',    url:'https://api.openai.com/v1',   model:'gpt-4o-mini' },
  claude:   { protocol:'anthropic', url:'',                             model:'claude-sonnet-4-6' },
  custom:   { protocol:'openai',    url:'',                             model:'' },
};

document.querySelectorAll('.btn-provider').forEach(btn => {
  btn.addEventListener('click', () => {
    const p = PROVIDERS[btn.dataset.provider];
    if (!p) return;
    document.querySelectorAll('input[name="llmProtocol"]').forEach(r => r.checked = (r.value === p.protocol));
    document.getElementById('llmBaseUrl').value = p.url;
    setModelInput(p.model);
    if (p.key) document.getElementById('llmApiKey').value = p.key;
    if (btn.dataset.provider === 'custom') {
      document.getElementById('llmBaseUrl').value = '';
      document.getElementById('llmApiKey').value = '';
      document.getElementById('llmBaseUrl').placeholder = 'API Base URL（如 https://api.xxx.com/v1）';
    }
    hideAll();
  });
});

// ── Model Input / Select toggle ──
const modelSelect = document.getElementById('llmModelSelect');
const modelInput  = document.getElementById('llmModelInput');

function setModelInput(val) {
  modelInput.value = val;
  modelSelect.value = val;
}
function getModelValue() {
  return modelSelect.style.display !== 'none' ? modelSelect.value : modelInput.value;
}

document.getElementById('fetchModelsBtn').addEventListener('click', async () => {
  const btn = document.getElementById('fetchModelsBtn');
  const url = document.getElementById('llmBaseUrl').value.trim();
  const key = document.getElementById('llmApiKey').value.trim();
  if (!url) { alert('请先填写 API Base URL'); return; }
  btn.disabled = true;
  btn.textContent = '获取中…';
  try {
    const r = await fetch('/api/fetch-models', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ base_url: url, api_key: key }),
    });
    if (!r.ok) {
      const err = await r.json().catch(() => ({}));
      throw new Error(err.detail || r.statusText);
    }
    const data = await r.json();
    const models = data.models || [];
    if (models.length === 0) throw new Error('未获取到模型列表，请检查 URL 和 Key');
    // Fill select
    modelSelect.innerHTML = '';
    models.forEach(m => {
      const opt = document.createElement('option');
      opt.value = opt.textContent = m;
      modelSelect.appendChild(opt);
    });
    // Try to preserve previously typed model
    const prev = modelInput.value.trim();
    if (prev && models.includes(prev)) modelSelect.value = prev;
    modelSelect.style.display = '';
    modelInput.style.display  = 'none';
    btn.textContent = `✓ ${models.length} 个模型`;
  } catch (e) {
    btn.textContent = '获取模型';
    alert('获取模型列表失败：' + e.message);
  } finally {
    btn.disabled = false;
  }
});

// ── TTS Voices ──
async function loadVoices() {
  try {
    const r = await fetch('/api/tts-voices');
    const data = await r.json();
    const voices = data.voices || [];
    [document.getElementById('ttsVoice'),
     document.getElementById('ttsVoiceA'),
     document.getElementById('ttsVoiceB')].forEach((sel, idx) => {
      sel.innerHTML = '';
      voices.forEach(v => {
        const opt = document.createElement('option');
        opt.value = v.id; opt.textContent = v.label || v.id;
        sel.appendChild(opt);
      });
      // Podcast: default host_b to Xiaoxiao
      if (idx === 2 && voices.length > 1) {
        const xiao = voices.find(v => v.id === 'zh-CN-XiaoxiaoNeural');
        if (xiao) sel.value = xiao.id;
      }
    });
  } catch {}
}
loadVoices();

// ── Custom TTS Model Fetch ──
document.getElementById('fetchTtsModelsBtn')?.addEventListener('click', async () => {
  const btn = document.getElementById('fetchTtsModelsBtn');
  const url = document.getElementById('customTtsUrl').value.trim();
  const key = document.getElementById('customTtsKey').value.trim();
  if (!url) { alert('请先填写 TTS Base URL'); return; }
  btn.disabled = true; btn.textContent = '获取中…';
  try {
    const r = await fetch('/api/fetch-models', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ base_url: url, api_key: key }),
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const { models = [] } = await r.json();
    if (!models.length) throw new Error('未获取到模型列表，请检查 URL 和 Key');
    const sel = document.getElementById('customTtsModelSelect');
    sel.innerHTML = '';
    models.forEach(m => { const o = document.createElement('option'); o.value = o.textContent = m; sel.appendChild(o); });
    const prev = document.getElementById('customTtsModel').value.trim();
    if (prev && models.includes(prev)) sel.value = prev;
    sel.style.display = '';
    document.getElementById('customTtsModel').style.display = 'none';
    btn.textContent = `✓ ${models.length} 个模型`;
  } catch (e) {
    btn.textContent = '获取 TTS 模型列表';
    alert('获取 TTS 模型失败：' + e.message);
  } finally {
    btn.disabled = false;
  }
});

// ── Output Type toggle ──
document.querySelectorAll('input[name="outputType"]').forEach(r => {
  r.addEventListener('change', () => {
    const otype = document.querySelector('input[name="outputType"]:checked').value;
    const isPodcast = otype === 'podcast';
    // Toggle skill section visibility
    skillSection.style.display = isPodcast ? 'none' : '';
    // Toggle voice layout
    document.getElementById('voiceStandard').style.display = isPodcast ? 'none' : '';
    document.getElementById('voicePodcast').style.display  = isPodcast ? '' : 'none';
  });
});

// ── File Selection ──
uploadZone.addEventListener('click', () => fileInput.click());
fileInput.addEventListener('change', e => { if (e.target.files.length) setFile(e.target.files[0]); });

uploadZone.addEventListener('dragover', e => { e.preventDefault(); uploadZone.classList.add('drag-over'); });
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('drag-over'));
uploadZone.addEventListener('drop', e => {
  e.preventDefault();
  uploadZone.classList.remove('drag-over');
  const f = e.dataTransfer.files[0];
  if (f) setFile(f);
});

function setFile(f) {
  const allowed = ['.epub','.pdf','.txt','.md','.markdown','.docx'];
  const ext = f.name.slice(f.name.lastIndexOf('.')).toLowerCase();
  if (!allowed.includes(ext)) { showError(`不支持的格式 "${ext}"，请上传 ${allowed.join(' / ')}`); return; }
  selectedFile = f;
  fileName.textContent = f.name;
  fileSize.textContent = fmtBytes(f.size);
  uploadZone.style.display = 'none';
  fileInfo.style.display   = 'flex';
  generateBtn.disabled     = false;
  generateBtn.textContent  = '开始生成';
  // Trigger parse-preview
  _previewFile(f);
}

async function _previewFile(f) {
  // Show skeleton immediately while fetching
  metaCard.style.display = '';
  metaCard.querySelectorAll('.meta-value').forEach(el => {
    el.classList.add('skeleton');
    el.textContent = '—';
  });
  try {
    const fd = new FormData();
    fd.append('file', f);
    const r = await fetch('/api/parse-preview', { method: 'POST', body: fd });
    metaCard.querySelectorAll('.meta-value').forEach(el => el.classList.remove('skeleton'));
    if (!r.ok) return;
    const d = await r.json();
    if (d.error) return;

    // Build author string: [国籍]原作者 / 译者
    let authorStr = d.author || '—';
    if (d.author_nationality && !authorStr.startsWith('[')) {
      authorStr = `[${d.author_nationality}] ${authorStr}`;
    }

    document.getElementById('metaTitle').textContent     = d.title      || '—';
    document.getElementById('metaAuthor').textContent    = authorStr;
    document.getElementById('metaWords').textContent     = d.word_count ? d.word_count.toLocaleString() + ' 字' : '—';
    document.getElementById('metaChapters').textContent  = d.chapter_count ? d.chapter_count + ' 章' : '—';
    document.getElementById('metaPublisher').textContent = d.publisher   || '—';
    document.getElementById('metaPubDate').textContent   = d.pub_date    || '—';
  } catch {
    metaCard.querySelectorAll('.meta-value').forEach(el => el.classList.remove('skeleton'));
  }
}

removeFile.addEventListener('click', resetAll);
function fmtBytes(b) {
  if (b < 1024) return b + ' B';
  if (b < 1048576) return (b/1024).toFixed(1) + ' KB';
  return (b/1048576).toFixed(1) + ' MB';
}

// ── Depth Toggle ──
document.querySelectorAll('input[name="depth"]').forEach(r => {
  r.addEventListener('change', () => {
    const depthVal = document.querySelector('input[name="depth"]:checked')?.value;
    durationCustom.classList.toggle('visible', depthVal === 'custom');
    // deep_chapters: hide skill section only (output options remain visible)
    const isDeepChapters = depthVal === 'deep_chapters';
    if (skillSection) skillSection.style.display = isDeepChapters ? 'none' : '';
  });
});

// ── Generate ──
generateBtn.addEventListener('click', startGenerate);
cancelBtn.addEventListener('click', cancelJob);

async function startGenerate() {
  if (!selectedFile) return;
  generateBtn.disabled = true;
  _typewriter(generateBtn, '正在启动…');
  cancelBtn.style.display = '';
  hideAll();
  showProgress();
  startTimer();

  const depth = document.querySelector('input[name="depth"]:checked')?.value || 'standard';
  const isDeepChapters = depth === 'deep_chapters';
  const selectedOtype = document.querySelector('input[name="outputType"]:checked')?.value || 'audio';
  // deep_chapters always triggers per-chapter pipeline regardless of output type selection
  const otype = isDeepChapters ? 'deep_chapters' : selectedOtype;
  const isPodcast = otype === 'podcast';
  window._currentOutputType = otype;

  const formData = new FormData();
  formData.append('file', selectedFile);
  formData.append('llm_base_url',  document.getElementById('llmBaseUrl').value);
  formData.append('llm_model',     getModelValue());
  formData.append('llm_api_key',   document.getElementById('llmApiKey').value);
  formData.append('llm_protocol',  document.querySelector('input[name="llmProtocol"]:checked').value);
  formData.append('skill',         document.querySelector('input[name="skill"]:checked')?.value || 'auto');
  formData.append('depth',         document.querySelector('input[name="depth"]:checked').value);
  formData.append('duration_minutes', document.getElementById('durationMinutes').value);
  formData.append('output_format', document.querySelector('input[name="outputFormat"]:checked').value);
  formData.append('output_type',   otype);

  if (isPodcast) {
    formData.append('tts_voice',   document.getElementById('ttsVoiceA').value);
    formData.append('tts_voice_b', document.getElementById('ttsVoiceB').value);
  } else {
    formData.append('tts_voice', document.getElementById('ttsVoice').value);
  }

  let jobId;
  try {
    const resp = await fetch('/api/generate', { method: 'POST', body: formData });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      throw new Error(err.detail || resp.statusText);
    }
    jobId = (await resp.json()).job_id;
    currentJobId = jobId;
  } catch (e) {
    stopTimer();
    showError('提交失败: ' + e.message);
    return;
  }

  const evtSource = new EventSource(`/api/stream/${jobId}`);
  currentEvtSource = evtSource;

  evtSource.onmessage = e => {
    let event;
    try { event = JSON.parse(e.data); } catch { return; }
    handleEvent(event, jobId);
  };

  evtSource.onerror = () => {
    evtSource.close();
    if (progressSection.style.display !== 'none') {
      stopTimer();
      showError('连接中断，请刷新页面重试。如果任务仍在运行，可重新连接查看结果。');
    }
  };
}

async function cancelJob() {
  if (!currentJobId) return;
  cancelBtn.disabled = true;
  cancelBtn.textContent = '停止中…';
  try {
    await fetch(`/api/job/${currentJobId}/cancel`, { method: 'POST' });
  } catch {}
}

// ── Timer ──
function startTimer() {
  _timerStart = Date.now();
  _timerInterval = setInterval(() => {
    const elapsed = Math.floor((Date.now() - _timerStart) / 1000);
    const m = Math.floor(elapsed / 60), s = elapsed % 60;
    progressTimer.textContent = `${m}:${s.toString().padStart(2,'0')}`;
  }, 1000);
}
function stopTimer() {
  if (_timerInterval) { clearInterval(_timerInterval); _timerInterval = null; }
}

// ── Progress animation ──
let _animTimer = null, _animCurrent = 0, _animTarget = 0;
function _clearAnim() { if (_animTimer) { clearTimeout(_animTimer); _animTimer = null; } }

function setProgress(pct, detail) {
  _clearAnim();
  _animCurrent = pct;
  progressBar.style.width = pct + '%';
  progressPct.textContent = pct + '%';
  if (detail && progressDetail) progressDetail.textContent = detail;
}

function _animateToward(target) {
  _clearAnim(); _animTarget = target;
  function tick() {
    if (_animCurrent >= _animTarget) return;
    const gap = _animTarget - _animCurrent;
    _animCurrent += Math.max(0.02, gap * 0.01);
    if (_animCurrent > _animTarget) _animCurrent = _animTarget;
    progressBar.style.width = _animCurrent.toFixed(2) + '%';
    progressPct.textContent  = Math.round(_animCurrent) + '%';
    _animTimer = setTimeout(tick, 250);
  }
  tick();
}

// ── Pipeline events ──
const LAYERS       = ['parser','analyzer','router','script_gen','notes_gen','tts'];
const LAYER_LABELS = {
  parser:'解析', analyzer:'分析', router:'路由',
  script_gen:'生成', notes_gen:'笔记', tts:'合成',
};
const LAYER_PCT = { parser:0, analyzer:15, router:35, script_gen:40, notes_gen:70, tts:85 };
const LAYER_WIT = {
  parser:     '正在翻开书页，知识的边界正在展开…',
  analyzer:   '硅基生物正在凝视这本书的灵魂…',
  router:     '为这本书召唤最合适的解读精灵…',
  script_gen: '灵感如电流涌动，正在提笔挥毫…',
  notes_gen:  '思维导图正在生长，知识开始结晶…',
  tts:        '声波已集结待命，正在合成音频…',
};

function handleEvent(event, jobId) {
  if (event.type === 'progress') {
    const idx = LAYERS.indexOf(event.layer);
    if (idx === -1) return;
    LAYERS.slice(0, idx).forEach(l => setStepState(l, 'done'));

    if (event.status === 'start') {
      setStepState(event.layer, 'active');
      const startPct = LAYER_PCT[event.layer] ?? Math.round(idx / LAYERS.length * 100);
      const nextKey  = LAYERS[idx + 1];
      const endPct   = nextKey ? (LAYER_PCT[nextKey] ?? startPct + 15) : 95;
      const witText  = LAYER_WIT[event.layer] || `${LAYER_LABELS[event.layer] || event.layer}…`;
      setProgress(startPct, witText);
      _typewriter(generateBtn, witText);
      const stepDetailEl = document.getElementById(`step-detail-${event.layer}`);
      if (stepDetailEl) _typewriter(stepDetailEl, witText, 28);
      _animateToward(startPct + (endPct - startPct) * 0.8);
    } else if (event.status === 'done') {
      setStepState(event.layer, 'done');
      const pct = LAYER_PCT[event.layer] !== undefined ? LAYER_PCT[event.layer] + 12 : Math.round((idx + 1) / LAYERS.length * 100);
      // For deep_chapters tts events, show chapter progress without resetting step state
      const detail = event.detail || '';
      const stepDetailEl = document.getElementById(`step-detail-${event.layer}`);
      if (stepDetailEl && detail) stepDetailEl.textContent = detail;
      if (window._currentOutputType === 'deep_chapters' && event.layer === 'tts' && /第\d+章/.test(detail)) {
        setProgress(Math.min(pct, 97), detail);
      } else {
        setProgress(Math.min(pct, 97), detail);
      }
    } else if (event.status === 'skipped') {
      setStepState(event.layer, 'skipped');
    }

  } else if (event.type === 'done') {
    if (currentEvtSource) { currentEvtSource.close(); currentEvtSource = null; }
    stopTimer();
    cancelBtn.style.display = 'none';
    setProgress(100, '完成！');
    LAYERS.forEach(l => setStepState(l, 'done'));
    playSuccessSound();
    _bgNotify('BookVoice 生成完成 ✅', `耗时 ${Math.round((event.elapsed_sec||0)/60)} 分钟`);
    const elapsedSec = event.elapsed_sec || 0;
    setTimeout(() => showResult(event.audio_url, event.notes_url, jobId, elapsedSec, event.output_dir), 400);

  } else if (event.type === 'error') {
    if (currentEvtSource) { currentEvtSource.close(); currentEvtSource = null; }
    stopTimer();
    cancelBtn.style.display = 'none';
    playFailSound();
    _bgNotify('BookVoice 出错了 ⚠', event.message || '未知错误');
    showError(event.message || '未知错误');

  } else if (event.type === 'cancelled') {
    if (currentEvtSource) { currentEvtSource.close(); currentEvtSource = null; }
    stopTimer();
    cancelBtn.style.display = 'none';
    showError('任务已取消。');
  }
  // 'meta' events are internal — ignore in UI
}

function setStepState(layer, state) {
  const el = document.getElementById(`step-${layer}`);
  if (!el) return;
  el.classList.remove('active','done','skipped');
  if (state) el.classList.add(state);
}

// ── Show/Hide ──
function hideAll() {
  progressSection.style.display = 'none';
  errorSection.style.display    = 'none';
  resultSection.style.display   = 'none';
}

function showProgress() {
  hideAll();
  progressSection.style.display = 'block';
  _animCurrent = 0;
  setProgress(0, '准备中…');
  LAYERS.forEach(l => {
    setStepState(l, '');
    const d = document.getElementById(`step-detail-${l}`);
    if (d) d.textContent = '';
  });
}

function showError(msg) {
  stopTimer();
  generateBtn.disabled = false;
  generateBtn.textContent = '重新生成';
  cancelBtn.style.display = 'none';
  cancelBtn.disabled = false;
  cancelBtn.textContent = '⏹ 停止';
  progressSection.style.display = 'none';
  resultSection.style.display   = 'none';
  errorMessage.innerHTML = msg.replace(/\n/g, '<br>');
  errorSection.style.display = 'block';
}

function showResult(audioUrl, notesUrl, jobId, elapsedSec, outputDir) {
  progressSection.style.display = 'none';
  errorSection.style.display    = 'none';

  const m = Math.floor(elapsedSec / 60), s = Math.round(elapsedSec % 60);
  resultElapsed.textContent = `耗时 ${m > 0 ? m + ' 分 ' : ''}${s} 秒`;

  // Audio output (keep player for in-browser listening, no download button)
  if (window._currentOutputType === 'deep_chapters') {
    audioOutput.style.display = 'none';
  } else if (audioUrl) {
    audioPlayer.src = audioUrl;
    audioOutput.style.display = '';
  } else {
    audioOutput.style.display = 'none';
  }

  // Notes output
  notesOutput.style.display = notesUrl ? '' : 'none';

  // Saved path info
  if (resultPathInfo) {
    const dirText = outputDir || '输出目录';
    const isDeepCh = window._currentOutputType === 'deep_chapters';
    const what = isDeepCh
      ? '概览 + 逐章音频'
      : (notesUrl && audioUrl ? '音频 · 笔记' : (notesUrl ? '笔记' : '音频'));
    resultPathInfo.textContent = `📁 ${what}已保存至：${dirText}`;
    resultPathInfo.style.display = '';
  }

  resultSection.style.display = 'block';
  generateBtn.disabled = false;
  generateBtn.textContent = '重新生成';
}

function resetAll() {
  if (currentEvtSource) { currentEvtSource.close(); currentEvtSource = null; }
  _clearAnim();
  stopTimer();
  selectedFile    = null;
  fileInput.value = '';
  fileInfo.style.display    = 'none';
  metaCard.style.display    = 'none';
  uploadZone.style.display  = 'flex';
  generateBtn.disabled      = true;
  generateBtn.textContent   = '选择文件后开始生成';
  cancelBtn.style.display   = 'none';
  cancelBtn.disabled        = false;
  cancelBtn.textContent     = '⏹ 停止';
  hideAll();
}

errorReset.addEventListener('click', resetAll);
resultReset.addEventListener('click', resetAll);

// ── Book Visual Signature ──
function _bookSignature(title, size = 28) {
  let seed = [...(title || 'book')].reduce((a, c) => (a * 31 + c.charCodeAt(0)) | 0, 1);
  function rand() { seed = (seed * 1664525 + 1013904223) | 0; return (seed >>> 0) / 0xffffffff; }

  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');

  // Background hue from title hash
  const hue = Math.round(rand() * 360);
  ctx.fillStyle = `hsl(${hue},45%,18%)`;
  ctx.fillRect(0, 0, size, size);

  // 4×4 mirrored grid
  const cell = size / 4;
  for (let row = 0; row < 4; row++) {
    for (let col = 0; col < 2; col++) {
      if (rand() > 0.42) {
        const lightness = 55 + Math.round(rand() * 25);
        ctx.fillStyle = `hsl(${hue},60%,${lightness}%)`;
        ctx.fillRect(col * cell, row * cell, cell, cell);
        ctx.fillRect((3 - col) * cell, row * cell, cell, cell);
      }
    }
  }
  return canvas;
}

// ── History ──
async function loadHistory() {
  try {
    const r = await fetch('/api/history');
    const data = await r.json();
    renderHistory(data.entries || []);
  } catch {
    renderHistory([]);
  }
}

function renderHistory(entries) {
  const count = document.getElementById('historyCount');
  const list  = document.getElementById('historyList');
  const done  = entries.filter(e => e.status === 'done');
  count.textContent = done.length + ' 条';

  if (done.length === 0) {
    list.innerHTML = '<div class="history-empty">暂无记录</div>';
    return;
  }

  list.innerHTML = '';
  done.forEach(e => {
    const bookName = e.book_title || e.filename || e.book_slug || e.id;
    const timeStr = e.timestamp ? new Date(e.timestamp).toLocaleString('zh-CN') : '';
    const dur = e.elapsed_sec ? (e.elapsed_sec >= 60
      ? `${Math.floor(e.elapsed_sec/60)}分${Math.round(e.elapsed_sec%60)}秒`
      : `${Math.round(e.elapsed_sec)}秒`) : '';
    const otype = { audio:'音频', notes:'笔记', both:'音频+笔记', podcast:'播客', deep_chapters:'逐章精读' }[e.output_type] || '';
    const actions = [];
    if (e.audio_url) actions.push(`<a href="${e.audio_url}" target="_blank" title="播放/下载音频">🎵 音频</a>`);
    if (e.notes_url) actions.push(`<a href="${e.notes_url}" title="下载笔记">📄 笔记</a>`);
    actions.push(`<button onclick="deleteHistory('${e.id}')" title="删除此记录">✕</button>`);

    const item = document.createElement('div');
    item.className = 'history-item';
    item.dataset.id = e.id;

    const sig = _bookSignature(bookName);
    sig.className = 'history-signature';
    sig.title = bookName;
    item.appendChild(sig);

    item.insertAdjacentHTML('beforeend', `
      <div class="history-item-info">
        <div class="history-item-name">${bookName}</div>
        <div class="history-item-meta">${timeStr}${dur ? ' · ' + dur : ''}${otype ? ' · ' + otype : ''}</div>
      </div>
      <div class="history-item-actions">${actions.join('')}</div>
    `);
    list.appendChild(item);
  });
}

async function deleteHistory(id) {
  await fetch(`/api/history/${id}`, { method: 'DELETE' });
  loadHistory();
}

document.getElementById('clearHistory').addEventListener('click', async () => {
  if (!confirm('确定清空所有历史记录？')) return;
  await fetch('/api/history', { method: 'DELETE' });
  loadHistory();
});

// Toggle history panel
document.getElementById('historyToggle').addEventListener('click', () => {
  const body    = document.getElementById('historyBody');
  const chevron = document.getElementById('historyChevron');
  const open = body.style.display === 'none' || body.style.display === '';
  body.style.display    = open ? 'block' : 'none';
  chevron.classList.toggle('open', open);
  if (open) loadHistory();
});

loadHistory(); // Load count on startup
_initSoundToggle();
_requestNotifPermission();
