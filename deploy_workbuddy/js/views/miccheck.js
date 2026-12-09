/* TASK-0090 v4.1 轮4 Mic Check 麦克风自检：四步流——
   F1 设备检测（getUserMedia + AnalyserNode 电平条）→ F2 简单句跟读（/api/tts 标准音 + MediaRecorder）
   → F3 复听对比（blob 回放 vs 标准音）→ F4 识别反馈（/api/asr/transcribe + 三态判定）。
   纯设备自检语义，v1 不做评分（与发音教练的练习评分区分，见 mic-check-proposal.md §7）。

   数据契约（backend/routers/asr.py，本车道只读消费；speaking.py / asr.py 不动）：
   - GET /api/tts?text=... → 音频流：复用 audio.js speak()（window.speak，inline onclick），
     含 speechSynthesis 兜底，不自建第二条 TTS 链路。
   - POST /api/asr/transcribe FormData{file,language,hints,context} → {code:0,data:{text,...}}；
     code!==0 → {code,message}。首次调用触发后端 lazy 拉起（10-40 秒）→ loading 文案如实覆盖。
   - 麦克风：一条 getUserMedia 流同时喂 AnalyserNode（电平条）与 MediaRecorder（录音），
     不做两次授权、不重复占设备；离开页面（任何隐藏路径）经 MutationObserver 释放。

   车道边界：视图切换自管（镜像 speaking.js 先例——switchMicCheckView 全量隐藏 11 视图 +
   tab 高亮，不依赖他人修复其 VIEWS 不含新视图的既有缺陷 D2）；从本页切走时的资源释放
   用 MutationObserver 兜底（main.js mGo 移动路径不带 .view-tab 类，click 捕获监听盖不住）。
   简单句硬编码自 data/input/texts.json A1 篇正文（本轮逐一核实存在），后端无专门端点。
 */
import { esc, notify } from '../store.js';
import { pickMimeType } from './audio.js';
import { pronKey } from './pron.js';

/* ---------------- 本地状态 ---------------- */

// A1 简单句轮换池（源自 data/input/texts.json A1 篇正文，3-5 词，本轮核实）
const MIC_SENTENCES = [
  { fr: 'Le ciel est bleu.',      cn: '天空是蓝色的。' },
  { fr: "J'ai deux frères.",      cn: '我有两个兄弟。' },
  { fr: 'Je bois du café.',       cn: '我喝咖啡。' },
  { fr: 'Comment ça va ?',        cn: '你好吗？' },
  { fr: 'Merci, bonne journée !', cn: '谢谢，祝今天顺利！' }
];

const REC_MAX_MS = 10000;      // 单次录音上限（短句足够，与 pron_coach 同口径）
const HEARD_LEVEL = 0.12;      // 电平峰值超此比例（满幅 1.0）记"检测到声音"

const mic = {
  sentenceIdx: 0,
  perm: 'idle',        // idle|pending|ok|denied|missing|busy|unsupported|error
  permMsg: '',         // 失败态的补充说明（如浏览器错误名）
  deviceName: '',      // track.label
  stream: null, ctx: null, analyser: null, levelBuf: null, raf: 0,
  heard: false,        // 电平条曾检测到声音（F4 判定辅助：没动过 → 输入设备/静音问题）
  rec: null, chunks: [], recording: false, timer: null, startTs: 0,
  blob: null, blobUrl: '', mineAudio: null,
  checking: false,     // 转写请求在途（lazy ASR loading 态）
  takeSeq: 0,          // 转写回包防串号：中途开新录音时丢弃旧回包
  result: null         // {state:'ok'|'warn'|'fail', title, detail, transcript}
};

function el(id){ return document.getElementById(id); }

/* ---------------- 视图切换（自管 + 全隐藏兜底，镜像 speaking.js） ---------------- */

const MIC_VIEW_IDS = ['viewToday','viewChat','viewRead','viewListen','viewAssessment','viewExam',
  'viewGrowth','viewRoadmap','viewProncoach','viewSpeaking','viewMicCheck'];
