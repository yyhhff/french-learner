// 云服务版 API 层：保留原有 apiRequest(path, options) 形态。
// A/A-RPC → cloud.database；C → cloud.llm + 后端后处理；B/D → 后端透传。
import { notify } from './store.js';
import { getCsrf, redirectToLogin, showAuthPrompt } from './auth.js';
import { getCloud, getSession, sessionEmail, llmText, cloudUidNumber, signOut } from './cloud.js?v=14';
import { STATIC_DATA } from './generated/static-data.js';
import { weightedSample } from './vn_engine.js';
// TASK-0125 P7 语义判定：默认总开关关闭，step 链零 LLM 调用、零第 12 参（线上零影响）。
import { SEMANTIC_V2_ENABLED, requestSemanticVerdict } from './vn_semantic.js?v=14';

/* ---------- 通用工具 ---------- */

function db() {
  return getCloud().database;
}

const NUMERIC_FIELDS = new Set([
  'id', 'user_id', 'card_id', 'word_card_id', 'family_id', 'scene_id_num',
  'repetitions', 'total_reviews', 'interval_days', 'practice_count', 'xp',
  'streak_days', 'sequence', 'score', 'points', 'seq'
]);
const BOOL_FIELDS = new Set([
  'is_correction', 'self_assessed', 'correct', 'email_verified',
  'must_change_password', 'profile_initialized', 'is_preset'
]);

// 云表里这些列实际是 INTEGER（0/1），SDK 直接送 boolean 会被 PostgREST 拒为 22P02。
function dbBoolFields(row) {
  const out = { ...row };
  for (const key of BOOL_FIELDS) {
    if (Object.prototype.hasOwnProperty.call(out, key) && typeof out[key] === 'boolean') {
      out[key] = out[key] ? 1 : 0;
    }
  }
  return out;
}

function normalizeRow(row) {
  if (!row || typeof row !== 'object' || Array.isArray(row)) return row;
  const out = { ...row };
  if ('owner_id' in out) {
    if (!('user_id' in out)) {
      const n = Number(out.owner_id);
      out.user_id = Number.isFinite(n) && n > 0 ? n : cloudUidNumber(out.owner_id);
    }
    delete out.owner_id;
  }
  for (const key of Object.keys(out)) {
    const value = out[key];
    if (BOOL_FIELDS.has(key) && typeof value !== 'boolean' && value != null) {
      out[key] = value === 1 || value === '1' || value === true || value === 't';
    } else if (NUMERIC_FIELDS.has(key) && typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value))) {
      out[key] = Number(value);
    }
  }
  return out;
}

function normalizeRows(rows) {
  return (rows || []).map(normalizeRow);
}

async function selectRows(table, opts = {}) {
  const { cols = '*', eq = null, notNull = null, lte = null, gte = null,
    order = null, ascending = true, range = null, count = false, single = false } = opts;
  let q = db().from(table).select(cols);
  if (eq) for (const [key, value] of Object.entries(eq)) q = q.eq(key, value);
  if (notNull) for (const [key, value] of Object.entries(notNull)) {
    if (value === null) q = q.not(key, 'is', null);
  }
  if (lte) for (const [key, value] of Object.entries(lte)) q = q.lte(key, value);
  if (gte) for (const [key, value] of Object.entries(gte)) q = q.gte(key, value);
  if (order) {
    const orders = Array.isArray(order) ? order : [[order, ascending]];
    for (const [column, dir] of orders) q = q.order(column, { ascending: dir !== false });
  }
  if (range) q = q.range(range[0], range[1]);
  // SDK 的查询构造器没有 .count()；总数由调用方用独立 id 查询统计，避免 22P02 式的运行时 TypeError。
  if (single) {
    const { data, error } = await q.maybeSingle();
    if (error) throw error;
    return normalizeRow(data);
  }
  const { data, error, count: total } = await q;
  if (error) throw error;
  const rows = normalizeRows(data);
  if (total != null) rows.count = Number(total);
  return rows;
}

async function insertRow(table, row) {
  const { data, error } = await db().from(table).insert(dbBoolFields(row)).select();
  if (error) throw error;
  return normalizeRow(data && data[0]);
}

async function updateRows(table, row, eq) {
  let q = db().from(table).update(dbBoolFields(row));
  for (const [key, value] of Object.entries(eq || {})) q = q.eq(key, value);
  const { data, error } = await q.select();
  if (error) throw error;
  return normalizeRows(data);
}

async function deleteRows(table, eq, notNull = null) {
  let q = db().from(table).delete();
  for (const [key, value] of Object.entries(eq || {})) q = q.eq(key, value);
  for (const [key, value] of Object.entries(notNull || {})) {
    if (value === null) q = q.not(key, 'is', null);
  }
  const { data, error } = await q.select();
  if (error) throw error;
  return normalizeRows(data);
}

async function rpcCall(name, params) {
  const { data, error } = await db().rpc(name, params);
  if (error) throw error;
  return data;
}

async function ownerId() {
  try {
    const session = await getSession();
    return (session && session.user && session.user.id) || '1';
  } catch (e) {
    return '1';
  }
}

async function currentUid() {
  const id = await ownerId();
  const n = Number(id);
  return Number.isFinite(n) && n > 0 ? n : cloudUidNumber(id);
}

function isoNow() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function project(obj, fields) {
  const out = {};
  for (const key of fields) out[key] = obj && obj[key] !== undefined ? obj[key] : null;
  return out;
}

function apiError(message) {
  notify(message || '这条内容暂时看不了，稍后再试～');
  return null;
}

function utcDay(stamp) {
  return String(stamp || isoNow()).slice(0, 10);
}

function nextStreak(lastActiveDate, streakDays, today) {
  const streak = Math.max(Number(streakDays) || 0, 0);
  if (lastActiveDate === today) return streak || 1;
  const yesterday = utcDay(new Date(Date.parse(today + 'T00:00:00Z') - 86400000).toISOString());
  return lastActiveDate === yesterday ? streak + 1 : 1;
}

