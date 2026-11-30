/* 本地账户 / 多存档层（纯 localStorage，供静态版与安卓 APP 使用）
 * - 每个账户一份独立存档；自动快照 + 最近 3 份历史备份
 * - 支持重命名、可选 PIN、导出/导入文本
 * - 必须早于 app.js 加载：先恢复当前账户数据，再劫持 sg_ 写入做自动保存
 */
(function () {
  'use strict';
  var META_KEY = 'sgm_accounts_v1';
  var SETTING_KEYS = { sg_quality: 1, sg_bgm: 1, sg_sfx: 1, sg_debug: 1 };
  var LS = window.localStorage;
  var origSet = Storage.prototype.setItem;
  var origGet = Storage.prototype.getItem;
  var origRemove = Storage.prototype.removeItem;

  function now() { return Date.now(); }
  function uid() { return 'acc' + now().toString(36) + Math.floor(Math.random() * 1e6).toString(36); }
  function isGameKey(k) { return typeof k === 'string' && k.indexOf('sg_') === 0 && !SETTING_KEYS[k]; }
  function clone(o) { try { return JSON.parse(JSON.stringify(o || {})); } catch (e) { return {}; } }

  function collectGame() {
    var out = {};
    try {
      for (var i = 0; i < LS.length; i++) {
        var k = LS.key(i);
        if (isGameKey(k)) out[k] = origGet.call(LS, k);
      }
    } catch (e) {}
    return out;
  }
  function clearGame() {
    var keys = [];
    try {
      for (var i = 0; i < LS.length; i++) {
        var k = LS.key(i);
        if (isGameKey(k)) keys.push(k);
      }
    } catch (e) {}
    keys.forEach(function (k) { try { origRemove.call(LS, k); } catch (e) {} });
  }
  function writeGame(data) {
    clearGame();
    Object.keys(data || {}).forEach(function (k) {
      if (isGameKey(k) && data[k] !== null && data[k] !== undefined) {
        try { origSet.call(LS, k, String(data[k])); } catch (e) {}
      }
    });
  }

  function loadMeta() {
    try { return JSON.parse(origGet.call(LS, META_KEY) || 'null'); } catch (e) { return null; }
  }
  function saveMeta() {
    try { origSet.call(LS, META_KEY, JSON.stringify(meta)); } catch (e) {}
  }
  function active() {
    if (!meta) return null;
    return meta.accounts.filter(function (a) { return a.id === meta.active; })[0] || meta.accounts[0] || null;
  }

  var meta = loadMeta();
  var migrated = false;
  if (!meta || !Array.isArray(meta.accounts) || !meta.accounts.length) {
    var base = collectGame();
    var a0 = { id: uid(), name: '主公', pin: '', created: now(), last: now(), histAt: 0, data: base, history: [] };
    meta = { v: 1, active: a0.id, accounts: [a0] };
    migrated = true;
    saveMeta();
  } else {
    var act0 = active();
    // 旧版升级：账户里没有数据但浏览器里有存档 → 迁移进当前账户
    if (act0 && (!act0.data || !Object.keys(act0.data).length)) {
      var existing = collectGame();
      if (Object.keys(existing).length) { act0.data = existing; act0.last = now(); saveMeta(); }
    }
  }
  if (active()) writeGame(active().data);

  /* ---------- 自动保存 ---------- */
  var timer = null, dirty = false;
  function snapshot(acc) { return { at: now(), data: clone(acc.data) }; }
  function pushHistory(acc, force) {
    var t = now();
    if (!force && t - (acc.histAt || 0) < 120000) return;
    acc.history = Array.isArray(acc.history) ? acc.history : [];
    acc.history.unshift(snapshot(acc));
    acc.history = acc.history.slice(0, 3);
    acc.histAt = t;
  }
  function flush(forceHistory) {
    if (timer) { clearTimeout(timer); timer = null; }
    var acc = active();
    if (!acc) return;
    acc.last = now();
    pushHistory(acc, !!forceHistory);
    saveMeta();
    dirty = false;
  }
  function schedule() {
    dirty = true;
    flush(false);
  }
  function onGameWrite(key, val) {
    var acc = active();
    if (!acc) return;
    if (!acc.data) acc.data = {};
    if (val === null || val === undefined) delete acc.data[key];
    else acc.data[key] = String(val);
    acc.last = now();
    schedule();
  }
  Storage.prototype.setItem = function (k, v) {
    origSet.call(this, k, v);
    if (this === LS && isGameKey(k)) onGameWrite(k, v);
  };
  Storage.prototype.removeItem = function (k) {
    origRemove.call(this, k);
    if (this === LS && isGameKey(k)) onGameWrite(k, null);
  };

  window.addEventListener('beforeunload', function () { flush(false); });
  window.addEventListener('pagehide', function () { flush(false); });
  document.addEventListener('visibilitychange', function () { if (document.hidden) flush(false); });
  if (navigator.storage && navigator.storage.persist) { try { navigator.storage.persist(); } catch (e) {} }

  /* ---------- 账户操作 ---------- */
  function reloadWith(accId) {
    var acc = active();
    if (acc) flush(true);
    meta.active = accId;
    var next = active();
    if (!next) return;
    writeGame(next.data);
    saveMeta();
    location.reload();
  }
  function createAccount(name, pin) {
    flush(true);
    var acc = { id: uid(), name: (name || '新账户').slice(0, 16), pin: pin || '', created: now(), last: now(), histAt: 0, data: {}, history: [] };
    meta.accounts.push(acc);
    meta.active = acc.id;
    writeGame({});
    saveMeta();
    location.reload();
  }
  function deleteAccount(id) {
    if (meta.accounts.length <= 1) return alert('至少保留一个账户');
    var acc = meta.accounts.filter(function (a) { return a.id === id; })[0];
    if (!acc) return;
    if (!confirm('删除账户「' + acc.name + '」及其存档？此操作不可恢复。')) return;
    var wasActive = meta.active === id;
    meta.accounts = meta.accounts.filter(function (a) { return a.id !== id; });
    if (wasActive) {
      meta.active = meta.accounts[0].id;
      writeGame(meta.accounts[0].data);
    }
    saveMeta();
    if (wasActive) location.reload(); else renderList();
  }
  function switchAccount(id) {
    var acc = meta.accounts.filter(function (a) { return a.id === id; })[0];
    if (!acc) return;
    if (acc.pin) {
      var p = prompt('账户「' + acc.name + '」已设置 PIN：');
      if (p === null) return;
      if (String(p) !== String(acc.pin)) { alert('PIN 不正确'); return; }
    }
    reloadWith(id);
  }
  function renameAccount(id) {
    var acc = meta.accounts.filter(function (a) { return a.id === id; })[0];
    if (!acc) return;
    var n = prompt('账户名（1–16 字）：', acc.name);
    if (n === null) return;
    n = String(n).trim().slice(0, 16);
    if (!n) return;
    acc.name = n;
    saveMeta(); renderList();
  }
  function setPin(id) {
    var acc = meta.accounts.filter(function (a) { return a.id === id; })[0];
    if (!acc) return;
    var p = prompt('设置 PIN（留空表示取消）：', acc.pin || '');
    if (p === null) return;
    acc.pin = String(p).slice(0, 12);
    saveMeta(); renderList();
  }
  function exportCurrent() {
    flush(true);
    var acc = active(); if (!acc) return;
    openModal();
    var payload = { game: '三国将星录', version: 1, account: acc.name, exportedAt: new Date().toISOString(), data: clone(acc.data) };
    var ta = document.getElementById('accIo');
    ta.value = JSON.stringify(payload, null, 2);
    ta.hidden = false;
    document.getElementById('accIoActions').hidden = false;
    ta.focus(); ta.select();
  }
  function importCurrent() {
    openModal();
    var ta = document.getElementById('accIo');
    ta.value = '';
    ta.hidden = false;
    document.getElementById('accIoActions').hidden = false;
    ta.placeholder = '粘贴导出的存档 JSON 后点「导入到当前账户」';
    ta.focus();
  }
  function doImport() {
    var ta = document.getElementById('accIo');
    var txt = (ta.value || '').trim();
    if (!txt) { alert('请先粘贴存档 JSON'); return; }
    var payload;
    try { payload = JSON.parse(txt); } catch (e) { alert('JSON 格式不正确'); return; }
    var data = payload && payload.data;
    if (!data || typeof data !== 'object') { alert('存档内容不正确'); return; }
    var clean = {};
    Object.keys(data).forEach(function (k) { if (isGameKey(k) && typeof data[k] === 'string') clean[k] = data[k]; });
    if (!Object.keys(clean).length) { alert('没有可导入的游戏存档'); return; }
    if (!confirm('导入会覆盖当前账户的存档，确定继续？')) return;
    var acc = active(); if (!acc) return;
    pushHistory(acc, true);
    acc.data = clean; acc.last = now();
    writeGame(acc.data); saveMeta();
    location.reload();
  }
  function restoreBackup() {
    var acc = active(); if (!acc) return;
    var hs = acc.history || [];
    if (!hs.length) { alert('暂无自动备份'); return; }
    var h = hs[0];
    if (!confirm('恢复最近一次自动备份（' + new Date(h.at).toLocaleString() + '）？当前进度会先备份。')) return;
    pushHistory(acc, true);
    acc.data = clone(h.data); acc.last = now();
    writeGame(acc.data); saveMeta();
    location.reload();
  }
  function copyExport() {
    var ta = document.getElementById('accIo');
    if (!ta || !ta.value) return;
    ta.select();
    try { navigator.clipboard.writeText(ta.value).then(function () { alert('已复制'); }, function () { document.execCommand('copy'); }); }
    catch (e) { try { document.execCommand('copy'); } catch (e2) {} }
  }

  /* ---------- UI ---------- */
  var modal = null;
  function ensureUI() {
    if (modal) return;
    var style = document.createElement('style');
    style.textContent = `
      #accountModal{z-index:220!important}
      #sgAccBtn{position:fixed;right:12px;bottom:78px;z-index:150;padding:8px 12px;border-radius:20px;border:1px solid rgba(195,164,104,.55);background:rgba(14,19,26,.94);color:#e3c27d;font:12px/1.2 system-ui,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.45)}
      #accountModal .acc-note{font-size:12px;color:#b7a98c;margin-bottom:8px}
      .acc-list{display:flex;flex-direction:column;gap:6px;max-height:38vh;overflow:auto;margin-bottom:10px}
      .acc-row{display:flex;align-items:center;gap:8px;padding:8px 9px;border:1px solid rgba(195,164,104,.22);border-radius:7px;background:rgba(12,20,18,.55)}
      .acc-row.active{border-color:#c3a468;box-shadow:0 0 12px rgba(195,164,104,.15)}
      .acc-row .an{flex:1;min-width:0}.acc-row .an b{display:block;font-size:13px;color:#e8e2d2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .acc-row .an span{display:block;font-size:10.5px;color:#9fb0a8;margin-top:2px}
      .acc-row button{font-size:11px;padding:4px 7px}
      .acc-form{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}
      .acc-form input{flex:1;min-width:100px;height:30px;border-radius:6px;border:1px solid rgba(195,164,104,.3);background:rgba(8,14,12,.7);color:#e8e2d2;padding:0 8px;font-size:12px}
      .acc-io{width:100%;min-height:160px;margin-top:8px;border-radius:6px;border:1px solid rgba(195,164,104,.3);background:rgba(8,14,12,.8);color:#dfe7e2;font:11px/1.5 ui-monospace,monospace;padding:8px}
    `;
    document.head.appendChild(style);
    var btn = document.createElement('button');
    btn.id = 'sgAccBtn';
    btn.onclick = openModal;
    document.body.appendChild(btn);
    var wrap = document.createElement('div');
    wrap.id = 'accountModal';
    wrap.className = 'overlay';
    wrap.hidden = true;
    wrap.innerHTML = `<div class="overlay-box sweep-box">
      <button id="accClose" class="detail-close">×</button>
      <div class="bmenu-title">账户 / 存档</div>
      <div class="acc-note" id="accActiveNote"></div>
      <div class="acc-list" id="accList"></div>
      <div class="acc-form">
        <input id="accName" maxlength="16" placeholder="新账户名">
        <input id="accPin" maxlength="12" placeholder="PIN（可空）">
        <button id="accCreate" class="mini">新建账户</button>
      </div>
      <div class="bmenu-actions">
        <button id="accExport" class="ghost">导出当前存档</button>
        <button id="accImport" class="ghost">导入存档</button>
        <button id="accRestore" class="ghost">恢复自动备份</button>
      </div>
      <textarea id="accIo" class="acc-io" hidden></textarea>
      <div class="bmenu-actions" id="accIoActions" hidden>
        <button id="accCopy" class="ghost">复制导出内容</button>
        <button id="accDoImport" class="start">导入到当前账户</button>
      </div>
    </div>`;
    document.body.appendChild(wrap);
    modal = wrap;
    document.getElementById('accClose').onclick = function () { modal.hidden = true; };
    document.getElementById('accCreate').onclick = function () {
      var n = document.getElementById('accName').value.trim();
      var p = document.getElementById('accPin').value.trim();
      if (!n) { alert('请输入账户名'); return; }
      createAccount(n, p);
    };
    document.getElementById('accExport').onclick = exportCurrent;
    document.getElementById('accImport').onclick = importCurrent;
    document.getElementById('accRestore').onclick = restoreBackup;
    document.getElementById('accCopy').onclick = copyExport;
    document.getElementById('accDoImport').onclick = doImport;
    modal.onclick = function (e) { if (e.target === modal) modal.hidden = true; };
    var btn2 = document.getElementById('sgAccBtn');
    btn2.textContent = '档 · ' + (active() ? active().name : '主公');
    ['exportSave', 'importSave', 'importFile'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.style.display = 'none';
    });
    var si = document.getElementById('setSaveInfo');
    if (si) si.textContent = '账户存档 · 右下角「档」管理';
  }
  function renderList() {
    if (!modal) return;
    var note = document.getElementById('accActiveNote');
    var acc = active();
    if (note) note.textContent = '当前账户：' + (acc ? acc.name : '-') + ' · 每个账户独立存档；自动保存，保留 3 份备份';
    var box = document.getElementById('accList');
    if (!box) return;
    box.innerHTML = (meta.accounts || []).map(function (a) {
      var keys = Object.keys(a.data || {}).length;
      var last = a.last ? new Date(a.last).toLocaleString() : '空档';
      return `<div class="acc-row${meta.active === a.id ? ' active' : ''}" data-id="${a.id}">
        <div class="an"><b>${escapeHtml(a.name)}${a.pin ? ' 🔒' : ''}</b><span>${last} · ${keys} 项</span></div>
        <button data-act="switch">${meta.active === a.id ? '当前' : '切换'}</button>
        <button data-act="rename" class="ghost">改名</button>
        <button data-act="pin" class="ghost">PIN</button>
        <button data-act="del" class="ghost">删除</button>
      </div>`;
    }).join('');
    box.querySelectorAll('.acc-row').forEach(function (row) {
      var id = row.getAttribute('data-id');
      row.querySelectorAll('button').forEach(function (b) {
        b.onclick = function () {
          var act = b.getAttribute('data-act');
          if (act === 'switch') switchAccount(id);
          else if (act === 'rename') renameAccount(id);
          else if (act === 'pin') setPin(id);
          else if (act === 'del') deleteAccount(id);
        };
      });
    });
  }
  function escapeHtml(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function openModal() {
    ensureUI();
    flush(false);
    renderList();
    modal.hidden = false;
    var ta = document.getElementById('accIo');
    if (ta) ta.hidden = true;
    var acts = document.getElementById('accIoActions');
    if (acts) acts.hidden = true;
  }

  window.SGAccount = {
    open: openModal,
    exportCurrent: exportCurrent,
    importCurrent: importCurrent,
    activeName: function () { var a = active(); return a ? a.name : ''; },
    _meta: function () { return meta; }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ensureUI);
  else ensureUI();
})();
