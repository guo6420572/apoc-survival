/* JS 战斗引擎 Worker（无 Pyodide）：接口与旧版一致 */
'use strict';
importScripts('engine.js');
let loading = null;
function boot() {
  if (!loading) {
    self.postMessage({ type: 'progress', text: '正在加载战斗数据…' });
    loading = fetch('../data/combat.json').then(function (r) { return r.json(); }).then(function (obj) {
      loadCombat(obj);
      self.postMessage({ type: 'progress', text: '' });
    });
  }
  return loading;
}
self.onmessage = async function (e) {
  var d = e.data, id = d.id;
  try {
    await boot();
    var out = handle(d.path, d.query || {}, d.body || {});
    self.postMessage({ id: id, status: out[0], json: out[1] });
  } catch (err) {
    self.postMessage({ id: id, error: String((err && err.message) || err) });
  }
};
