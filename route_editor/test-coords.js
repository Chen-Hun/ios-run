// 验证 route-editor/index.html 里实际发布的坐标函数（不是重写一份）
const fs = require('fs');
const html = fs.readFileSync('index.html', 'utf8');

function extractFunction(src, name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('not found: ' + name);
  let i = src.indexOf('{', start), depth = 0, end = -1;
  for (let j = i; j < src.length; j++) {
    if (src[j] === '{') depth++;
    else if (src[j] === '}') { depth--; if (depth === 0) { end = j; break; } }
  }
  return src.slice(start, end + 1);
}

const consts = (() => {
  const a = html.indexOf('var X_PI');
  const b = html.indexOf('var EE = 0.00669342162296594323;');
  return html.slice(a, b + 'var EE = 0.00669342162296594323;'.length);
})();

const code = consts + '\n' +
  ['gcj02ToBd09', 'bd09ToGcj02', 'haversine', 'loopLength']
    .map(n => extractFunction(html, n)).join('\n') +
  '\nmodule.exports = { gcj02ToBd09, bd09ToGcj02, haversine, loopLength };';

fs.writeFileSync('_funcs.js', code);
const { gcj02ToBd09, bd09ToGcj02, haversine, loopLength } = require('./_funcs.js');
fs.unlinkSync('_funcs.js');

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✅ ' + name + (detail ? '  ' + detail : '')); }
  else { fail++; console.log('  ❌ ' + name + (detail ? '  ' + detail : '')); }
}

// ---------- 1. 坐标转换自洽性 ----------
console.log('\n[1] GCJ-02 <-> BD-09 往返');
const samples = [
  [120.7442, 30.5318, '海宁操场'],
  [120.7550, 30.5300, '杭州下沙'],
  [116.4040, 39.9150, '北京'],
  [113.2644, 23.1291, '广州'],
];
for (const [lng, lat, nm] of samples) {
  const b = gcj02ToBd09(lng, lat);
  const g = bd09ToGcj02(b.lng, b.lat);
  const err = haversine({ lng, lat }, g);
  // BD-09/GCJ-02 互转本身是近似公式，往返残差约 4~10cm，物理上可忽略
  check(nm + ' 往返误差 < 20cm', err < 0.2, err.toFixed(4) + ' m');
}

// ---------- 2. 与仓库自带示例路线的一致性 ----------
console.log('\n[2] 导入仓库示例路线再导出，是否还原');
const raw = fs.readFileSync((process.env.ROUTE_SAMPLE || '../routes/swust-track.txt'), 'utf8').trim();
const pts = JSON.parse('[' + raw + ']').map(o => ({ lng: parseFloat(o.lng), lat: parseFloat(o.lat) }));

// 编辑器导入：BD-09 -> GCJ-02（地图显示）
const displayed = pts.map(p => {
  const g = bd09ToGcj02(p.lng, p.lat);
  return { lng: +g.lng.toFixed(13), lat: +g.lat.toFixed(13) };
});
// 编辑器导出：GCJ-02 -> BD-09
const reExported = displayed.map(p => gcj02ToBd09(p.lng, p.lat));

let maxErr = 0, maxIdx = 0;
for (let i = 0; i < pts.length; i++) {
  const e = haversine(pts[i], reExported[i]);
  if (e > maxErr) { maxErr = e; maxIdx = i; }
}
check('还原误差 < 1m', maxErr < 1.0, '最大 ' + maxErr.toFixed(4) + ' m @点' + (maxIdx + 1) + '，共 ' + pts.length + ' 点');

// ---------- 3. 长度计算 ----------
console.log('\n[3] 长度计算');
const lenOrig = loopLength(pts);
const lenRe = loopLength(displayed);
check('原文件圈长在 300~600m 之间', lenOrig > 300 && lenOrig < 600, lenOrig.toFixed(1) + ' m');
check('显示后圈长一致(<0.5m)', Math.abs(lenOrig - lenRe) < 0.5, lenRe.toFixed(1) + ' m');

// ---------- 4. 导出字符串格式与项目解析器兼容 ----------
console.log('\n[4] 导出格式');
const exportedStr = reExported.map(b =>
  '{"lng":"' + b.lng.toFixed(13) + '","lat":"' + b.lat.toFixed(13) + '"}').join(',');
check('无空格，逗号分隔', !/ /.test(exportedStr) && exportedStr.split('},{').length === pts.length);
check('13 位小数', /"lng":"\d+\.\d{13}"/.test(exportedStr));
console.log('  样例: ' + exportedStr.slice(0, 78) + '…');

// 用 Python ast.literal_eval 的等价语法校验（JSON 同构）
const reparsed = JSON.parse('[' + exportedStr + ']');
check('可被 JSON/ast.literal_eval 解析', reparsed.length === pts.length && typeof reparsed[0].lng === 'string');

console.log('\n================ ' + pass + ' 通过, ' + fail + ' 失败 ================');
process.exit(fail ? 1 : 0);