async function insertSkillEvents(events) {
  const stamp = isoNow();
  const owner = await ownerId();
  for (const [skill, delta, source, sourceId] of events) {
    await insertRow('skill_events', { skill, delta, source, source_id: sourceId || null, created_at: stamp });
  }
  return owner;
}

async function awardXp(source, amount, detail, stamp = isoNow()) {
  if (!amount) return;
  const day = utcDay(stamp);
  await insertRow('xp_events', { day, source, amount, detail: detail || null, created_at: stamp });
  const owner = await ownerId();
  const user = await selectRows('users', { cols: 'xp,streak_days,last_active_date', eq: { owner_id: owner }, single: true });
  await updateRows('users', {
    xp: (Number(user && user.xp) || 0) + amount,
    streak_days: nextStreak(user && user.last_active_date, user && user.streak_days, day),
    last_active_date: day
  }, { owner_id: owner });
}

async function backendGetWithData(path, data) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(data || {})) params.set(key, JSON.stringify(value));
  const qs = params.toString();
  return backendRequest(qs ? path + '?' + qs : path, {});
}

async function upsertSkillProfile(item) {
  if (!item || !item.skill) return;
  const eq = { owner_id: await ownerId(), skill: item.skill };
  const row = project(item, ['level_estimate', 'score', 'prev_score', 'trend', 'updated_at']);
  const existing = await selectRows('skill_profile', { eq, single: true });
  if (existing) await updateRows('skill_profile', row, eq);
  else await insertRow('skill_profile', row);
}

const USER_FIELDS = ['id', 'username', 'cefr_level', 'target_level', 'xp', 'streak_days', 'last_active_date'];
const AUTH_FIELDS = [...USER_FIELDS, 'email', 'email_verified', 'family_id', 'role', 'must_change_password', 'provider'];
const FAMILY_FIELDS = ['family_id', 'name', 'invite_code', 'created_by', 'created_at'];

/* ---------- 仍走后端的请求（无状态计算 / 语音 / AI 后处理） ---------- */

async function backendRequest(path, options) {
  const method = options.method || 'GET';
  const headers = { 'Content-Type': 'application/json', 'Accept': 'application/json' };
  if (method !== 'GET' && !options.skipCsrf) {
    const csrf = getCsrf();
    if (csrf) headers['X-CSRF-Token'] = csrf;
  }
  const res = await fetch(path, {
    method,
    headers,
    credentials: 'include',
    body: options.body === undefined ? undefined : JSON.stringify(options.body)
  });
  let json;
  try { json = await res.json(); }
  catch (e) { throw new Error('服务返回了无法解析的内容'); }
  if (!json || typeof json.code !== 'number') throw new Error('服务响应格式异常');
  if (json.code !== 0) {
    if (json.code === 40101 || json.code === 40103) {
      redirectToLogin(location.pathname + location.search);
      return null;
    }
    if (json.code === 40301) {
      notify(json.message || '验证邮箱后就能用这个功能啦～');
      showAuthPrompt();
      return null;
    }
    if (json.code === 42901) {
      notify('慢一点点，歇口气再试～');
      return null;
    }
    notify(json.message || '操作没成功，稍后再试一下～');
    return null;
  }
  return json.data;
}

/* ---------- C：云 LLM + 后端后处理 ---------- */

const CHAT_SYSTEM = 'You are a gentle French tutor. Reply only with one JSON object. Keys: ai_text (French recast or reply), recast_of (corrected original French or null), explanation (short Chinese explanation or null), cn (Chinese translation of ai_text), error_tag (lowercase grammar tag or null), new_words (array of {word,meaning,pos,example,pronunciation,cefr_level}). No markdown, no extra text.';
function extractJson(text) {
  const raw = String(text || '');
  const start = raw.indexOf('{');
  const end = raw.lastIndexOf('}');
  if (start < 0 || end <= start) throw new Error('模型没有返回 JSON');
  return JSON.parse(raw.slice(start, end + 1));
}

function validTag(tag) {
  return typeof tag === 'string' && Object.prototype.hasOwnProperty.call(STATIC_DATA.grammarErrorTags, tag);
}

async function cloudChat(body) {
  let fields = {};
  try {
    const prompt = `场景：${body.scene_id || ''}\n学生说：${body.user_text || ''}\n最近对话：${JSON.stringify(body.history || [])}`;
    const parsed = extractJson(await llmText({ system: CHAT_SYSTEM, prompt }));
    fields = {
      llm_text: typeof parsed.ai_text === 'string' ? parsed.ai_text : null,
      llm_recast_of: typeof parsed.recast_of === 'string' ? parsed.recast_of : null,
      llm_explanation: typeof parsed.explanation === 'string' ? parsed.explanation : null,
      llm_cn: typeof parsed.cn === 'string' ? parsed.cn : null,
      llm_error_tag: validTag(parsed.error_tag) ? parsed.error_tag : null,
      llm_new_words: Array.isArray(parsed.new_words) ? parsed.new_words.slice(0, 4) : null
    };
  } catch (e) {
    fields = {}; // 云 LLM 失败时后端自动降级本地规则，不打断对话
  }
  // 语法计数必须在后端请求前完成：后端 cloud_shim 模式依赖 error_count 决定是否推卡。
  let errorCount = null;
  if (fields.llm_error_tag && fields.llm_recast_of) {
    try {
      const counted = await rpcCall('log_grammar_error', {
        p_tag: fields.llm_error_tag, p_scene_id: body.scene_id || '',
        p_user_text: body.user_text || '', p_recast_text: fields.llm_recast_of, p_source: 'llm'
      });
      const raw = typeof counted === 'number'
        ? counted
        : (counted && (counted.count != null ? counted.count : counted.error_count));
      const n = Number(raw);
      errorCount = Number.isFinite(n) && n > 0 ? n : null;
    } catch (e) {
      errorCount = null;
      notify('语法记录稍后补上，不影响这次对话～');
    }
  }
  const data = await backendRequest('/api/chat', {
    method: 'POST',
    body: { ...body, ...fields, cloud_shim: true, error_count: errorCount }
  });
  if (data) {
    const sceneId = body.scene_id || '';
    const stamp = isoNow();
    const isCorrection = Boolean(data.recast_of || fields.llm_recast_of);
    try {
      const userTurn = await insertRow('dialogue_turns', { scene_id: sceneId, role: 'user', fr: body.user_text || '', cn: '（你刚说的）', created_at: stamp });
      if (userTurn && userTurn.id != null) data.user_turn_id = String(userTurn.id); // TASK-0116：VN step 回表用
      await insertRow('dialogue_turns', {
        scene_id: sceneId, role: 'assistant', fr: data.ai_text || '', cn: fields.llm_cn || null,
        recast_of: data.recast_of || fields.llm_recast_of || null, explanation: data.explanation || null,
        is_correction: isCorrection, created_at: stamp
      });
      await insertSkillEvents([
        ['speaking', isCorrection ? 55 : 70, 'chat', sceneId],
        ['fluency', 65, 'chat', sceneId],
        ['grammar', isCorrection ? 45 : 65, 'chat', sceneId]
      ]);
      await awardXp('chat', 3, sceneId, stamp);
    } catch (e) { notify('对话已显示，进度保存稍后重试～'); }
  }
  return data;
}

