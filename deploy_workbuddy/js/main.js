// Wave 0 入口：装配所有模块，发布函数到 window（保 inline onclick），执行顶层副作用。
import { apiRequest } from './api.js';
import { requireInvitedUser, cloudUidNumber, signOut } from './cloud.js?v=14';
import {
  bootstrapAuth, redirectToLogin, setCurrentUid, isAuthOffline,
  getCsrf, setCsrf, uidKey, currentUid, clearSession, switchFamilyMember,
  openAccountPanel, closeAccountPanel, showAuthPrompt, closeAuthPrompt, authPromptResend,
  authGoStep, authLoginSubmit, authRegisterSubmit, authForgotSubmit, authResetSubmit, authChangeSubmit,
  accountCreateFamily, accountJoinFamily, accountLeaveFamily, accountResendVerify,
  accountCopyInvite, accountLogout, accountGoChange,
  AUTH_CAN_SWITCH, authInitLoginPage, authMsg
} from './auth.js';
import { a1PathDone, a1PathFinish, a1PathGo, a1PathNext, closeA1Path, openA1Path } from './views/a1-path.js';
import { FALLBACK_PROFILE, FALLBACK_SCENES, buildFallbackCards, capitalize, esc, fmtNum, normalizeTurn, notify, setMicStatus, state, userTurn } from './store.js';
import { answerAssessment, goAssessmentRecommend, initAssessment, jumpAssessmentLevel, nextAssessment, prevAssessment, renderAssessmentQuestion, renderAssessmentResult, showAssessmentPane, startAssessment, submitAssessment } from './views/assessment.js';
import { browserRecognizeFallback, buildAsrContext, buildAsrHints, checkAsr, fallbackSpeak, pickMimeType, playCurrentAudio, speak, stopWholePlayback, toggleMic, transcribeAudio, unlockAudio } from './views/audio.js';
import { applyChatResult, chatLinkBtnHTML, cleanToken, detailFromFallback, detectLinkingPairs, fallbackChat, messageHTML, renderChat, renderHeader, renderLedger, renderScenes, renderTop, renderTries, renderVocab, resetChat, sceneCards, selectScene, sendTyped, sentenceTokensHTML, submitUserText, translateTurns, tryIt, wordTokensHTML } from './views/chat.js';
import { answerExamChoice, backExamToPapers, examAnswerDone, examTypeName, initExam, nextExam, onExamTextInput, openExamPaper, prevExam, renderExamPapers, renderExamQuestion, renderExamResult, saveExamCurrentText, showExamPane, submitExam, toggleExamRecord, transcribeExamAudio } from './views/exam.js';
import { closeFeedback, openFeedback, selectFbCat, submitFeedback } from './views/feedback.js';
import { achievementCardHTML, dailyGoalsCardHTML, microProgressCardHTML, renderGrowth, renderRoadmap, skillCardHTML, switchView } from './views/growth.js';
import { listenBack, listenFinish, listenOpen, listenPickLevel, listenPlay, listenPlayAll, listenSetSpeed, listenSetVariant, listenSubmit, listenToggleDictation, listenToggleLoop, switchListenView } from './views/listen.js';
import { closeOnboarding, closeRetention, goOnboardingTarget, maybeShowOnboarding, maybeShowRetention, onboardingSeen, reopenOnboarding, retentionContinue, showOnboardingStep } from './views/onboarding.js';
import { applyPronProgressItem, buildPronIndex, closePronBook, closePronCard, dismissPronTip, findRulesForCard, loadPronData, loadPronDetails, loadPronProgress, loadPronSummaries, maybeShowPronTip, normIpa, openPronBook, openPronCard, openPronCardForNoRule, postPronProgress, pronBadgeHTML, pronFocusLabel, pronKey, pronLearnedTotal, pronProgressHTML, pronStageOf, pronTotalRules, renderPronBook, renderPronCard, switchPronCard, updatePronBookEntry, updatePronCardProgressUI } from './views/pron.js';
import { applyCollectResult, collectAllWords, collectReadWord, gentleReadNote, loadReadLevels, markReadComplete, openReadText, postCollect, readBack, recommendNext, renderReadLevels, renderReadLines, renderReadTexts, renderReadWords, selectReadLevel, setOffline, setOnline, showReadDetail } from './views/reading.js';
import { createHealthWatch } from './health.js';
import { closeReview, doReview, openReview, readOfflineNote, renderReviewCard, updateReadVocabBadge } from './views/review.js';
import { ipaEq, levDistance, pronShadowReset, pronShadowSection, scoreShadow, shadowFeedback, shadowSelfAssess, stringSim, toggleShadowRecord, transcribeShadowAudio } from './views/shadow.js';
import { speakCatAnswer, speakCatBegin, speakCatRestart, speakReportReload, switchSpeakingView } from './views/speaking.js';
import { micNextSentence, micPlayMine, micRetranscribe, micRetryProbe, micToggleRecord, switchMicCheckView } from './views/miccheck.js';
import { closePronPopover, openFullFromPop, openWordPopover, pronPopOutside, toggleLinkingInline } from './views/word-popover.js';
import { initPronCoach, nextPronCoachSentence, setPronCoachFocus, switchPronCoachView, togglePronCoachRecord } from './views/pron_coach.js';
import { closeGrammarPop, dismissGrammarBanner, openGrammarPop } from './views/grammar.js';
import { goTodayTask, initToday } from './views/today.js';
import { vnInit, vnStart, vnReset, vnRefreshState, vnChoose, vnSetChannel, vnSetAgree,
  vnSubmitUtterance, vnVoice, vnStep, vnRender } from './views/vn.js';

