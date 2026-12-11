// TASK-0116 P3 · S9 VN 前端接线。
// 边界：此处只提交契约 9 项证据，affinity / XP / flag / passed 一律只读展示；
// 判定权永远在服务端 vn_step_atomic。本模块只依赖 apiRequest 与 vn_engine.js 纯函数，
// 复用 chat 的文本/语音路径取得 user_turn_id（经 window 出口，不 import 云专有模块）。
import { apiRequest } from '../api.js';
import { hash32 } from '../vn_engine.js';

const CLIENT_VERSION = 'p4-s9-1';
const TURN_MIN_FALLBACK = { bibliotheque: 4, nuit_deadline: 2 };
const STEP_FIELDS = ['run_id', 'choice_id', 'dialogue_turn_ids', 'user_text_evidence',
  'idempotency_key', 'client_version', 'content_version', 'affinity_config_version', 'step_no'];
const EVIDENCE_FIELDS = ['text', 'channel', 'pattern_id', 'agree_text_id'];

// TASK-0122 P5：只读呈现标签。判定仍全在服务端，这里只把内部 id 翻译成人话。
const CHAR_LABELS = {
  chloe:'Chloé · 克洛伊', anais:'Anaïs · 阿奈斯', ines:'Inès · 伊内斯',
  yuna:'Yuna · 尤娜', lea:'Léa · 莱娅', manon:'Manon · 马侬', margot:'Margot · 玛戈'
};
const FAMILY_LABELS = {
  errands:'街角小事', cafe:'咖啡馆', wayfinding:'问路', health:'看医生',
  study:'图书馆', night_help:'深夜赶工', admin:'办事窗口', sport:'运动场'
};

