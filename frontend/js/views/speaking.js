/* TASK-0080 v4.0 口语体检：四维雷达图（纯 SVG 多边形，零依赖）+ 综合分/CEFR 参考档
   + CAT 自适应定级步进入口（POST /api/assessment/adaptive/step）。

   数据契约（backend/routers/speaking.py 与 assessment.py，本车道只读消费）：
   - GET /api/speaking/report → {overall{score,cefr_ref,note,weights}, dimensions{四维:
     key/name/weight/source/score/status/metrics}, honesty{cefr_disclaimer,b2_boundary},
     snapshot_id}；status≠'ok' 即"数据积累中"，前端只降级展示、绝不出假分。
   - POST /api/assessment/adaptive/step body{answers:[{id,answer_idx}]}：服务端无状态全量
     重放轨迹；未定档 → {finished:false,next_question,progress{asked,current_level}}；
     定档 → {finished:true,result{level,trail,decisions,rules_zh,interpretation_zh,
     persisted,next_retest_at,…}}。

   车道边界：视图切换自管（镜像 listen/pron_coach 先例，switchView 他人车道零改动）；
   反向兜底（别的视图切走本页）用 document 捕获阶段监听 .view-tab，不改 growth.js。
   历史快照：后端当前只有快照写入、无列表端点 → history 区块代码就绪，
   data.history（数组）一旦返回即自动渲染，无字段时整块隐藏（绝不伪造历史）。
 */
import { apiRequest } from '../api.js';
import { FALLBACK_PROFILE, esc, notify, state } from '../store.js';
import { renderTop } from './chat.js';

/* ---------------- 本地状态 ---------------- */

const speak = {
  loaded: false,   // 本会话是否已成功拉过报告（报告 GET 带落快照副作用，避免每次切页都写）
  report: null     // GET /api/speaking/report 的 data
};
const cat = {
  phase: 'entry',  // entry | quiz | result
  answers: [],     // 已提交给服务端的作答轨迹（[{id,answer_idx}]，失败即回退尾步）
  q: null,         // 当前题（next_question 公开 5 字段）
  progress: null,  // {asked, current_level}
  busy: false,     // 请求在途（防双击重复提交）
  result: null     // 定档结果
};

// 雷达四维固定顺序（与后端 dimensions 键序一致：上/右/下/左）
const DIM_ORDER = ['fluency', 'accuracy', 'complexity', 'engagement'];
const DIM_NAMES = { fluency:'流利度', accuracy:'准确度', complexity:'复杂度', engagement:'互动性' };
// 准确度趋势中文（后端 trend 字段；insufficient 不展示，禁施压只说事实）
const TREND_ZH = {
  improving: '近 7 天比之前更准 ↑',
  flat: '保持平稳 →',
  worsening: '近 7 天纠错多了点，慢慢来 →'
};

/* ---------------- 视图切换（自管 + 反向兜底） ---------------- */

function switchSpeakingView(name){
  const on = name === 'speaking';
  // 隐藏其余全部视图（含 listen/pron_coach 自管视图），防两视图重叠（TASK-0068 教训）
  ['viewToday','viewChat','viewRead','viewListen','viewAssessment','viewExam',
   'viewGrowth','viewRoadmap','viewProncoach','viewSpeaking']
    .forEach(id => { const el = document.getElementById(id); if (el) el.classList.toggle('hidden', id !== 'viewSpeaking'); });
  ['tabToday','tabChat','tabRead','tabListen','tabAssessment','tabExam',
   'tabGrowth','tabRoadmap','tabProncoach','tabSpeaking']
    .forEach(id => { const el = document.getElementById(id); if (el) el.classList.toggle('on', on && id === 'tabSpeaking'); });
  if (on) {
    const vv = document.getElementById('viewSpeaking'); if(vv) vv.scrollTop=0;
    initSpeakReport(true);  // TASK-0080 验收修复 D1：体检报告反映当前状态，每次切进强制重拉（原 false 只在首进拉一次，之后永远渲染缓存）
  }
}

// 反向兜底：growth.js/listen.js 的 switch 不认识本视图，从本页点其他 tab 时由这里先隐藏
// （捕获阶段先于 inline onclick 执行，随后原 switch 正常切换；TASK-0068 两视图重叠教训）。
// 本监听不修改任何他人车道文件。
document.addEventListener('click', function(e){
  const tab = e.target && e.target.closest ? e.target.closest('.view-tab') : null;
  if(!tab || tab.id === 'tabSpeaking') return;
  const v = document.getElementById('viewSpeaking');
  if(v && !v.classList.contains('hidden')) v.classList.add('hidden');
  const t = document.getElementById('tabSpeaking');
  if(t) t.classList.remove('on');
}, true);

