/* ═══════════════════════════════════════════════════════
   Planuvalnyk  v2.1 – by Oleksii Horbachevskyi

   NEW: archive collections, move tasks between collections,
        due dates, completion timestamps, "Due today" widget
═══════════════════════════════════════════════════════ */

'use strict';

const EMOJIS = ['📋','📝','📌','🎯','💡','🔖','🗂','📂','🏠','💼','🎨','🎵','📚','🛒','✈️','💪','🌱','⭐','🔥','💎','🚀','🌙','☀️','🌈','💼','🎓','🍎','🐾','🎮','🧠'];
const PALETTE = ['#7c6af7','#6aafff','#34d399','#fbbf24','#fb923c','#f472b6','#f87171','#a78bfa','#60a5fa','#22d3ee','#e879f9','#84cc16'];
const TEXT_COLORS_DARK  = ['default','#f0f0fa','#7c6af7','#6aafff','#34d399','#fbbf24','#fb923c','#f472b6','#f87171','#a0a0bd'];
const TEXT_COLORS_LIGHT = ['default','#14141c','#7c6af7','#3b82f6','#10b981','#d97706','#ea580c','#db2777','#dc2626','#6b7280'];
const BG_COLORS_DARK    = ['none','#1c1c26','#1e2a1e','#2a1e1e','#1e2430','#2a2518','#241e2c','#1f2937'];
const BG_COLORS_LIGHT   = ['none','#f5f5f9','#e7f7e7','#fde8e8','#e6f0fb','#fff4e0','#f5e8fb','#f0f4f8'];
const FONT_MAP = {
  'inter':   'font-inter',
  'grotesk': 'font-grotesk',
  'serif':   'font-serif',
  'display': 'font-display',
  'mono':    'font-mono',
};

// ── State ────────────────────────────────────────────────
const state = {
  collections:      [],   // active collections
  archivedCache:    [],   // archived, loaded on demand
  showArchived:     false,
  activeId:         null,
  items:            [],
  dueTodayItems:    [],
  // ?? — налаштування зі старої назви (oholex.*), поки нових ще немає
  dueExpanded:      (localStorage.getItem('planuvalnyk.dueExpanded') ?? localStorage.getItem('oholex.dueExpanded')) === '1',
  theme:            localStorage.getItem('planuvalnyk.theme') || localStorage.getItem('oholex.theme') || 'dark',
  loadingItemsToken: 0,
  rec: { active: false, itemId: null, recorder: null, stream: null },
  newCol:  { emoji: EMOJIS[0], color: PALETTE[0], type: 'tasks' },
  style:   { item: null, draft: defaultStyle() },
  moveItemId: null,
  allTags:    [],         // [{tag, count}] — для підказок і фільтра
  tagEditFor: null,       // id елемента, у якого відкрите поле «+ tag»
  search:     { q: '', tag: '', status: 'all', token: 0, timer: null },
};

function defaultStyle() {
  return { font: 'inter', weight: '400', size: 14, italic: 'normal',
           textColor: 'default', bgColor: 'none', tagColor: 'none' };
}

// ── DOM helpers ──────────────────────────────────────────
const $  = (s, p = document) => p.querySelector(s);
const $$ = (s, p = document) => Array.from(p.querySelectorAll(s));
const h  = (tag, props = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const k in props) {
    if (k === 'class') el.className = props[k];
    else if (k === 'dataset') Object.assign(el.dataset, props[k]);
    else if (k === 'style' && typeof props[k] === 'object') Object.assign(el.style, props[k]);
    else if (k.startsWith('on')) el.addEventListener(k.slice(2).toLowerCase(), props[k]);
    else el[k] = props[k];
  }
  for (const kid of kids) {
    if (kid == null) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(kid));
  }
  return el;
};
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const autoH = ta => { ta.style.height = '0'; ta.style.height = ta.scrollHeight + 'px'; };

// ── Date helpers ─────────────────────────────────────────
function todayISO() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}
function formatDueLabel(iso) {
  if (!iso) return '';
  const today = todayISO();
  if (iso === today) return t('Today');
  const nowD = new Date();
  const tomorrow = new Date(nowD.getFullYear(), nowD.getMonth(), nowD.getDate() + 1);
  const isoTom = `${tomorrow.getFullYear()}-${String(tomorrow.getMonth()+1).padStart(2,'0')}-${String(tomorrow.getDate()).padStart(2,'0')}`;
  if (iso === isoTom) return t('Tomorrow');
  const date = new Date(iso + 'T00:00');
  return date.toLocaleDateString(LOCALE, { month: 'short', day: 'numeric' });
}
function dueUrgency(iso) {
  if (!iso) return null;
  const today = todayISO();
  if (iso < today)  return 'overdue';
  if (iso === today) return 'today';
  return null;
}
function formatCompletedAt(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const today = new Date();
  const isToday = d.toDateString() === today.toDateString();
  const time = d.toLocaleTimeString(LOCALE, { hour: '2-digit', minute: '2-digit' });
  if (isToday) return t('Today {time}', { time });
  const date = d.toLocaleDateString(LOCALE, { month: 'short', day: 'numeric' });
  return `${date} ${time}`;
}

// ── API ──────────────────────────────────────────────────
async function api(method, path, body, { signal } = {}) {
  const opts = { method, headers: {}, signal };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch('/api' + path, opts);
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  return res.status === 204 ? null : res.json();
}

// ── Toast ────────────────────────────────────────────────
function toast(msg, type = 'ok') {
  const icon = type === 'ok' ? '✓' : '✕';
  const el = h('div', { class: `toast ${type}` },
    h('span', { class: 'toast-icon' }, icon),
    h('span', null, msg)
  );
  $('#toast').appendChild(el);
  setTimeout(() => {
    el.style.transition = 'all .3s ease';
    el.style.opacity = '0';
    el.style.transform = 'translateX(40px)';
    setTimeout(() => el.remove(), 300);
  }, 2400);
}

// ── Modals ───────────────────────────────────────────────
function openModal(id)  { $('#' + id).classList.remove('hidden'); }
function closeModal(id) { $('#' + id).classList.add('hidden'); }

document.addEventListener('click', e => {
  if (e.target.matches('[data-close]') || e.target.closest('[data-close]')) {
    const modal = e.target.closest('[data-modal]');
    if (modal) closeModal(modal.id);
  } else if (e.target.classList.contains('modal-overlay')) {
    closeModal(e.target.id);
  }
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') $$('.modal-overlay:not(.hidden)').forEach(m => closeModal(m.id));
});

function confirmDialog(title, msg, okLabel = t('Delete'), destructive = true) {
  return new Promise(resolve => {
    $('#cf-title').textContent = title;
    $('#cf-msg').textContent   = msg;
    const okBtn = $('#cf-ok');
    okBtn.textContent = okLabel;
    okBtn.classList.toggle('btn-destructive', destructive);
    const cleanup = v => {
      okBtn.onclick = null; $('#cf-cancel').onclick = null;
      closeModal('m-confirm'); resolve(v);
    };
    okBtn.onclick = () => cleanup(true);
    $('#cf-cancel').onclick = () => cleanup(false);
    openModal('m-confirm');
  });
}

// ── Theme ────────────────────────────────────────────────
function applyTheme(t) {
  state.theme = t;
  document.documentElement.classList.toggle('light', t === 'light');
  localStorage.setItem('planuvalnyk.theme', t);
  $('.ico-sun').classList.toggle('hidden',  t === 'light');
  $('.ico-moon').classList.toggle('hidden', t === 'dark');
}
applyTheme(state.theme);
$('#btn-theme').onclick = () => applyTheme(state.theme === 'dark' ? 'light' : 'dark');

// ── Language ─────────────────────────────────────────────
applyI18n();
$('#btn-lang').textContent = LANG === 'uk' ? 'UA' : 'EN';
$('#btn-lang').onclick = () => setLang(LANG === 'uk' ? 'en' : 'uk');
fetch('/api/health').then(r => r.json()).then(j => { $('#app-version').textContent = `v${j.version} · 100% local`; }).catch(() => {});

// ╔══ COLLECTIONS ═════════════════════════════════════════╗