const MIC_TAB_IDS = ['tabToday','tabChat','tabRead','tabListen','tabAssessment','tabExam',
  'tabGrowth','tabRoadmap','tabProncoach','tabSpeaking','tabMicCheck'];

function switchMicCheckView(name){
  const on = name === 'miccheck';
  // 先隐藏全部 11 视图再点亮自己：不依赖 switchView/switchPronCoachView 认识本视图
  MIC_VIEW_IDS.forEach(id => { const v = el(id); if (v) v.classList.toggle('hidden', id !== 'viewMicCheck'); });
  MIC_TAB_IDS.forEach(id => { const t = el(id); if (t) t.classList.toggle('on', on && id === 'tabMicCheck'); });
  if (on) {
    const vv = document.getElementById('viewMicCheck'); if(vv) vv.scrollTop=0;
    micCheckEnter();
  } else micLeave();
}

// 反向兜底：别的 switch 不认识本视图，桌面从本页点其他 .view-tab 时由这里先隐藏（TASK-0068 教训）。
// 本监听不修改任何他人车道文件。
document.addEventListener('click', function(e){
  const tab = e.target && e.target.closest ? e.target.closest('.view-tab') : null;
  if(!tab || tab.id === 'tabMicCheck') return;
  const v = el('viewMicCheck');
  if(v && !v.classList.contains('hidden')) v.classList.add('hidden');
  const t = el('tabMicCheck');
  if(t) t.classList.remove('on');
}, true);

// 移动端 mGo 直改 classList、不经过 .view-tab：class 一变隐藏即释放麦克风（MutationObserver 兜底）
const _micViewEl = el('viewMicCheck');
if(_micViewEl && window.MutationObserver){
  new MutationObserver(()=>{
    if(_micViewEl.classList.contains('hidden') && (mic.stream || mic.raf || mic.recording)) micLeave();
  }).observe(_micViewEl, { attributes:true, attributeFilter:['class'] });
}

function micCheckEnter(){
  renderMicCheck();
  micProbe(); // 已有活流时内部直接跳过；失败/被释放的权限态每次进入都重探
}

/* ---------------- F1 设备检测：权限 + 设备名 + 实时电平条 ---------------- */

async function micProbe(){
  if(mic.stream && mic.stream.active && mic.perm === 'ok') return; // 活流已在跑
  if(mic.perm === 'pending') return;
  mic.perm = 'pending'; mic.permMsg = '';
  updateMicStep1();
  if(!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia){
    mic.perm = 'unsupported';
    mic.permMsg = window.isSecureContext
      ? '这个浏览器不支持麦克风（建议用 Chrome / Edge）。'
      : '当前页面不是 https，浏览器不开放麦克风。请改用 https 链接打开本应用。';
    updateMicStep1();
    return;
  }
  let stream = null;
  try{ stream = await navigator.mediaDevices.getUserMedia({ audio:true }); }
  catch(e){
    const n = (e && e.name) || '';
    if(n === 'NotAllowedError' || n === 'SecurityError' || n === 'PermissionDeniedError'){
      mic.perm = 'denied';
      mic.permMsg = '麦克风权限被拒绝了。恢复方法：点浏览器地址栏左侧的 🔒（或 ⓘ）图标 → 把「麦克风」改成「允许」→ 刷新页面再测。手机浏览器：长按地址栏 → 网站设置 → 麦克风 → 允许。';
    }else if(n === 'NotFoundError' || n === 'DevicesNotFoundError' || n === 'OverconstrainedError'){
      mic.perm = 'missing';
      mic.permMsg = '没有找到麦克风设备。检查麦克风是否插好，或在系统声音设置里确认默认输入设备；手机上确认浏览器 App 本身有麦克风权限。';
    }else if(n === 'NotReadableError' || n === 'TrackStartError'){
      mic.perm = 'busy';
      mic.permMsg = '麦克风被别的应用占用了（比如微信、腾讯会议）。关掉它们，再点「重新检测」。';
    }else{
      mic.perm = 'error';
      mic.permMsg = '麦克风打开失败（' + (n || '未知原因') + '）。';
    }
    updateMicStep1();
    return;
  }
  mic.stream = stream;
  const track = stream.getAudioTracks()[0];
  mic.deviceName = (track && track.label) || '';
  mic.heard = false;
  // AnalyserNode 只分析不外放（不连 destination，避免回声啸叫）；分析器失败不影响录音
  try{
    const AC = window.AudioContext || window.webkitAudioContext;
    mic.ctx = new AC();
    const src = mic.ctx.createMediaStreamSource(stream);
    mic.analyser = mic.ctx.createAnalyser();
    mic.analyser.fftSize = 512;
    mic.levelBuf = null;
    src.connect(mic.analyser);
    if(mic.ctx.state === 'suspended') mic.ctx.resume().catch(()=>{});
  }catch(e){ mic.analyser = null; }
  mic.perm = 'ok';
  updateMicStep1();
  micLevelLoop();
}