// VN 状态机与几处 inline 逻辑按历史约定读 window.state；store.js 的 state 是模块作用域，
// 不挂出来会让 vnInit 静默 no-op（剧情页空白）。这是装配层的唯一出口。
window.state = state;

// TASK-0137：健康监控器单例——重复 init 不叠加定时器/事件监听；只在云闸门通过后才创建/启动。
let healthWatch = null;
function getHealthWatch(){
  if(!healthWatch){
    healthWatch = createHealthWatch({
      probe: () => apiRequest('/api/health'),
      getAppOnline: () => state.online,
      onTransition: async (online) => {
        if(online){
          // TASK-0139：健康 OK + 云闸门已过即可回在线，setOnline 不再被 /api/* 空壳否决。
          const ok = await setOnline().catch(() => false);
          if(!ok && healthWatch) healthWatch.forceOffline(); // 渲染异常兜底，下一轮继续尝试
        }else{
          setOffline();
        }
      }
    });
  }
  return healthWatch;
}
// TASK-0139：setOffline 只由 health 连续失败（watch）与云闸门失败触发；
// 业务数据端点失败一律降级到 fallback，不再拖垮在线态。
window.addEventListener('pagehide', () => { if(healthWatch) healthWatch.stop(); });
window.addEventListener('pageshow', (e) => { if(e.persisted && healthWatch) healthWatch.start(); });

function showCloudGate(reason){
  const box = document.createElement('div');
  box.className = 'cloud-gate';
  box.style.cssText = 'position:fixed;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.35);z-index:99999';
  const card = document.createElement('div');
  card.className = 'auth-card';
  const title = document.createElement('h2');
  title.textContent = reason === 'cloud-error' ? '云服务暂时连不上' : '这个邮箱还没有邀请资格';
  const desc = document.createElement('p');
  desc.className = 'auth-lead';
  desc.textContent = reason === 'cloud-error'
    ? '请稍后刷新再试，学习进度不会丢。'
    : '呀呀目前只对邀请名单里的邮箱开放，请联系管理员开通后再来。';
  const btn = document.createElement('button');
  btn.className = 'auth-submit';
  btn.type = 'button';
  btn.textContent = '退出登录';
  btn.onclick = async ()=>{ try{ await signOut(); }catch(e){} location.reload(); };
  card.append(title, desc, btn);
  box.appendChild(card);
  document.body.appendChild(box);
}