async function loadCollections() {
  try {
    const [active, dueList] = await Promise.all([
      api('GET', `/collections?archived=${state.showArchived}`),
      api('GET', '/items/due-today'),
    ]);
    if (state.showArchived) state.archivedCache = active;
    else                    state.collections   = active;
    state.dueTodayItems = dueList;
    renderSidebar();
    renderDueWidget();
  } catch (e) {
    console.error('loadCollections', e);
    toast(t('Could not load collections'), 'err');
  }
}

function renderSidebar() {
  const list = $('#col-list');
  const cols = state.showArchived ? state.archivedCache : state.collections;
  list.innerHTML = '';
  $('#section-title').textContent = t(state.showArchived ? 'Archived' : 'Collections');
  $('#btn-toggle-archived').classList.toggle('active', state.showArchived);

  if (cols.length === 0) {
    list.appendChild(h('div', {
      style: { padding: '20px 11px', fontSize: '12.5px', color: 'var(--text3)', textAlign: 'center' }
    }, t(state.showArchived ? 'No archived collections' : 'No collections yet')));
    return;
  }

  for (const col of cols) {
    const total = col.task_count || 0;
    const done  = col.done_count || 0;
    const due   = col.due_today_count || 0;
    let meta;
    if (col.type === 'notes')       meta = t('Notes');
    else if (total === 0)            meta = t('Empty');
    else                             meta = `${done}/${total}`;

    const badge = due > 0
      ? h('span', { class: 'col-item-badge overdue' }, String(due))
      : null;

    const el = h('div', {
      class: 'col-item' + (col.id === state.activeId ? ' active' : ''),
      dataset: { id: col.id },
      onclick: () => openCollection(col.id),
    },
      h('span', { class: 'col-item-icon' }, col.icon),
      h('div', { class: 'col-item-body' },
        h('div', { class: 'col-item-name' }, col.title),
        h('div', { class: 'col-item-meta' }, meta),
      ),
      badge,
    );
    list.appendChild(el);
  }
}

// ── Due today widget ─────────────────────────────────────
function renderDueWidget() {
  const widget = $('#due-today-widget');
  const items  = state.dueTodayItems;

  if (!items || items.length === 0) {
    widget.classList.add('hidden');
    return;
  }
  widget.classList.remove('hidden');

  const overdueCount = items.filter(i => i.urgency === 'overdue').length;
  widget.classList.toggle('overdue', overdueCount > 0);
  widget.classList.toggle('expanded', state.dueExpanded);

  const label = overdueCount > 0
    ? t(items.length === overdueCount ? 'Overdue' : 'Overdue + Today')
    : t('Due today');
  $('#due-count').textContent = String(items.length);
  $('.due-label').textContent = label;

  const listEl = $('#due-list');
  listEl.innerHTML = '';
  for (const it of items) {
    const isOverdue = it.urgency === 'overdue';
    const dateLbl = isOverdue ? t('Overdue · {date}', { date: formatDueLabel(it.due_date) }) : t('Today');
    listEl.appendChild(h('div', {
      class: 'due-item',
      onclick: () => {
        openCollection(it.collection_id);
        state.dueExpanded = false;
        localStorage.setItem('planuvalnyk.dueExpanded', '0');
        renderDueWidget();
      },
    },
      h('span', { class: 'due-item-icon' }, it.collection_icon || '📋'),
      h('div', { class: 'due-item-body' },
        h('div', { class: 'due-item-title' }, it.title || t('(Untitled)')),
        h('div', { class: 'due-item-meta' + (isOverdue ? ' overdue' : '') },
          `${it.collection_title} · ${dateLbl}`),
      ),
    ));
  }
}

$('#due-widget-toggle').onclick = () => {
  state.dueExpanded = !state.dueExpanded;
  localStorage.setItem('planuvalnyk.dueExpanded', state.dueExpanded ? '1' : '0');
  $('#due-today-widget').classList.toggle('expanded', state.dueExpanded);
};

// ── Toggle archived view ─────────────────────────────────
$('#btn-toggle-archived').onclick = async () => {
  state.showArchived = !state.showArchived;
  if (state.showArchived) {
    // fetch archived
    state.archivedCache = await api('GET', '/collections?archived=true');
    // leave activeId — but if it's not in archived, deselect
    if (!state.archivedCache.find(c => c.id === state.activeId)) {
      state.activeId = null;
      state.items = [];
      $('#col-view').classList.add('hidden');
      $('#empty-view').classList.remove('hidden');
    }
  } else {
    // returning to active view; also deselect if not in active
    if (!state.collections.find(c => c.id === state.activeId)) {
      state.activeId = null;
      state.items = [];
      $('#col-view').classList.add('hidden');
      $('#empty-view').classList.remove('hidden');
    }
  }
  renderSidebar();
};

// ── Open collection ──────────────────────────────────────
async function openCollection(id) {
  if (state.activeId === id) { if (isSearchOpen()) showView('col'); return; }

  // If we're currently viewing archived and this ID isn't in the visible list,
  // find it in either cache
  state.activeId = id;
  state.items = [];
  renderSidebar();

  const col = findCollection(id);
  if (!col) return;

  showView('col');
  renderCollectionHeader(col);
  await loadItems();
}

function findCollection(id) {
  return state.collections.find(c => c.id === id)
      || state.archivedCache.find(c => c.id === id);
}

function renderCollectionHeader(col) {
  $('#col-head-icon').textContent = col.icon;

  const meta = $('#col-head-meta');
  meta.innerHTML = '';
  meta.appendChild(h('span', null,
    t(col.type === 'tasks' ? 'Task list' :
      col.type === 'notes' ? 'Notes'     : 'Mixed (tasks + notes)')
  ));
  if (col.archived) {
    meta.appendChild(h('span', { class: 'archived-badge' }, t('📦 Archived')));
  }

  const titleEl = $('#col-head-title');
  titleEl.textContent = col.title;
  titleEl.dataset.collectionId = col.id;

  // Archive / Unarchive button label
  $('#archive-btn-text').textContent = t(col.archived ? 'Unarchive' : 'Archive');

  // add buttons
  const ab = $('#add-btns');
  ab.innerHTML = '';
  const addType = (label, type) => ab.appendChild(h('button', {
    class: 'btn-add',
    onclick: () => addItem(type),
  }, label));
  if (col.type !== 'notes') { addType(t('+ Task'), 'task'); addType(t('# Heading'), 'heading'); }
  if (col.type !== 'tasks') { addType(t('+ Note'), 'note'); }
}

// ── Items ────────────────────────────────────────────────
async function loadItems() {
  if (!state.activeId) return;
  const token = ++state.loadingItemsToken;
  try {
    const items = await api('GET', `/collections/${state.activeId}/items`);
    if (token !== state.loadingItemsToken) return;
    state.items = items;
    renderItems();
    renderProgress();
  } catch (e) {
    if (token === state.loadingItemsToken) {
      console.error('loadItems', e);
      toast(t('Could not load items'), 'err');
    }
  }
}

function renderItems() {
  const list = $('#items');
  list.innerHTML = '';
  if (state.items.length === 0) {
    list.appendChild(h('div', { class: 'items-empty' },
      t('No items yet — use the buttons above to add tasks or notes.')));
    return;
  }
  const frag = document.createDocumentFragment();
  for (const it of rootItems()) frag.appendChild(buildItem(it));
  list.appendChild(frag);
  bindDragDrop();
}

// ── Subtasks ─────────────────────────────────────────────
// A task may have any number of subtasks (any depth). A task can be completed only when all its subtasks
// are done; completing it with open subtasks asks to complete them too. Tab / Shift+Tab in a title nests /
// un-nests the task under the task above.
const childrenOf = id => state.items.filter(i => i.parent_id === id);
function descendantsOf(id) {
  const out = [];
  const walk = pid => { for (const c of childrenOf(pid)) { out.push(c); walk(c.id); } };
  walk(id);
  return out;
}
function rootItems() {
  const ids = new Set(state.items.map(i => i.id));
  return state.items.filter(i => !i.parent_id || !ids.has(i.parent_id));
}
const collapsed = new Set(JSON.parse(localStorage.getItem('planuvalnyk.collapsed') || '[]'));
function setCollapsed(id, on) {
  if (on) collapsed.add(id); else collapsed.delete(id);
  localStorage.setItem('planuvalnyk.collapsed', JSON.stringify([...collapsed]));
}
function rerenderCard(item) {
  const old = $(`.item[data-id="${item.id}"]`);
  if (old) { old.replaceWith(buildItem(item)); bindDragDrop(); }
}
function focusTitle(id) {
  $(`.item[data-id="${id}"] .item-title`)?.focus();
}

