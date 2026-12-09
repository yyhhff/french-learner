// TASK-0113 P4 · Étrangère 判定/引擎孪生（零构建 ESM）。
//
// 本文件只做「渲染预测 / 双端互测」：speechActMatch 是 backend/speech_act.py
// 的字节级双胞胎，前端绝不持判定权与评分细则；真正的通过/否决、好感/XP/成就
// 一律由服务端 vn_step_atomic 重算（ADR-001 / ADR-002，见 docs/VN_P4_CONTRACT.md）。
//
// 引擎核心（hash32/draw/weightedSample/cond/eligible/applyEffects）与
// backend/vn_engine.py 同构，固定 seed golden 互测；禁用 Math.random。

// ---------------------------------------------------------------- 常量
export const NORMALIZE_NAME = 'nfkc_lower_ascii_fold_strip_punct';
export const ON_FAIL_VALUES = ['remediation', 'defer_flag_no_penalty'];
const DEFAULT_ON_FAIL = 'remediation';

const REASON_OK = 'ok';
const REASON_SLOT_MISSING = 'slot_missing';
const REASON_FORBIDDEN = 'forbidden';
const REASON_MISSES = 'misses';
const REASON_MIN_HITS = 'min_hits';

const APOSTROPHES = new Set(["'", '\u2019', '\u2018', '\u02BC', '\u02B9']);
const PLACEHOLDER_RE = /\{\{([^{}]+)\}\}/g;
const PUNCT_OR_SYMBOL_RE = /[\p{P}\p{S}]/u;

// ---------------------------------------------------------------- 归一化
// NFKC → 小写 → NFD 去 combining marks → 去标点（c' 特例）→ 空白折叠。
// 与 Python 版逐字符同构：c' → 空格；其余撇号 → 黏合；其余 P/S → 空格。
// 短语匹配另用 folded（去空格）形态做等价比较，堵住 forbidden 撇号假阴性；
// 本函数输出仍为 strict 口径。
export function normalizeFrenchText(text) {
  if (typeof text !== 'string' || !text) return '';
  const s = text.normalize('NFKC').toLowerCase().normalize('NFD');
  const chars = Array.from(s).filter(ch => !/\p{M}/u.test(ch));
  const out = [];
  let i = 0;
  while (i < chars.length) {
    const ch = chars[i];
    if (APOSTROPHES.has(ch)) { i += 1; continue; }
    if (ch === 'c' && i + 1 < chars.length && APOSTROPHES.has(chars[i + 1])) {
      // c'est → c est：保留 c，撇号改空格
      out.push('c ');
      i += 2;
      continue;
    }
    out.push(PUNCT_OR_SYMBOL_RE.test(ch) ? ' ' : ch);
    i += 1;
  }
  return out.join('').replace(/\s+/g, ' ').trim();
}

// ---------------------------------------------------------------- 槽位工具
function collectPlaceholders(obj) {
  const keys = new Set();
  const scan = (value) => {
    if (typeof value === 'string') {
      for (const m of value.matchAll(PLACEHOLDER_RE)) keys.add(m[1].trim());
    } else if (Array.isArray(value)) {
      value.forEach(scan);
    } else if (value && typeof value === 'object') {
      Object.values(value).forEach(scan);
    }
  };
  scan(obj);
  return [...keys].sort();
}

function inject(value, slots) {
  if (typeof value !== 'string') return value;
  return value.replace(PLACEHOLDER_RE, (_, key) => {
    const slot = slots[key.trim()];
    return typeof slot === 'string' ? slot : '';
  });
}

function asList(value) {
  if (Array.isArray(value)) return value;
  if (typeof value === 'string') return [value];
  return [];
}

// 去空格等价：删除全部空格，使黏合写法与空格写法互认。
// folded 只作用于短语匹配层，normalizeFrenchText 输出仍为 strict 口径。
function fold(text) { return text.replace(/ /g, ''); }

function phrasesHit(normText, phrases, slots) {
  const hits = [];
  const foldedText = fold(normText);
  for (const phrase of asList(phrases)) {
    const resolved = inject(phrase, slots);
    if (typeof resolved !== 'string' || !resolved) continue;
    const needle = normalizeFrenchText(resolved);
    if (!needle) continue;
    const foldedNeedle = fold(needle);
    if (normText.includes(needle) || (foldedNeedle && foldedText.includes(foldedNeedle))) {
      hits.push(phrase);
    }
  }
  return hits;
}

