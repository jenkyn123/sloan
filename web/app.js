/* 课拍智记 —— 前端逻辑（原生 JS，无构建步骤） */

const state = {
  courses: [],
  weekOffset: 0,
  cardIndex: 0,
  cards: [],
  flipped: false,
  pendingFile: null,
};

const CAT_LABEL = { knowledge: '知识点', homework: '作业', quiz: '测验', exam: '考试' };
const KIND_LABEL = { homework: '作业', quiz: '测验', exam: '考试' };
const WEEK_CN = ['一', '二', '三', '四', '五', '六', '日'];

/* ------------------------------ 工具 ------------------------------ */

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch (e) { /* ignore */ }
    throw new Error(msg);
  }
  const ct = res.headers.get('content-type') || '';
  return ct.includes('application/json') ? res.json() : res.text();
}

let toastTimer = null;
function toast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2200);
}

function fmtDate(iso) {
  if (!iso) return '未定';
  const [y, m, d] = iso.split('-').map(Number);
  return `${m}月${d}日`;
}

function dayDiff(iso) {
  if (!iso) return null;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const target = new Date(iso + 'T00:00:00');
  return Math.round((target - today) / 86400000);
}

function dueClass(iso, done) {
  if (done) return '';
  const d = dayDiff(iso);
  if (d === null) return '';
  if (d < 0) return 'overdue';
  if (d === 0) return 'today';
  if (d <= 3) return 'soon';
  return '';
}

function dueText(iso, done) {
  if (!iso) return '无截止日期';
  const d = dayDiff(iso);
  if (done) return fmtDate(iso);
  if (d < 0) return `已逾期 ${-d} 天`;
  if (d === 0) return '今天截止';
  if (d === 1) return '明天截止';
  if (d <= 3) return `${d} 天后截止`;
  return fmtDate(iso);
}

function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/* ------------------------------ 初始化 ------------------------------ */

document.addEventListener('DOMContentLoaded', async () => {
  bindTabs();
  bindUpload();
  bindWeekNav();
  bindCardActions();

  const d = new Date();
  document.getElementById('todayLabel').textContent =
    `${d.getMonth() + 1}月${d.getDate()}日 周${WEEK_CN[(d.getDay() + 6) % 7]}`;

  try {
    const h = await api('/api/health');
    const badge = document.getElementById('engineBadge');
    if (h.ocr_engine === 'paddle') {
      badge.textContent = 'PaddleOCR 本地识别';
      badge.className = 'badge badge-ok';
    } else {
      badge.textContent = '演示引擎 mock';
      badge.className = 'badge badge-warn';
      badge.title = '当前为内置样例识别，设置 OCR_ENGINE=paddle 可启用真实识别';
    }
  } catch (e) { /* 后端未就绪时静默 */ }

  await loadCourses();
  await loadOverview();
});

function bindTabs() {
  document.querySelectorAll('.tab').forEach(btn => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });
  // 支持 #notes / #schedule 这类深链，方便直接分享某个页面
  const hash = (location.hash || '').replace('#', '');
  if (hash) switchView(hash, false);

  // 浏览器前进/后退也要跟着切换
  window.addEventListener('hashchange', () => {
    const h = (location.hash || '').replace('#', '');
    if (h) switchView(h, false);
  });
}

function switchView(name, push = true) {
  const btn = document.querySelector(`.tab[data-view="${name}"]`);
  if (!btn) return;
  document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('view-' + name).classList.add('active');
  if (push && location.hash !== '#' + name) {
    history.replaceState(null, '', '#' + name);
  }
  if (name === 'notes') loadNotes();
  if (name === 'schedule') loadSchedule();
  if (name === 'todos') loadTodos();
  if (name === 'cards') loadCards();
  if (name === 'capture') loadOverview();
}

function bindWeekNav() {
  document.getElementById('prevWeek').onclick = () => {
    state.weekOffset -= 1; loadSchedule();
  };
  document.getElementById('nextWeek').onclick = () => {
    state.weekOffset += 1; loadSchedule();
  };
}

/* ------------------------------ 概览 ------------------------------ */

async function loadOverview() {
  const ov = await api('/api/overview');
  const el = document.getElementById('overview');
  const courseNames = ov.courses_today.length
    ? ov.courses_today.map(c => `${c.name}（${c.start_period}-${c.end_period}节）`).join('、')
    : '今天没有课';

  el.innerHTML = `
    <div class="ov-item primary">
      <div class="ov-num">${ov.courses_today.length}</div>
      <div class="ov-label">今日课程</div>
    </div>
    <div class="ov-item ${ov.overdue.length ? 'danger' : 'ok'}">
      <div class="ov-num">${ov.overdue.length}</div>
      <div class="ov-label">已逾期</div>
    </div>
    <div class="ov-item ${ov.due_today.length ? 'warn' : ''}">
      <div class="ov-num">${ov.due_today.length}</div>
      <div class="ov-label">今天截止</div>
    </div>
    <div class="ov-item">
      <div class="ov-num">${ov.stats.cards_due}</div>
      <div class="ov-label">待复习卡片</div>
    </div>
    <div class="ov-item" style="grid-column: 1 / -1;">
      <div class="ov-label" style="margin:0 0 4px;">今天的课</div>
      <div style="font-size:13px;font-weight:550;line-height:1.6;">${esc(courseNames)}</div>
    </div>`;
}