async function setParent(item, parentId) {
  const oldParent = state.items.find(i => i.id === item.parent_id);
  try {
    await api('PUT', `/items/${item.id}`, { parent_id: parentId || '' });
  } catch (e) {
    toast(t(String(e.message).includes('400') ? "Can't nest the task there" : 'Could not change nesting'), 'err');
    return;
  }
  item.parent_id = parentId || null;
  if (parentId) setCollapsed(parentId, false);
  if (!parentId && oldParent) {   // un-nested: place it right after its former parent's subtree
    state.items = state.items.filter(i => i !== item);
    const tail = [oldParent, ...descendantsOf(oldParent.id)].pop();
    state.items.splice(state.items.indexOf(tail) + 1, 0, item);
  }
  renderItems();
  await saveOrder();
  await loadItems();               // the server may have reopened parent tasks
  focusTitle(item.id);
}

function indentItem(item) {
  const siblings = item.parent_id ? childrenOf(item.parent_id) : rootItems();
  const prev = siblings.slice(0, siblings.indexOf(item)).reverse().find(s => s.type === 'task');
  if (!prev) { toast(t('No task above to nest under')); return; }
  setParent(item, prev.id);
}

function outdentItem(item) {
  if (!item.parent_id) return;
  const parent = state.items.find(i => i.id === item.parent_id);
  setParent(item, parent?.parent_id || null);
}

function renderProgress() {
  const col   = findCollection(state.activeId);
  const tasks = state.items.filter(i => i.type === 'task');
  const total = tasks.length;
  const done  = tasks.filter(i => i.done).length;
  const bar   = $('#progress-bar');
  if (!col || col.type === 'notes' || total === 0) {
    bar.classList.add('hidden');
    return;
  }
  bar.classList.remove('hidden');
  const pct = Math.round(done / total * 100);
  $('#progress-fill').style.width = pct + '%';
  $('#progress-text').textContent = `${done}/${total} · ${pct}%`;
}

function syncSidebarCounts() {
  const col = findCollection(state.activeId);
  if (!col) return;
  const tasks = state.items.filter(i => i.type === 'task');
  col.task_count = tasks.length;
  col.done_count = tasks.filter(i => i.done).length;
  col.due_today_count = tasks.filter(i => !i.done && i.due_date &&
    (i.due_date <= todayISO())).length;
  renderSidebar();
}

// ── Build item ───────────────────────────────────────────
function buildItem(item) {
  const style = parseStyle(item.item_style);
  const urg = item.type === 'task' && !item.done ? dueUrgency(item.due_date) : null;

  const card = h('div', {
    class: 'item'
      + (item.type === 'heading' ? ' heading-type' : '')
      + (item.type === 'note'    ? ' note-type'    : '')
      + (style.tagColor !== 'none' && style.tagColor ? ' has-tag' : '')
      + (urg === 'today'   ? ' due-today'   : '')
      + (urg === 'overdue' ? ' due-overdue' : ''),
    dataset: { id: item.id },
    draggable: true,
  });

  if (style.bgColor && style.bgColor !== 'none') card.style.background = style.bgColor;
  if (style.tagColor && style.tagColor !== 'none') card.style.borderLeftColor = style.tagColor;

  const row = h('div', { class: 'item-row' });
  row.appendChild(h('div', { class: 'item-drag' }, iconSVG('drag', 14)));

  let checkEl;
  if (item.type === 'task') {
    checkEl = h('div', {
      class: 'item-check' + (item.done ? ' done' : ''),
      onclick: () => toggleDone(item, checkEl, titleEl),
    }, iconSVG('check', 12));
    row.appendChild(checkEl);

    if (style.tagColor && style.tagColor !== 'none') {
      row.appendChild(h('span', {
        class: 'item-tag-dot',
        style: { background: style.tagColor }
      }));
    }
  }

  const body = h('div', { class: 'item-body' });

  const titleEl = h('textarea', {
    class: 'item-title' + (item.done ? ' done' : ''),
    value: item.title || '',
    rows:  1,
    placeholder: t(item.type === 'heading' ? 'Heading…'
              : item.type === 'note'    ? 'Note title…'
              :                            'New task…'),
    oninput: e => { autoH(e.target); scheduleSave(item, { title: e.target.value }); },
    onkeydown: e => {
      if (e.key === 'Enter' && !e.shiftKey && item.type === 'task') {
        e.preventDefault(); addItem('task', item.parent_id || null);
      }
      if (e.key === 'Tab' && item.type === 'task') {
        e.preventDefault();
        if (e.shiftKey) outdentItem(item); else indentItem(item);
      }
    },
  });
  applyTextStyle(titleEl, style);
  body.appendChild(titleEl);
  setTimeout(() => autoH(titleEl), 0);

  if (item.type !== 'heading') {
    const desc = h('div', {
      class: 'item-desc',
      contentEditable: 'true',
      dataset: { ph: t(item.type === 'note' ? 'Note content…' : 'Description…') },
      innerHTML: item.content || '',
      oninput: e => scheduleSave(item, { content: e.target.innerHTML }),
    });
    applyTextStyle(desc, style);
    body.appendChild(desc);
  }

  // ── task-specific meta row (due date + completion timestamp + tags) ──
  if (item.type === 'task') {
    body.appendChild(buildTaskMeta(item));
  } else if (item.type === 'note') {
    body.appendChild(h('div', { class: 'item-meta' }, ...buildTagChips(item)));
  }

  row.appendChild(body);

  // actions
  const actions = h('div', { class: 'item-actions' });
  if (item.type === 'task') {
    actions.appendChild(iconBtn(t('Add subtask'), 'subtask', () => addItem('task', item.id)));
  }
  if (item.type !== 'heading') {
    actions.appendChild(iconBtn(t('Format'), 'type', () => openStyleModal(item)));
    actions.appendChild(iconBtn(t('Move to…'), 'move', () => openMoveModal(item)));
    actions.appendChild(iconBtn(t('Attach file'), 'paperclip', () => fileInput.click()));
    const recBtn = iconBtn(t('Record audio'), 'mic', () => toggleRecording(item.id, recBtn));
    recBtn.dataset.recBtn = item.id;
    actions.appendChild(recBtn);
  }
  actions.appendChild(iconBtn(t('Delete'), 'trash', () => deleteItem(item), true));
  row.appendChild(actions);
  card.appendChild(row);

  let fileInput;
  if (item.type !== 'heading') {
    const { row: attRow, input } = buildAttsRow(item);
    fileInput = input;
    card.appendChild(attRow);
  }

  const kids = item.type === 'task' ? childrenOf(item.id) : [];
  if (kids.length) {
    const box = h('div', { class: 'subtasks' + (collapsed.has(item.id) ? ' hidden' : ''), dataset: { parent: item.id } });
    for (const k of kids) box.appendChild(buildItem(k));
    card.appendChild(box);
  }

  return card;
}