function micRetryProbe(){ micProbe(); }

function micLevelLoop(){
  mic.raf = 0;
  const fill = el('micMeterFill');
  const heardEl = el('micHeard');
  if(mic.analyser){
    if(!mic.levelBuf) mic.levelBuf = new Uint8Array(mic.analyser.frequencyBinCount);
    mic.analyser.getByteTimeDomainData(mic.levelBuf);
    let peak = 0;
    for(let i = 0; i < mic.levelBuf.length; i++){
      const v = Math.abs(mic.levelBuf[i] - 128);
      if(v > peak) peak = v;
    }
    const amp = peak / 128;
    if(fill){
      fill.style.width = Math.min(100, Math.round(amp * 160)) + '%';
      fill.classList.toggle('hot', mic.recording);
    }
    if(!mic.heard && amp > HEARD_LEVEL){
      mic.heard = true;
      if(heardEl){ heardEl.textContent = '✓ 检测到声音'; heardEl.classList.add('ok'); }
    }
  }
  mic.raf = requestAnimationFrame(micLevelLoop);
}

/* ---------------- 资源释放（离开页面 / 切走时） ---------------- */

function micLeave(){
  if(mic.raf){ cancelAnimationFrame(mic.raf); mic.raf = 0; }
  if(mic.recording && mic.rec && mic.rec.state !== 'inactive'){ try{ mic.rec.stop(); }catch(e){} }
  mic.recording = false;
  if(mic.timer){ clearTimeout(mic.timer); mic.timer = null; }
  if(mic.stream){ mic.stream.getTracks().forEach(t => t.stop()); mic.stream = null; }
  if(mic.ctx){ try{ mic.ctx.close(); }catch(e){} mic.ctx = null; }
  mic.analyser = null; mic.levelBuf = null;
}

/* ---------------- F2 简单句跟读：换一句 / 标准音 / 录音 ---------------- */

function micNextSentence(){
  mic.sentenceIdx = (mic.sentenceIdx + 1) % MIC_SENTENCES.length;
  renderMicCheck();
}

async function micToggleRecord(){
  // 转写在途也允许重录：takeSeq 会让旧回包作废，不必干等 lazy 冷启动
  if(mic.recording){
    if(mic.rec && mic.rec.state !== 'inactive') mic.rec.stop();
    return;
  }
  if(!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder){
    notify('这个浏览器不支持录音，请用 Chrome / Edge');
    return;
  }
  if(!mic.stream || !mic.stream.active){ await micProbe(); }
  if(mic.perm !== 'ok' || !mic.stream || !mic.stream.active) return;
  // 新录音作废旧录音与旧判定（对象 URL 一并释放）
  if(mic.blobUrl){ try{ URL.revokeObjectURL(mic.blobUrl); }catch(e){} }
  mic.blob = null; mic.blobUrl = ''; mic.result = null; mic.checking = false;
  mic.takeSeq++;
  try{
    const mime = pickMimeType();
    const rec = new MediaRecorder(mic.stream, mime ? { mimeType:mime } : undefined);
    mic.rec = rec; mic.chunks = []; mic.recording = true; mic.startTs = Date.now();
    rec.ondataavailable = e => { if(e.data && e.data.size) mic.chunks.push(e.data); };
    rec.onstop = micOnRecStop;
    rec.start();
    renderMicCheck();
    mic.timer = setTimeout(()=>{ if(mic.recording && rec.state !== 'inactive') rec.stop(); }, REC_MAX_MS);
  }catch(e){
    mic.recording = false;
    notify('录音启动没成功，稍后再试～');
    renderMicCheck();
  }
}

