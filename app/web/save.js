/* 《三国·将星录》本机存档层
 * 作用：localStorage 里所有 sg_ 开头的键，实时同步到 saves/<档案>.json。
 *       - 启动时优先用服务端快照覆盖本地（清缓存/换浏览器不会丢档）
 *       - 服务端没有档而本地有 → 自动迁移上传
 *       - 写入走 debounce 1.5s 批量推送，关页面前 sendBeacon 兜底
 *       - 提供档案切换/新建/导出/导入（window.SGSave）
 * 不触碰任何游戏逻辑，只接管存储读写。
 */
(function () {
  'use strict';

  var NS = 'sg_';
  var PKEY = 'sgp_profile';
  var LS = window.localStorage;
  var rawSet = Storage.prototype.setItem;
  var rawGet = Storage.prototype.getItem;
  var rawDel = Storage.prototype.removeItem;

  var cur = profileName();
  var dirty = {};
  var timer = null;
  var status = 'init';
  var lastSync = '';
  var lastRev = 0;
  var listeners = [];
  var uiEl = null;

  function profileName() {
    var v = '';
    try { v = rawGet.call(LS, PKEY) || ''; } catch (e) {}
    v = String(v).replace(/[^\w\u4e00-\u9fa5-]/g, '');
    if (!v || v.length > 24) v = 'main';
    return v;
  }

  function collectLocal() {
    var out = {};
    try {
      for (var i = 0; i < LS.length; i++) {
        var k = LS.key(i);
        if (k && k.indexOf(NS) === 0) out[k] = rawGet.call(LS, k);
      }
    } catch (e) {}
    return out;
  }

  function writeLocal(map) {
    for (var k in map) {
      var v = map[k];
      try {
        if (v === null || v === undefined) rawDel.call(LS, k);
        else rawSet.call(LS, k, String(v));
      } catch (e) {}
    }
  }

  function clearLocal() {
    var keys = [];
    try {
      for (var i = 0; i < LS.length; i++) {
        var k = LS.key(i);
        if (k && k.indexOf(NS) === 0) keys.push(k);
      }
    } catch (e) {}
    for (var j = 0; j < keys.length; j++) {
      try { rawDel.call(LS, keys[j]); } catch (e) {}
    }
  }

  function notify() {
    for (var i = 0; i < listeners.length; i++) {
      try { listeners[i](status, lastSync); } catch (e) {}
    }
  }

  /* ---------- 启动：与服务端握手 ---------- */
  function fetchSnapSync() {
    try {
      var xhr = new XMLHttpRequest();
      xhr.open('GET', '/api/save?p=' + encodeURIComponent(cur), false);
      xhr.send(null);
      if (xhr.status === 200) {
        var r = JSON.parse(xhr.responseText);
        return (r && r.snapshot) || null;
      }
    } catch (e) {}
    return null;
  }

  var snap = fetchSnapSync();
  var serverData = (snap && snap.data) || null;
  var hasServer = !!(serverData && Object.keys(serverData).length);
  var localAll = collectLocal();
  var hasLocal = Object.keys(localAll).length > 0;

  if (hasServer) {
    // 服务端为准：覆盖本地；本地独有的键（新模块/首次迁移）保留并补传
    writeLocal(serverData);
    var extra = {};
    for (var k in localAll) if (!(k in serverData)) extra[k] = localAll[k];
    for (var k2 in extra) dirty[k2] = extra[k2];
    status = 'synced';
    lastSync = (snap && snap.updated) || '';
    lastRev = (snap && snap.revision) || 0;
    if (Object.keys(dirty).length) schedule();
  } else if (hasLocal) {
    // 首次运行：把浏览器里的老档迁到本机文件
    for (var k3 in localAll) dirty[k3] = localAll[k3];
    status = 'migrating';
    flush(true);
  } else {
    status = 'empty';
  }

  /* ---------- 推送 ---------- */
  function saveUrl() {
    return '/api/save?p=' + encodeURIComponent(cur);
  }

  function schedule() {
    if (timer) clearTimeout(timer);
    timer = setTimeout(function () { flush(false); }, 1500);
  }

  function flush(beacon) {
    if (timer) { clearTimeout(timer); timer = null; }
    var keys = Object.keys(dirty);
    if (!keys.length) return;
    var payload = {};
    for (var i = 0; i < keys.length; i++) payload[keys[i]] = dirty[keys[i]];

    if (beacon && navigator.sendBeacon) {
      try {
        var blob = new Blob([JSON.stringify({ data: payload })], { type: 'application/json' });
        if (navigator.sendBeacon(saveUrl(), blob)) {
          for (var b = 0; b < keys.length; b++)
            if (dirty[keys[b]] === payload[keys[b]]) delete dirty[keys[b]];
          return;
        }
      } catch (e) {}
    }

    try {
      var xhr = new XMLHttpRequest();
      xhr.open('POST', saveUrl(), true);
      xhr.setRequestHeader('Content-Type', 'application/json');
      xhr.onload = function () {
        if (xhr.status === 200) {
          try {
            var r = JSON.parse(xhr.responseText);
            if (r && r.ok) {
              for (var j = 0; j < keys.length; j++)
                if (dirty[keys[j]] === payload[keys[j]]) delete dirty[keys[j]];
              lastSync = r.updated || lastSync;
              lastRev = r.revision || lastRev;
              status = 'synced';
              notify();
              return;
            }
          } catch (e) {}
        }
        status = 'error';
        notify();
        schedule();
      };
      xhr.onerror = function () { status = 'error'; notify(); schedule(); };
      xhr.send(JSON.stringify({ data: payload }));
    } catch (e) { status = 'error'; }
  }

  function flushSync() {
    if (timer) { clearTimeout(timer); timer = null; }
    var keys = Object.keys(dirty);
    if (!keys.length) return true;
    var payload = {};
    for (var i = 0; i < keys.length; i++) payload[keys[i]] = dirty[keys[i]];
    try {
      var xhr = new XMLHttpRequest();
      xhr.open('POST', saveUrl(), false);
      xhr.setRequestHeader('Content-Type', 'application/json');
      xhr.send(JSON.stringify({ data: payload }));
      if (xhr.status === 200) { dirty = {}; return true; }
    } catch (e) {}
    return false;
  }

  /* ---------- 劫持写入 ---------- */
  Storage.prototype.setItem = function (k, v) {
    rawSet.call(this, k, v);
    if (this === LS && typeof k === 'string' && k.indexOf(NS) === 0) {
      dirty[k] = String(v);
      if (status !== 'migrating') status = 'dirty';
      schedule();
    }
  };

  Storage.prototype.removeItem = function (k) {
    rawDel.call(this, k);
    if (this === LS && typeof k === 'string' && k.indexOf(NS) === 0) {
      dirty[k] = null;
      if (status !== 'migrating') status = 'dirty';
      schedule();
    }
  };

  setInterval(function () {
    if (Object.keys(dirty).length) flush(false);
  }, 30000);

  window.addEventListener('beforeunload', function () { flush(true); });
  window.addEventListener('pagehide', function () { flush(true); });
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') flush(true);
  });

  /* ---------- 对外接口 ---------- */
  function apiList(cb) {
    try {
      var xhr = new XMLHttpRequest();
      xhr.open('GET', '/api/saves', true);
      xhr.onload = function () {
        try { cb(JSON.parse(xhr.responseText).list || []); } catch (e) { cb([]); }
      };
      xhr.onerror = function () { cb([]); };
      xhr.send(null);
    } catch (e) { cb([]); }
  }

  function switchTo(name) {
    name = String(name || '').replace(/[^\w\u4e00-\u9fa5-]/g, '');
    if (!name) return false;
    if (!flushSync()) return false;          // 先确保当前档写实，否则拒绝切换
    clearLocal();                            // 清掉本地缓存，避免把旧档内容带进新档
    rawSet.call(LS, PKEY, name);
    location.reload();
    return true;
  }

  function exportFile() {
    flushSync();
    var dump = { game: '三国将星录', profile: cur, exported: new Date().toISOString(), data: collectLocal() };
    var blob = new Blob([JSON.stringify(dump, null, 2)], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = '将星录存档_' + cur + '_' +
      new Date().toISOString().slice(0, 10).replace(/-/g, '') + '.json';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () {
      URL.revokeObjectURL(a.href);
      if (a.parentNode) a.parentNode.removeChild(a);
    }, 400);
  }

  function importFile(file, done) {
    if (!file) return;
    var fr = new FileReader();
    fr.onload = function () {
      try {
        var obj = JSON.parse(fr.result);
        var data = (obj && obj.data) || obj;
        var n = 0, map = {};
        for (var k in data) {
          if (k.indexOf(NS) === 0 && typeof data[k] === 'string') { map[k] = data[k]; n++; }
        }
        if (!n) { done && done(false, 0); return; }
        writeLocal(map);
        for (var k2 in map) dirty[k2] = map[k2];
        flushSync();
        done && done(true, n);
        setTimeout(function () { location.reload(); }, 600);
      } catch (e) { done && done(false, 0); }
    };
    fr.onerror = function () { done && done(false, 0); };
    fr.readAsText(file, 'utf-8');
  }

  window.SGSave = {
    get profile() { return cur; },
    get status() { return status; },
    get lastSync() { return lastSync; },
    get revision() { return lastRev; },
    list: apiList,
    switchTo: switchTo,
    exportFile: exportFile,
    importFile: importFile,
    flush: function () { flush(false); },
    on: function (fn) { if (typeof fn === 'function') listeners.push(fn); },
    openPanel: function () { openPanel(); }
  };

  /* ---------- 档案面板（自绘，不依赖游戏 DOM） ---------- */
  var CSS = ''
    + '#sgp-mask{position:fixed;inset:0;background:rgba(4,8,7,.72);z-index:9999;display:none;'
    + 'align-items:center;justify-content:center;font-family:inherit}'
    + '#sgp-box{width:min(92vw,360px);max-height:80vh;overflow:auto;background:linear-gradient(180deg,#16211e,#0d1715);'
    + 'border:1px solid rgba(195,164,104,.55);border-radius:10px;padding:16px 16px 12px;'
    + 'box-shadow:0 12px 40px rgba(0,0,0,.6);color:#d9cfb8;font-size:13px}'
    + '#sgp-box h3{margin:0 0 10px;font-size:15px;color:#e6c98a;letter-spacing:2px;font-weight:600}'
    + '#sgp-box .sgp-row{display:flex;justify-content:space-between;gap:8px;padding:5px 0;'
    + 'border-bottom:1px dashed rgba(195,164,104,.18);color:#9fb0a4}'
    + '#sgp-box .sgp-row b{color:#e0d5bd;font-weight:500}'
    + '#sgp-list{margin:10px 0 4px;border:1px solid rgba(127,165,149,.25);border-radius:6px;overflow:hidden}'
    + '#sgp-list .sgp-item{display:flex;align-items:center;justify-content:space-between;gap:6px;'
    + 'padding:7px 9px;border-bottom:1px solid rgba(127,165,149,.14)}'
    + '#sgp-list .sgp-item:last-child{border-bottom:0}'
    + '#sgp-list .sgp-item.on{background:rgba(127,165,149,.14)}'
    + '#sgp-list .sgp-meta{font-size:11px;color:#7f8f86;margin-top:2px}'
    + '#sgp-btns{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}'
    + '#sgp-btns button{flex:1 1 46%;padding:7px 8px;background:rgba(22,33,30,.9);color:#cfe3d8;'
    + 'border:1px solid rgba(127,165,149,.45);border-radius:4px;font-size:12px;cursor:pointer}'
    + '#sgp-btns button:hover{background:rgba(127,165,149,.22);color:#fff}'
    + '#sgp-btns button.pri{border-color:rgba(195,164,104,.7);color:#e6c98a}'
    + '#sgp-tip{margin-top:9px;font-size:11px;color:#8b9a91;line-height:1.5}'
    + '#sgp-close{position:sticky;top:0;float:right;cursor:pointer;color:#9fb0a4;font-size:16px;'
    + 'line-height:1;padding:0 0 6px 6px}'
    + '#sgp-entry{position:fixed;right:10px;bottom:46px;z-index:9998;padding:4px 9px;'
    + 'font-size:11px;color:#a8b8ad;background:rgba(13,23,21,.82);'
    + 'border:1px solid rgba(127,165,149,.4);border-radius:4px;cursor:pointer}'
    + '#sgp-entry:hover{color:#e6c98a;border-color:rgba(195,164,104,.6)}';

  function installCSS() {
    if (document.getElementById('sgp-style')) return;
    var s = document.createElement('style');
    s.id = 'sgp-style';
    s.textContent = CSS;
    document.head.appendChild(s);
  }

  function fmtSize(n) {
    if (!n) return '0 B';
    if (n < 1024) return n + ' B';
    return n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.round(n / 1024) + ' KB';
  }

  function openPanel() {
    installCSS();
    if (uiEl) { uiEl.style.display = 'flex'; refreshPanel(); return; }
    uiEl = document.createElement('div');
    uiEl.id = 'sgp-mask';
    uiEl.style.display = 'flex';
    uiEl.innerHTML = ''
      + '<div id="sgp-box">'
      + '<span id="sgp-close">✕</span>'
      + '<h3>档 案</h3>'
      + '<div class="sgp-row"><span>当前档案</span><b id="sgp-cur">-</b></div>'
      + '<div class="sgp-row"><span>最近保存</span><b id="sgp-time">-</b></div>'
      + '<div class="sgp-row"><span>存放位置</span><b>saves/&lt;档案&gt;.json</b></div>'
      + '<div id="sgp-list"></div>'
      + '<div id="sgp-btns">'
      + '<button class="pri" data-act="save">立即保存</button>'
      + '<button data-act="new">新建档案</button>'
      + '<button data-act="export">导出存档</button>'
      + '<button data-act="import">导入存档</button>'
      + '</div>'
      + '<div id="sgp-tip">每次写入都会在 saves/ 下留 3 份历史备份，坏档可回退；清浏览器缓存不会影响本机存档。</div>'
      + '<input type="file" id="sgp-file" accept=".json,application/json" style="display:none">'
      + '</div>';
    document.body.appendChild(uiEl);

    uiEl.addEventListener('click', function (e) {
      var t = e.target;
      if (t.id === 'sgp-close' || (t === uiEl)) { uiEl.style.display = 'none'; return; }
      var act = t.getAttribute && t.getAttribute('data-act');
      if (act === 'save') {
        flushSync(); status = 'synced'; notify();
        refreshPanel();
        toast('已保存到本机');
      } else if (act === 'new') {
        var n = prompt('新建档案名（字母/数字/中文，不超过 24 字）', '');
        if (n) {
          var ok = switchTo(n);
          if (!ok) toast('当前档保存失败，已取消切换');
        }
      } else if (act === 'export') {
        exportFile();
      } else if (act === 'import') {
        document.getElementById('sgp-file').click();
      } else if (act === 'use') {
        var to = t.getAttribute('data-p');
        if (to && to !== cur) {
          if (!switchTo(to)) toast('当前档保存失败，已取消切换');
        }
      }
    });

    document.getElementById('sgp-file').addEventListener('change', function () {
      var f = this.files && this.files[0];
      if (!f) return;
      importFile(f, function (ok, n) {
        toast(ok ? ('已导入 ' + n + ' 项，即将重载') : '文件里没有可识别的存档');
      });
    });

    refreshPanel();
  }

  function refreshPanel() {
    if (!uiEl) return;
    var set = function (id, txt) {
      var el = document.getElementById(id);
      if (el) el.textContent = txt;
    };
    set('sgp-cur', cur + '　rev ' + lastRev);
    set('sgp-time', lastSync || '（尚未写入）');
    apiList(function (list) {
      var box = document.getElementById('sgp-list');
      if (!box) return;
      if (!list.length) { box.innerHTML = '<div class="sgp-item"><span class="sgp-meta">还没有本机存档</span></div>'; return; }
      var html = '';
      for (var i = 0; i < list.length; i++) {
        var it = list[i];
        html += '<div class="sgp-item' + (it.profile === cur ? ' on' : '') + '">'
          + '<div><div><b>' + esc(it.profile) + '</b>' + (it.profile === cur ? '　<span style="color:#e6c98a">当前</span>' : '') + '</div>'
          + '<div class="sgp-meta">rev ' + it.revision + ' · ' + esc(it.updated || '-') + ' · ' + fmtSize(it.size) + ' · ' + it.keys + ' 项</div></div>'
          + (it.profile === cur ? '' : '<button data-act="use" data-p="' + esc(it.profile) + '" style="padding:3px 8px;font-size:11px;background:transparent;color:#cfe3d8;border:1px solid rgba(127,165,149,.45);border-radius:3px;cursor:pointer">切换</button>')
          + '</div>';
      }
      box.innerHTML = html;
    });
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function toast(msg) {
    installCSS();
    var d = document.createElement('div');
    d.textContent = msg;
    d.style.cssText = 'position:fixed;left:50%;bottom:90px;transform:translateX(-50%);z-index:10000;' +
      'padding:7px 14px;background:rgba(13,23,21,.94);border:1px solid rgba(195,164,104,.6);' +
      'border-radius:4px;color:#e6c98a;font-size:12px';
    document.body.appendChild(d);
    setTimeout(function () { if (d.parentNode) d.parentNode.removeChild(d); }, 1600);
  }

  /* ---------- 入口按钮（右下角，紧贴底部导航之上） ---------- */
  function mountEntry() {
    installCSS();
    if (document.getElementById('sgp-entry')) return;
    var b = document.createElement('div');
    b.id = 'sgp-entry';
    b.textContent = '档';
    b.title = '档案 / 本机存档';
    b.addEventListener('click', openPanel);
    document.body.appendChild(b);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountEntry);
  } else {
    mountEntry();
  }

  // 启动页那句"本地存档 · 自动保存"改成真实状态
  setTimeout(function () {
    var foot = document.getElementById('menuFoot');
    if (foot) foot.textContent = '本机存档 · 自动备份（saves/' + cur + '.json）';
    var info = document.getElementById('setSaveInfo');
    if (info) info.textContent = '本机存档 · ' + cur + ' · 自动备份';
  }, 800);

  notify();
})();