// ── Task meta row ────────────────────────────────────────
function buildTaskMeta(item) {
  const meta = h('div', { class: 'item-meta' });

  // Subtasks counter: done/total direct subtasks; click — hide / show them
  const kids = childrenOf(item.id);
  if (kids.length) {
    const doneKids = kids.filter(k => k.done).length;
    const isCollapsed = collapsed.has(item.id);
    meta.appendChild(h('button', {
      class: 'item-meta-chip subtask-count' + (doneKids === kids.length ? ' all-done' : ''),
      title: t(isCollapsed ? 'Show subtasks' : 'Hide subtasks'),
      onclick: () => { setCollapsed(item.id, !isCollapsed); rerenderCard(item); },
    }, iconSVG('subtask', 11), `${doneKids}/${kids.length}`, h('span', { class: 'chev' }, isCollapsed ? '▸' : '▾')));
  }

  // Due date chip
  const urg = !item.done ? dueUrgency(item.due_date) : null;
  const dueLabel = item.due_date ? formatDueLabel(item.due_date) : t('Add date');
  const dueChipClass = 'item-meta-chip'
    + (urg === 'today'   ? ' due-today'   : '')
    + (urg === 'overdue' ? ' due-overdue' : '');

  const dateInput = h('input', {
    type: 'date',
    class: 'item-date-input',
    style: {
      position: 'absolute',
      inset: '0',
      opacity: '0',
      cursor: 'pointer',
      width: '100%',
      height: '100%',
    },
    value: item.due_date || '',
    onchange: e => setDueDate(item, e.target.value || null),
  });

  const dueChip = h('label', {
    class: dueChipClass,
    title: t(item.due_date ? 'Change due date' : 'Set due date'),
    onclick: e => {
      // showPicker() gives instant native picker on Chromium
      try { dateInput.showPicker(); } catch {}
    },
  },
    iconSVG('calendar', 11),
    h('span', { class: 'due-date-text' }, dueLabel),
    dateInput,
  );
  dueChip.style.position = 'relative';
  meta.appendChild(dueChip);

  // Clear date button if set
  if (item.due_date) {
    meta.appendChild(h('button', {
      class: 'item-meta-chip',
      title: t('Remove due date'),
      style: { padding: '2px 6px' },
      onclick: () => setDueDate(item, null),
    }, iconSVG('x', 10)));
  }

  // Completion timestamp (read-only)
  if (item.done && item.completed_at) {
    meta.appendChild(h('span', { class: 'item-meta-chip completed' },
      iconSVG('check', 11),
      t('Completed · {when}', { when: formatCompletedAt(item.completed_at) })
    ));
  }

  for (const el of buildTagChips(item)) meta.appendChild(el);
  return meta;
}

async function setDueDate(item, value) {
  item.due_date = value;
  try {
    await api('PUT', `/items/${item.id}`, { due_date: value });
    // re-render just this card
    const oldCard = $(`.item[data-id="${item.id}"]`);
    if (oldCard) oldCard.replaceWith(buildItem(item));
    syncSidebarCounts();
    // refresh due widget
    loadDueToday();
    toast(value ? t('Due {date}', { date: formatDueLabel(value) }) : t('Due date removed'));
  } catch (e) {
    toast(t('Could not update date'), 'err');
  }
}

async function loadDueToday() {
  try {
    state.dueTodayItems = await api('GET', '/items/due-today');
    renderDueWidget();
  } catch {}
}

function iconBtn(title, icon, onClick, danger = false) {
  return h('button', {
    class: 'ico-btn-sm' + (danger ? ' danger' : ''),
    title,
    onclick: onClick,
  }, iconSVG(icon, 14));
}

function parseStyle(raw) {
  if (!raw) return defaultStyle();
  try { return { ...defaultStyle(), ...JSON.parse(raw) }; }
  catch { return defaultStyle(); }
}

function applyTextStyle(el, st) {
  for (const c of Array.from(el.classList)) {
    if (c.startsWith('font-')) el.classList.remove(c);
  }
  if (st.font && FONT_MAP[st.font]) el.classList.add(FONT_MAP[st.font]);
  el.style.fontWeight = st.weight || '400';
  el.style.fontSize   = (st.size || 14) + 'px';
  el.style.fontStyle  = st.italic === 'italic' ? 'italic' : 'normal';
  el.style.color      = (st.textColor && st.textColor !== 'default') ? st.textColor : '';
}

// ── Attachments row ──────────────────────────────────────
function buildAttsRow(item) {
  const row = h('div', { class: 'atts', dataset: { attRow: item.id } });
  for (const a of (item.attachments || [])) row.appendChild(buildChip(a, item.id));
  const input = h('input', {
    type: 'file',
    multiple: true,
    style: { display: 'none' },
    onchange: () => handleFiles(item.id, input),
  });
  row.appendChild(input);
  return { row, input };
}

function buildChip(att, itemId) {
  const isImg   = att.mime_type.startsWith('image/');
  const isAudio = att.mime_type.startsWith('audio/');
  const isPdf   = att.mime_type === 'application/pdf';
  const icon    = isAudio ? '🎵' : isPdf ? '📄' : '📎';
  return h('div', {
    class: 'att',
    dataset: { attId: att.id },
    onclick: () => openViewer(att),
  },
    isImg
      ? h('img', { class: 'att-img', src: `/uploads/${att.filename}`, alt: '' })
      : h('div', { class: 'att-icon' }, icon),
    h('span', { class: 'att-name' }, att.original_name),
    h('button', {
      class: 'att-x',
      onclick: e => { e.stopPropagation(); deleteAttachment(att.id, itemId); },
    }, iconSVG('x', 9))
  );
}

async function handleFiles(itemId, input) {
  for (const file of input.files) {
    try {
      const fd = new FormData();
      fd.append('file', file);
      const att = await fetch(`/api/items/${itemId}/attachments`, { method: 'POST', body: fd })
                          .then(async r => r.ok ? r.json() : Promise.reject((await r.json().catch(() => ({}))).detail || r.statusText));
      const row = $(`[data-att-row="${itemId}"]`);
      if (row) row.insertBefore(buildChip(att, itemId), row.querySelector('input'));
      const it = state.items.find(i => i.id === itemId);
      if (it) (it.attachments ||= []).push(att);
      toast(t('Uploaded: {name}', { name: file.name }));
    } catch (e) { toast(t('Failed: {name}', { name: file.name }) + (typeof e === 'string' && e ? ' — ' + e : ''), 'err'); }
  }
  input.value = '';
}

async function deleteAttachment(attId, itemId) {
  try {
    await api('DELETE', `/attachments/${attId}`);
    $(`[data-att-id="${attId}"]`)?.remove();
    const it = state.items.find(i => i.id === itemId);
    if (it) it.attachments = (it.attachments || []).filter(a => a.id !== attId);
    toast(t('Attachment removed'));
  } catch { toast(t('Could not delete attachment'), 'err'); }
}

function openViewer(att) {
  $('#v-title').textContent = att.original_name;
  const body = $('#v-body');
  body.innerHTML = '';
  const url = `/uploads/${att.filename}`;
  if      (att.mime_type.startsWith('image/'))  body.innerHTML = `<img src="${url}" style="max-width:100%;border-radius:10px">`;
  else if (att.mime_type.startsWith('audio/'))  body.innerHTML = `<audio controls src="${url}" style="width:100%;margin:16px 0;accent-color:var(--accent)"></audio>`;
  else if (att.mime_type === 'application/pdf') body.innerHTML = `<iframe src="${url}" style="width:100%;height:520px;border:none;border-radius:10px"></iframe>`;
  else                                          body.innerHTML = `<p style="color:var(--text2);margin-bottom:14px">${esc(t('No preview available for this file type.'))}</p>`;
  body.innerHTML += `<div style="margin-top:14px;text-align:center"><a href="${url}" download="${esc(att.original_name)}" style="display:inline-flex;align-items:center;gap:8px;padding:10px 18px;background:var(--surface2);border:1px solid var(--border);border-radius:8px;color:var(--text);text-decoration:none;font-size:13px;font-weight:500">${esc(t('⬇ Download'))}</a></div>`;
  openModal('m-viewer');
}

