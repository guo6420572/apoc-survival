/* 战斗引擎 Worker（Pyodide 版）：直接跑正式版 Python 引擎，277 条人物特性原样生效
   与旧 worker 接口一致：收到 {id, path, query, body}，回 {id, status, json}，加载期发 {type:'progress'}
   2026-12-14：12 个引擎文件改为并行预取 + IndexedDB 本地缓存，二次进入秒开 */
var SITE = new URL('../', self.location.href).href;
var FILES = [
  'py/pyapi.py', 'py/data.json', 'py/bio.json', 'py/levels_cal.json', 'py/levels_auto.json',
  'py/engine/__init__.py', 'py/engine/core.py', 'py/engine/api.py',
  'py/engine/traits.py',
  'py/engine/traits_data1.py', 'py/engine/traits_data2.py',
  'py/engine/traits_data3.py', 'py/engine/traits_data4.py'
];
var BUILD = '20261215diff1';
var ready = null;

function progress(t) { self.postMessage({ type: 'progress', text: t }); }

/* ---------- 引擎文件本地缓存（IndexedDB；localStorage 放不下 750KB） ---------- */
var DB_NAME = 'sg_engine', DB_STORE = 'files';
function idb() {
  return new Promise(function (res, rej) {
    if (!self.indexedDB) return rej(new Error('no idb'));
    var req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = function () { req.result.createObjectStore(DB_STORE); };
    req.onsuccess = function () { res(req.result); };
    req.onerror = function () { rej(req.error || new Error('idb open failed')); };
  });
}
function idbGet(db, key) {
  return new Promise(function (res) {
    try {
      var tx = db.transaction(DB_STORE, 'readonly').objectStore(DB_STORE).get(key);
      tx.onsuccess = function () { res(tx.result || null); };
      tx.onerror = function () { res(null); };
    } catch (e) { res(null); }
  });
}
function idbPut(db, key, val) {
  return new Promise(function (res) {
    try {
      var st = db.transaction(DB_STORE, 'readwrite').objectStore(DB_STORE);
      st.put(val, key);
      st.onsuccess = function () { res(true); };
      st.onerror = function () { res(false); };
    } catch (e) { res(false); }
  });
}

/* 单个文件：先查缓存，未命中再下载并写回缓存 */
function loadOne(py, db, f, done) {
  var key = BUILD + '|' + f;
  var hit = db ? idbGet(db, key) : Promise.resolve(null);
  return hit.then(function (buf) {
    if (buf && buf.byteLength) {
      py.FS.writeFile('/' + f, new Uint8Array(buf));
      done();
      return;
    }
    return fetch(new URL(f + '?v=' + BUILD, SITE).href, { cache: 'force-cache' }).then(function (r) {
      if (!r.ok) throw new Error('缺少文件 ' + f + '（' + r.status + '）');
      return r.arrayBuffer();
    }).then(function (raw) {
      py.FS.writeFile('/' + f, new Uint8Array(raw));
      done();
      if (db) idbPut(db, key, raw);
    });
  });
}

function boot() {
  importScripts(new URL('pyodide/pyodide.js', SITE).href);
  progress('正在启动战斗引擎…');
  var t0 = Date.now();
  var dbPromise = idb().catch(function () { return null; });
  return Promise.all([loadPyodide({ indexURL: new URL('pyodide/', SITE).href }), dbPromise])
    .then(function (arr) {
      var py = arr[0], db = arr[1];
      progress('正在装载战斗数据 0/' + FILES.length + '…');
      py.FS.mkdirTree('/py/engine');
      var ok = 0;
      var tick = function () {
        ok += 1;
        if (ok >= FILES.length) progress('正在编译战斗引擎…');
        else if (ok % 4 === 0) progress('正在装载战斗数据 ' + ok + '/' + FILES.length + '…');
      };
      // 并行预取：13 个文件同一轮并发下载（原来是一条串行链，13 次往返叠加）
      return Promise.all(FILES.map(function (f) { return loadOne(py, db, f, tick); }))
        .then(function () {
          py.runPython("import sys\nif '/py' not in sys.path: sys.path.insert(0, '/py')\nimport pyapi\n_handle_json = pyapi.handle_json\n");
          progress('');
          try { self.postMessage({ type: 'ready', ms: Date.now() - t0 }); } catch (e) { /* ignore */ }
          return py;
        });
    })
    .catch(function (err) {
      ready = null;
      var msg = (err && (err.message || err)) || '未知错误';
      try { self.postMessage({ type: 'boot-error', message: String(msg).slice(0, 300) }); } catch (e) { /* ignore */ }
      throw err;
    });
}

self.onmessage = function (e) {
  var d = e.data || {};
  if (d.type === 'warm') { if (!ready) ready = boot(); return; }   // 页面空闲时提前预热
  if (!ready) ready = boot();
  ready.then(function (py) {
    var res;
    try {
      var fn = py.globals.get('_handle_json');
      res = fn(d.path || '', JSON.stringify(d.query || {}),
               JSON.stringify(d.body === undefined ? null : d.body));
    } catch (err) {
      self.postMessage({ id: d.id, error: '引擎执行失败：' + ((err && err.message) || err) });
      return;
    }
    var parsed;
    try { parsed = JSON.parse(res); } catch (err2) { parsed = { status: 500, json: { error: '引擎返回异常' } }; }
    self.postMessage({ id: d.id, status: parsed.status, json: parsed.json });
  }, function (err) {
    ready = null;
    self.postMessage({ id: d.id, error: '引擎加载失败：' + ((err && err.message) || err) });
  });
};