function micOnRecStop(){
  mic.recording = false;
  if(mic.timer){ clearTimeout(mic.timer); mic.timer = null; }
  const type = (mic.rec && mic.rec.mimeType) || 'audio/webm';
  mic.rec = null;
  const blob = new Blob(mic.chunks, { type });
  mic.chunks = [];
  if(blob.size){
    if(mic.blobUrl){ try{ URL.revokeObjectURL(mic.blobUrl); }catch(e){} }
    mic.blob = blob;
    mic.blobUrl = URL.createObjectURL(blob);
    mic.result = null;
  }else{
    // F4 三态之 ❌：有录音动作但零音频数据（静音/输入设备选错/驱动问题）
    mic.blob = null; mic.blobUrl = '';
    mic.result = { state:'fail', transcript:'', title:'❌ 没收到声音',
      detail:'这次录音没有产生任何音频数据——检查麦克风是否被静音、系统输入设备选的是哪一个，然后回第 1 步「重新检测」。' };
  }
  renderMicCheck();
  // 用户已切走本页就不自动转写（不留后台请求）；录音保留，回来可复听/识别
  const view = el('viewMicCheck');
  if(blob.size && view && !view.classList.contains('hidden')) micTranscribe(blob);
}

/* ---------------- F3 复听对比 ---------------- */

function micPlayMine(){
  if(!mic.blobUrl) return;
  if(mic.mineAudio){ try{ mic.mineAudio.pause(); }catch(e){} }
  const a = new Audio(mic.blobUrl);
  mic.mineAudio = a;
  a.play().catch(()=>notify('回放没播出来，再点一次试试'));
}

/* ---------------- F4 识别反馈：/api/asr/transcribe + 三态判定 ---------------- */

function micNorm(s){
  return pronKey(s).replace(/[^\p{L}\p{N}\s]/gu, '').replace(/\s+/g, ' ').trim();
}

// 三态判定规则（提案 §2 口径）：
//   ✅ 转写与目标接近——归一化全等，或目标句词重叠率 ≥ 0.6（词集合精确命中）
//   ⚠️ 有音频但转写空（没听清/服务没就绪）或词重叠不足
//   ❌ 无音频数据——在 micOnRecStop 里提前短路（零字节 blob），不进本函数
function micJudge(targetFr, transcript){
  const t = micNorm(targetFr);
  const a = micNorm(transcript);
  if(a === t){
    return { state:'ok', transcript, title:'✅ 收音正常',
      detail:'转写和目标句一致——麦克风、收音、识别整条链路都正常，可以去「发音教练」跟读练习了。' };
  }
  const tw = t.split(' ').filter(Boolean);
  const aw = new Set(a.split(' ').filter(Boolean));
  const hit = tw.filter(w => aw.has(w)).length;
  const ratio = tw.length ? hit / tw.length : 0;
  if(ratio >= 0.6){
    return { state:'ok', transcript, title:'✅ 收音正常',
      detail:'目标句 ' + tw.length + ' 个词里认出了 ' + hit + ' 个——收音和识别都工作正常，小差别不打紧，可以去跟读练习了。' };
  }
  const extra = mic.heard ? '' : '（另外：这次录音时电平条没动过——麦克风可能被静音，或系统选了别的输入设备。）';
  return { state:'warn', transcript, title:'⚠️ 能听到但识别不准',
    detail:'收到了音频，但转写对不上目标句——检查环境噪音，离麦克风近一点，按原句的语速再录一次。' + extra };
}

function micWarnNotRecognized(){
  const extra = mic.heard ? '' : '（另外：这次录音时电平条没动过——麦克风可能被静音，或系统选了别的输入设备。）';
  return { state:'warn', transcript:'', title:'⚠️ 能听到你，但没认出词',
    detail:'收到了音频，但没转写出内容——检查环境噪音，离麦克风近一点，再录一次试试。' + extra };
}