async function cloudTranslate(body) {
  const texts = Array.isArray(body.texts) ? body.texts : [];
  let translations = null;
  try {
    const raw = await llmText({
      system: 'You are a French-to-Chinese translator. Reply only with a JSON array of Chinese strings, one per input sentence, same order.',
      prompt: JSON.stringify(texts)
    });
    const start = raw.indexOf('[');
    const end = raw.lastIndexOf(']');
    if (start >= 0 && end > start) {
      const parsed = JSON.parse(raw.slice(start, end + 1));
      if (Array.isArray(parsed) && parsed.length === texts.length) {
        translations = parsed.map((x) => (x == null ? null : String(x)));
      }
    }
  } catch (e) { translations = null; }
  return backendRequest('/api/translate', { method: 'POST', body: { texts, llm_translations: translations } });
}

/* ---------- A / A-RPC：静态公开投影 ---------- */

function roadmapData() {
  const items = STATIC_DATA.roadmapDefs;
  const done = items.filter((r) => r.status === 'done');
  const active = items.find((r) => r.status === 'active');
  const vnItems = STATIC_DATA.vnRoadmapDefs || [];
  const vnDone = vnItems.filter((r) => r.status === 'done');
  const vnActive = vnItems.find((r) => r.status === 'active');
  return {
    items,
    current_version: active ? active.version : (done.length ? done[done.length - 1].version : (items[0] || {}).version),
    done_count: done.length,
    total: items.length,
    vn_items: vnItems,
    vn_done_count: vnDone.length,
    vn_current_version: vnActive ? vnActive.version : (vnDone.length ? vnDone[vnDone.length - 1].version : (vnItems[0] || {}).version)
  };
}

const PRON_GROUPS = new Set(STATIC_DATA.pronRules.map((r) => r.group));

const STATIC_GET = {
  // S9：defs 零网络，产物自带双版本键（content_version / affinity_config_version）
  '/api/vn/defs': () => STATIC_DATA.vnDefs,
  '/api/roadmap': () => roadmapData(),
  '/api/feedback/categories': () => Object.entries(STATIC_DATA.feedbackCategories).map(([code, label]) => ({ code, label })),
  '/api/assessment/questions': () => ({ questions: STATIC_DATA.assessmentQuestions, total: STATIC_DATA.assessmentQuestions.length }),
  '/api/exam/papers': () => STATIC_DATA.examPapers,
  '/api/grammar/cards': () => ({ items: STATIC_DATA.grammarCards, total: STATIC_DATA.grammarCards.length }),
  '/api/pron-coach/focus-tags': () => ({ tags: STATIC_DATA.pronCoachTags }),
  '/api/pronunciation/rules': (query) => {
    const group = query.group;
    if (group && !PRON_GROUPS.has(group)) return apiError('这个读音分组不存在');
    return group ? STATIC_DATA.pronRules.filter((r) => r.group === group) : STATIC_DATA.pronRules;
  }
};

const STATIC_GET_TEMPLATES = {
  '/api/exam/papers/{paper_id}': (params) => {
    const detail = STATIC_DATA.examPaperDetails[params.paper_id];
    return detail || apiError('这份卷子暂时看不了');
  },
  '/api/pronunciation/rules/{rule_id}': (params) => {
    const detail = STATIC_DATA.pronRuleDetails[params.rule_id];
    return detail || apiError('这条读音规则暂时看不了');
  }
};

/* ---------- A / A-RPC：云数据库 ---------- */

// 受邀邮箱首次登录时云端 users 行可能尚未建立；只补最小档案，不写任何学习结果。
async function ensureUserRow() {
  const owner = await ownerId();
  const row = await selectRows('users', { eq: { owner_id: owner }, single: true });
  if (row) return row;
  try {
    return await insertRow('users', {
      username: 'YaYa', cefr_level: 'A2', target_level: 'B2',
      xp: 0, streak_days: 0, created_at: isoNow()
    });
  } catch (e) {
    // 并发首登可能已被另一请求建好；再读一次，仍失败才交给上层提示。
    return selectRows('users', { eq: { owner_id: owner }, single: true }).catch(() => null);
  }
}

async function authMe() {
  const session = await getSession();
  if (!session) return null;
  const row = await ensureUserRow();
  if (!row) return null;
  const out = project(normalizeRow(row), AUTH_FIELDS);
  out.email = row.email || sessionEmail(session);
  return out;
}