async function init(){
  // 云服务版闸门：先确认登录身份 + 邀请名单，再拉任何业务数据。
  const gate = await requireInvitedUser().catch((e)=>({ok:false, reason:'cloud-error', error:e}));
  if(!gate.ok){
    if(gate.reason === 'login' || gate.reason === 'no-email'){
      redirectToLogin(location.pathname + location.search);
      return;
    }
    setOffline(); // TASK-0139：云闸门失败是离线态的合法触发之一（health 之外的唯一入口）
    showCloudGate(gate.reason);
    return;
  }
  // 旧 localStorage 键沿用数字 uid；云 uid 稳定映射，避免多用户串键。
  setCurrentUid(cloudUidNumber(gate.session.user.id));

  document.addEventListener('keydown', e=>{
    if(e.key!=='Escape') return;
    closeReview();
    closePronCard();
    closePronBook();
    closeA1Path();
    closeRetention();
    closeFeedback();
    closeGrammarPop();
    closeAccountPanel();
    closeAuthPrompt();
  });

  // TASK-0052：阅读完成落库——内容超一屏时，滚动到文末自动标记（幂等）
  const readBody = document.getElementById('readBody');
  if(readBody){
    readBody.addEventListener('scroll', function(){
      if(!state.read.currentId) return;
      if(this.scrollHeight <= this.clientHeight + 24) return; // 短文走停留计时，不靠滚动
      if(this.scrollTop + this.clientHeight >= this.scrollHeight - 24){
        markReadComplete(state.read.currentId);
      }
    }, {passive:true});
  }

  // TASK-0137：有界重试健康检查——单次抖动不离线，连续失败到阈值才降级；
  // 探测与后续恢复轮询都只在云闸门通过后的会话内存在。
  const watch = getHealthWatch();
  await watch.checkNow();

  if(state.online){
    try {
      const [scenes, cards, profile] = await Promise.all([
        apiRequest('/api/scenes'),
        apiRequest('/api/cards'),
        apiRequest('/api/profile')
      ]);
      // 云版本地后端 /api/* 是空壳（scenes 返 object / profile 返 null），拿不到就保留空、
      // 由下方 fallback 兜底；数据缺失只降级内容，不改在线态（在线由 health 探测决定）。
      if(Array.isArray(scenes) && scenes.length) state.scenes = scenes;
      if(Array.isArray(cards) && cards.length) state.cards = cards;
      if(profile != null) state.profile = profile;
    }catch(e){
      // 业务端点失败不拖垮在线态：仅降级内容，不 goOffline 污染 health 监控器。
    }
    // TASK-0060 留存数据单独拉取（增益功能，失败不拖垮首屏/不误进离线）
    try { const rt = await apiRequest('/api/retention'); if(rt) state.retention = rt; } catch(e){}
  }

  if(!state.scenes.length){
    state.scenes = FALLBACK_SCENES.slice(); // 数据兜底，不切离线
  }
  if(!state.cards.length) state.cards = buildFallbackCards();
  if(!state.profile) state.profile = FALLBACK_PROFILE;

  renderTop();
  renderScenes();
  renderVocab();
  renderLedger();
  updateReadVocabBadge();
  const firstId = state.scenes[0].id;
  await selectScene(firstId);
  // TASK-0070 v3.0：今日为默认首屏视图，启动即加载三件事/XP/streak（失败由 initToday 降级）
  initToday();
  // 读音规则 P0：静默加载（失败只降级读音入口，不影响上面已完成的界面）
  loadPronData();
  // TASK-0053：首次引导（localStorage 一次性，每步可跳过）
  const obPending = !onboardingSeen();
  maybeShowOnboarding();
  // TASK-0060：留存温和浮层（onboarding 未完成时不抢弹；有「接着上次」才弹）
  if(!obPending) maybeShowRetention();
  // TASK-0137：后台恢复探测（固定间隔 + 回到前台即时重试），成功自动 setOnline()
  watch.start();
}