// ── Audio recording ──────────────────────────────────────
async function toggleRecording(itemId, btnEl) {
  if (state.rec.active && state.rec.itemId === itemId) {
    state.rec.recorder?.stop();
    return;
  }
  if (state.rec.active) state.rec.recorder?.stop();
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks = [];
    const recorder = new MediaRecorder(stream);
    state.rec = { active: true, itemId, recorder, stream };
    btnEl.classList.add('rec-active');
    toast(t('🔴 Recording… click mic to stop'));
    recorder.ondataavailable = e => chunks.push(e.data);
    recorder.onstop = async () => {
      stream.getTracks().forEach(t => t.stop());
      state.rec = { active: false, itemId: null, recorder: null, stream: null };
      btnEl.classList.remove('rec-active');
      const blob = new Blob(chunks, { type: 'audio/webm' });
      const fd = new FormData();
      fd.append('file', blob, `recording_${Date.now()}.webm`);
      try {
        const att = await fetch(`/api/items/${itemId}/attachments`, { method: 'POST', body: fd })
                            .then(r => r.ok ? r.json() : Promise.reject(r.statusText));
        const row = $(`[data-att-row="${itemId}"]`);
        if (row) row.insertBefore(buildChip(att, itemId), row.querySelector('input'));
        const it = state.items.find(i => i.id === itemId);
        if (it) (it.attachments ||= []).push(att);
        toast(t('Recording saved'));
      } catch { toast(t('Could not save recording'), 'err'); }
    };
    recorder.start();
  } catch { toast(t('Microphone access denied'), 'err'); }
}

// ── Item CRUD ────────────────────────────────────────────
async function addItem(type, parentId = null) {
  if (!state.activeId) return;
  if (parentId) {
    try {
      const item = await api('POST', `/collections/${state.activeId}/items`, {
        type: 'task', title: '', content: '', position: state.items.length, parent_id: parentId,
      });
      setCollapsed(parentId, false);
      await loadItems();             // the parent may have been reopened
      syncSidebarCounts();
      loadDueToday();
      focusTitle(item.id);
    } catch { toast(t('Could not create subtask'), 'err'); }
    return;
  }
  try {
    const item = await api('POST', `/collections/${state.activeId}/items`, {
      type, title: '', content: '', position: state.items.length,
    });
    item.attachments = [];
    state.items.push(item);
    const list = $('#items');
    list.querySelector('.items-empty')?.remove();
    const card = buildItem(item);
    list.appendChild(card);
    card.querySelector('.item-title')?.focus();
    renderProgress();
    syncSidebarCounts();
  } catch { toast(t('Could not create item'), 'err'); }
}

const saveDebouncer = new Map();
function scheduleSave(item, changes) {
  Object.assign(item, changes);
  const existing = saveDebouncer.get(item.id);
  if (existing) clearTimeout(existing.timer);
  const pending = existing?.pending || {};
  Object.assign(pending, changes);
  const timer = setTimeout(async () => {
    saveDebouncer.delete(item.id);
    try { await api('PUT', `/items/${item.id}`, pending); }
    catch (e) { console.warn('save failed', e); }
  }, 400);
  saveDebouncer.set(item.id, { timer, pending });
}

async function toggleDone(item, checkEl, titleEl) {
  const kids = descendantsOf(item.id);
  if (!kids.length && !item.parent_id) return toggleDoneSimple(item, checkEl, titleEl);
  const body = { done: !item.done };
  const open = kids.filter(k => !k.done);
  if (body.done && open.length) {
    const ok = await confirmDialog(t('Complete subtasks too?'), TX.openSubtasks(open.length), t('Complete all'), false);
    if (!ok) return;
    body.with_subtasks = true;
  }
  try { await api('PUT', `/items/${item.id}`, body); }
  catch { toast('Could not save change', 'err'); return; }
  await loadItems();
  syncSidebarCounts();
  loadDueToday();
}

function toggleDoneSimple(item, checkEl, titleEl) {
  const wasDone = item.done;
  item.done = !item.done;
  item.completed_at = item.done ? new Date().toISOString() : null;

  checkEl.classList.toggle('done', item.done);
  titleEl.classList.toggle('done', item.done);

  // Re-render the meta row (for completed timestamp / due-date urgency)
  const card = checkEl.closest('.item');
  const oldMeta = card.querySelector('.item-meta');
  if (oldMeta) {
    oldMeta.replaceWith(buildTaskMeta(item));
  }
  // Also update due-* border class on card
  card.classList.remove('due-today', 'due-overdue');
  if (!item.done) {
    const u = dueUrgency(item.due_date);
    if (u === 'today')   card.classList.add('due-today');
    if (u === 'overdue') card.classList.add('due-overdue');
  }

  renderProgress();
  syncSidebarCounts();
  loadDueToday();

  api('PUT', `/items/${item.id}`, { done: item.done }).catch(() => {
    item.done = wasDone;
    item.completed_at = wasDone ? item.completed_at : null;
    checkEl.classList.toggle('done', item.done);
    titleEl.classList.toggle('done', item.done);
    if (oldMeta) card.querySelector('.item-meta')?.replaceWith(buildTaskMeta(item));
    renderProgress();
    syncSidebarCounts();
    loadDueToday();
    toast('Could not save change', 'err');
  });
}

async function deleteItem(item) {
  const subs = descendantsOf(item.id);
  const ok = await confirmDialog(t('Delete item?'), subs.length
    ? TX.deleteWithSubtasks(subs.length)
    : t('This action cannot be undone.'), t('Delete'));
  if (!ok) return;
  try {
    await api('DELETE', `/items/${item.id}`);
    const gone = new Set([item.id, ...subs.map(x => x.id)]);
    state.items = state.items.filter(i => !gone.has(i.id));
    $(`.item[data-id="${item.id}"]`)?.remove();
    if (state.items.length === 0 || item.parent_id) renderItems();   // parent's counter
    renderProgress();
    syncSidebarCounts();
    loadDueToday();
    toast(t('Item deleted'));
  } catch { toast('Could not delete', 'err'); }
}

// ╔══ MOVE ITEM ═══════════════════════════════════════════╗
function openMoveModal(item) {
  state.moveItemId = item.id;
  const list = $('#m-move-list');
  list.innerHTML = '';

  // Show only ACTIVE collections; must be compatible with item type
  const col = findCollection(item.collection_id);
  const compatible = c => {
    if (item.type === 'task' || item.type === 'heading') return c.type !== 'notes';
    if (item.type === 'note') return c.type !== 'tasks';
    return true;
  };

  const eligible = state.collections.filter(compatible);
  if (eligible.length === 0) {
    list.appendChild(h('div', {
      style: { padding: '20px', textAlign: 'center', color: 'var(--text3)', fontSize: '13px' }
    }, t('No compatible collections')));
    openModal('m-move');
    return;
  }

  for (const c of eligible) {
    const isCurrent = c.id === item.collection_id;
    list.appendChild(h('div', {
      class: 'move-item' + (isCurrent ? ' current' : ''),
      onclick: isCurrent ? null : () => moveItem(item, c.id),
    },
      h('span', { class: 'move-item-icon' }, c.icon),
      h('span', { class: 'move-item-name' }, c.title),
    ));
  }
  openModal('m-move');
}

async function moveItem(item, targetCollectionId) {
  try {
    const updated = await api('POST', `/items/${item.id}/move`, {
      target_collection_id: targetCollectionId,
    });
    closeModal('m-move');
    // Remove from current view (subtasks move together with the task)
    const gone = new Set([item.id, ...descendantsOf(item.id).map(x => x.id)]);
    state.items = state.items.filter(i => !gone.has(i.id));
    $(`.item[data-id="${item.id}"]`)?.remove();
    if (state.items.length === 0 || item.parent_id) renderItems();
    renderProgress();
    syncSidebarCounts();
    // Update the target collection's counts silently
    await loadCollections();
    const targetCol = state.collections.find(c => c.id === targetCollectionId);
    toast(t('Moved to "{title}"', { title: targetCol?.title || t('collection') }));
  } catch (e) {
    toast(t('Could not move item'), 'err');
  }
}