async function profileData() {
  const me = await ensureUserRow();
  if (!me) return apiError('还没找到你的学习档案');
  const eq = { owner_id: await ownerId() };
  const [reviews, cards, turns, reads] = await Promise.all([
    selectRows('review_logs', { eq }),
    selectRows('word_cards', { eq }),
    selectRows('dialogue_turns', { cols: 'id,created_at', eq, notNull: { created_at: null } }),
    selectRows('reading_logs', { cols: 'id,text_id,cefr_level,title,created_at', eq, order: 'id', ascending: false })
  ]);
  const reps = reviews.reduce((sum, r) => sum + (Number(r.repetitions) || 0), 0);
  const totalReviews = reviews.reduce((sum, r) => sum + (Number(r.total_reviews) || 0), 0);
  const weekAgo = new Date(Date.now() - 7 * 86400000).toISOString().replace(/\.\d{3}Z$/, 'Z');
  const stats = {
    due_cards_count: reviews.filter((r) => r.next_due && r.next_due <= isoNow()).length,
    new_words_week: cards.filter((c) => c.created_at && c.created_at >= weekAgo).length,
    mastered_count: reviews.filter((r) => Number(r.repetitions) >= 5).length,
    accuracy: totalReviews ? Math.round((reps / totalReviews) * 100) / 100 : 0,
    total_cards: cards.length,
    dialogue_count: turns.length,
    review_count: totalReviews,
    read_count: reads.length,
    last_read: reads[0] ? project(reads[0], ['text_id', 'cefr_level', 'title', 'created_at']) : null
  };
  return { ...project(normalizeRow(me), USER_FIELDS), stats };
}

async function inputLevels() {
  const rows = await selectRows('input_texts', { cols: 'cefr_level' });
  const counts = {};
  for (const row of rows) counts[row.cefr_level] = (counts[row.cefr_level] || 0) + 1;
  return ['A1', 'A2', 'B1', 'B2'].filter((level) => counts[level] > 0)
    .map((level) => ({ level, count: counts[level] }));
}

async function inputTexts(query) {
  const level = query.level || null;
  if (level && !['A1', 'A2', 'B1', 'B2'].includes(level)) return apiError('level 必须是 A1/A2/B1/B2');
  const limit = Math.min(Math.max(Number(query.limit) || 20, 1), 50);
  const offset = Math.max(Number(query.offset) || 0, 0);
  const eq = level ? { cefr_level: level } : null;
  const rows = await selectRows('input_texts', { eq });
  rows.sort((a, b) => ['A1', 'A2', 'B1', 'B2'].indexOf(a.cefr_level) - ['A1', 'A2', 'B1', 'B2'].indexOf(b.cefr_level)
    || (Number(a.sort_order) || 0) - (Number(b.sort_order) || 0) || String(a.id).localeCompare(String(b.id)));
  return {
    items: rows.slice(offset, offset + limit).map((r) => project(r, ['id', 'title', 'format', 'cefr_level', 'topic', 'word_count', 'audio_url', 'sort_order'])),
    total: rows.length,
    level
  };
}

async function inputDetail(params) {
  const row = await selectRows('input_texts', { eq: { id: params.text_id }, single: true });
  if (!row) return apiError('这篇语料暂时看不了');
  const [lines, words] = await Promise.all([
    selectRows('input_lines', { cols: 'seq,speaker,fr,cn,audio_url', eq: { text_id: params.text_id }, order: 'seq' }),
    selectRows('input_words', { cols: 'word,meaning,pos,cefr_level,example,pronunciation,line_seq,word_card_id', eq: { text_id: params.text_id } })
  ]);
  words.sort((a, b) => (a.line_seq == null ? 1 : 0) - (b.line_seq == null ? 1 : 0)
    || (Number(a.line_seq) || 0) - (Number(b.line_seq) || 0) || String(a.word).localeCompare(String(b.word)));
  return {
    ...project(row, ['id', 'title', 'format', 'cefr_level', 'topic', 'body_fr', 'body_cn', 'audio_url', 'audio_text', 'word_count', 'sort_order', 'created_at', 'updated_at']),
    lines: lines.map((l) => project(l, ['seq', 'speaker', 'fr', 'cn', 'audio_url'])),
    words: words.map((w) => project(w, ['word', 'meaning', 'pos', 'cefr_level', 'example', 'pronunciation', 'line_seq', 'word_card_id']))
  };
}

async function reviewDue(query) {
  const limit = Math.min(Math.max(Number(query.limit) || 50, 1), 100);
  const offset = Math.max(Number(query.offset) || 0, 0);
  const rows = await selectRows('review_logs', {
    cols: '*,word_cards!inner(*)',
    eq: { owner_id: await ownerId() }, lte: { next_due: isoNow() },
    order: [['next_due', true], ['id', true]], range: [offset, offset + limit - 1]
  });
  const allIds = await selectRows('review_logs', {
    cols: 'id', eq: { owner_id: await ownerId() }, lte: { next_due: isoNow() }
  });
  const items = rows.map((r) => {
    const card = Array.isArray(r.word_cards) ? (r.word_cards[0] || {}) : (r.word_cards || {});
    return {
      ...project(normalizeRow(card), ['id', 'word', 'meaning', 'pos', 'example', 'pronunciation', 'cefr_level', 'source_scene_id', 'created_at']),
      review_state: project(r, ['repetitions', 'ease_factor', 'interval_days', 'next_due', 'total_reviews'])
    };
  });
  return { items, total: allIds.length, today_count: items.length };
}

async function pronProgress() {
  const rows = await selectRows('pronunciation_progress', { eq: { owner_id: await ownerId() }, order: 'rule_id' });
  const counts = { seen: 0, learned: 0, confident: 0 };
  for (const row of rows) if (row.stage in counts) counts[row.stage] += 1;
  return {
    user_id: await currentUid(),
    total_rules: STATIC_DATA.pronRules.length,
    seen_count: counts.seen,
    learned_count: counts.learned,
    confident_count: counts.confident,
    learned_total: counts.learned + counts.confident,
    items: rows.map((r) => project(r, ['rule_id', 'stage', 'practice_count', 'last_practiced_at', 'self_assessed']))
  };
}