// 发布全部顶层函数到 window：原单文件脚本里 function 声明天然是全局的，
// 内联 onclick="fn()" 依赖此行为，ES module 需显式挂载。
window.a1PathDone = a1PathDone;
window.a1PathFinish = a1PathFinish;
window.a1PathGo = a1PathGo;
window.a1PathNext = a1PathNext;
window.closeA1Path = closeA1Path;
window.openA1Path = openA1Path;
window.achievementCardHTML = achievementCardHTML;
window.answerAssessment = answerAssessment;
window.answerExamChoice = answerExamChoice;
window.apiRequest = apiRequest;
window.applyChatResult = applyChatResult;
window.applyCollectResult = applyCollectResult;
window.applyPronProgressItem = applyPronProgressItem;
window.backExamToPapers = backExamToPapers;
window.browserRecognizeFallback = browserRecognizeFallback;
window.buildAsrContext = buildAsrContext;
window.buildAsrHints = buildAsrHints;
window.buildFallbackCards = buildFallbackCards;
window.buildPronIndex = buildPronIndex;
window.capitalize = capitalize;
window.chatLinkBtnHTML = chatLinkBtnHTML;
window.checkAsr = checkAsr;
window.cleanToken = cleanToken;
window.closeFeedback = closeFeedback;
window.closeOnboarding = closeOnboarding;
window.closePronBook = closePronBook;
window.closePronCard = closePronCard;
window.closePronPopover = closePronPopover;
window.closeRetention = closeRetention;
window.closeReview = closeReview;
window.collectAllWords = collectAllWords;
window.collectReadWord = collectReadWord;
window.dailyGoalsCardHTML = dailyGoalsCardHTML;
window.detailFromFallback = detailFromFallback;
window.detectLinkingPairs = detectLinkingPairs;
window.dismissPronTip = dismissPronTip;
window.doReview = doReview;
window.esc = esc;
window.examAnswerDone = examAnswerDone;
window.examTypeName = examTypeName;
window.fallbackChat = fallbackChat;
window.fallbackSpeak = fallbackSpeak;
window.findRulesForCard = findRulesForCard;
window.fmtNum = fmtNum;
window.gentleReadNote = gentleReadNote;
window.goAssessmentRecommend = goAssessmentRecommend;
window.goOnboardingTarget = goOnboardingTarget;
window.init = init;
window.initAssessment = initAssessment;
window.initExam = initExam;
window.ipaEq = ipaEq;
window.jumpAssessmentLevel = jumpAssessmentLevel;
window.levDistance = levDistance;
window.loadPronData = loadPronData;
window.loadPronDetails = loadPronDetails;
window.loadPronProgress = loadPronProgress;
window.loadPronSummaries = loadPronSummaries;
window.loadReadLevels = loadReadLevels;
window.markReadComplete = markReadComplete;
window.maybeShowOnboarding = maybeShowOnboarding;
window.maybeShowPronTip = maybeShowPronTip;
window.maybeShowRetention = maybeShowRetention;
window.messageHTML = messageHTML;
window.microProgressCardHTML = microProgressCardHTML;
window.nextAssessment = nextAssessment;
window.nextExam = nextExam;
window.normIpa = normIpa;
window.normalizeTurn = normalizeTurn;
window.notify = notify;
window.onExamTextInput = onExamTextInput;
window.onboardingSeen = onboardingSeen;
window.openExamPaper = openExamPaper;
window.openFeedback = openFeedback;
window.openFullFromPop = openFullFromPop;
window.openPronBook = openPronBook;
window.openPronCard = openPronCard;
window.openPronCardForNoRule = openPronCardForNoRule;
window.openReadText = openReadText;
window.openReview = openReview;
window.openWordPopover = openWordPopover;
window.pickMimeType = pickMimeType;
window.playCurrentAudio = playCurrentAudio;
window.postCollect = postCollect;
window.postPronProgress = postPronProgress;
window.prevAssessment = prevAssessment;
window.prevExam = prevExam;
window.pronBadgeHTML = pronBadgeHTML;
window.pronFocusLabel = pronFocusLabel;
window.pronKey = pronKey;
window.pronLearnedTotal = pronLearnedTotal;
window.pronPopOutside = pronPopOutside;
window.pronProgressHTML = pronProgressHTML;
window.pronShadowReset = pronShadowReset;
window.pronShadowSection = pronShadowSection;
window.pronStageOf = pronStageOf;
window.pronTotalRules = pronTotalRules;
window.readBack = readBack;
window.readOfflineNote = readOfflineNote;
window.recommendNext = recommendNext;
window.renderAssessmentQuestion = renderAssessmentQuestion;
window.renderAssessmentResult = renderAssessmentResult;
window.renderChat = renderChat;
window.renderExamPapers = renderExamPapers;
window.renderExamQuestion = renderExamQuestion;
window.renderExamResult = renderExamResult;
window.renderGrowth = renderGrowth;
window.renderHeader = renderHeader;
window.renderLedger = renderLedger;
window.renderPronBook = renderPronBook;
window.renderPronCard = renderPronCard;
window.renderReadLevels = renderReadLevels;
window.renderReadLines = renderReadLines;
window.renderReadTexts = renderReadTexts;
window.renderReadWords = renderReadWords;
window.renderReviewCard = renderReviewCard;
window.renderRoadmap = renderRoadmap;
window.renderScenes = renderScenes;
window.renderTop = renderTop;
window.renderTries = renderTries;
window.renderVocab = renderVocab;
window.reopenOnboarding = reopenOnboarding;
window.resetChat = resetChat;
window.retentionContinue = retentionContinue;
window.saveExamCurrentText = saveExamCurrentText;
window.sceneCards = sceneCards;
window.scoreShadow = scoreShadow;
window.selectFbCat = selectFbCat;
window.selectReadLevel = selectReadLevel;
window.selectScene = selectScene;
window.sendTyped = sendTyped;
window.sentenceTokensHTML = sentenceTokensHTML;
window.setMicStatus = setMicStatus;
window.setOffline = setOffline;
window.setOnline = setOnline; // TASK-0137：真机测试可手动触发恢复
window.shadowFeedback = shadowFeedback;
window.shadowSelfAssess = shadowSelfAssess;
window.showAssessmentPane = showAssessmentPane;
window.showExamPane = showExamPane;
window.showOnboardingStep = showOnboardingStep;
window.showReadDetail = showReadDetail;
window.skillCardHTML = skillCardHTML;
window.speak = speak;
window.startAssessment = startAssessment;
window.stringSim = stringSim;
window.submitAssessment = submitAssessment;
window.submitExam = submitExam;
window.submitFeedback = submitFeedback;
window.submitUserText = submitUserText;
window.switchPronCard = switchPronCard;
window.switchView = switchView;
window.toggleExamRecord = toggleExamRecord;
window.toggleLinkingInline = toggleLinkingInline;
window.toggleMic = toggleMic;
window.toggleShadowRecord = toggleShadowRecord;
window.transcribeAudio = transcribeAudio;
window.transcribeExamAudio = transcribeExamAudio;
window.transcribeShadowAudio = transcribeShadowAudio;
window.translateTurns = translateTurns;
window.tryIt = tryIt;
window.unlockAudio = unlockAudio;
window.updatePronBookEntry = updatePronBookEntry;
window.updatePronCardProgressUI = updatePronCardProgressUI;
window.updateReadVocabBadge = updateReadVocabBadge;
window.userTurn = userTurn;
window.wordTokensHTML = wordTokensHTML;
window.switchPronCoachView = switchPronCoachView;
// TASK-0071 v3.1 听力磨耳 handlers（集中一块，便于跨车道合并）
window.listenBack = listenBack;
window.listenFinish = listenFinish;
window.listenOpen = listenOpen;
window.listenPickLevel = listenPickLevel;
window.listenPlay = listenPlay;
window.listenPlayAll = listenPlayAll;
window.listenSetSpeed = listenSetSpeed;
window.listenSetVariant = listenSetVariant;
window.listenSubmit = listenSubmit;
window.listenToggleDictation = listenToggleDictation;
window.listenToggleLoop = listenToggleLoop;
window.switchListenView = switchListenView;
window.setPronCoachFocus = setPronCoachFocus;
window.nextPronCoachSentence = nextPronCoachSentence;
window.togglePronCoachRecord = togglePronCoachRecord;
window.initPronCoach = initPronCoach;
window.goTodayTask = goTodayTask;
window.initToday = initToday;