function regexHit(normText, regexes, slots) {
  const hits = [];
  for (const regex of asList(regexes)) {
    const resolved = inject(regex, slots);
    if (typeof resolved !== 'string' || !resolved) continue;
    try {
      if (new RegExp(resolved).test(normText)) hits.push(regex);
    } catch (_e) { /* 非法正则 fail-closed：永不命中 */ }
  }
  return hits;
}

// ---------------------------------------------------------------- 主判定（Python 孪生）
// 返回 10 键：passed / on_fail / hit_groups / misses / forbidden_hits /
//            branch_hits / flags_set / normalized_text / slot_injected / reason。
// flags_set 由规则层按 branch_on_match 配置顺序直接产出（QA 四元组直接取，不做兜底抽取）。
// recast 与 options.turnCount 只作证据，不参与通过/否决。
export function speechActMatch(userText, pattern, recast, { slots, turnCount } = {}) {
  void recast; void turnCount;
  const pat = pattern && typeof pattern === 'object' ? pattern : {};
  const slotMap = slots && typeof slots === 'object' ? slots : {};
  const declaredOnFail = pat.on_fail;
  const onFail = ON_FAIL_VALUES.includes(declaredOnFail) ? declaredOnFail : DEFAULT_ON_FAIL;
  const groups = asList(pat.groups).filter(g => g && typeof g === 'object');

  const result = {
    passed: false,
    on_fail: onFail,
    hit_groups: [],
    misses: [],
    forbidden_hits: [],
    branch_hits: [],
    flags_set: [],
    normalized_text: '',
    slot_injected: true,
    reason: REASON_MISSES,
  };

  const norm = normalizeFrenchText(userText);
  result.normalized_text = norm;

  // ① 槽位未注入 → fail-closed（最高优先级）
  const missingKeys = collectPlaceholders(pat).filter(
    key => typeof slotMap[key] !== 'string' || !slotMap[key].trim()
  );
  if (missingKeys.length || norm.includes('{{') || norm.includes('}}')) {
    result.slot_injected = false;
    result.reason = REASON_SLOT_MISSING;
    result.misses = groups.map(g => g.id);
    return result;
  }

  // ② group any_of
  const hitGroups = [];
  const misses = [];
  for (const group of groups) {
    const anyOf = group.any_of && typeof group.any_of === 'object' ? group.any_of : {};
    const ok = phrasesHit(norm, anyOf.phrases, slotMap).length > 0
      || regexHit(norm, anyOf.regex, slotMap).length > 0;
    (ok ? hitGroups : misses).push(group.id);
  }
  result.hit_groups = hitGroups;
  result.misses = misses;

  const mode = pat.mode || 'all_groups';
  const minHits = Math.trunc(Number(pat.min_hits ?? 1)) || 1;
  let groupsOk;
  if (mode === 'all_groups') groupsOk = groups.length > 0 && misses.length === 0;
  else if (mode === 'any_groups') groupsOk = hitGroups.length > 0;
  else groupsOk = false; // 未知 mode → fail-closed
  const passed = groupsOk && hitGroups.length >= minHits;

  // ③ forbidden 一票否决，且优先于 branch_on_match
  const forbidden = pat.forbidden && typeof pat.forbidden === 'object' ? pat.forbidden : {};
  const forbiddenHits = [
    ...phrasesHit(norm, forbidden.phrases, slotMap),
    ...regexHit(norm, forbidden.regex, slotMap),
  ];
  result.forbidden_hits = forbiddenHits;

  // ⑤ branch_on_match：仅 forbidden 未命中时置位；不改 passed、不扣分
  const branchFlags = [];
  if (forbiddenHits.length === 0) {
    for (const branch of asList(pat.branch_on_match)) {
      if (!branch || typeof branch !== 'object') continue;
      const match = branch.match && typeof branch.match === 'object' ? branch.match : {};
      const matched = phrasesHit(norm, match.phrases, slotMap).length > 0
        || regexHit(norm, match.regex, slotMap).length > 0;
      const flag = branch.flag;
      if (matched && typeof flag === 'string' && flag && !branchFlags.includes(flag)) {
        branchFlags.push(flag);
      }
    }
  }
  result.branch_hits = [...branchFlags].sort();
  // flags_set 保留配置顺序（branchFlags 即按 branch_on_match 定义顺序追加，已去重）；
  // 槽位失败提前返回、forbidden 命中时本值保持初始空数组。
  result.flags_set = [...branchFlags];

  // ④/⑥ forbidden 否决：reason=forbidden，扣分由上层 boundary_on_violation 处理
  if (forbiddenHits.length) {
    result.passed = false;
    result.reason = REASON_FORBIDDEN;
    return result;
  }

  result.passed = passed;
  result.reason = passed ? REASON_OK : (groupsOk ? REASON_MIN_HITS : REASON_MISSES);
  return result;
}