/* ---------------- 报告拉取与渲染 ---------------- */

async function initSpeakReport(force){
  if(speak.loaded && !force) return;
  const wrap = document.getElementById('speakWrap');
  if(!wrap) return;
  if(!speak.report) wrap.innerHTML = '<div class="speak-empty">正在生成体检报告…</div>';
  let d = null;
  try { d = await apiRequest('/api/speaking/report'); } catch(e){ d = null; }
  if(d){
    speak.report = d;
    speak.loaded = true;
    renderReport();
  } else if(!speak.report){
    // 业务错误已由 apiRequest 统一 toast；这里给温和的重试入口
    wrap.innerHTML = '<div class="speak-empty">体检报告暂时没准备好，稍后再试试 🌱<br>' +
      '<button class="speak-btn" onclick="speakReportReload()">再试一次</button></div>';
  }
}

function speakReportReload(){ initSpeakReport(true); }

function renderReport(){
  const wrap = document.getElementById('speakWrap');
  if(!wrap) return;
  const d = speak.report;
  if(!d){
    wrap.innerHTML = '<div class="speak-empty">体检报告还没就绪，点「刷新报告」再试一次 🌱</div>';
    return;
  }
  // 四维骨架：后端必返四键；万一缺维按"无数据"补位（绝不前端补假分）
  const dims = DIM_ORDER.map(k =>
    (d.dimensions && d.dimensions[k]) ||
    { key:k, name:DIM_NAMES[k], weight:null, source:'', score:null, status:'数据积累中', metrics:{} });
  wrap.innerHTML = `
    <div class="speak-head">
      <div>
        <h2>🗣️ 口语体检</h2>
        <p>流利度 · 准确度 · 复杂度 · 互动性——全部来自你真实的对话与跟读记录，是一份练习侧写，不是考试。</p>
      </div>
      <button class="speak-refresh" onclick="speakReportReload()">↻ 刷新报告</button>
    </div>
    <div class="speak-grid">
      <div class="speak-card speak-radar-card">
        ${radarSVG(dims)}
        ${overallHTML(d.overall || {}, d.honesty || {})}
      </div>
      <div class="speak-dims">${dims.map(dimCardHTML).join('')}</div>
    </div>
    ${historyHTML(d)}
    ${catSectionHTML()}`;
}

/* ---------------- 雷达图（纯 SVG，零依赖） ----------------
   顶点公式：第 i 维角度 a = -90° + i×90°（上→右→下→左顺时针），
   x = CX + r·cos(a)，y = CY + r·sin(a)，r = R × 分值/100。
   网格：0–100 每 20 分一环共 5 环，每环是与四轴对齐的四边形（四维图的网格
   环必须与轴同顶点数，"五边形网格"落地为"五环网格"）。
   无分维度顶点落在圆心（r=0）：形状自然塌向中心 + 标签显示 —，是诚实画法，
   不用邻点连线假插值。 */

function radarSVG(dims){
  const CX = 190, CY = 150, R = 95, LBL_R = 117;
  const pt = (i, r) => {
    const a = (-90 + i * 90) * Math.PI / 180;
    return [CX + r * Math.cos(a), CY + r * Math.sin(a)];
  };
  const poly = pts => pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
  const rings = [20, 40, 60, 80, 100].map(v =>
    `<polygon class="speak-ring" points="${poly([0,1,2,3].map(i => pt(i, R * v / 100)))}"/>`).join('');
  const axes = [0,1,2,3].map(i => {
    const p = pt(i, R);
    return `<line class="speak-axis" x1="${CX}" y1="${CY}" x2="${p[0].toFixed(1)}" y2="${p[1].toFixed(1)}"/>`;
  }).join('');
  const scale = [20, 40, 60, 80, 100].map(v => {
    const p = pt(0, R * v / 100);
    return `<text class="speak-scale" x="${(p[0]+6).toFixed(1)}" y="${(p[1]+3).toFixed(1)}">${v}</text>`;
  }).join('');
  const dataPts = dims.map((d, i) => {
    const v = (d.score == null) ? 0 : Math.max(0, Math.min(100, Number(d.score)));
    return pt(i, R * v / 100);
  });
  const data = `<polygon class="speak-data" points="${poly(dataPts)}"/>`;
  const dots = dataPts.map(p =>
    `<circle class="speak-dot" cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3.5"/>`).join('');
  const labels = dims.map((d, i) => {
    const p = pt(i, LBL_R);
    const anchor = i === 0 ? 'middle' : (i === 1 ? 'start' : (i === 2 ? 'middle' : 'end'));
    const dy = i === 0 ? -6 : (i === 2 ? 16 : 5);
    const val = (d.score == null) ? '—' : String(Math.round(Number(d.score)));
    return `<text class="speak-lbl" x="${p[0].toFixed(1)}" y="${(p[1]+dy).toFixed(1)}" text-anchor="${anchor}">${esc(d.name || DIM_NAMES[d.key] || d.key)} <tspan class="speak-lbl-v">${val}</tspan></text>`;
  }).join('');
  return `<svg class="speak-radar" viewBox="0 0 380 300" role="img" aria-label="口语四维雷达图">${rings}${axes}${scale}${data}${dots}${labels}</svg>`;
}