// v3.3 语法微卡（TASK-0078）：inline onclick 需要的全局出口
window.openGrammarPop = openGrammarPop;
window.closeGrammarPop = closeGrammarPop;
window.dismissGrammarBanner = dismissGrammarBanner;
// TASK-0080 v4.0 口语体检 handlers（集中一块，便于跨车道合并）
window.switchSpeakingView = switchSpeakingView;
window.speakCatBegin = speakCatBegin;
window.speakCatAnswer = speakCatAnswer;
window.speakCatRestart = speakCatRestart;
window.speakReportReload = speakReportReload;
// TASK-0090 v4.1 轮4 麦克风自检 handlers（集中一块；speak 复用上方 window.speak）
window.switchMicCheckView = switchMicCheckView;
window.micToggleRecord = micToggleRecord;
window.micNextSentence = micNextSentence;
window.micPlayMine = micPlayMine;
window.micRetryProbe = micRetryProbe;
window.micRetranscribe = micRetranscribe;
// TASK-0116 S9 剧情模式 handlers（inline onclick 出口）
window.vnInit = vnInit;
window.vnStart = vnStart;
window.vnReset = vnReset;
window.vnRefreshState = vnRefreshState;
window.vnChoose = vnChoose;
window.vnSetChannel = vnSetChannel;
window.vnSetAgree = vnSetAgree;
window.vnSubmitUtterance = vnSubmitUtterance;
window.vnVoice = vnVoice;
window.vnStep = vnStep;
window.vnRender = vnRender;