async function grammarProfile() {
  const rows = await selectRows('grammar_error_log', { cols: 'tag,created_at', eq: { owner_id: await ownerId() } });
  const byTag = {};
  for (const row of rows) {
    if (!validTag(row.tag)) continue;
    if (!byTag[row.tag]) byTag[row.tag] = { count: 0, last_at: row.created_at };
    byTag[row.tag].count += 1;
    if (row.created_at > byTag[row.tag].last_at) byTag[row.tag].last_at = row.created_at;
  }
  const tags = Object.entries(byTag).map(([tag, v]) => ({
    tag, label: STATIC_DATA.grammarErrorTags[tag], count: v.count, last_at: v.last_at
  })).sort((a, b) => b.count - a.count || String(b.last_at).localeCompare(String(a.last_at)));
  const hot = tags.find((t) => t.count >= 3);
  const card = hot && STATIC_DATA.grammarCards.find((c) => c.tag === hot.tag);
  return {
    tags,
    total: tags.reduce((sum, t) => sum + t.count, 0),
    suggest: card ? { tag: hot.tag, tag_label: hot.label, count: hot.count, card } : null
  };
}

async function feedbackSummary() {
  const rows = await selectRows('feedback', { eq: { owner_id: await ownerId() }, order: 'id', ascending: false, limit: 20 });
  const all = await selectRows('feedback', { cols: 'category', eq: { owner_id: await ownerId() } });
  const counts = {};
  for (const row of all) counts[row.category] = (counts[row.category] || 0) + 1;
  const labels = STATIC_DATA.feedbackCategories;
  const byCategory = Object.entries(labels).map(([category, label]) => ({ category, label, count: counts[category] || 0 }))
    .sort((a, b) => b.count - a.count || a.category.localeCompare(b.category));
  return {
    total: all.length,
    by_category: byCategory,
    recent: rows.map((r) => ({ id: r.id, category: r.category, label: labels[r.category] || r.category, content: r.content, created_at: r.created_at }))
  };
}

async function listenProfile() {
  const rows = await selectRows('listening_logs', { eq: { owner_id: await ownerId() } });
  const skills = await selectRows('skill_profile', { eq: { owner_id: await ownerId(), skill: 'listening' }, single: true });
  const total = rows.length;
  const correct = rows.filter((r) => r.correct === true).length;
  const weekAgo = new Date(Date.now() - 7 * 86400000).toISOString().replace(/\.\d{3}Z$/, 'Z');
  return {
    answers_total: total,
    answers_correct: correct,
    accuracy: total ? Math.round((correct / total) * 100) : null,
    texts_practiced: new Set(rows.map((r) => r.text_id)).size,
    answers_7d: rows.filter((r) => r.created_at >= weekAgo).length,
    skill: skills ? project(skills, ['score', 'trend', 'level_estimate', 'updated_at']) : null
  };
}

async function reviewCard(params, body) {
  const cardId = Number(params.id);
  if (!Number.isFinite(cardId)) return apiError('卡片 id 不是数字');
  const owner = await ownerId();
  const rows = await selectRows('review_logs', {
    eq: { owner_id: owner, card_id: cardId }, order: 'id', ascending: false, limit: 1
  });
  if (!rows.length) return apiError('这张卡片暂时不在你的复习计划里');
  const state = project(rows[0], ['repetitions', 'ease_factor', 'interval_days', 'next_due', 'total_reviews']);
  const data = await backendRequest('/api/cards/' + encodeURIComponent(params.id) + '/review', {
    method: 'POST', body: { rating: body.rating, state }
  });
  if (!data) return null;
  try {
    const stamp = isoNow();
    await updateRows('review_logs', { ...data.state, last_reviewed_at: stamp }, { card_id: cardId, owner_id: owner });
    const good = Number(body.rating) >= 3;
    await insertSkillEvents([
      ['memory', good ? 75 : 40, 'review', String(cardId)],
      ['vocabulary', good ? 70 : 45, 'review', String(cardId)]
    ]);
    await awardXp('review', 2, String(cardId), stamp);
  } catch (e) { notify('复习进度保存稍后重试～'); }
  return { next_due: data.next_due, interval_days: data.interval_days };
}

async function profileSkills() {
  const owner = await ownerId();
  const events = await selectRows('skill_events', {
    cols: 'skill,delta,source', eq: { owner_id: owner }, order: [['skill', true], ['id', true]]
  });
  const data = await backendGetWithData('/api/profile/skills', { events, event_count: events.length });
  if (data) {
    try {
      for (const item of data.items || []) await upsertSkillProfile(item);
    } catch (e) { notify('画像快照保存稍后重试～'); }
  }
  return data;
}

async function achievements() {
  const owner = await ownerId();
  const [me, cards, reviews, reads, turns, earned] = await Promise.all([
    selectRows('users', { cols: 'streak_days,last_active_date', eq: { owner_id: owner }, single: true }),
    selectRows('word_cards', { cols: 'id', eq: { owner_id: owner } }),
    selectRows('review_logs', { cols: 'repetitions,total_reviews', eq: { owner_id: owner } }),
    selectRows('reading_logs', { cols: 'id', eq: { owner_id: owner } }),
    selectRows('dialogue_turns', { cols: 'id', eq: { owner_id: owner }, notNull: { created_at: null } }),
    selectRows('achievements', { cols: 'code,earned_at', eq: { owner_id: owner } })
  ]);
  const stats = {
    dialogue_count: turns.length,
    total_cards: cards.length,
    mastered_count: reviews.filter((r) => Number(r.repetitions) >= 5).length,
    review_count: reviews.reduce((sum, r) => sum + (Number(r.total_reviews) || 0), 0),
    read_count: reads.length,
    streak_days: Number(me && me.streak_days) || 0
  };
  const data = await backendGetWithData('/api/achievements', {
    stats,
    earned: earned.map((r) => project(r, ['code', 'earned_at']))
  });
  if (data) {
    try {
      const codes = (data.new_codes || data.new_unlocked || []).map((c) => (typeof c === 'string' ? c : c && c.code)).filter(Boolean);
      const stamp = isoNow();
      for (const code of codes) await insertRow('achievements', { code, earned_at: stamp });
      if (codes.length) await awardXp('achievement', 10 * codes.length, codes.join(','), stamp);
    } catch (e) { notify('成就进度保存稍后重试～'); }
  }
  return data;
}