// ╔══ COLLECTION ACTIONS ══════════════════════════════════╗
// ╔══ COLLECTION ACTIONS (delegated — bulletproof) ════════╗
// Using event delegation so handlers work even if earlier code throws.
document.addEventListener('click', async e => {
  const btn = e.target.closest('button');
  if (!btn) return;

  // ── Delete collection ──
  if (btn.id === 'btn-del-col') {
    const col = findCollection(state.activeId);
    if (!col) return;
    const ok = await confirmDialog(
      t('Delete collection?'),
      t('"{title}" and all its items will be permanently deleted.', { title: col.title }),
      t('Delete collection')
    );
    if (!ok) return;
    try {
      await api('DELETE', `/collections/${state.activeId}`);
      state.collections   = state.collections.filter(c => c.id !== state.activeId);
      state.archivedCache = state.archivedCache.filter(c => c.id !== state.activeId);
      state.activeId = null;
      state.items = [];
      $('#col-view').classList.add('hidden');
      $('#empty-view').classList.remove('hidden');
      renderSidebar();
      loadDueToday();
      toast(t('Collection deleted'));
    } catch { toast('Could not delete', 'err'); }
    return;
  }

  // ── Archive / Unarchive collection ──
  if (btn.id === 'btn-archive-col') {
    console.log('[archive] clicked. activeId =', state.activeId);
    const col = findCollection(state.activeId);
    console.log('[archive] found col =', col);
    if (!col) { console.warn('[archive] no active collection'); return; }

    const currentlyArchived = !!col.archived;
    const newState = !currentlyArchived;
    console.log('[archive] currentlyArchived =', currentlyArchived, '→ newState =', newState);

    try {
      const updated = await api('PUT', `/collections/${state.activeId}`, { archived: newState });
      console.log('[archive] server response:', updated);
      col.archived = updated.archived;

      if (newState) {
        state.collections = state.collections.filter(c => c.id !== col.id);
        if (!state.archivedCache.find(c => c.id === col.id)) state.archivedCache.push(col);
        if (!state.showArchived) {
          state.activeId = null;
          state.items = [];
          $('#col-view').classList.add('hidden');
          $('#empty-view').classList.remove('hidden');
        }
        toast(t('Archived "{title}"', { title: col.title }));
      } else {
        state.archivedCache = state.archivedCache.filter(c => c.id !== col.id);
        if (!state.collections.find(c => c.id === col.id)) state.collections.push(col);
        if (state.showArchived) {
          state.activeId = null;
          state.items = [];
          $('#col-view').classList.add('hidden');
          $('#empty-view').classList.remove('hidden');
        }
        toast(t('Unarchived "{title}"', { title: col.title }));
      }

      renderSidebar();
      loadDueToday();
      if (state.activeId) renderCollectionHeader(findCollection(state.activeId));
      console.log('[archive] done');
    } catch (err) {
      console.error('[archive] failed:', err);
      toast(t('Could not archive: {msg}', { msg: err.message || '?' }), 'err');
    }
    return;
  }
});

// Collection title — listener bound ONCE
{
  const titleEl = $('#col-head-title');
  let savedValue = '';
  titleEl.addEventListener('focus', () => { savedValue = titleEl.textContent.trim(); });
  titleEl.addEventListener('blur', async () => {
    const newVal = titleEl.textContent.trim();
    const id = titleEl.dataset.collectionId;
    if (!id || newVal === savedValue) return;
    const col = findCollection(id);
    if (!col) return;
    if (!newVal) { titleEl.textContent = savedValue || t('Untitled'); return; }
    try {
      await api('PUT', `/collections/${id}`, { title: newVal });
      col.title = newVal;
      renderSidebar();
    } catch { titleEl.textContent = savedValue; toast(t('Could not rename'), 'err'); }
  });
  titleEl.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); titleEl.blur(); }
    if (e.key === 'Escape') { titleEl.textContent = savedValue; titleEl.blur(); }
  });
}

// ╔══ EXPORT / IMPORT ═════════════════════════════════════╗
$('#btn-export-md').onclick = () => {
  if (!state.activeId) return;
  const a = h('a', { href: `/api/collections/${state.activeId}/export.md` });
  document.body.appendChild(a); a.click(); a.remove();
};
$('#btn-print').onclick = () => {
  if (state.activeId) window.open(`/api/collections/${state.activeId}/print?lang=${LANG}`, '_blank');
};
$('#btn-import').onclick = () => $('#import-file').click();
$('#import-file').addEventListener('change', async e => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try {
    const text = await file.text();
    const col = await api('POST', '/import/markdown', { text, filename: file.name });
    if (state.showArchived) state.showArchived = false;
    await loadCollections();
    await openCollection(col.id);
    loadTags();
    toast(t('Imported "{title}": {n}', { title: col.title, n: TX.items(col.imported) }));
  } catch (err) {
    let msg = String(err.message || err);
    try { msg = JSON.parse(msg.slice(msg.indexOf(':') + 1)).detail || msg; } catch {}
    toast(t('Could not import: {msg}', { msg: t(msg) }), 'err');
  }
});

// ╔══ NEW COLLECTION MODAL ════════════════════════════════╗
function openNewColModal() {
  state.newCol = { emoji: EMOJIS[0], color: PALETTE[0], type: 'tasks' };
  $('#m-new-title').value = '';
  $$('#m-new-type .seg-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.val === 'tasks');
  });
  const eg = $('#m-new-emoji');
  eg.innerHTML = '';
  for (let i = 0; i < EMOJIS.length; i++) {
    const em = EMOJIS[i];
    eg.appendChild(h('div', {
      class: 'emoji-opt' + (i === 0 ? ' sel' : ''),
      onclick: e => {
        $$('.emoji-opt', eg).forEach(x => x.classList.remove('sel'));
        e.currentTarget.classList.add('sel');
        state.newCol.emoji = em;
      },
    }, em));
  }
  const cg = $('#m-new-color');
  cg.innerHTML = '';
  for (let i = 0; i < PALETTE.length; i++) {
    const c = PALETTE[i];
    cg.appendChild(h('div', {
      class: 'swatch' + (i === 0 ? ' sel' : ''),
      style: { background: c, color: c },
      onclick: e => {
        $$('.swatch', cg).forEach(x => x.classList.remove('sel'));
        e.currentTarget.classList.add('sel');
        state.newCol.color = c;
      },
    }));
  }
  openModal('m-new');
  setTimeout(() => $('#m-new-title').focus(), 100);
}
$('#btn-new-col').onclick = openNewColModal;
$('#btn-empty-new').onclick = openNewColModal;

$('#m-new-type').addEventListener('click', e => {
  const btn = e.target.closest('.seg-btn'); if (!btn) return;
  $$('#m-new-type .seg-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  state.newCol.type = btn.dataset.val;
});

$('#m-new-confirm').onclick = async () => {
  const title = $('#m-new-title').value.trim();
  if (!title) { $('#m-new-title').focus(); return; }
  const btn = $('#m-new-confirm');
  btn.disabled = true;
  try {
    const col = await api('POST', '/collections', {
      title, icon: state.newCol.emoji, color: state.newCol.color, type: state.newCol.type,
    });
    col.task_count = 0; col.done_count = 0; col.due_today_count = 0;
    state.collections.push(col);
    closeModal('m-new');
    // If we're on archived view, switch back to active first
    if (state.showArchived) {
      state.showArchived = false;
    }
    await openCollection(col.id);
    toast(t('Collection created'));
  } catch { toast(t('Could not create collection'), 'err'); }
  finally { btn.disabled = false; }
};

$('#m-new-title').addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); $('#m-new-confirm').click(); }
});

// ╔══ STYLE MODAL ═════════════════════════════════════════╗
function openStyleModal(item) {
  state.style.item  = item;
  state.style.draft = parseStyle(item.item_style);
  $('#s-font').value = state.style.draft.font;
  $('#s-size-val').textContent = state.style.draft.size + 'px';
  setSegActive('s-weight', state.style.draft.weight);
  setSegActive('s-italic', state.style.draft.italic);
  const textColors = state.theme === 'light' ? TEXT_COLORS_LIGHT : TEXT_COLORS_DARK;
  const bgColors   = state.theme === 'light' ? BG_COLORS_LIGHT   : BG_COLORS_DARK;
  buildSwatches('#s-text-color', textColors,           state.style.draft.textColor, v => state.style.draft.textColor = v);
  buildSwatches('#s-bg-color',   bgColors,             state.style.draft.bgColor,   v => state.style.draft.bgColor   = v);
  buildSwatches('#s-tag-color',  ['none', ...PALETTE], state.style.draft.tagColor,  v => state.style.draft.tagColor  = v);
  openModal('m-style');
}