// ===== 为你推荐：对话/听力/阅读页顶部卡（各页独立容器，失败静默温和降级） =====
// 切页 hook 覆盖两条路径：桌面 tab 走 window.switchView / window.switchListenView（下面包装）；
// 移动底栏走 mGo（mGo 内部用模块原始 fn，包装拦不到，故在 mGo 内直接调 refreshRec）。
const REC_SEQ = { chat:0, listen:0, read:0 };
const recListenSeen = new Set(); // 本会话开过的听力 id → /api/listen/recommend 的 exclude_ids

function recPlaceholder(el, msg){
  if(!el) return;
  el.innerHTML = '<div class="rec-hero-card rec-hero-muted"><span class="rec-hero-kicker">✨ 为你推荐</span>'+
    '<span class="rec-hero-sub">'+esc(msg)+'</span></div>';
}
function recFallbackMsg(){
  return state.online ? '暂时没有更合适的推荐，先看看下面的内容吧 🌱' : '离线中，先看看下面的内容吧 🌱';
}
function recWhy(res, lv, hint){
  const r = res && res.reason;
  if(r==='level_only_fallback') return '先从这个难度开始，慢慢来 🌱';
  if(r && r!=='no_candidate') return esc(r);
  return hint || ('按你现在的 '+esc(lv||'A2')+'，这个最合适 ✨');
}

async function loadChatRec(){
  const el = document.getElementById('chatRec');
  if(!el) return;
  const seq = ++REC_SEQ.chat;
  recPlaceholder(el, '正在为你挑一个…');
  if(!state.online){ recPlaceholder(el, recFallbackMsg()); return; }
  const url = '/api/scenes/recommend' +
    (state.currentSceneId ? '?exclude_id='+encodeURIComponent(state.currentSceneId) : '');
  let res = null;
  try{ res = await apiRequest(url); }catch(e){ res = null; }
  if(seq!==REC_SEQ.chat || !document.getElementById('chatRec')) return;
  const s = res && res.scene;
  if(!res || res.reason==='no_candidate' || !s || !s.id){ recPlaceholder(el, recFallbackMsg()); return; }
  const lv = res.target_level || s.cefr_level || (state.profile && state.profile.cefr_level) || 'A2';
  const why = recWhy(res, lv, '按你现在的 '+esc(lv)+'，这个场景最合适 ✨');
  el.innerHTML = '<div class="rec-hero-card">'+
    '<div class="rec-hero-ico" style="background:'+esc(s.color||'var(--brand-soft)')+'">'+esc(s.emoji||'💬')+'</div>'+
    '<div class="rec-hero-copy"><span class="rec-hero-kicker">✨ 为你推荐 · 对话场景</span>'+
    '<b>'+esc(s.title||'新场景')+'</b><span class="rec-hero-sub">'+why+'</span></div>'+
    '<button class="rec-hero-btn" onclick="selectScene(\''+esc(s.id)+'\')">开始聊 →</button></div>';
}