/* ------------------------------ 课程 ------------------------------ */

async function loadCourses() {
  state.courses = await api('/api/courses');
  const sel = document.getElementById('coursePick');
  sel.innerHTML = '<option value="">自动匹配</option>' +
    state.courses.map(c =>
      `<option value="${c.id}">${esc(c.name)} · 周${WEEK_CN[c.weekday - 1]}</option>`
    ).join('');
}

/* ------------------------------ 上传与识别 ------------------------------ */

function bindUpload() {
  const dz = document.getElementById('dropzone');
  const input = document.getElementById('fileInput');

  dz.addEventListener('click', () => input.click());

  ['dragenter', 'dragover'].forEach(ev =>
    dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('drag'); })
  );
  ['dragleave', 'drop'].forEach(ev =>
    dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('drag'); })
  );
  dz.addEventListener('drop', e => {
    const f = e.dataTransfer.files[0];
    if (f) setPending(f);
  });

  input.addEventListener('change', () => {
    if (input.files[0]) setPending(input.files[0]);
  });

  document.getElementById('btnRecognize').onclick = runRecognize;
}

function setPending(file) {
  state.pendingFile = file;
  const url = URL.createObjectURL(file);
  document.getElementById('preview').src = url;
  document.getElementById('previewWrap').hidden = false;
  document.getElementById('coursePickRow').hidden = false;
  document.getElementById('result').hidden = true;

  const dz = document.getElementById('dropzone');
  dz.classList.add('compact');
  dz.querySelector('.dz-title').textContent = '重新选择照片';
}