function setSegActive(groupId, val) {
  $$('#' + groupId + ' .seg-btn').forEach(b => b.classList.toggle('active', b.dataset.val === val));
}
function buildSwatches(sel, colors, current, onChange) {
  const grid = $(sel);
  grid.innerHTML = '';
  for (const c of colors) {
    const isNone = (c === 'none' || c === 'default');
    grid.appendChild(h('div', {
      class: 'swatch' + (isNone ? ' none' : '') + (c === current ? ' sel' : ''),
      title: c === 'none' ? t('None') : c === 'default' ? t('Default') : c,
      style: isNone ? {} : { background: c, color: c },
      onclick: e => {
        $$('.swatch', grid).forEach(x => x.classList.remove('sel'));
        e.currentTarget.classList.add('sel');
        onChange(c);
      },
    }));
  }
}

$('#s-font').addEventListener('change', e => state.style.draft.font = e.target.value);
$('#s-weight').addEventListener('click', e => {
  const b = e.target.closest('.seg-btn'); if (!b) return;
  setSegActive('s-weight', b.dataset.val);
  state.style.draft.weight = b.dataset.val;
});
$('#s-italic').addEventListener('click', e => {
  const b = e.target.closest('.seg-btn'); if (!b) return;
  setSegActive('s-italic', b.dataset.val);
  state.style.draft.italic = b.dataset.val;
});
$('#s-size-down').onclick = () => {
  state.style.draft.size = Math.max(10, state.style.draft.size - 1);
  $('#s-size-val').textContent = state.style.draft.size + 'px';
};
$('#s-size-up').onclick = () => {
  state.style.draft.size = Math.min(32, state.style.draft.size + 1);
  $('#s-size-val').textContent = state.style.draft.size + 'px';
};
$('#s-apply').onclick = async () => {
  const item = state.style.item;
  if (!item) return;
  const newStyle = JSON.stringify(state.style.draft);
  item.item_style = newStyle;
  try {
    await api('PUT', `/items/${item.id}`, { item_style: newStyle });
    const oldCard = $(`.item[data-id="${item.id}"]`);
    if (oldCard) oldCard.replaceWith(buildItem(item));
    closeModal('m-style');
    toast(t('Style applied'));
  } catch { toast(t('Could not save style'), 'err'); }
};

// ╔══ DRAG & DROP ═════════════════════════════════════════╗
let dragNode = null;
function bindDragDrop() {
  const list = $('#items');
  $$('.item', list).forEach(card => {
    if (card.dataset.dnd) return;        // already bound (cards are re-bound after partial re-renders)
    card.dataset.dnd = '1';
    card.addEventListener('dragstart', e => {
      e.stopPropagation();               // a subtask card is inside its parent card
      dragNode = card;
      card.classList.add('dragging');
      e.dataTransfer.effectAllowed = 'move';
    });
    card.addEventListener('dragend', e => {
      e.stopPropagation();
      card.classList.remove('dragging');
      dragNode = null;
      saveOrder();
    });
    card.addEventListener('dragover', e => {
      e.preventDefault();
      // reorder only among siblings (same parent); otherwise let the event reach the parent card
      if (!dragNode || dragNode === card || dragNode.parentElement !== card.parentElement) return;
      e.stopPropagation();
      const rect = card.getBoundingClientRect();
      const after = e.clientY > rect.top + rect.height / 2;
      card.parentElement.insertBefore(dragNode, after ? card.nextSibling : card);
    });
  });
}
async function saveOrder() {
  const ids = $$('.item', $('#items')).map((c, i) => ({ id: c.dataset.id, position: i }));
  state.items.sort((a, b) => {
    const pa = ids.findIndex(x => x.id === a.id);
    const pb = ids.findIndex(x => x.id === b.id);
    return pa - pb;
  });
  state.items.forEach((it, i) => it.position = i);
  try { await api('POST', '/items/reorder', ids); } catch {}
}

// ╔══ TAGS ════════════════════════════════════════════════╗
// Tags live on tasks and notes. Click a tag — see everything with it across collections.
async function loadTags() {
  try {
    state.allTags = await api('GET', '/tags');
    const dl = $('#tag-options');
    dl.innerHTML = '';
    for (const t of state.allTags) dl.appendChild(h('option', { value: t.tag }));
    if (isSearchOpen()) renderSearchTags();
  } catch {}
}