async function loadListenRec(){
  const el = document.getElementById('listenRec');
  if(!el) return;
  const seq = ++REC_SEQ.listen;
  recPlaceholder(el, '正在为你挑一个…');
  if(!state.online){ recPlaceholder(el, recFallbackMsg()); return; }
  const ids = recListenSeen.size ? Array.from(recListenSeen).join(',') : '';
  const url = '/api/listen/recommend' + (ids ? '?exclude_ids='+encodeURIComponent(ids) : '');
  let res = null;
  try{ res = await apiRequest(url); }catch(e){ res = null; }
  if(seq!==REC_SEQ.listen || !document.getElementById('listenRec')) return;
  const t = res && res.text;
  if(!res || res.reason==='no_candidate' || !t || !t.id){ recPlaceholder(el, recFallbackMsg()); return; }
  const lv = res.target_level || t.cefr_level || (state.profile && state.profile.cefr_level) || 'A2';
  const badge = esc(t.cefr_level || lv);
  const why = recWhy(res, lv, '按你现在的 '+esc(lv)+'，这篇听力刚刚好 🎧');
  el.innerHTML = '<div class="rec-hero-card">'+
    '<div class="rec-hero-ico" style="background:var(--blue-soft)">🎧</div>'+
    '<div class="rec-hero-copy"><span class="rec-hero-kicker">✨ 为你推荐 · 听力素材</span>'+
    '<b>'+esc(t.title||'听一篇')+' <span class="listen-badge lv-'+badge+'">'+badge+'</span></b>'+
    '<span class="rec-hero-sub">'+why+'</span></div>'+
    '<button class="rec-hero-btn" onclick="listenOpen(\''+esc(t.id)+'\')">开始听 →</button></div>';
}

async function loadReadRec(){
  const el = document.getElementById('readRec');
  if(!el) return;
  const seq = ++REC_SEQ.read;
  recPlaceholder(el, '正在为你挑一个…');
  if(!state.online){ recPlaceholder(el, recFallbackMsg()); return; }
  let url = '/api/input/recommend?limit=1';
  if(state.read.readIds.length) url += '&exclude_ids='+encodeURIComponent(state.read.readIds.join(','));
  let res = null;
  try{ res = await apiRequest(url); }catch(e){ res = null; }
  if(seq!==REC_SEQ.read || !document.getElementById('readRec')) return;
  const t = res && res.text;
  if(!res || res.reason==='no_candidate' || !t || !t.id){ recPlaceholder(el, recFallbackMsg()); return; }
  const lv = res.target_level || t.cefr_level || (state.profile && state.profile.cefr_level) || 'A2';
  const badge = esc(t.cefr_level || lv);
  const why = recWhy(res, lv, '按你现在的 '+esc(lv)+'，这篇短文刚刚好 ✨');
  el.innerHTML = '<div class="rec-hero-card">'+
    '<div class="rec-hero-ico" style="background:var(--teal-soft)">📖</div>'+
    '<div class="rec-hero-copy"><span class="rec-hero-kicker">✨ 为你推荐 · 分级阅读</span>'+
    '<b>'+esc(t.title||'读一篇')+' <span class="listen-badge lv-'+badge+'">'+badge+'</span></b>'+
    '<span class="rec-hero-sub">'+why+'</span></div>'+
    '<button class="rec-hero-btn" onclick="openReadText(\''+esc(t.id)+'\')">开始读 →</button></div>';
}

const REC_LOADERS = { chat:loadChatRec, listen:loadListenRec, read:loadReadRec };
function refreshRec(view){ const fn = REC_LOADERS[view]; if(fn) fn(); }
// 切页 hook 已下沉到 growth.js switchView / listen.js switchListenView 本体，
// 覆盖桌面 tab、移动底栏、内部深链所有入口；此处只导出 loader 供本体间接调用。
// 顺带记住本会话开过的听力 id，供 exclude_ids 用（listen.js 内部调用不走 window，不重复记账）
const _listenOpen = listenOpen;
window.listenOpen = function(id){ if(id) recListenSeen.add(String(id)); return _listenOpen(id); };
window.loadChatRec = loadChatRec;
window.loadListenRec = loadListenRec;
window.loadReadRec = loadReadRec;
window.refreshRec = refreshRec;