async function todaySummary() {
  const owner = await ownerId();
  const day = utcDay(isoNow());
  const [me, reviews, reads, turns, xpEvents] = await Promise.all([
    selectRows('users', { cols: 'xp,streak_days,last_active_date,cefr_level', eq: { owner_id: owner }, single: true }),
    selectRows('review_logs', { cols: 'next_due,last_reviewed_at', eq: { owner_id: owner } }),
    selectRows('reading_logs', { cols: 'created_at', eq: { owner_id: owner } }),
    selectRows('dialogue_turns', { cols: 'created_at', eq: { owner_id: owner }, notNull: { created_at: null } }),
    selectRows('xp_events', { cols: 'day,source,amount', eq: { owner_id: owner } })
  ]);
  const now = isoNow();
  const payload = {
    user: {
      xp: Number(me && me.xp) || 0,
      streak_days: Number(me && me.streak_days) || 0,
      last_active_date: (me && me.last_active_date) || null,
      cefr_level: (me && me.cefr_level) || 'A2'
    },
    due_count: reviews.filter((r) => r.next_due && r.next_due <= now).length,
    reviewed_today: reviews.filter((r) => r.last_reviewed_at && r.last_reviewed_at.slice(0, 10) === day).length,
    read_today: reads.filter((r) => r.created_at && r.created_at.slice(0, 10) === day).length,
    chat_today: turns.filter((r) => r.created_at && r.created_at.slice(0, 10) === day).length,
    xp_events_today: xpEvents.filter((r) => r.day === day).map((r) => ({ source: r.source, amount: Number(r.amount) || 0 })),
    xp_total: Number(me && me.xp) || 0
  };
  return backendGetWithData('/api/today', payload);
}

async function familyCreate(body) {
  const name = body.name || '我的家庭';
  const inviteCode = globalThis.crypto && crypto.randomUUID ? crypto.randomUUID() : String(Date.now());
  const owner = await ownerId();
  const family = await insertRow('families', { name, invite_code: inviteCode, created_by: owner, created_at: isoNow() });
  await updateRows('users', { family_id: family.family_id }, { owner_id: owner });
  return project(normalizeRow(family), ['family_id', 'name', 'invite_code']);
}

async function familyJoin(body) {
  const family = await selectRows('families', { eq: { invite_code: body.invite_code }, single: true });
  if (!family) return apiError('邀请码没找到，再核对一下～');
  await updateRows('users', { family_id: family.family_id }, { owner_id: await ownerId() });
  return { family: project(normalizeRow(family), FAMILY_FIELDS) };
}

async function familyGet() {
  const me = await selectRows('users', { cols: 'family_id', eq: { owner_id: await ownerId() }, single: true });
  if (!me || me.family_id == null) return { family: null };
  const family = await selectRows('families', { eq: { family_id: me.family_id }, single: true });
  return { family: family ? project(normalizeRow(family), FAMILY_FIELDS) : null };
}

async function familyMembers() {
  const me = await selectRows('users', { cols: 'family_id', eq: { owner_id: await ownerId() }, single: true });
  if (!me || me.family_id == null) return { members: [], count: 0 };
  const members = await selectRows('users', { eq: { family_id: me.family_id }, order: 'id' });
  const safe = members.map((m) => project(m, ['id', 'username', 'cefr_level', 'target_level', 'xp', 'streak_days', 'family_id', 'role']));
  return { members: safe, count: safe.length };
}

async function submitFeedback(body) {
  const category = body.category;
  const content = typeof body.content === 'string' ? body.content.trim() : '';
  const contact = typeof body.contact === 'string' ? body.contact.trim() : null;
  if (!Object.prototype.hasOwnProperty.call(STATIC_DATA.feedbackCategories, category)) return apiError('feedback 方向无效');
  if (!content || content.length > 1000) return apiError('请写下想说的话（不超过 1000 字）');
  if (contact && contact.length > 200) return apiError('联系方式不能超过 200 字');
  const row = await insertRow('feedback', { category, content, contact: contact || null, created_at: isoNow() });
  return { id: row.id };
}

/* S9 存档回读：owner_id 用 session.user.id 文本，严格与写入侧同口径 */
async function vnState(query) {
  const runId = query.run_id;
  if (!runId) return apiError('缺少 run_id');
  const owner = await ownerId();
  const eq = { owner_id: owner, run_id: runId };
  const [row, trace] = await Promise.all([
    selectRows('vn_runs', { eq, single: true }),
    selectRows('vn_trace', { eq, cols: 'id' })
  ]);
  if (!row) return apiError('这份存档暂时看不到');
  let sj = row.state_json;
  if (typeof sj === 'string') {
    try { sj = JSON.parse(sj); } catch (e) { sj = {}; }
  }
  if (!sj || typeof sj !== 'object') sj = {};
  const STATE_FIELDS = ['level', 'affinity', 'tick', 'prng_state', 'flags',
    'content_version', 'affinity_config_version', 'scene_event_id', 'choices',
    'world', 'fired', 'locks', 'step_no'];
  return {
    run_id: runId,
    status: row.status || 'running',
    step_no: Number(row.step_no) || 0,
    trace_count: Array.isArray(trace) ? trace.length : 0,
    state_json: project(sj, STATE_FIELDS),
    content_version: row.content_version || sj.content_version || '',
    affinity_config_version: row.affinity_config_version || sj.affinity_config_version || ''
  };
}