function W(){ return globalThis.window || null; }
function doc(){ const w = W(); return w && w.document ? w.document : null; }
function byId(id){ const d = doc(); return d ? d.getElementById(id) : null; }
function notify(msg){ const w = W(); if(w && typeof w.notify === 'function') w.notify(msg); }
function esc(v){ const w = W(); if(w && typeof w.esc === 'function') return w.esc(v);
  return String(v == null ? '' : v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

// TASK-0136：步号只接受数字或非负整数数字串；非法值返回 null，由调用方保持原值。
function normalizeStepNo(raw){
  if(typeof raw !== 'number' && typeof raw !== 'string') return null;
  if(typeof raw === 'string' && raw.trim() === '') return null;
  const n = Number(raw);
  return Number.isFinite(n) && Number.isInteger(n) && n >= 0 ? n : null;
}

function ensureState(){
  const w = W();
  if(!w || !w.state) return null;
  if(!w.state.vn) w.state.vn = {
    run_id:null, scene:null, step_no:0, content_version:'', affinity_config_version:'',
    pendingTurnIds:[], currentIdemKey:null
  };
  const v = w.state.vn;
  if(!Array.isArray(v.pendingTurnIds)) v.pendingTurnIds = [];
  return v;
}

function newIdemKey(){
  const c = globalThis.crypto;
  if(c && typeof c.randomUUID === 'function') return c.randomUUID();
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function turnMin(v){
  const table = (v.defs && v.defs.turn_min) || TURN_MIN_FALLBACK;
  const id = v.scene && v.scene.event_id;
  return Math.max(0, Number(id && table[id]) || 0);
}

function versionMismatch(v, data){
  const sj = data && data.state_json;
  const cv = data && data.content_version;
  const av = data && data.affinity_config_version;
  return Boolean((cv && v.content_version && cv !== v.content_version)
    || (av && v.affinity_config_version && av !== v.affinity_config_version)
    || (sj && sj.content_version && v.content_version && sj.content_version !== v.content_version)
    || (sj && sj.affinity_config_version && v.affinity_config_version
        && sj.affinity_config_version !== v.affinity_config_version));
}

async function vnInit(){
  const v = ensureState();
  if(!v) return;
  if(!v.defs){
    const defs = await apiRequest('/api/vn/defs');
    if(!defs) return;
    v.defs = defs;
    v.content_version = defs.content_version || '';
    v.affinity_config_version = defs.affinity_config_version || '';
  }
  if(v.run_id) await vnRefreshState(false);
  vnRender();
}

async function vnRefreshState(show = true){
  const v = ensureState();
  if(!v || !v.run_id) return;
  const data = await apiRequest('/api/vn/state?run_id=' + encodeURIComponent(v.run_id));
  if(!data){
    if(show) notify('存档暂时读不到，稍后再试～');
    return;
  }
  v.stateJson = data.state_json || v.stateJson || null;
  v.step_no = Number(data.step_no || 0);
  v.versionMismatch = versionMismatch(v, data);
  if(show) notify('存档已刷新～');
  vnRender();
}

async function vnStart(seed){
  const v = ensureState();
  if(!v) return;
  await vnInit();
  if(!v.defs) return;
  const raw = String(seed == null || seed === '' ? (byId('vnSeed') && byId('vnSeed').value || '') : seed).trim()
    || `${Date.now()}-${Math.random()}`;
  const numeric = /^\d+$/.test(raw) ? (Number(raw) >>> 0) : hash32(raw);
  const data = await apiRequest('/api/vn/start', {
    method:'POST',
    body:{ seed:numeric, content_version:v.content_version, affinity_config_version:v.affinity_config_version }
  });
  if(!data || !data.run_id) return;
  v.run_id = data.run_id;
  v.content_version = data.content_version || v.content_version;
  v.affinity_config_version = data.affinity_config_version || v.affinity_config_version;
  v.stateJson = data.state_json || null;
  v.step_no = Number((data.state_json && data.state_json.step_no) || 0);
  v.scene = data.scene || { event_id:(data.state_json && data.state_json.scene_event_id) || '', choices:[], required_pattern_id:'' };
  v.choiceId = (v.scene.choices || [])[0] || '';
  v.pendingTurnIds = [];
  v.currentIdemKey = null;
  v.lastResult = null;
  v.lastUserText = '';
  v.channel = 'text';
  v.agreedTextId = null;
  v.versionMismatch = false;
  notify('新的一幕开始了，说句法语试试～');
  vnRender();
}

async function vnReset(autoStart = false){
  const v = ensureState();
  if(!v) return;
  if(v.run_id) await apiRequest('/api/vn/reset', { method:'POST', body:{ run_id:v.run_id } });
  v.run_id = null;
  v.scene = null;
  v.stateJson = null;
  v.step_no = 0;
  v.pendingTurnIds = [];
  v.currentIdemKey = null;
  v.lastResult = null;
  v.lastUserText = '';
  v.agreedTextId = null;
  v.versionMismatch = false;
  vnRender();
  if(autoStart) await vnStart();
}

function vnChoose(id){
  const v = ensureState();
  if(!v || !v.scene || !(v.scene.choices || []).includes(id)) return;
  v.choiceId = id;
  vnRender();
}

function vnSetChannel(channel){
  const v = ensureState();
  if(!v || !['text', 'speech'].includes(channel)) return;
  v.channel = channel;
  vnRender();
}

function vnSetAgree(id){
  const v = ensureState();
  if(!v || !v.defs) return;
  const pool = (v.defs.consent && v.defs.consent.agree_text_ids) || [];
  if(id && !pool.includes(id)) return;
  v.agreedTextId = id || null;
  vnRender();
}

function vnAccumulate(turn, text, channel){
  const v = ensureState();
  if(!v || !v.run_id) return;
  const tid = turn && (turn.user_turn_id || turn.id);
  if(!tid){ notify('这句还没记进对话轮，联网后再试试～'); return; }
  const id = String(tid);
  if(!v.pendingTurnIds.includes(id)) v.pendingTurnIds.push(id);
  v.lastUserText = String(text || (turn && turn.fr) || '').trim();
  v.channel = channel;
  // 失败后新增证据视为新尝试；成功前重试一律复用同一 idempotency_key。
  if(v.lastResult && v.lastResult.code !== 0 && !v.lastResult.replayed) v.currentIdemKey = null;
  vnRender();
}

async function vnSubmitUtterance(){
  const v = ensureState();
  if(!v || !v.run_id){ notify('先点「开始新的一局」～'); return; }
  const input = byId('vnUtterance');
  const text = String((input && input.value) || '').trim();
  if(!text){ notify('先说一句法语吧～'); return; }
  if(v.busy) return;
  if(text.length > 500){ notify('一句话不超过 500 字哦'); return; }
  const w = W();
  const log = w && w.state ? w.state.chatLog : null;
  const baseline = Array.isArray(log) ? log.length : 0;
  v.busy = true;
  vnRender();
  try {
    if(!w || typeof w.submitUserText !== 'function'){ notify('对话通道还没准备好～'); return; }
    const ret = await w.submitUserText(text, undefined);
    const turn = Array.isArray(log) ? log[baseline] : null;
    let tid = typeof ret === 'string' ? ret : (ret && (ret.user_turn_id || ret.id));
    if(!tid) tid = turn && (turn.user_turn_id || turn.id);
    vnAccumulate({ ...(turn || {}), user_turn_id:tid }, text, 'text');
  } finally {
    v.busy = false;
    vnRender();
  }
}

// 语音走 audio.js 的既有 toggleMic：ASR 完成后它会调用同一个 chat 路径，
// 这里只守候新落下的 user turn，拿到 user_turn_id 后继续 VN 状态机。
function vnVoice(){
  const v = ensureState();
  if(!v || !v.run_id){ notify('先点「开始新的一局」～'); return; }
  const w = W();
  if(!w || typeof w.toggleMic !== 'function'){ notify('语音暂时不可用，先打字吧～'); return; }
  const log = w.state && Array.isArray(w.state.chatLog) ? w.state.chatLog : [];
  const baseline = log.length;
  v.channel = 'speech';
  v.busy = true;
  vnRender();
  let ticks = 0;
  const timer = setInterval(() => {
    const turned = w.state && Array.isArray(w.state.chatLog) ? w.state.chatLog[baseline] : null;
    if(turned && turned.role === 'user' && turned.fr){
      clearInterval(timer);
      v.busy = false;
      vnAccumulate(turned, turned.fr, 'speech');
      vnRender();
      return;
    }
    if(++ticks > 120){
      clearInterval(timer);
      v.busy = false;
      vnRender();
    }
  }, 500);
  w.toggleMic();
}

function vnEnsureKey(v){
  if(!v.currentIdemKey) v.currentIdemKey = newIdemKey();
  return v.currentIdemKey;
}

async function vnStep(){
  const v = ensureState();
  if(!v || !v.run_id){ notify('先点「开始新的一局」～'); return; }
  if(v.busy) return;
  const need = turnMin(v);
  if(v.pendingTurnIds.length < need){
    notify(`这一幕还需要 ${need - v.pendingTurnIds.length} 句法语～`);
    return;
  }
  if(!v.lastUserText){ notify('先说一句法语，再推进剧情～'); return; }
  const evidence = {
    text:v.lastUserText,
    channel:v.channel === 'speech' ? 'speech' : 'text',
    pattern_id:String((v.scene && (v.scene.required_pattern_id || v.scene.event_id)) || '')
  };
  if(v.agreedTextId) evidence.agree_text_id = v.agreedTextId;
  const body = {
    run_id:v.run_id,
    choice_id:String(v.choiceId || ((v.scene && v.scene.choices || [])[0]) || ''),
    dialogue_turn_ids:[...v.pendingTurnIds],
    user_text_evidence:evidence,
    idempotency_key:vnEnsureKey(v),
    client_version:CLIENT_VERSION,
    content_version:v.content_version,
    affinity_config_version:v.affinity_config_version,
    step_no:Number(v.step_no || 0)
  };
  // 出向白名单自检：多一个字段就不发（契约 §2.1）。
  const clean = {};
  for(const key of STEP_FIELDS) if(Object.prototype.hasOwnProperty.call(body, key)) clean[key] = body[key];
  clean.user_text_evidence = {};
  for(const key of EVIDENCE_FIELDS) if(Object.prototype.hasOwnProperty.call(evidence, key)) clean.user_text_evidence[key] = evidence[key];
  // 成功后 scene 会切到下一幕，先留住本幕台词供结果区展示。
  v.lastSceneDisplay = ((v.scene && vnEventDef(v, v.scene.event_id)) || {}).display || null;
  v.busy = true;
  vnRender();
  let result;
  try {
    result = await apiRequest('/api/vn/step', { method:'POST', body:clean });
  } finally {
    v.busy = false;
  }
  if(!result) return; // 网络错保留 idem key 供重试；业务错由 apiRequest 温和提示
  v.lastResult = result;
  if(result.code === 41002) v.versionMismatch = true;
  if(result.code === 41006){
    const reason = String((result.data && result.data.reason) || '');
    if(!reason || /agree|consent|gate|privacy|phase|level/.test(reason)) v.consentRequired = true;
  }
  if(result.code === 0){
    v.versionMismatch = v.versionMismatch || versionMismatch(v, result);
    if(result.state_json) v.stateJson = result.state_json;
    // 云端 RPC 返回字符串 step_no，需显式转数字；非法值不置位、保持原值。
    const stepNo = normalizeStepNo(result.step_no);
    if(stepNo !== null) v.step_no = stepNo;
    if(!result.replayed){
      v.pendingTurnIds = [];
      v.currentIdemKey = null;
      v.lastUserText = '';
      v.agreedTextId = null;
      const sj = result.state_json || {};
      if(sj.scene_event_id){
        v.scene = { event_id:sj.scene_event_id, choices:sj.choices || [],
          required_pattern_id:(v.defs && (v.defs.events || []).find(e => e.id === sj.scene_event_id) || {}).required_pattern_id || sj.scene_event_id };
        v.choiceId = (v.scene.choices || [])[0] || '';
      } else {
        v.scene = null;
      }
      notify('剧情往前走了一步～');
    }
  }
  vnRender(); // replayed=true 整体覆盖显示：不再 toast / 动画 / 成就重复播报
}

/* ---------- 渲染（全部只读投影，不展示任何客户端判定） ---------- */

function vnChangesHTML(changes){
  const rows = Object.entries(changes || {});
  if(!rows.length) return '<span class="vn-muted">本步无变化</span>';
  return rows.map(([k, v]) => {
    const txt = v && typeof v === 'object'
      ? (v.to != null ? `${v.from ?? '—'} → ${v.to}${v.delta != null ? ` (${v.delta > 0 ? '+' : ''}${v.delta})` : ''}` : JSON.stringify(v))
      : String(v);
    return `<span class="vn-chip">${esc(k)} ${esc(txt)}</span>`;
  }).join('');
}

function vnEventDef(v, eventId){
  const defs = v && v.defs ? v.defs : {};
  return (defs.events || []).find(e => e && e.id === eventId) || null;
}

function vnLinesHTML(display){
  if(!display) return '';
  const fr = Array.isArray(display.npc_lines_fr) ? display.npc_lines_fr : [];
  const cn = Array.isArray(display.npc_lines_cn) ? display.npc_lines_cn : [];
  const parts = [];
  if(display.intro_fr) parts.push(`<p class="vn-fr">${esc(display.intro_fr)}</p>`);
  if(display.intro_cn) parts.push(`<p class="vn-cn">${esc(display.intro_cn)}</p>`);
  fr.forEach((line, i) => {
    parts.push(`<p class="vn-fr">${esc(line)}</p>`);
    if(cn[i]) parts.push(`<p class="vn-cn">${esc(cn[i])}</p>`);
  });
  return parts.length ? `<div class="vn-dialogue">${parts.join('')}</div>` : '';
}

function vnEndingHTML(v){
  if(v.scene) return '';
  const defs = v.defs || {};
  const aff = (v.stateJson && v.stateJson.affinity) || {};
  const chars = defs.characters || [];
  const top = chars.slice().sort((a, b) => Number(aff[b] || 0) - Number(aff[a] || 0))[0];
  const ending = top && defs.endings && defs.endings[top];
  if(!ending) return '';
  return `<div class="vn-ending" style="padding:14px;border:1px solid var(--line,#ddd);border-radius:10px">
    <h3>结局 · ${esc(ending.title_zh || '未命名')}</h3>
    <p class="vn-muted">${esc(ending.title_fr || '')}</p>
    <p class="vn-fr">${esc(ending.ending_line_fr || '')}</p>
    <p class="vn-muted">按当前好感最高角色展示的结局文本（只读预览，不代表已解锁）</p>
  </div>`;
}

function vnResultHTML(v){
  const r = v.lastResult;
  if(!r) return '<div class="vn-empty">推进剧情后，这里会显示好感、XP、flags 与故事进展。</div>';
  const nextEv = r.state_json && r.state_json.scene_event_id
    ? vnEventDef(v, r.state_json.scene_event_id) : null;
  const story = nextEv
    ? `当前幕：<b>${esc(FAMILY_LABELS[nextEv.family] || nextEv.family || '下一幕')}</b>`
    : '本段故事暂告一段落';
  const replay = r.replayed ? '<span class="vn-replay">幂等重放 · 未重复结算</span>' : '';
  const bad = r.code !== 0 ? `<div class="vn-error">${esc(r.message || '这一步没成功')}（${esc(r.code)}）</div>` : '';
  const display = v.lastSceneDisplay || null;
  const spoken = display
    ? (r.code === 0 ? display.success_line_fr : display.fail_line_fr) : '';
  return `<div class="vn-result">
    <div class="vn-result-head"><b>第 ${esc(r.step_no)} 步</b>${replay}</div>
    ${bad}
    <div class="vn-story">${story}</div>
    ${spoken ? `<div class="vn-spoken"><b>对方：</b>${esc(spoken)}</div>` : ''}
    <div class="vn-line"><span>好感变化</span>${vnChangesHTML(r.affinity_changes)}</div>
    <div class="vn-line"><span>等级变化</span>${vnChangesHTML(r.level_changes)}</div>
    <div class="vn-line"><span>flags</span>${(r.flags_set || []).length ? (r.flags_set || []).map(f => `<span class="vn-chip">${esc(f)}</span>`).join('') : '<span class="vn-muted">无</span>'}</div>
    <div class="vn-line"><span>XP（只读）</span><b>${Number(r.xp_granted) || 0}</b></div>
    <div class="vn-line"><span>成就</span>${(r.achievements || []).length ? (r.achievements || []).map(a => `<span class="vn-chip">${esc(a)}</span>`).join('') : '<span class="vn-muted">无</span>'}</div>
  </div>`;
}

function vnRender(){
  const root = byId('vnWrap');
  const v = ensureState();
  if(!root || !v) return;
  const defs = v.defs || {};
  const scene = v.scene;
  const need = turnMin(v);
  const count = v.pendingTurnIds.length;
  const pool = (defs.consent && defs.consent.agree_text_ids) || [];
  const levels = (v.stateJson && v.stateJson.level) || {};
  const consentUI = Boolean(v.consentRequired || Object.values(levels).some(n => Number(n) >= 2));
  const choices = (scene && scene.choices) || [];
  const warn = v.versionMismatch
    ? `<div class="vn-warn">存档版本与当前内容不一致，剧情推进会被拒绝。请重置并新开一局。
        <button onclick="vnReset(true)">重置并新开</button></div>` : '';
  const startHTML = v.run_id
    ? `<div class="vn-run">本局 <code>${esc(v.run_id)}</code> · 第 ${esc(v.step_no)} 步
        <button onclick="vnReset()">重开</button><button onclick="vnRefreshState()">刷新存档</button></div>`
    : `<div class="vn-start"><input id="vnSeed" placeholder="可选的种子（留空随机）" style="padding:8px;border:1px solid var(--line,#ddd);border-radius:8px">
        <button onclick="vnStart()">开始新的一局</button></div>`;
  const evDef = scene ? vnEventDef(v, scene.event_id) : null;
  const character = evDef && evDef.character;
  const display = evDef && evDef.display;
  const title = FAMILY_LABELS[evDef && evDef.family] || (evDef && evDef.family) || '当前幕';
  const choicesHTML = choices.map(c => {
    const label = /:continue$/.test(String(c)) ? '继续' : String(c);
    return `<button class="${c === v.choiceId ? 'on' : ''}" onclick="vnChoose('${esc(c)}')">${esc(label)}</button>`;
  }).join('') || '<span class="vn-muted">本幕暂不需要抉择</span>';
  const sceneHTML = scene
    ? `<h3>${esc(title)} · ${esc(CHAR_LABELS[character] || '路上遇见的人')}</h3>
       <p class="vn-muted">这一幕需要你自己说出 ${need} 句法语，剧情才会往前走。</p>
       ${vnLinesHTML(display)}
       <details class="vn-debug" style="font-size:12px;color:var(--muted,#888)">
         <summary>场景信息（验收用）</summary>
         <span>${esc(CHAR_LABELS[character] || '路人')} · 资源 v${esc(String(v.content_version || '').split('-p')[1] || '?')}</span>
       </details>
       <div class="vn-choices">${choicesHTML}</div>`
    : `<div class="vn-empty">点「开始新的一局」，服务端会抽一幕场景。</div>${vnEndingHTML(v)}`;
  const agreeTexts = (defs.consent && defs.consent.agree_texts) || {};
  const agreeHTML = consentUI && pool.length
    ? `<div class="vn-agree"><small>同意句（仅关系升级场景需要，从池内选择）</small>
        <div class="vn-choices">${pool.map(id => {
          const label = agreeTexts[id] || id;
          return `<button class="${v.agreedTextId === id ? 'on' : ''}" onclick="vnSetAgree('${esc(id)}')">${esc(label)}</button>`;
        }).join('')}
        <button onclick="vnSetAgree('')">不选</button></div></div>` : '';
  root.innerHTML = `<div class="vn-wrap-inner" style="display:grid;gap:16px">
    ${warn}
    <div class="card" style="padding:18px"><h2>🎬 剧情模式</h2>${startHTML}${sceneHTML}</div>
    <div class="card" style="padding:18px">
      <h3>说一句法语</h3>
      <div class="vn-choices"><button class="${v.channel === 'text' ? 'on' : ''}" onclick="vnSetChannel('text')">打字</button><button class="${v.channel === 'speech' ? 'on' : ''}" onclick="vnSetChannel('speech')">语音</button></div>
      <textarea id="vnUtterance" rows="2" placeholder="用法语说出这一幕需要的话…" style="width:100%;box-sizing:border-box;padding:10px;border:1px solid var(--line,#ddd);border-radius:8px">${esc(v.lastUserText || '')}</textarea>
      <div class="vn-actions"><button onclick="vnSubmitUtterance()">记录这句</button><button onclick="vnVoice()">🎤 语音输入</button><button onclick="vnStep()" ${count < need ? 'disabled' : ''}>推进剧情（${count}/${need} 轮）</button></div>
      ${agreeHTML}
      <p class="vn-muted">本轮对话轮 id：${count ? esc(v.pendingTurnIds.join(', ')) : '尚未记录'}</p>
    </div>
    <div class="card" style="padding:18px">${vnResultHTML(v)}</div>
  </div>`;
}

export { CLIENT_VERSION, normalizeStepNo, vnInit, vnStart, vnReset, vnRefreshState, vnChoose,
  vnSetChannel, vnSetAgree, vnSubmitUtterance, vnVoice, vnStep, vnRender };