async function micTranscribe(blob){
  const take = ++mic.takeSeq;
  mic.checking = true;
  mic.result = null;
  renderMicCheck();
  const s = MIC_SENTENCES[mic.sentenceIdx];
  const ext = blob.type.includes('mp4') ? '.m4a' : blob.type.includes('ogg') ? '.ogg' : '.webm';
  let data = null, netErr = false;
  try{
    const fd = new FormData();
    fd.append('file', blob, 'miccheck' + ext);
    fd.append('language', 'fr');
    fd.append('hints', s.fr.slice(0, 200)); // 热词偏置：自检读的就是这句，合法提速
    fd.append('context', '');
    const resp = await fetch('/api/asr/transcribe', { method:'POST', body:fd });
    data = await resp.json();
  }catch(e){ netErr = true; data = null; }
  if(take !== mic.takeSeq) return; // 期间开了新录音：旧回包作废
  mic.checking = false;
  if(!data || typeof data.code !== 'number'){
    mic.result = { state:'warn', transcript:'', title:'⚠️ 识别这次没走通',
      detail:'网络或语音服务暂时没就绪（' + (netErr ? '网络异常' : '响应异常') + '）。录音已保留，可以先复听，稍后点「识别一次」再试。' };
  }else if(data.code !== 0){
    const msg = String(data.message || '');
    // 服务端 40001「没听清」= 有音频没内容 → 噪音/收音问题；其余（服务未启动/启动失败）→ 服务问题，原话如实展示
    mic.result = msg.indexOf('没听清') >= 0
      ? micWarnNotRecognized()
      : { state:'warn', transcript:'', title:'⚠️ 语音服务暂时没就绪',
          detail: (msg || '转写没成功') + ' 录音已保留，可以复听，稍后点「识别一次」再试。' };
  }else{
    mic.result = micJudge(s.fr, String((data.data && data.data.text) || '').trim());
  }
  renderMicCheck();
}

function micRetranscribe(){
  if(mic.blob && !mic.checking) micTranscribe(mic.blob);
}

/* ---------------- 渲染 ---------------- */

function micStep1HTML(){
  const head = '<div class="mic-card-title">1 · 设备检测</div>';
  if(mic.perm === 'pending'){
    return head + '<div class="mic-perm"><span>⏳ 正在请求麦克风权限…请在浏览器弹窗里点「允许」</span></div>';
  }
  if(mic.perm === 'ok'){
    return head + `
      <div class="mic-perm"><span class="ok">✓ 麦克风已允许，收音通道正常</span></div>
      <div class="mic-meter-row">
        <div class="mic-meter"><div class="mic-meter-fill" id="micMeterFill"></div></div>
        <span class="mic-heard" id="micHeard">对着它说句话试试</span>
      </div>
      <div class="mic-device">设备：${esc(mic.deviceName || '默认麦克风')}</div>`;
  }
  const titles = {
    denied:  '❌ 麦克风权限被拒绝',
    missing: '❌ 没有找到麦克风设备',
    busy:    '❌ 麦克风被其他应用占用',
    unsupported: '❌ 这个浏览器环境不开放麦克风',
    error:   '❌ 麦克风打开失败'
  };
  return head + `
    <div class="mic-perm"><span class="bad">${esc(titles[mic.perm] || '❌ 麦克风暂时不可用')}</span></div>
    <div class="mic-guide">${esc(mic.permMsg || '稍后再试一次。')}</div>
    <div class="mic-escape">
      <button class="mic-mini" onclick="micRetryProbe()">↻ 重新检测</button>
      <button class="mic-skip" onclick="window.mGo('chat')">→ 跳过自测，去打字练习</button>
    </div>`;
}