async function runRecognize() {
  if (!state.pendingFile) return toast('请先选择一张照片');
  const btn = document.getElementById('btnRecognize');
  btn.disabled = true;
  btn.textContent = '识别中…';

  const fd = new FormData();
  fd.append('file', state.pendingFile);
  const cid = document.getElementById('coursePick').value;
  const qs = cid ? `?course_id=${cid}` : '';

  try {
    const data = await api('/api/notes/upload' + qs, { method: 'POST', body: fd });
    renderResult(data);
    await loadOverview();
    toast('识别完成，已归档到笔记');
  } catch (e) {
    toast('识别失败：' + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = '开始识别';
  }
}

function renderResult(data) {
  const box = document.getElementById('result');
  const ocr = data.ocr;
  const course = data.course;
  const reasonMap = {
    manual: '手动指定',
    time_slot: '按拍摄时间匹配到课时',
    weekday_only: '当天仅一门课',
    ambiguous: '当天多门课，未自动匹配',
    no_course_today: '今天没有课',
  };

  const catChips = Object.entries(data.category_counts)
    .filter(([, v]) => v > 0)
    .map(([k, v]) => `<span class="chip ${k}">${CAT_LABEL[k]} ${v} 条</span>`)
    .join('');

  const cands = data.candidates.map((c, i) => `
    <div class="cand">
      <input type="checkbox" id="cand-${i}" checked
             data-title="${esc(c.title)}" data-kind="${c.kind}"
             data-raw="${esc(c.due_raw)}" data-conf="${c.confidence}">
      <div class="cand-body">
        <label class="cand-title" for="cand-${i}">${esc(c.title)}</label>
        <div class="cand-meta">
          <span class="chip ${c.kind}">${KIND_LABEL[c.kind]}</span>
          <input type="date" class="cand-date" data-idx="${i}" value="${c.due_date || ''}">
          ${c.due_raw ? `<span class="cand-raw">原文「${esc(c.due_raw)}」</span>` : '<span class="cand-raw">未识别到时间，请手动填</span>'}
          <span class="cand-raw">置信度 ${Math.round(c.confidence * 100)}%</span>
        </div>
      </div>
    </div>`).join('');

  const cards = data.card_suggestions.map((c, i) => `
    <div class="cand">
      <input type="checkbox" id="card-${i}" checked
             data-front="${esc(c.front)}" data-back="${esc(c.back)}">
      <div class="cand-body">
        <label class="cand-title" for="card-${i}">${esc(c.front)}</label>
        <div class="cand-meta"><span class="cand-raw">${esc(c.back)}</span></div>
      </div>
    </div>`).join('');

  box.innerHTML = `
    <div class="result-block">
      <h3>
        识别结果
        <span class="chip engine">${ocr.engine} · ${ocr.elapsed_ms}ms</span>
        <span class="chip">${data.blocks.length} 个结构化条目</span>
      </h3>
      ${ocr.warning ? `<div class="notice">${esc(ocr.warning)}</div>` : ''}
      <div class="ocr-text">${esc(ocr.text) || '（未识别到文字）'}</div>
    </div>

    <div class="result-block">
      <h3>分类与归档</h3>
      <div class="chips" style="margin-bottom:10px;">${catChips || '<span class="chip">暂无分类结果</span>'}</div>
      <div style="font-size:12.5px;color:var(--text-2);">
        归档课程：<b style="color:var(--text)">${course ? esc(course.name) : '未归档'}</b>
        <span style="color:var(--text-3)">（${reasonMap[data.match_reason] || data.match_reason}）</span>
      </div>
    </div>

    <div class="result-block">
      <h3>候选待办 <span class="chip">${data.candidates.length} 条 · 确认后入库</span></h3>
      ${cands || '<div class="empty" style="padding:16px 0;">这段文字里没有识别到作业/测验/考试信息</div>'}
      ${data.candidates.length ? '<div style="margin-top:12px;"><button class="btn btn-primary btn-sm" id="btnSaveTodos">确认生成待办</button></div>' : ''}
    </div>

    ${data.card_suggestions.length ? `
    <div class="result-block">
      <h3>复习卡片建议 <span class="chip">${data.card_suggestions.length} 张</span></h3>
      ${cards}
      <div style="margin-top:12px;"><button class="btn btn-ghost btn-sm" id="btnSaveCards">加入卡片盒</button></div>
    </div>` : ''}
  `;
  box.hidden = false;

  const saveBtn = document.getElementById('btnSaveTodos');
  if (saveBtn) saveBtn.onclick = () => saveTodos(data);
  const cardBtn = document.getElementById('btnSaveCards');
  if (cardBtn) cardBtn.onclick = () => saveCards(data);

  box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

async function saveTodos(data) {
  const items = [];
  document.querySelectorAll('.cand input[type="checkbox"]').forEach(cb => {
    if (!cb.id.startsWith('cand-') || !cb.checked) return;
    const idx = cb.id.split('-')[1];
    const dateInput = document.querySelector(`.cand-date[data-idx="${idx}"]`);
    items.push({
      title: cb.dataset.title,
      kind: cb.dataset.kind,
      due_raw: cb.dataset.raw,
      due_date: dateInput && dateInput.value ? dateInput.value : null,
      course_id: data.course ? data.course.id : null,
      note_id: data.note ? data.note.id : null,
      remind_days: 2,
    });
  });
  if (!items.length) return toast('没有勾选任何待办');
  await api('/api/todos/bulk', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(items),
  });
  toast(`已生成 ${items.length} 条待办`);
  await loadOverview();
}

async function saveCards(data) {
  const items = [];
  document.querySelectorAll('.cand input[type="checkbox"]').forEach(cb => {
    if (!cb.id.startsWith('card-') || !cb.checked) return;
    items.push({
      front: cb.dataset.front,
      back: cb.dataset.back,
      note_id: data.note ? data.note.id : null,
      course_id: data.course ? data.course.id : null,
    });
  });
  if (!items.length) return toast('没有勾选卡片');
  await api('/api/cards/bulk', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(items),
  });
  toast(`已加入 ${items.length} 张卡片`);
}

/* ------------------------------ 笔记 ------------------------------ */

async function loadNotes() {
  const notes = await api('/api/notes');
  const el = document.getElementById('notesList');
  if (!notes.length) {
    el.innerHTML = '<div class="empty">还没有笔记<br>去「拍照」上传一张课堂照片试试</div>';
    return;
  }
  el.innerHTML = notes.map(n => `
    <div class="note" data-id="${n.id}">
      <div class="note-top">
        <span class="dot" style="background:${n.course_color || '#c7ccd6'}"></span>
        <span class="note-title">${esc(n.title)}</span>
        <span class="chip ${n.category}">${CAT_LABEL[n.category] || '知识点'}</span>
        <span class="chip">${n.course_name ? esc(n.course_name) : '待归档'}</span>
      </div>
      <div class="note-meta">${fmtDate(n.session_date)}${n.period ? ` · 第${n.period}节起` : ''} · ${(n.raw_text || '').length} 字</div>
      <div class="note-body">${esc(n.raw_text)}</div>
      <span class="note-toggle">展开 / 收起</span>
    </div>`).join('');

  el.querySelectorAll('.note-toggle').forEach(t => {
    t.onclick = () => t.closest('.note').classList.toggle('expanded');
  });
}

/* ------------------------------ 日程 ------------------------------ */