/* ---------------- 综合分 / 参考档 / 诚实边界 ---------------- */

function overallHTML(o, honesty){
  const has = o != null && o.score != null;
  const weights = (o && o.weights)
    ? Object.keys(o.weights).map(k => `${DIM_NAMES[k] || k} ${Math.round(o.weights[k] * 100)}%`).join(' · ')
    : '';
  return `
    <div class="speak-overall">
      <div class="speak-overall-score">${has ? Math.round(o.score) : '—'}${has ? '<span>/100</span>' : ''}</div>
      <div class="speak-overall-side">
        <span class="speak-cefr ${has ? '' : 'pend'}">${has ? '参考档 ' + esc(String(o.cefr_ref || '')) : '参考档待积累'}</span>
        ${o && o.note ? `<span class="speak-note">${esc(o.note)}</span>` : ''}
        ${weights ? `<span class="speak-note">权重：${esc(weights)}</span>` : ''}
      </div>
    </div>
    <div class="speak-honesty"><b>参考档上限 B1，B2 需真人实践。</b>${esc(honesty.cefr_disclaimer || '')} ${esc(honesty.b2_boundary || '')}</div>`;
}

/* ---------------- 四维卡片（来源说明 + 降级文案，status 驱动） ---------------- */

function dimMetricLine(d){
  if(d.status !== 'ok') return '';
  const m = d.metrics || {};
  if(d.key === 'fluency'){
    return `平均语速 ${m.mean_wpm != null ? m.mean_wpm : '—'} wpm · 每分钟停顿 ${m.mean_pauses_per_min != null ? m.mean_pauses_per_min : '—'} 次 · ${m.records || 0} 条跟读记录`;
  }
  if(d.key === 'accuracy'){
    const tr = m.trigger_rate == null ? '—' : (Math.round(m.trigger_rate * 1000) / 10) + '%';
    const trend = TREND_ZH[m.trend] || '';
    return `重述触发率 ${tr}（越低越准）${trend ? ' · ' + trend : ''} · ${m.total_user_turns || 0} 轮真实发言`;
  }
  if(d.key === 'complexity'){
    return `词汇多样性 TTR ${m.ttr != null ? m.ttr : '—'} · 句式覆盖 ${m.pattern_types_covered || 0}/4 · 平均每轮 ${m.mean_words_per_turn != null ? m.mean_words_per_turn : '—'} 词`;
  }
  return `${m.sessions || 0} 个会话 · 平均 ${m.avg_turns_per_session != null ? m.avg_turns_per_session : '—'} 轮/会话（满 ${m.target_turns_per_session || 8} 轮记满分）`;
}

function dimPendingLine(d){
  const m = d.metrics || {};
  if(d.key === 'fluency'){
    const n = (d.practice_footprint && d.practice_footprint.total) || 0;
    return n > 0
      ? `数据积累中——跟读已练 ${n} 次（只留次数不留录音）；语音数据落库后这一维自动出分`
      : '数据积累中——先去「发音教练」跟读几句，练习次数会先留痕';
  }
  if(d.key === 'accuracy'){
    return `数据积累中——已有 ${m.total_user_turns || 0} 轮真实发言（满 ${m.min_turns_required || 5} 轮出分），多聊几句就来`;
  }
  if(d.key === 'complexity'){
    return `数据积累中——已积累 ${m.turns || 0} 轮 / ${m.total_words || 0} 个词（需 ≥3 轮且 ≥30 词），继续聊就快了`;
  }
  return `数据积累中——已看出 ${m.sessions || 0} 个会话（需 ≥2 个），多来几天就攒起来了`;
}

