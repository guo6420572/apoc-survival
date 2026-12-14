/* 战斗引擎 Worker（Pyodide 版）：直接跑正式版 Python 引擎，277 条人物特性原样生效
   与旧 worker 接口一致：收到 {id, path, query, body}，回 {id, status, json}，加载期发 {type:'progress'} */
var SITE = new URL('../', self.location.href).href;
var FILES = [
  'py/pyapi.py', 'py/data.json', 'py/bio.json', 'py/levels_cal.json', 'py/levels_auto.json',
  'py/engine/__init__.py', 'py/engine/core.py', 'py/engine/api.py',
  'py/engine/traits.py',
  'py/engine/traits_data1.py', 'py/engine/traits_data2.py',
  'py/engine/traits_data3.py', 'py/engine/traits_data4.py'
];
var BUILD = '20261214balance';
var ready = null;

function progress(t) { self.postMessage({ type: 'progress', text: t }); }

function boot() {
  importScripts(new URL('pyodide/pyodide.js', SITE).href);
  progress('正在加载战斗引擎…');
  return loadPyodide({ indexURL: new URL('pyodide/', SITE).href }).then(function (py) {
    progress('正在装载战斗数据…');
    py.FS.mkdirTree('/py/engine');
    var chain = Promise.resolve();
    FILES.forEach(function (f) {
      chain = chain.then(function () {
        return fetch(new URL(f + '?v=' + BUILD, SITE).href, { cache: 'no-store' }).then(function (r) {
          if (!r.ok) throw new Error('缺少文件 ' + f + '（' + r.status + '）');
          return r.arrayBuffer();
        }).then(function (buf) {
          py.FS.writeFile('/' + f, new Uint8Array(buf));
        });
      });
    });
    return chain.then(function () {
      py.runPython("import sys\nif '/py' not in sys.path: sys.path.insert(0, '/py')\nimport pyapi\n_handle_json = pyapi.handle_json\n");
      progress('');
      return py;
    });
  });
}

self.onmessage = function (e) {
  var d = e.data || {};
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