async function loadSchedule() {
  const s = await api('/api/schedule?week_offset=' + state.weekOffset);
  document.getElementById('weekLabel').textContent =
    `${state.weekOffset === 0 ? '本周' : `第 ${s.week_no} 周`} · ${fmtDate(s.monday)}起`;

  document.getElementById('weekGrid').innerHTML = s.days.map(d => {
    const slots = d.courses.map(c => `
      <div class="slot" style="background:${c.color}" title="${esc(c.name)} ${esc(c.location)}">
        <span class="slot-name">${esc(c.name)}</span>
        <small>${c.start_period}-${c.end_period}节</small>
        <small>${esc(c.location)}</small>
      </div>`).join('');
    const dues = d.todos.map(t => `
      <div class="due-mini ${t.kind}">${esc(t.title.slice(0, 14))}</div>`).join('');
    return `
      <div class="day-col ${d.is_today ? 'is-today' : ''}">
        <div class="day-head">周${WEEK_CN[d.weekday - 1]}<b>${d.date.slice(8)}</b></div>
        ${slots}${dues}
      </div>`;
  }).join('');
}

/* ------------------------------ 待办 ------------------------------ */

async function loadTodos() {
  const showDone = document.getElementById('showDone').checked;
  const todos = await api('/api/todos?include_done=' + showDone);
  const el = document.getElementById('todosList');

  if (!todos.length) {
    el.innerHTML = '<div class="empty">没有待办<br>拍照识别后会自动抽取作业与考试时间</div>';
    return;
  }

  el.innerHTML = todos.map(t => {
    const cls = dueClass(t.due_date, t.done);
    return `
      <div class="todo ${cls} ${t.done ? 'done' : ''}" data-id="${t.id}">
        <input type="checkbox" ${t.done ? 'checked' : ''} class="todo-check">
        <div class="todo-body">
          <div class="todo-title">${esc(t.title)}</div>
          <div class="todo-meta">
            <span class="chip ${t.kind}">${KIND_LABEL[t.kind] || '作业'}</span>
            ${t.course_name ? `<span>${esc(t.course_name)}</span>` : ''}
            <span class="due-tag ${cls}">${dueText(t.due_date, t.done)}</span>
            ${t.due_raw ? `<span style="color:var(--text-3)">原文「${esc(t.due_raw)}」</span>` : ''}
          </div>
        </div>
        <button class="icon-btn" title="删除">×</button>
      </div>`;
  }).join('');

  el.querySelectorAll('.todo').forEach(row => {
    const id = row.dataset.id;
    row.querySelector('.todo-check').onchange = async (e) => {
      await api(`/api/todos/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ done: e.target.checked ? 1 : 0 }),
      });
      await loadTodos();
      await loadOverview();
    };
    row.querySelector('.icon-btn').onclick = async () => {
      await api(`/api/todos/${id}`, { method: 'DELETE' });
      await loadTodos();
      await loadOverview();
    };
  });
}

document.addEventListener('change', e => {
  if (e.target.id === 'showDone') loadTodos();
});

/* ------------------------------ 卡片 ------------------------------ */

async function loadCards() {
  state.cards = await api('/api/cards');
  state.cardIndex = 0;
  state.flipped = false;
  renderCard();
}

function renderCard() {
  const stage = document.getElementById('cardStage');
  const actions = document.getElementById('cardActions');

  if (!state.cards.length) {
    stage.innerHTML = '<div class="empty">卡片盒是空的<br>识别课堂照片时会自动建议知识点卡片</div>';
    actions.hidden = true;
    return;
  }
  if (state.cardIndex >= state.cards.length) state.cardIndex = 0;

  const c = state.cards[state.cardIndex];
  stage.innerHTML = `
    <div class="flashcard" id="flashcard">
      <div>
        <div class="face-tag">${state.flipped ? '答案' : '问题'} · ${state.cardIndex + 1}/${state.cards.length}
          ${c.course_name ? ' · ' + esc(c.course_name) : ''}</div>
        <div class="${state.flipped ? 'a' : 'q'}">
          ${esc(state.flipped ? c.back : c.front)}
        </div>
      </div>
    </div>`;
  document.getElementById('flashcard').onclick = () => {
    state.flipped = !state.flipped;
    renderCard();
  };
  actions.hidden = !state.flipped;
}

function bindCardActions() {
  document.getElementById('btnGood').onclick = () => review('good');
  document.getElementById('btnAgain').onclick = () => review('again');
}

async function review(quality) {
  const c = state.cards[state.cardIndex];
  if (!c) return;
  await api(`/api/cards/${c.id}/review?quality=${quality}`, { method: 'POST' });
  toast(quality === 'good' ? '记住了，间隔拉长' : '放回第一盒，明天再见');
  state.cardIndex += 1;
  state.flipped = false;
  renderCard();
}