const CLOUD_GET = {
  '/api/auth/me': authMe,
  '/api/vn/state': vnState,
  '/api/scenes': () => selectRows('scenes', { cols: 'id,title,description,emoji,color,cefr_level,sort_order', order: [['sort_order', true], ['id', true]] }),
  '/api/cards': (query) => selectRows('word_cards', {
    cols: 'id,owner_id,word,meaning,pos,example,pronunciation,cefr_level,source_scene_id,created_at',
    eq: query.scene_id ? { source_scene_id: query.scene_id } : null,
    order: [['created_at', false], ['id', false]]
  }),
  '/api/profile': profileData,
  '/api/chat/history': async (query) => {
    const sceneId = query.scene_id || null;
    const limit = Math.min(Math.max(Number(query.limit) || 50, 1), 200);
    const eq = { owner_id: (await ownerId()) };
    if (sceneId) eq.scene_id = sceneId;
    return selectRows('dialogue_turns', { eq, notNull: { created_at: null }, order: 'id', ascending: false, limit })
      .then((items) => ({ items: items.reverse(), has_more: items.length === limit }));
  },
  '/api/review/due': reviewDue,
  '/api/profile/skills': profileSkills,
  '/api/achievements': achievements,
  '/api/today': todaySummary,
  '/api/families': familyGet,
  '/api/families/members': familyMembers,
  '/api/input/levels': inputLevels,
  '/api/input/texts': inputTexts,
  '/api/pronunciation/progress': pronProgress,
  '/api/grammar/profile': grammarProfile,
  '/api/feedback/summary': feedbackSummary,
  '/api/listen/profile': listenProfile,
  ...STATIC_GET
};

const CLOUD_GET_TEMPLATES = {
  '/api/input/texts/{text_id}': (params) => inputDetail(params),
  ...STATIC_GET_TEMPLATES
};

/* ---------- TASK-0116 S9：VN 证据白名单 + RPC 直调 ---------- */

const VN_STEP_FIELDS = ['run_id', 'choice_id', 'dialogue_turn_ids', 'user_text_evidence',
  'idempotency_key', 'client_version', 'content_version', 'affinity_config_version', 'step_no'];
const VN_EVIDENCE_FIELDS = ['text', 'channel', 'pattern_id', 'agree_text_id'];

function vnStepBody(body) {
  const src = body && typeof body === 'object' ? body : {};
  const out = {};
  for (const key of VN_STEP_FIELDS) {
    if (Object.prototype.hasOwnProperty.call(src, key)) out[key] = src[key];
  }
  const evidence = src.user_text_evidence;
  if (evidence && typeof evidence === 'object') {
    out.user_text_evidence = {};
    for (const key of VN_EVIDENCE_FIELDS) {
      if (Object.prototype.hasOwnProperty.call(evidence, key)) out.user_text_evidence[key] = evidence[key];
    }
  }
  return out;
}

/* S9 start/step/reset/simulate：全部走云 RPC 直调 */
async function vnStart(body) {
  const defs = STATIC_DATA.vnDefs || {};
  const contentVersion = body.content_version || defs.content_version || '';
  const affinityVersion = body.affinity_config_version || defs.affinity_config_version || '';
  const n = Number(body.seed);
  const seed = Number.isFinite(n) ? n : Number(Date.now());
  const [picked] = weightedSample((defs.events || []), seed >>> 0, (e) => e.weight);
  const eventId = String((picked && picked.id) || '');
  const scene = {
    event_id: eventId,
    choices: eventId ? [eventId + ':continue'] : [],
    required_pattern_id: eventId
  };
  const p_state_json = {
    seed, prng: seed, tick: 0,
    level: {}, affinity: {}, flags: [], fired: [], last_fired: {}, pending: null,
    content_version: contentVersion, affinity_config_version: affinityVersion,
    status: 'running', scene_event_id: eventId, choices: scene.choices,
    world: { cefr: 'A2' }, step_no: 0
  };
  const raw = await rpcCall('vn_start', {
    p_seed: seed, p_content_version: contentVersion,
    p_affinity_config_version: affinityVersion, p_state_json
  });
  // RPC 只返回 run_id(uuid) 字符串；shim 补成 vn.py /api/vn/start 的同形投影，供前端状态机消费。
  const runId = typeof raw === 'string' ? raw
    : (raw && (raw.run_id || raw.data && raw.data.run_id)) || '';
  return {
    run_id: runId,
    content_version: contentVersion,
    affinity_config_version: affinityVersion,
    state_json: p_state_json,
    scene
  };
}