function buildTagChips(item) {
  const out = [];
  for (const tag of (item.tags || [])) {
    out.push(h('span', {
      class: 'item-meta-chip tag-chip',
      title: t('Show everything tagged #{tag}', { tag }),
      onclick: () => openSearch({ q: '', tag, status: 'all' }),
    }, '#' + tag, h('button', {
      class: 'tag-x', title: t('Remove tag'),
      onclick: e => { e.stopPropagation(); saveTags(item, item.tags.filter(x => x !== tag)); },
    }, iconSVG('x', 9))));
  }
  if (state.tagEditFor === item.id) {
    const input = h('input', {
      class: 'tag-input', placeholder: t('tag…'), maxLength: 30,
      onkeydown: e => {
        if (e.key === 'Enter' || e.key === ',') {
          e.preventDefault();
          const v = input.value.trim().replace(/^#/, '');
          if (v) saveTags(item, [...(item.tags || []), v], true);
          else closeTagEditor(item);
        } else if (e.key === 'Escape') { e.stopPropagation(); closeTagEditor(item); }
      },
      onblur: () => setTimeout(() => {
        if (state.tagEditFor !== item.id || !input.isConnected) return;
        const v = input.value.trim().replace(/^#/, '');
        if (v) saveTags(item, [...(item.tags || []), v]); else closeTagEditor(item);
      }, 120),
    });
    input.setAttribute('list', 'tag-options');
    out.push(input);
    setTimeout(() => input.focus(), 0);
  } else {
    out.push(h('button', {
      class: 'item-meta-chip tag-add', title: t('Add tag'),
      onclick: () => { state.tagEditFor = item.id; rerenderMeta(item); },
    }, iconSVG('tag', 11), t('Tag')));
  }
  return out;
}

function rerenderMeta(item) {
  const card = $(`.item[data-id="${item.id}"]`);
  const meta = card && $(':scope > .item-row .item-meta', card);
  if (!meta) return;
  meta.replaceWith(item.type === 'task' ? buildTaskMeta(item) : h('div', { class: 'item-meta' }, ...buildTagChips(item)));
}
function closeTagEditor(item) {
  if (state.tagEditFor === item.id) state.tagEditFor = null;
  rerenderMeta(item);
}

async function saveTags(item, tags, keepEditing = false) {
  try {
    const row = await api('PUT', `/items/${item.id}`, { tags });
    item.tags = row.tags;
  } catch (e) {
    toast(t(String(e.message).startsWith('400') ? 'Too many tags (20 at most)' : 'Could not save tags'), 'err');
  }
  state.tagEditFor = keepEditing ? item.id : null;
  rerenderMeta(item);
  loadTags();
}

// ╔══ SEARCH & FILTERS ════════════════════════════════════╗
// One screen for all collections: text (title + description), status filter and a tag.
const isSearchOpen = () => !$('#search-view').classList.contains('hidden');

function showView(name) {
  $('#search-view').classList.toggle('hidden', name !== 'search');
  $('#col-view').classList.toggle('hidden', name !== 'col');
  $('#empty-view').classList.toggle('hidden', name !== 'empty');
  $('#btn-search').classList.toggle('active', name === 'search');
}

function openSearch(opts = {}) {
  Object.assign(state.search, opts);
  showView('search');
  $('#search-q').value = state.search.q;
  setSegActive('search-status', state.search.status);
  renderSearchTags();
  loadTags();
  runSearch();
  setTimeout(() => $('#search-q').focus(), 0);
}

function closeSearch() {
  showView(state.activeId && findCollection(state.activeId) ? 'col' : 'empty');
}

function renderSearchTags() {
  const box = $('#search-tags');
  box.innerHTML = '';
  if (!state.allTags.length) {
    box.appendChild(h('span', { class: 'search-hint' }, t('No tags yet — add one with the tag button on any task or note.')));
    return;
  }
  for (const t of state.allTags) {
    const on = state.search.tag === t.tag;
    box.appendChild(h('button', {
      class: 'tag-filter' + (on ? ' active' : ''),
      onclick: () => { state.search.tag = on ? '' : t.tag; renderSearchTags(); runSearch(); },
    }, '#' + t.tag, h('span', { class: 'tag-count' }, String(t.count))));
  }
}

function runSearch(delay = 0) {
  clearTimeout(state.search.timer);
  state.search.timer = setTimeout(async () => {
    const token = ++state.search.token;
    const { q, tag, status } = state.search;
    const qs = new URLSearchParams({ q, tag, status });
    try {
      const res = await api('GET', `/search?${qs}`);
      if (token === state.search.token) renderSearchResults(res);
    } catch { toast(t('Search failed'), 'err'); }
  }, delay);
}

function highlight(text, terms) {
  const frag = document.createDocumentFragment();
  if (!terms.length || !text) { frag.append(text || ''); return frag; }
  const re = new RegExp('(' + terms.map(t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'giu');
  for (const part of text.split(re)) {
    if (!part) continue;
    frag.append(terms.some(t => t.toLowerCase() === part.toLowerCase()) ? h('mark', null, part) : part);
  }
  return frag;
}

const STATUS_LABEL = { all: '', open: 'open tasks', today: 'tasks due today', overdue: 'overdue tasks', nodate: 'tasks without a date', done: 'done tasks', due: 'tasks due today or overdue' };

function renderSearchResults(res) {
  const { q, tag, status } = state.search;
  const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
  const list = $('#search-results');
  list.innerHTML = '';
  const what = [STATUS_LABEL[status] && t(STATUS_LABEL[status]), tag && `#${tag}`, q && `“${q}”`].filter(Boolean).join(' · ');
  $('#search-summary').textContent = res.total
    ? `${TX.found(res.total)}${what ? ' — ' + what : ''}${res.total > res.items.length ? t(' (showing first {n})', { n: res.items.length }) : ''}`
    : '';
  if (!res.items.length) {
    list.appendChild(h('div', { class: 'items-empty' },
      t(what ? 'Nothing found. Try other words, another filter or remove the tag.' : 'Nothing here yet.')));
    return;
  }
  for (const it of res.items) {
    const isTask = it.type === 'task';
    const meta = h('div', { class: 'item-meta' },
      h('span', { class: 'item-meta-chip res-col' }, `${it.collection_icon || '📋'} ${it.collection_title}`),
      it.parent_title ? h('span', { class: 'item-meta-chip' }, iconSVG('subtask', 11), it.parent_title) : null,
      isTask && it.due_date ? h('span', {
        class: 'item-meta-chip' + (it.urgency === 'today' ? ' due-today' : it.urgency === 'overdue' ? ' due-overdue' : ''),
      }, iconSVG('calendar', 11), it.urgency === 'overdue' ? t('Overdue · {date}', { date: formatDueLabel(it.due_date.slice(0, 10)) }) : formatDueLabel(it.due_date.slice(0, 10))) : null,
      ...(it.tags || []).map(t => h('span', {
        class: 'item-meta-chip tag-chip' + (t === tag ? ' active' : ''),
        onclick: e => { e.stopPropagation(); state.search.tag = t; renderSearchTags(); runSearch(); },
      }, '#' + t)),
    );
    list.appendChild(h('div', {
      class: 'search-result' + (isTask && it.done ? ' is-done' : ''),
      onclick: () => revealItem(it.collection_id, it.id),
    },
      h('div', { class: 'res-kind' + (isTask && it.done ? ' done' : '') + (isTask ? '' : ' plain') },
        isTask ? iconSVG('check', 11) : it.type === 'note' ? iconSVG('note', 12) : iconSVG('hash', 12)),
      h('div', { class: 'res-body' },
        h('div', { class: 'res-title' }, highlight(it.title || t('(Untitled)'), terms)),
        it.snippet ? h('div', { class: 'res-snippet' }, highlight(it.snippet, terms)) : null,
        meta,
      ),
    ));
  }
}

async function revealItem(colId, itemId) {
  await openCollection(colId);
  if (state.activeId !== colId) return;
  // unfold collapsed parents so the item is visible
  let changed = false;
  for (let p = state.items.find(i => i.id === itemId)?.parent_id; p; p = state.items.find(i => i.id === p)?.parent_id) {
    if (collapsed.has(p)) { setCollapsed(p, false); changed = true; }
  }
  if (changed) renderItems();
  const card = $(`.item[data-id="${itemId}"]`);
  if (!card) return;
  card.scrollIntoView({ block: 'center', behavior: 'smooth' });
  card.classList.add('flash');
  setTimeout(() => card.classList.remove('flash'), 1800);
}

$('#btn-search').onclick = () => openSearch();
$('#search-close').onclick = closeSearch;
$('#search-q').addEventListener('input', e => { state.search.q = e.target.value.trim(); runSearch(220); });
$('#search-status').addEventListener('click', e => {
  const b = e.target.closest('.seg-btn'); if (!b) return;
  state.search.status = b.dataset.val;
  setSegActive('search-status', b.dataset.val);
  runSearch();
});
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K' || e.code === 'KeyK')) {
    e.preventDefault();
    if (isSearchOpen()) $('#search-q').select(); else openSearch();
  } else if (e.key === 'Escape' && isSearchOpen() && !$$('.modal-overlay:not(.hidden)').length) {
    closeSearch();
  }
});
// «Due today» header: right-click / middle — not obvious; a small link inside the widget is clearer
$('#due-list').before(h('button', {
  class: 'due-all-link',
  onclick: () => openSearch({ q: '', tag: '', status: 'due' }),
}, t('Show in search →')));

// ╔══ ICONS ═══════════════════════════════════════════════╗
const ICONS = {
  plus:      '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  hash:      '<line x1="4" y1="9" x2="20" y2="9"/><line x1="4" y1="15" x2="20" y2="15"/><line x1="10" y1="3" x2="8" y2="21"/><line x1="16" y1="3" x2="14" y2="21"/>',
  note:      '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
  check:     '<polyline points="20 6 9 17 4 12"/>',
  subtask:   '<polyline points="15 10 20 15 15 20"/><path d="M4 4v7a4 4 0 0 0 4 4h12"/>',
  drag:      '<circle cx="9" cy="6" r="1.5" fill="currentColor"/><circle cx="15" cy="6" r="1.5" fill="currentColor"/><circle cx="9" cy="12" r="1.5" fill="currentColor"/><circle cx="15" cy="12" r="1.5" fill="currentColor"/><circle cx="9" cy="18" r="1.5" fill="currentColor"/><circle cx="15" cy="18" r="1.5" fill="currentColor"/>',
  type:      '<polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/>',
  paperclip: '<path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
  mic:       '<path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/>',
  trash:     '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4h6v2"/>',
  x:         '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  calendar:  '<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>',
  tag:       '<path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/>',
  move:      '<polyline points="5 9 2 12 5 15"/><polyline points="9 5 12 2 15 5"/><polyline points="15 19 12 22 9 19"/><polyline points="19 9 22 12 19 15"/><line x1="2" y1="12" x2="22" y2="12"/><line x1="12" y1="2" x2="12" y2="22"/>',
};
function iconSVG(name, size = 14) {
  const wrap = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  wrap.setAttribute('viewBox', '0 0 24 24');
  wrap.setAttribute('fill', 'none');
  wrap.setAttribute('stroke', 'currentColor');
  wrap.setAttribute('stroke-width', '2');
  wrap.setAttribute('stroke-linecap', 'round');
  wrap.setAttribute('stroke-linejoin', 'round');
  wrap.style.width = size + 'px';
  wrap.style.height = size + 'px';
  wrap.innerHTML = ICONS[name] || '';
  return wrap;
}

// ── Refresh due-today every 5 minutes (day rollover safety) ──
setInterval(loadDueToday, 5 * 60 * 1000);

// ╔══ BOOT ════════════════════════════════════════════════╗
loadCollections();
loadTags();