function dimCardHTML(d){
  const ok = d.status === 'ok' && d.score != null;
  const weight = (d.weight != null) ? Math.round(d.weight * 100) : null;
  const metric = dimMetricLine(d);
  return `
    <div class="speak-dim ${ok ? '' : 'is-pend'}">
      <div class="speak-dim-head">
        <b>${esc(d.name || DIM_NAMES[d.key] || d.key)}</b>
        ${weight ? `<span class="speak-w">权重 ${weight}%</span>` : ''}
        <span class="speak-badge ${ok ? 'ok' : 'pend'}">${ok ? Math.round(d.score) + ' 分' : esc(d.status || '数据积累中')}</span>
      </div>
      ${metric ? `<div class="speak-metric">${esc(metric)}</div>` : ''}
      ${ok ? '' : `<div class="speak-pend-line">${esc(dimPendingLine(d))}</div>`}
      <div class="speak-src">数据来源：${esc(d.source || '—')}</div>
    </div>`;
}

/* ---------------- 历史快照（后端暂未返回 → 区块自动隐藏） ---------------- */

function historyHTML(d){
  const rows = (d && Array.isArray(d.history)) ? d.history : [];
  if(!rows.length) return '';
  const items = rows.slice(0, 10).map(h => {
    const has = h && h.overall_score != null;
    return `<div class="speak-hist-row">
      <span class="speak-hist-date">${esc(String((h && h.created_at) || '').slice(0, 10))}</span>
      <b>${has ? Math.round(h.overall_score) : '—'}</b>
      <span class="speak-cefr ${has ? '' : 'pend'}">${esc(String((h && h.cefr_ref) || ''))}</span>
    </div>`;
  }).join('');
  return `<div class="speak-card speak-hist"><div class="speak-card-title">🕰️ 历史快照</div>${items}</div>`;
}

/* ---------------- CAT 自适应定级（步进交互） ---------------- */

function catSectionHTML(){
  return `<div class="speak-card speak-cat-card">
    <div class="speak-card-title">🎯 CAT 自适应定级</div>
    <div id="speakCatBox">${catBodyHTML()}</div>
  </div>`;
}

function catBodyHTML(){
  if(cat.phase === 'quiz') return catQuizHTML();
  if(cat.phase === 'result') return catResultHTML();
  return `
    <p class="speak-cat-desc">比全量测试更快：从 A2 起步，连续答对 2 题升一档（B2 封顶），连续答错 2 题降一档（A1 保底），同一档作答满 2 题未升降即定档。</p>
    <button class="speak-btn" onclick="speakCatBegin()">开始自适应定级</button>
    <p class="speak-note">与「定级」页共用同一条落库规则：首次定级落库，之后重测只作练习、不覆盖。</p>`;
}

function catQuizHTML(){
  if(!cat.q) return '<div class="speak-loading">正在出题…</div>';
  const p = cat.progress || {};
  const opts = (Array.isArray(cat.q.options) ? cat.q.options : []).map((o, j) => `
    <button class="speak-opt" onclick="speakCatAnswer(${j})">
      <span class="speak-opt-key">${'ABCD'[j] || (j + 1)}</span><span>${esc(o)}</span>
    </button>`).join('');
  return `
    <div class="speak-cat-progress"><span>第 ${(p.asked || 0) + 1} 题</span><span>当前档 ${esc(p.current_level || '—')}</span></div>
    <div class="speak-cat-q">${esc(cat.q.question || '')}</div>
    <div class="speak-cat-opts">${opts}</div>
    <div class="speak-note">每答一题，下一题的难度就跟着调整一次。</div>`;
}

function renderCat(){
  const box = document.getElementById('speakCatBox');
  if(box) box.innerHTML = catBodyHTML();
}

async function speakCatBegin(){
  if(cat.busy) return;
  cat.busy = true;
  cat.answers = [];
  cat.q = null;
  cat.progress = null;
  cat.result = null;
  cat.phase = 'quiz';
  renderCat(); // 先出「正在出题…」骨架
  let r = null;
  try {
    r = await apiRequest('/api/assessment/adaptive/step', { method:'POST', body:{ answers: [] } });
  } catch(e){ r = null; notify('网络开小差了，稍后再试一次'); }
  cat.busy = false;
  if(!r){
    cat.phase = 'entry'; // 业务错误已 toast；回到入口态
  } else if(r.finished){
    cat.phase = 'result';
    cat.result = r.result || {};
    onCatFinished(cat.result);
  } else {
    cat.q = r.next_question || null;
    cat.progress = r.progress || null;
    if(!cat.q){ notify('取题失败，稍后再试'); cat.phase = 'entry'; }
  }
  renderCat();
}