function micStep2HTML(){
  const s = MIC_SENTENCES[mic.sentenceIdx];
  const recReady = mic.perm === 'ok';
  const status = mic.recording ? '🎙 在听，读屏幕上的句子…最长 10 秒'
    : (mic.blob ? '录好了 ✓ 到下面复听对比' : '点开始，读上面的句子');
  return `
    <div class="mic-card-title">2 · 读一句简单的</div>
    <div class="mic-sentence">
      <button class="mic-play" data-text="${esc(s.fr)}" onclick="speak(this)" title="听标准音">🎧 听标准音</button>
      <b class="mic-fr">${esc(s.fr)}</b>
      <span class="mic-cn">${esc(s.cn)}</span>
      <button class="mic-next" onclick="micNextSentence()">换一句</button>
    </div>
    <div class="mic-rec-row">
      <button id="micRecBtn" class="mic-rec-btn${mic.recording ? ' rec' : ''}" onclick="micToggleRecord()"${recReady ? '' : ' disabled'}>${mic.recording ? '⏹ 停止' : '🎙 开始录音'}</button>
      <span class="mic-rec-status">${esc(status)}</span>
    </div>
    ${recReady ? '' : '<div class="mic-hint">先完成第 1 步允许麦克风，录音键才可用（听标准音不受影响）。</div>'}`;
}

function micStep3HTML(){
  const s = MIC_SENTENCES[mic.sentenceIdx];
  if(!mic.blob){
    return `
      <div class="mic-card-title">3 · 复听对比</div>
      <div class="mic-compare">
        <button class="mic-play2" disabled>🔊 听我刚才说的</button>
        <button class="mic-play" data-text="${esc(s.fr)}" onclick="speak(this)">🎧 再听标准音</button>
      </div>
      <div class="mic-hint">录完音，这里就能回放你的声音、对比标准音。</div>`;
  }
  return `
    <div class="mic-card-title">3 · 复听对比</div>
    <div class="mic-compare">
      <button class="mic-play2" onclick="micPlayMine()">🔊 听我刚才说的</button>
      <button class="mic-play" data-text="${esc(s.fr)}" onclick="speak(this)">🎧 再听标准音</button>
    </div>`;
}

function micStep4HTML(){
  if(mic.checking){
    return `
      <div class="mic-card-title">4 · 识别反馈</div>
      <div class="mic-loading"><span class="dot"></span>正在识别你的录音…语音服务冷启动中，首次约 10-40 秒，别关页面。</div>`;
  }
  const r = mic.result;
  if(!r){
    return `
      <div class="mic-card-title">4 · 识别反馈</div>
      <div class="mic-hint">录完音自动识别（语音服务冷启动时首次约 10-40 秒）。</div>`;
  }
  const canRetry = r.state === 'warn' && !r.transcript; // 服务类失败：录音还在，可只重跑识别
  return `
    <div class="mic-card-title">4 · 识别反馈</div>
    <div class="mic-judge ${esc(r.state)}">${esc(r.title)}</div>
    ${r.transcript ? `<div class="mic-transcript">我们听到你说：<b>${esc(r.transcript)}</b></div>` : ''}
    <div class="mic-detail">${esc(r.detail)}</div>
    ${canRetry ? '<button class="mic-mini" onclick="micRetranscribe()">↻ 识别一次</button>' : ''}`;
}

function renderMicCheck(){
  const wrap = el('micWrap');
  if(!wrap) return;
  wrap.innerHTML = `
    <div class="mic-head">
      <h2>🧪 麦克风测试</h2>
      <p>四步确认收音：允许麦克风 → 看电平条 → 朗读一句 → 听回自己、看识别。这里是设备自检，不打分。</p>
    </div>
    <div class="mic-card" id="micStep1">${micStep1HTML()}</div>
    <div class="mic-card${mic.perm === 'ok' ? '' : ' mic-dim'}" id="micStep2">${micStep2HTML()}</div>
    <div class="mic-card" id="micStep3">${micStep3HTML()}</div>
    <div class="mic-card" id="micStep4">${micStep4HTML()}</div>`;
}

// F1 权限态变化只换第 1 张卡（电平条 RAF 每帧 getElementById，重渲染不影响动画）
function updateMicStep1(){
  const c = el('micStep1');
  if(c) c.innerHTML = micStep1HTML();
  const s2 = el('micStep2'); // 录音键可用性跟随权限态
  if(s2) s2.innerHTML = micStep2HTML();
}

export { micJudge, micNextSentence, micPlayMine, micRetranscribe, micRetryProbe, micToggleRecord, micTranscribe, switchMicCheckView };