// ===== TASK-0090 v4.1 轮1 移动端底部导航（.m-nav / #mMorePanel，挂载点见 index.html 末段） =====
// 只做导航壳：复用四个视图切换函数，不修改任何 views/*.js 逻辑。
// 兜底：先隐藏全部视图再交给目标 switch 点亮——switchView/switchListenView/switchPronCoachView
// 均不隐藏 viewSpeaking（桌面靠 speaking.js 捕获监听 .view-tab 兜底，TASK-0068 教训），
// 移动导航按钮不带 .view-tab 类，绕过了该监听，故在此复刻 switchSpeakingView 的全量隐藏模式。
const M_VIEW_IDS = ['viewToday','viewChat','viewRead','viewListen','viewAssessment','viewExam',
  'viewGrowth','viewRoadmap','viewProncoach','viewSpeaking','viewMicCheck','viewVn'];
const M_SWITCH_FNS = {
  today: switchView, chat: switchView, read: switchView,
  listen: switchListenView, assessment: switchView, exam: switchView,
  growth: switchView, roadmap: switchView,
  proncoach: switchPronCoachView, speaking: switchSpeakingView,
  miccheck: switchMicCheckView, vn: switchView
};
function mGo(view){
  const fn = M_SWITCH_FNS[view];
  if(!fn) return;
  stopWholePlayback(); // 切视图停掉「听整篇」连播，避免声音跨页继续
  const targetId = 'view'+view.charAt(0).toUpperCase()+view.slice(1);
  M_VIEW_IDS.forEach(id=>{
    const v = document.getElementById(id);
    if(v) v.classList.toggle('hidden', id!==targetId);
  });
  fn(view); // fn 为视图切换本体，内部已统一触发 refreshRec（含 listen 自管视图）
  // 同步移动导航高亮（底部 5 + 抽屉 5；「更多」按钮无 data-view 不参与）
  document.querySelectorAll('#mNav [data-view], #mMorePanel [data-view]').forEach(b=>{
    b.classList.toggle('on', b.getAttribute('data-view')===view);
  });
  mCloseMore();
}
function mToggleMore(){
  const panel = document.getElementById('mMorePanel');
  if(!panel) return;
  panel.classList.toggle('hidden');
  const btn = document.getElementById('mMoreBtn');
  if(btn) btn.setAttribute('aria-expanded', panel.classList.contains('hidden') ? 'false' : 'true');
}
function mCloseMore(){
  const panel = document.getElementById('mMorePanel');
  if(panel) panel.classList.add('hidden');
  const btn = document.getElementById('mMoreBtn');
  if(btn) btn.setAttribute('aria-expanded','false');
}
document.addEventListener('keydown', e=>{ if(e.key==='Escape') mCloseMore(); });
window.mGo = mGo;
window.mToggleMore = mToggleMore;
window.mCloseMore = mCloseMore;

// ===== 账号系统（auth.js）出口：inline onclick / 家庭组面板依赖 =====
window.bootstrapAuth = bootstrapAuth;
window.redirectToLogin = redirectToLogin;
window.setCurrentUid = setCurrentUid;
window.isAuthOffline = isAuthOffline;
window.getCsrf = getCsrf;
window.setCsrf = setCsrf;
window.uidKey = uidKey;
window.currentUid = currentUid;
window.clearSession = clearSession;
window.switchFamilyMember = switchFamilyMember;
window.openAccountPanel = openAccountPanel;
window.closeAccountPanel = closeAccountPanel;
window.showAuthPrompt = showAuthPrompt;
window.closeAuthPrompt = closeAuthPrompt;
window.authPromptResend = authPromptResend;
window.authGoStep = authGoStep;
window.authLoginSubmit = authLoginSubmit;
window.authRegisterSubmit = authRegisterSubmit;
window.authForgotSubmit = authForgotSubmit;
window.authResetSubmit = authResetSubmit;
window.authChangeSubmit = authChangeSubmit;
window.accountCreateFamily = accountCreateFamily;
window.accountJoinFamily = accountJoinFamily;
window.accountLeaveFamily = accountLeaveFamily;
window.accountResendVerify = accountResendVerify;
window.accountCopyInvite = accountCopyInvite;
window.accountLogout = accountLogout;
window.accountGoChange = accountGoChange;
window.AUTH_CAN_SWITCH = AUTH_CAN_SWITCH;
window.authInitLoginPage = authInitLoginPage;
window.authMsg = authMsg;

// 顶层副作用（原 app.js 末尾）
document.addEventListener('pointerdown', unlockAudio, {once:false});
document.addEventListener('keydown', unlockAudio, {once:false});
init();