const CLOUD_POST = {
  '/api/chat': (body) => cloudChat(body || {}),
  '/api/vn/start': (body) => vnStart(body || {}),
  // step 由 shim 接管后直调 RPC，不再落 backendRequest / 不注入鉴权头。
  '/api/vn/step': async (body) => {
    const clean = vnStepBody(body || {});
    // TASK-0125 P7：语义判定仅在总开关开启时调 SDK LLM（合规前端调用），5 键判定随 RPC 入参提交。
    // 开关关闭 / 判定失败 → semanticVerdict=null → 不传第 12 参，保持 11 参签名无关云端函数行为。
    let semanticVerdict = null;
    if (SEMANTIC_V2_ENABLED) {
      const evText = (clean.user_text_evidence && clean.user_text_evidence.text) || '';
      const evEvent = String((clean.user_text_evidence && clean.user_text_evidence.pattern_id) || '');
      semanticVerdict = await requestSemanticVerdict({
        llmText, text: evText, eventId: evEvent, timeoutMs: 3500
      });
    }
    const rpcParams = {
      p_run_id: clean.run_id,
      p_owner_id: '',
      p_idempotency_key: clean.idempotency_key,
      // 客户端记的是已完成步号；RPC 要的是「本次认领的下一步」。
      p_step_no: Number(clean.step_no || 0) + 1,
      p_content_version: clean.content_version,
      p_affinity_config_version: clean.affinity_config_version,
      // 事件以证据里的 pattern_id 为准；空串会被判成非法 choice_id（41001）。
      p_event_id: String((clean.user_text_evidence && clean.user_text_evidence.pattern_id) || ''),
      p_state_json: {},
      p_response_json: {},
      p_dialogue_turn_ids: clean.dialogue_turn_ids,
      p_choice_id: clean.choice_id
    };
    // 仅当判定合法时附第 12 参；否则绝不传，兼容当前 11 参云端函数（线上零影响）。
    if (semanticVerdict) rpcParams.p_semantic_verdict = semanticVerdict;
    const raw = await rpcCall('vn_step_atomic', rpcParams);
    if (typeof raw === 'string') {
      try { return JSON.parse(raw); } catch (e) { /* 非 JSON 字符串原样回传，由视图层温和降级 */ }
    }
    return raw;
  },
  '/api/vn/reset': async (body) => {
    const runId = body.run_id;
    const result = await rpcCall('vn_reset', { p_run_id: runId });
    return result && typeof result === 'object' ? result : { run_id: runId, deleted: true };
  },
  '/api/vn/simulate': async (body) => rpcCall('vn_simulate_admin', {
    p_seed: String(body.seed == null ? 'vn-sim' : body.seed),
    p_ticks: Math.max(0, Math.min(Number(body.ticks) || 0, 365))
  }),
  '/api/vn/simulate-admin': async (body) => rpcCall('vn_simulate_admin', {
    p_seed: String(body.seed == null ? 'vn-sim' : body.seed),
    p_ticks: Math.max(0, Math.min(Number(body.ticks) || 0, 365))
  }),
  '/api/translate': (body) => cloudTranslate(body || {}),
  '/api/auth/logout': async () => { await signOut(); return { ok: true }; },
  '/api/families': (body) => familyCreate(body || {}),
  '/api/families/join': (body) => familyJoin(body || {}),
  '/api/families/leave': async () => {
    await updateRows('users', { family_id: null }, { owner_id: await ownerId() });
    return { ok: true };
  },
  '/api/feedback': (body) => submitFeedback(body || {}),
  '/api/pronunciation/progress': async (body) => {
    const params = {
      p_rule_id: body.rule_id,
      p_stage: body.stage == null ? null : body.stage,
      p_self_assessed: body.self_assessed == null ? null : (body.self_assessed ? 1 : 0)
    };
    return normalizeRow(await rpcCall('upsert_pron_progress', params));
  }
};

const CLOUD_POST_TEMPLATES = {
  '/api/input/texts/{text_id}/collect': async (params, body) => {
    const result = await rpcCall('collect_input_words', {
      p_text_id: params.text_id,
      p_words: Array.isArray(body.words) ? body.words.filter((w) => typeof w === 'string' && w.trim()) : []
    });
    if (!result) return null;
    const out = { ...result };
    if (Array.isArray(out.collected)) out.collected = normalizeRows(out.collected);
    return out;
  },
  '/api/input/texts/{text_id}/complete': async (params) => rpcCall('complete_reading', { p_text_id: params.text_id }),
  '/api/cards/{id}/review': (params, body) => reviewCard(params, body || {})
};

const CLOUD_DELETE = {
  '/api/chat/history': async (query) => {
    const eq = { owner_id: await ownerId() };
    if (query.scene_id) eq.scene_id = query.scene_id;
    const removed = await deleteRows('dialogue_turns', eq, { created_at: null });
    return { deleted: removed.length };
  }
};

function matchTemplate(path, templates) {
  for (const pattern of Object.keys(templates)) {
    if (!pattern.includes('{')) continue;
    const names = [...pattern.matchAll(/\{(\w+)\}/g)].map((m) => m[1]);
    const re = new RegExp('^' + pattern.replace(/\{\w+\}/g, '([^/]+)') + '$');
    const found = path.match(re);
    if (!found) continue;
    const params = {};
    names.forEach((name, i) => { params[name] = decodeURIComponent(found[i + 1]); });
    return { handler: templates[pattern], params };
  }
  return null;
}

async function cloudRequest(path, options) {
  const method = options.method || 'GET';
  const [clean, qs = ''] = path.split('?');
  const query = Object.fromEntries(new URLSearchParams(qs));
  if (method === 'GET') {
    if (CLOUD_GET[clean]) return { handled: true, data: await CLOUD_GET[clean](query) };
    const templated = matchTemplate(clean, CLOUD_GET_TEMPLATES);
    if (templated) return { handled: true, data: await templated.handler(templated.params, query) };
  } else if (method === 'POST') {
    const body = options.body || {};
    if (CLOUD_POST[clean]) return { handled: true, data: await CLOUD_POST[clean](body) };
    const templated = matchTemplate(clean, CLOUD_POST_TEMPLATES);
    if (templated) return { handled: true, data: await templated.handler(templated.params, body) };
  } else if (method === 'DELETE') {
    if (CLOUD_DELETE[clean]) return { handled: true, data: await CLOUD_DELETE[clean](query) };
  }
  return { handled: false }; // 未接管的路径统一落回后端（含 /api/health）
}

/* ---------- 统一出口 ---------- */

async function apiRequest(path, options = {}) {
  try {
    const result = await cloudRequest(path, options);
    if (result.handled) return result.data;
  } catch (e) {
    return apiError(e && e.message ? e.message : '云服务暂时不可用');
  }
  return backendRequest(path, options);
}

export { apiRequest, llmText, selectRows, insertRow, updateRows, deleteRows, rpcCall };