function speakCatRestart(){ speakCatBegin(); }

async function speakCatAnswer(idx){
  const q = cat.q;
  if(!q || cat.busy || cat.phase !== 'quiz') return;
  const n = Array.isArray(q.options) ? q.options.length : 0;
  if(!Number.isInteger(idx) || idx < 0 || idx >= n) return;
  cat.busy = true;
  cat.answers.push({ id: q.id, answer_idx: idx });
  let r = null;
  try {
    r = await apiRequest('/api/assessment/adaptive/step', { method:'POST', body:{ answers: cat.answers.slice() } });
  } catch(e){ r = null; notify('网络开小差了，再点一次就好'); }
  if(!r){
    // 服务端无状态重放：失败的本步必须回退，否则轨迹错序会被 400 拒绝
    cat.answers.pop();
    cat.busy = false;
    renderCat();
    return;
  }
  if(r.finished){
    cat.phase = 'result';
    cat.result = r.result || {};
    onCatFinished(cat.result);
  } else {
    const nq = r.next_question || null;
    if(!nq){
      cat.answers.pop(); // 未定档又无下一题：同样回退本步让用户重试
      notify('下一题暂时没取到，再试一次');
    } else {
      cat.q = nq;
      cat.progress = r.progress || cat.progress;
    }
  }
  cat.busy = false;
  renderCat();
}

function onCatFinished(res){
  // 与 assessment.js 同款：CAT 首次定级已由后端落库 cefr_level，顶部等级即时刷新
  if(res && res.persisted){
    const level = String(res.level || 'A1');
    if(state.profile) state.profile.cefr_level = level;
    else state.profile = Object.assign({}, FALLBACK_PROFILE, { cefr_level: level });
    renderTop();
  }
}

function catResultHTML(){
  const r = cat.result || {};
  const trail = Array.isArray(r.trail) ? r.trail : [];
  const decisions = Array.isArray(r.decisions) ? r.decisions : [];
  const lc = r.level_counts || {};
  const rate = (r.rate != null) ? Math.round(r.rate * 100) : null;
  const trailRows = trail.map(t => `
    <div class="speak-trail-row">
      <span>第 ${t.seq != null ? t.seq : '?'} 题</span>
      <span class="speak-pill">${esc(t.level || '')}</span>
      <span>${esc(t.skill || '')}</span>
      <span class="${t.correct ? 'speak-ok' : 'speak-no'}">${t.correct ? '✓' : '✗'}</span>
    </div>`).join('');
  const decRows = decisions.map(dc =>
    `<div class="speak-dec"><b>${esc(dc.rule || '')}</b>${esc(dc.detail_zh || '')}</div>`).join('');
  const counts = ['A1','A2','B1','B2'].map(lv => lv + '×' + (lc[lv] || 0)).join(' · ');
  const retest = r.next_retest_at
    ? `<div class="speak-note">下次复测建议：${esc(String(r.next_retest_at).slice(0, 10))}（不着急，慢慢来）</div>` : '';
  return `
    <div class="speak-cat-result">
      <div class="speak-level-badge">${esc(r.level || '—')}</div>
      <div class="speak-cat-nums">共 ${r.asked != null ? r.asked : trail.length} 题 · 答对 ${r.correct || 0} 题${rate != null ? ' · 正确率 ' + rate + '%' : ''}</div>
      <div class="speak-metric">${esc(r.interpretation_zh || '')}</div>
      ${r.persisted === false ? '<div class="speak-note">已保留你更早的定级结果，本次当作练习测 🌱</div>' : ''}
      ${retest}
      <button class="speak-btn ghost" onclick="speakCatRestart()">再测一次</button>
      <details class="speak-trail">
        <summary>轨迹摘要（${trail.length} 题 · 判定过程）</summary>
        ${trailRows ? `<div class="speak-trail-list">${trailRows}</div><div class="speak-note">各档作答：${counts}</div>` : ''}
        ${decRows ? `<div class="speak-dec-list">${decRows}</div>` : ''}
        ${r.rules_zh ? `<div class="speak-note">${esc(r.rules_zh)}</div>` : ''}
      </details>
    </div>`;
}

export { speakCatAnswer, speakCatBegin, speakCatRestart, speakReportReload, switchSpeakingView };