// ---------------------------------------------------------------- 引擎核心（Python 孪生）
const MASK = 0xFFFFFFFF;
const FNV_PRIME = 0x01000193;

export function hash32(text) {
  let h = 0x811C9DC5;
  const bytes = new TextEncoder().encode(String(text));
  for (const byte of bytes) {
    h ^= byte;
    h = Math.imul(h, FNV_PRIME) >>> 0;
  }
  return h >>> 0;
}

// mulberry32：返回 [u, nextPrng]，u ∈ [0,1)。n 为保留参数，语义与 Python 一致（不使用）。
export function draw(prng, n = 1.0) {
  void n;
  let t = (prng + 0x6D2B79F5) >>> 0;
  let x = t;
  x = Math.imul(x ^ (x >>> 15), x | 1) >>> 0;
  const inner = Math.imul(x ^ (x >>> 7), x | 61) >>> 0;
  x = (x ^ ((x + inner) >>> 0)) >>> 0;
  return [((x ^ (x >>> 14)) >>> 0) / 4294967296, t];
}

export function weightedSample(items, prng, weightFn) {
  if (!items || !items.length) return [null, prng];
  const weights = items.map(it => {
    const raw = weightFn ? weightFn(it) : (it.weight ?? 1);
    return Math.max(0, Number(raw) || 0);
  });
  const total = weights.reduce((a, b) => a + b, 0);
  if (total <= 0) return [items[0], prng];
  const [r, nextPrng] = draw(prng, total);
  let acc = 0;
  for (let i = 0; i < items.length; i++) {
    acc += weights[i] / total;
    if (r < acc) return [items[i], nextPrng];
  }
  return [items[items.length - 1], nextPrng]; // 浮点兜底
}

// 声明式条件 DSL（禁 eval）：all/any/not + 比较/has/in
export function cond(node, state) {
  if (!node) return true;
  if (Array.isArray(node.all)) return node.all.every(child => cond(child, state));
  if (Array.isArray(node.any)) return node.any.some(child => cond(child, state));
  if (node.not) return !cond(node.not, state);
  const current = state[node.field];
  const value = node.value;
  switch (node.op) {
    case '>=': return current != null && current >= value;
    case '<=': return current != null && current <= value;
    case '>':  return current != null && current > value;
    case '<':  return current != null && current < value;
    case '==': case 'eq': return current === value;
    case '!=': case 'ne': return current !== value;
    case 'in': return Array.isArray(value) && value.includes(current);
    case 'has': return (Array.isArray(current) || (current && typeof current === 'object'))
      && value in current;
    default: return false; // 未知 op → fail-closed
  }
}

export function eligible(defs, state) {
  const fired = new Set(state.fired || []);
  const tick = state.tick || 0;
  return (defs || []).filter(event => {
    if (fired.has(event.id)) return false;
    const conds = event.conditions || {};
    const cooldown = Number(conds.cooldown_days || 0);
    const last = (state.last_fired || {})[event.id];
    if (last != null && cooldown && tick - Number(last) < cooldown) return false;
    return cond(conds.dsl, state);
  });
}

export function newState(seed, contentVersion = '', affinityConfigVersion = '') {
  const s = (Number(seed) >>> 0);
  return {
    seed: s, prng: s, tick: 0,
    level: {}, affinity: {}, flags: [], fired: [], last_fired: {}, pending: null,
    content_version: contentVersion, affinity_config_version: affinityConfigVersion,
    status: 'running',
  };
}

// effects 合入（flags 单调只增）；xp/achievement 由服务端结算，此处只透传
export function applyEffects(state, effects) {
  const eff = effects && typeof effects === 'object' ? effects : {};
  for (const flag of eff.flags_set || []) {
    if (typeof flag === 'string' && flag && !state.flags.includes(flag)) state.flags.push(flag);
  }
  for (const [key, delta] of Object.entries(eff.affinity_delta || {})) {
    state.affinity[key] = (state.affinity[key] || 0) + delta;
  }
  for (const [key, delta] of Object.entries(eff.state_delta || {})) {
    state[key] = (state[key] || 0) + delta;
  }
  return state;
}
