/* 《三国·将星录》浏览器内战斗引擎（JS，替代 Pyodide）
 * 数据来自 data/combat.json（Python 引擎预解析后的武将/技能状态）。
 */
'use strict';

const SIX = ['武勇', '智谋', '统御', '机变', '威仪', '天命'];
const HP_BASE = 900, HP_PER_TONG = 15, MAX_ROUNDS = 25;
const TROOP_COUNTER = { '步兵': '骑兵', '骑兵': '弓兵', '弓兵': '方士', '方士': '步兵' };
const BOND_TABLE = { 2: [0.05, 0, 0], 3: [0.08, 0.08, 0], 4: [0.12, 0.12, 0.05], 5: [0.15, 0.15, 0.10] };
const FEMALE = new Set(['孙尚香','大乔','小乔','孙鲁班','甄姬','貂蝉','祝融夫人','鲍三娘','马云禄','蔡文姬','黄月英','张春华','王异','卞夫人','吴国太']);
const YELLOW = new Set(['张角','张宝','张梁','张燕','管亥','张勋','桥蕤','程远志','邓茂','高升','裴元绍']);
const HEBEI = new Set(['颜良','文丑','袁绍']);

function mulberry32(a) {
  return function () {
    a |= 0; a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
class RNG {
  constructor(seed) { this.r = mulberry32((seed | 0) || 1); }
  random() { return this.r(); }
  randint(a, b) { return a + Math.floor(this.r() * (b - a + 1)); }
  choice(arr) { return arr[Math.floor(this.r() * arr.length)]; }
  sample(arr, n) {
    const a = arr.slice();
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(this.r() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a.slice(0, Math.min(n, a.length));
  }
}

function deepCopy(o) {
  if (o === null || typeof o !== 'object') return o;
  if (Array.isArray(o)) return o.map(deepCopy);
  const out = {};
  for (const k in o) out[k] = deepCopy(o[k]);
  return out;
}

class Unit {
  constructor(spec, side) {
    Object.assign(this, deepCopy(spec.fields));
    this.name = this.name || spec.rec['姓名'];
    this.faction = spec.rec['阵营'];
    this.rarity = spec.rec['稀有度'];
    this.role = spec.rec['定位'];
    this.troop = spec.rec['兵种'];
    this.stats = {};
    this.stats0 = {};
    for (const k of SIX) {
      this.stats[k] = spec.rec[k] || 0;
      this.stats0[k] = spec.rec[k] || 0;
    }
    if (spec.rec['武勇成长'] !== undefined) {
      // 成长由引擎在 _finalize 前按等级应用（与 Python 一致：faction/成长在 rec 中）
    }
    this.skills = deepCopy(spec.skills);
    this.talent_texts = deepCopy(spec.talents || []);
    this.side = side;
    this.row = 'front';
    this.next_time = 0;
    this.hp = this.max_hp || 1;
    this.alive = true;
    this.buffs = [];
    this.status = {};
    this.dots = {};
    this.chain = null;
    this.cd = { '奇谋': 0 };
    this.rage = 0;
    this.shield = 0;
    this.perm = Object.assign({ atk: 0, dr: 0, crit: 0, crit_dmg: 0, hp: 0, strategy_dmg: 0, heal: 0, speed: 0, effect_hit: 0, lifesteal: 0, dodge: 0, pen: 0, resist: 0 }, this.perm || {});
    this.flags = this.flags || {};
    this.team_flags = this.team_flags || {};
    this.team_rules = this.team_rules || [];
    this.battle_round = 1;
    this.battle = null;
    this.team_units = [];
    this.is_summon = false;
    this.summoner = null;
    this.duration = 0;
    this.extra_action = false;
    this.extra_action_used_round = 0;
    this.forced_crit = 0;
    this.hit_dr_stacks = 0;
    this.hit_atk_stacks = 0;
    this.counter_stacks = 0;
    this.consecutive_stacks = 0;
    this.last_target = null;
    this.slow_count = 0;
    this.round_ramp_stacks = 0;
    this.hots = [];
    this._ally_death_gain = 0;
    this.untargetable = 0;
    this.invuln_rounds = 0;
    this.unyielding_used = false;
    this.used_survive = false;
    this.bodyguard_used = false;
    this.ally_death_heal_used = false;
    this.first_round_used = false;
    this.free_skill = false;
    this.taunt_source = null;
    this.in_deathmatch = false;
    this.stats0 = Object.assign({}, this.stats);
  }

  _finalize() {
    const hp_lv = 1 + 0.007 * (this.level - 1);
    this.base_hp = Math.trunc((this.stats['统御'] * HP_PER_TONG + HP_BASE) * hp_lv);
    this.max_hp = Math.trunc(this.base_hp * (1 + this.perm.hp));
    this.hp = this.max_hp;
  }

  stat(k) {
    let v = this.stats[k] * (1 + (this.perm['stat_' + k] || 0) + this.perm.atk);
    if (k === '威仪') {
      const team = (this.team_units || []).filter(a => a.alive);
      if (team.length) {
        const per = team.reduce((s, a) => s + (a.team_wei_per_ally || 0), 0);
        if (per) v *= 1 + per * team.length;
        for (const a of team) {
          if (a.team_lost_wei && a.battle) {
            const [step, per2, cap] = a.team_lost_wei;
            const tot = a.battle.units.filter(x => x.side === a.side).reduce((s, x) => s + x.max_hp, 0);
            const cur = a.battle.units.filter(x => x.alive && x.side === a.side).reduce((s, x) => s + x.hp, 0);
            const lost = Math.max(0, 1 - cur / Math.max(1, tot));
            v *= 1 + Math.min(cap, per2 * Math.trunc(lost / step));
          }
        }
      }
    }
    return v;
  }

  _aura_applies(cond) {
    if (!cond) return true;
    if (cond.troop && this.troop !== cond.troop) return false;
    if (cond.faction && this.faction !== cond.faction) return false;
    if (cond.female && !FEMALE.has(this.name)) return false;
    if (cond.ranged && !['弓兵', '方士'].includes(this.troop)) return false;
    return true;
  }

  team_bonus(stat) {
    const fields = {
      speed: 'team_speed', crit: 'team_crit', atk: 'team_atk', strategy: 'team_strategy_dmg',
      effect_hit: 'team_effect_hit_aura', dodge: 'team_dodge_aura', control_resist: 'team_control_resist'
    };
    let v = 0;
    for (const a of (this.team_units || [])) {
      if (!a.alive) continue;
      v += (a[fields[stat]] || 0);
      for (const rule of (a.team_rules || [])) {
        if (rule.stat === stat && this._aura_applies(rule.cond)) v += rule.value;
      }
    }
    return v;
  }

  speed() {
    let base = 100 + this.stats['机变'] * 0.8;
    base *= 1 + this.perm.speed + this.buff_sum('speed') + this.team_bonus('speed');
    if (this.first_round_speed && this.battle_round <= 1) base *= 1 + this.first_round_speed;
    if (this.first_rounds_speed && this.battle_round <= this.first_rounds_speed[0]) base *= 1 + this.first_rounds_speed[1];
    if (this.flags['疾行'] && this.battle_round <= 1) base *= 1 + this.flags['疾行'][0] / 100;
    return Math.max(30, base);
  }

  crit() {
    let v = 0.05 + this.stats['天命'] * 0.004 + this.perm.crit + this.buff_sum('crit') + this.team_bonus('crit');
    if (this.flags['背水一战'] && this.hp / Math.max(1, this.max_hp) < 0.5) v += this.flags['背水一战'][0] / 100;
    if (this.low_hp && this.low_hp[1] === '暴击率' && this.hp / Math.max(1, this.max_hp) < this.low_hp[0] / 100) v += this.low_hp[2] / 100;
    return Math.min(0.65, Math.max(0, v));
  }

  crit_dmg() {
    let v = 1.5 + this.stats['天命'] * 0.003 + this.perm.crit_dmg + this.buff_sum('crit_dmg');
    if (this.flags['致命一击']) v += this.flags['致命一击'][0] / 100;
    return v;
  }

  damage_reduction(dtype) {
    const tong = this.stat('统御');
    const base = Math.min(0.6, tong / (tong + 200 + 5 * this.level));
    let v = base + this.perm.dr + this.buff_sum('dr') + (this.self_dr || 0);
    const team = (this.team_units || []).filter(x => x.alive);
    if (team.length) {
      const low = team.reduce((a, b) => (a.hp / Math.max(1, a.max_hp) <= b.hp / Math.max(1, b.max_hp) ? a : b));
      let disadvantaged = false;
      if (this.battle) {
        const mine = this.battle.units.filter(x => x.alive && x.side === this.side).reduce((s, x) => s + x.hp / Math.max(1, x.max_hp), 0);
        const theirs = this.battle.units.filter(x => x.alive && x.side !== this.side).reduce((s, x) => s + x.hp / Math.max(1, x.max_hp), 0);
        disadvantaged = mine < theirs;
      }
      for (const a of team) {
        v += a.team_dr || 0;
        if (dtype === 'strategy') v += a.team_dr_strat || 0;
        else if (dtype === 'physical') v += a.team_dr_phys || 0;
        if (this.shield > 0) v += a.team_dr_shield || 0;
        if (disadvantaged) v += a.team_dr_disadvantage || 0;
        if (a.lowest_dr && this === low) v += a.lowest_dr;
      }
    }
    if (this.dr_ramp && this.hit_dr_stacks) v += Math.min(this.dr_ramp[1], this.dr_ramp[0] * this.hit_dr_stacks);
    if (this.dr_low_hp) v += this.dr_low_hp * Math.trunc((1 - this.hp / Math.max(1, this.max_hp)) * 10);
    if (Object.keys(this.status).length || Object.keys(this.dots).length) {
      v -= team.reduce((s, a) => s + (a.team_debuff_vuln || 0), 0) * (Object.keys(this.dots).length + Object.keys(this.status).length);
    }
    if (this.flags['坚守'] && this.hp / Math.max(1, this.max_hp) < 0.5) v += this.flags['坚守'][0] / 100;
    if (this.flags['死守'] && this.hp / Math.max(1, this.max_hp) < 0.3) v += this.flags['死守'][0] / 100;
    if (this.taunt_dr && (this.status['嘲讽'] || 0) > 0) v += this.taunt_dr;
    if (this.dots['雷印']) v -= (this.dots['雷印'].lei_dr || 0) * Math.min(5, this.dots['雷印'].stacks);
    return Math.min(0.85, Math.max(0, v));
  }

  effect_hit() {
    return Math.min(0.85, 0.15 + this.stats['威仪'] * 0.005 + this.perm.effect_hit + this.buff_sum('effect_hit') + this.team_bonus('effect_hit'));
  }

  dodge_chance() {
    let v = (this.perm.dodge || 0) + this.buff_sum('dodge') + this.team_bonus('dodge');
    if (this.troop === '骑兵') v += (this.team_units || []).filter(a => a.alive).reduce((s, a) => s + (a.team_dodge_cavalry || 0), 0);
    if (this.first_round_dodge && this.battle_round <= 1) v += this.first_round_dodge;
    if (this.low_hp && this.low_hp[1] === '闪避' && this.hp / Math.max(1, this.max_hp) < this.low_hp[0] / 100) v += this.low_hp[2] / 100;
    return Math.min(0.45, Math.max(0, v));
  }

  control_resist_value() {
    return Math.min(0.85, Math.max(0, (this.control_resist || 0) + (this.perm.resist || 0) + this.team_bonus('control_resist')));
  }

  atk_bonus() {
    let v = this.perm.atk + this.buff_sum('atk') + this.team_bonus('atk');
    const team = (this.team_units || []).filter(a => a.alive);
    if (this.hit_atk_ramp && this.hit_atk_stacks) v += Math.min(this.hit_atk_ramp[1], this.hit_atk_ramp[0] * this.hit_atk_stacks);
    if (this.per_named_atk) {
      const [names, val] = this.per_named_atk;
      v += val * team.filter(a => names.includes(a.name)).length;
    }
    if (this.first_rounds_atk && this.battle_round <= this.first_rounds_atk[0]) v += this.first_rounds_atk[1];
    if (this.flags['锐气'] && this.hp / Math.max(1, this.max_hp) > 0.7) v += this.flags['锐气'][0] / 100;
    if (this.flags['血勇']) v += this.flags['血勇'][0] / 100 * (Math.max(0, 1 - this.hp / Math.max(1, this.max_hp)) * 10);
    if (this.lost_hp_atk) {
      const [per, gain] = Array.isArray(this.lost_hp_atk) ? this.lost_hp_atk : [10, 6];
      v += gain / 100 * (Math.max(0, 1 - this.hp / Math.max(1, this.max_hp)) * 100 / per);
    }
    if (this.main_low_atk) {
      const [pct, gain] = this.main_low_atk;
      const leader = (this.team_units || [])[0];
      if (leader && leader.alive && leader.hp / Math.max(1, leader.max_hp) < pct / 100) v += gain / 100;
    }
    return v;
  }

  buff_sum(key) { return this.buffs.filter(b => b.stat === key).reduce((s, b) => s + b.value, 0); }
  is_debuffed() { return Object.keys(this.dots).length > 0 || ['虚弱', '防御下降'].some(s => this.status[s]); }
  add_buff(stat, value, turns, src) { if (Math.abs(value) < 1e-9) return; this.buffs.push({ stat, value, turns, src: src || null }); }

  tick() {
    this.buffs = this.buffs.filter(b => b.turns > 0);
    for (const b of this.buffs) b.turns -= 1;
    for (const k of Object.keys(this.status)) {
      if (['沉默', '虚弱', '恐惧', '魅惑', '混乱', '嘲讽', '破甲', '禁疗'].includes(k)) {
        this.status[k] -= 1;
        if (this.status[k] <= 0) delete this.status[k];
      }
    }
  }
}

/* ================= Battle ================= */
class Battle {
  constructor(units, seed) {
    this.rng = new RNG(seed);
    this.units = units;
    for (const u of units) { u.battle = this; u.next_time = 1000 / u.speed(); u.battle_round = 1; }
    this.round = 1; this.done = false; this.winner = null; this.timeout = false;
    this.acted = new Set();
    this.pending = null; this.events = []; this.log = [];
    this.strategy_history = { 0: [], 1: [] };
    this.deathmatch = null; this.combos_a = []; this.combo_used = false; this.any_death = false;
    this._start();
    for (const u of units) u.next_time = 1000 / u.speed();
  }

  ev(kind, kw) {
    kw = kw || {};
    for (const k of ['dmg', 'amount', 'hp', 'dst_hp']) if (typeof kw[k] === 'number') kw[k] = Math.round(kw[k]);
    kw.round = this.round; kw.kind = kind; this.events.push(kw);
  }

  _start() {
    for (const side of [0, 1]) {
      const team = this.units.filter(u => u.side === side && u.alive);
      const byF = {};
      for (const u of team) (byF[u.faction] = byF[u.faction] || []).push(u);
      for (const f in byF) {
        const g = byF[f], n = g.length;
        if (BOND_TABLE[n]) {
          const [atk, hp, eff] = BOND_TABLE[n];
          for (const u of g) { u.perm.atk += atk; u.perm.hp += hp; u.perm.effect_hit += eff; if (n === 5) u.rage = Math.min(100, u.rage + 20); }
        }
      }
    }
    for (const u of this.units) {
      const team = this.units.filter(x => x.side === u.side);
      for (const name in (u.team_flags || {})) {
        for (const vals of u.team_flags[name]) {
          if (name === '督战') for (const a of team) a.perm.crit += vals[0] / 100;
          else if (name === '军心') for (const a of team) a.perm.dr += vals[0] / 100;
          else if (name === '仁心') for (const a of team) a.perm.heal += vals[0] / 100;
          else if (name === '同袍') {
            const same = team.filter(a => a.faction === u.faction).length;
            for (const a of team) if (a.faction === u.faction) a.perm.atk += vals[0] / 100 * same;
          } else if (name === '号令') {
            for (const a of team) { a.add_buff('atk', vals[0] / 100, 1); a.add_buff('atk', vals[0] / 100, 1); }
          }
        }
      }
    }
    for (const u of this.units) {
      u._finalize();
      if (u.cd_rage) u.rage = 100;
      if (u.team_survive) for (const a of this.units.filter(x => x.side === u.side)) a.survive_lethal = Math.max(a.survive_lethal || 0, 0.01);
      u.next_time = 1000 / u.speed();
    }
    for (const side of [0, 1]) {
      const team = this.units.filter(x => x.side === side && x.alive);
      for (const a of team) a.team_units = team;
      for (const a of team) if (a.team_rage_start) for (const b of team) b.rage = Math.min(100, b.rage + a.team_rage_start);
      const names = new Set(team.map(x => x.name));
      for (const a of team) if (a.duo_with && names.has(a.duo_with)) {
        for (const b of team) if (b.name === a.name || b.name === a.duo_with) b.perm.crit += a.duo_crit || 0;
      }
    }
    for (const u of this.units) {
      if (!u.alive) continue;
      const enemies = this.units.filter(x => x.alive && x.side !== u.side);
      for (const e of enemies) {
        if (u.enemy_effect_hit_down) e.perm.effect_hit -= u.enemy_effect_hit_down;
        if (u.enemy_stat_wei) e.perm['stat_威仪'] = (e.perm['stat_威仪'] || 0) - u.enemy_stat_wei;
      }
      if (u.start_aoe) {
        const [mult, down, turns] = u.start_aoe;
        for (const e of enemies.slice()) {
          if (!e.alive) continue;
          const dmg = Math.max(1, Math.trunc(u.stat('武勇') * mult * (1 - Math.min(0.9, e.damage_reduction('physical')))));
          e.hp -= dmg; e.add_buff('atk', -down, turns, u);
          this.ev('damage', { src: u.name, src_side: u.side, dst: e.name, dst_side: e.side, skill: '虎牢之威', dmg, crit: false, dst_hp: Math.round(e.hp) });
          if (e.hp <= 0) this._kill(e, u, 0);
        }
      }
    }
    for (const u of this.units) {
      if (!u.alive) continue;
      if (u.start_ban) {
        const [ef, af, allstats, else_dr] = u.start_ban;
        const enemies = this.units.filter(x => x.alive && x.side !== u.side);
        if (enemies.some(e => e.faction === ef)) {
          for (const a of this.units.filter(x => x.side === u.side && x.faction === af)) for (const k of SIX) a.perm['stat_' + k] += allstats;
        } else for (const a of this.units.filter(x => x.side === u.side)) a.perm.dr += else_dr;
      }
      if (u.duo_allstats && this.units.some(a => a.name === u.duo_allstats[0] && a.side === u.side)) {
        for (const k of SIX) u.perm['stat_' + k] += u.duo_allstats[1];
      }
      if (u.start_stat_boost) for (const a of this.units.filter(x => x.side === u.side && x.alive)) {
        let best = SIX[0]; for (const k of SIX) if (a.stats[k] > a.stats[best]) best = k;
        a.perm['stat_' + best] += u.start_stat_boost;
      }
      if (u.start_faction_boost) {
        const team = this.units.filter(x => x.side === u.side && x.alive);
        if (team.filter(x => x.faction === u.faction).length >= 3) for (const a of team) for (const k of SIX) a.perm['stat_' + k] += u.start_faction_boost;
      }
      if (u.start_invuln) {
        const mine = this.units.filter(x => x.side === u.side).reduce((s, x) => s + x.max_hp, 0);
        const theirs = this.units.filter(x => x.side !== u.side).reduce((s, x) => s + x.max_hp, 0);
        if (mine < theirs) { u.invuln_rounds = u.start_invuln[0]; for (const a of this.units.filter(x => x.side === u.side && x.alive)) this.heal(u, a, u.start_invuln[1], null, ''); }
      }
      if (u.start_confuse) {
        const es = this.units.filter(x => x.alive && x.side !== u.side);
        if (es.length) {
          const t = this.rng.choice(es);
          t.status['混乱'] = Math.max(t.status['混乱'] || 0, u.start_confuse[0]);
          t.add_buff('dr', -u.start_confuse[1], u.start_confuse[0], u);
          this.ev('control', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, status: '混乱' });
        }
      }
      if (u.first_rounds_atk) u.add_buff('atk', u.first_rounds_atk[1], u.first_rounds_atk[0], u);
      if (u.first_rounds_speed) u.add_buff('speed', u.first_rounds_speed[1], u.first_rounds_speed[0], u);
      if (u.team_wu_female_atk) {
        const team = this.units.filter(x => x.side === u.side && x.alive);
        const cnt = team.filter(x => x.faction === '吴' && FEMALE.has(x.name)).length;
        if (cnt) for (const a of team) if (a.faction === '吴') a.perm.atk += u.team_wu_female_atk * cnt;
      }
    }
    for (const u of this.units) if (u.talent_deathmatch) this.start_deathmatch(u, '死斗2回合');
    for (const u of this.units) if (u.first_round_untargetable) u.untargetable = 1;
    for (const u of this.units.filter(x => x.alive && x.start_summon)) {
      const [cnt, _name, coef, dur] = u.start_summon;
      this.summon(u, [cnt, coef, dur]);
    }
  }

  run() {
    let guard = 0;
    while (!this.done && this.round <= MAX_ROUNDS) { this.step(true); if (++guard > 20000) break; }
    if (!this.done) this.judge();
    return this.winner;
  }

  available_skills(u) {
    const silenced = (u.status['沉默'] || 0) > 0;
    const out = [];
    for (const typ of ['普攻', '战法', '奇谋']) {
      if (!u.skills[typ]) continue;
      let ok = true, reason = '';
      if (typ === '战法') { ok = !silenced && u.rage >= 100; reason = u.rage < 100 ? '怒气不足' : (silenced ? '沉默' : ''); }
      else if (typ === '奇谋') { ok = !silenced && (u.cd['奇谋'] || 0) <= 0; reason = (u.cd['奇谋'] || 0) > 0 ? `冷却${u.cd['奇谋']}回合` : (silenced ? '沉默' : ''); }
      out.push({ type: typ, name: u.skills[typ].name || typ, available: ok, reason, desc: u.skills[typ].desc || '' });
    }
    return out;
  }

  prepare_turn(u) {
    u.battle_round = this.round;
    if ((u.status['眩晕'] || 0) > 0) { u.status['眩晕']--; this.ev('skip', { unit: u.name, side: u.side, reason: '眩晕' }); return false; }
    if ((u.status['恐惧'] || 0) > 0) { u.status['恐惧']--; this.ev('skip', { unit: u.name, side: u.side, reason: '恐惧' }); return false; }
    u.tick();
    u.rage = Math.min(100, u.rage + u.stats['威仪'] * 0.02);
    if ((u.cd['奇谋'] || 0) > 0) u.cd['奇谋']--;
    return true;
  }

  autoSkill(u) {
    const silenced = (u.status['沉默'] || 0) > 0;
    if (!silenced && u.rage >= 100 && u.skills['战法']) return '战法';
    if (!silenced && u.skills['奇谋'] && (u.cd['奇谋'] || 0) <= 0) return '奇谋';
    return '普攻';
  }

  take_turn(u, skill_type) {
    if (u.charge_pending) {
      const sk = u.charge_pending; u.charge_pending = null;
      const power = Math.pow(2, Math.min(3, Math.max(0, this.round - (u.charge_round || this.round) - 1)));
      u.charge_ready = true;
      this.ev('action', { unit: u.name, side: u.side, skill: sk.name, hp: Math.round(u.hp) });
      this.cast(u, sk, power);
      u.charge_ready = false;
      if (sk.type === '战法') { const hist = this.strategy_history[u.side]; hist.push([u, sk]); if (hist.length > 8) hist.shift(); }
      return;
    }
    const avail = {};
    for (const x of this.available_skills(u)) avail[x.type] = x.available;
    if (!skill_type || !avail[skill_type]) skill_type = this.autoSkill(u);
    if (skill_type === '战法') { if (!u.free_skill) u.rage = 0; u.free_skill = false; }
    else if (skill_type === '奇谋') u.cd['奇谋'] = Math.trunc(u.skills['奇谋'].cd || 3);
    const sk = u.skills[skill_type];
    if (!sk) return;
    this.ev('action', { unit: u.name, side: u.side, skill: sk.name, hp: Math.round(u.hp) });
    this.cast(u, sk);
    if (sk.type === '战法') {
      const hist = this.strategy_history[u.side];
      hist.push([u, sk]); if (hist.length > 8) hist.shift();
    }
    if (u.forced_crit > 0) u.forced_crit--;
  }

  finish_turn(u) {
    u.next_time += 1000 / u.speed();
    this.acted.add(u);
    if (u.alive && u.extra_action_chance && u.extra_action_used_round !== this.round) {
      if (this.rng.random() < u.extra_action_chance) { u.extra_action = true; u.extra_action_used_round = this.round; }
    }
    if (u.extra_action && u.alive) {
      u.extra_action = false;
      if (this.prepare_turn(u)) { this.take_turn(u); u.next_time += 1000 / u.speed(); this.acted.add(u); }
    }
    if (this.check_end()) return;
    const alive = this.units.filter(x => x.alive);
    if (alive.length && alive.every(x => this.acted.has(x))) this.end_round();
  }

  state_units() {
    return this.units.map(u => ({
      name: u.name, side: u.side, row: u.row, max_hp: u.max_hp, hp: Math.round(u.hp), rage: Math.round(u.rage),
      alive: u.alive, is_summon: u.is_summon, level: u.level, role: u.role, rarity: u.rarity, faction: u.faction,
      status: Object.assign({}, ...Object.keys(u.status).filter(k => u.status[k] > 0).map(k => ({ [k]: u.status[k] })), u.chain ? { '连环': u.chain.turns } : {}),
      dots: Object.fromEntries(Object.entries(u.dots).map(([k, v]) => [k, v.stacks || 1])),
      cd: Object.assign({}, u.cd)
    }));
  }

  step(auto, skill_type) {
    const start = this.events.length;
    const out = () => ({ done: this.done, winner: this.winner, round: this.round, events: this.events.slice(start), prompt: null, units: this.state_units() });
    if (this.done) return out();
    if (this.pending) {
      const p = this.pending; this.pending = null;
      this.take_turn(p.unit, skill_type || '普攻'); this.finish_turn(p.unit); return out();
    }
    const alive = this.units.filter(u => u.alive);
    if (!alive.length) { this.judge(); return out(); }
    alive.sort((a, b) => (a.next_time - b.next_time) || (this.rng.random() - 0.5));
    const u = alive[0];
    if (!this.prepare_turn(u)) { this.finish_turn(u); return out(); }
    if (auto === false && u.side === 0 && !u.is_summon) {
      const skills = this.available_skills(u);
      this.pending = { unit: u, skills };
      return { done: this.done, winner: this.winner, round: this.round, events: this.events.slice(start),
        prompt: { unit: u.name, side: u.side, hp: Math.round(u.hp), max_hp: u.max_hp, rage: Math.round(u.rage), skills },
        units: this.state_units() };
    }
    this.take_turn(u, auto ? null : skill_type);
    this.finish_turn(u);
    return out();
  }
}

/* ================= cast / damage / kill ================= */
Battle.prototype.targets = function (u, target) {
  if (typeof target === 'string') target = [target, 0];
  const allies = this.units.filter(x => x.alive && x.side === u.side);
  let enemies = this.units.filter(x => x.alive && x.side !== u.side && x.untargetable <= 0);
  if (!enemies.length) enemies = this.units.filter(x => x.alive && x.side !== u.side);
  const [kind, n] = target;
  if (kind.startsWith('enemy')) {
    if (u.status['嘲讽'] && u.taunt_source && u.taunt_source.alive) return [u.taunt_source];
    if (u.status['魅惑']) return allies;
    if (u.status['混乱']) { const pool = allies.concat(enemies); return pool.length ? [this.rng.choice(pool)] : []; }
    const pool = enemies;
    if (u.ignore_row_first && this.round === 1 && ['enemy_single', 'enemy_front', 'enemy_back'].includes(kind)) return pool.length ? [this.rng.choice(pool)] : [];
    if (kind === 'enemy_all') return pool;
    if (kind === 'enemy_front') { const r = pool.filter(x => x.row === 'front'); return (r.length ? r : pool).slice(0, 1); }
    if (kind === 'enemy_back') { const r = pool.filter(x => x.row === 'back'); return (r.length ? r : pool).slice(0, 1); }
    if (kind === 'enemy_random') return this.rng.sample(pool, Math.min(n || 1, pool.length));
    const r = pool.filter(x => x.row === 'front');
    return (r.length ? r : pool).slice(0, 1);
  }
  if (kind === 'self') return [u];
  if (kind === 'ally_lowest') return allies.length ? [allies.reduce((a, b) => (a.hp / Math.max(1, a.max_hp) <= b.hp / Math.max(1, b.max_hp) ? a : b))] : [];
  if (kind === 'ally_random') return allies.length ? [this.rng.choice(allies)] : [];
  return allies;
};

Battle.prototype.cast = function (u, sk, power) {
  power = power === undefined ? 1.0 : power;
  const eff = sk.eff || { damage: null, target: ['enemy_single', 0], heal_target: ['self', 0], heal: null, heal_stat: null, buffs: [], control: [], shield: null, rage: null, dispel: null, summon: null, true_pct: 0, hits: 1, extra_action: false, dtype: 'physical' };
  const desc = sk.desc || '';
  if (eff.charge && !u.charge_ready) {
    u.charge_pending = sk;
    u.charge_round = this.round;
    u.untargetable = Math.max(u.untargetable || 0, eff.charge);
    this.ev('charge', { unit: u.name, side: u.side, turns: eff.charge });
    return;
  }
  const targetsAll = (side) => this.units.filter(x => x.alive && (side === 'enemy' ? x.side !== u.side : x.side === u.side));
  if (desc.includes('复制我方一名友军上一次释放的战法效果')) { this.copy_strategy(u); return; }
  if (desc.includes('重新分配我方全体怒气')) {
    const allies = targetsAll('ally');
    if (allies.length) {
      const avg = allies.reduce((s, a) => s + a.rage, 0) / allies.length;
      for (const a of allies) a.rage = Math.min(100, avg);
      const low = allies.reduce((a, b) => (a.rage <= b.rage ? a : b));
      low.rage = Math.min(100, low.rage + 50);
      this.ev('rage', { src: u.name, src_side: u.side, dst: low.name, dst_side: low.side, amount: Math.round(low.rage) });
    }
    return;
  }
  if (desc.includes('死斗') && desc.includes('互攻')) eff.buffs = (eff.buffs || []).filter(b => b[0] !== '减伤');
  let hitTargets = [];
  if (eff.damage) {
    const targets = this.targets(u, eff.target);
    hitTargets = targets.slice();
    let mult = eff.damage;
    if (u.multi_segment_plus) {
      const mm = /(\d+)次[^。；]*?每次(\d+)%/.exec(desc);
      if (mm) mult *= (parseInt(mm[1]) + 1) / parseInt(mm[1]);
    }
    mult *= power;
    if (sk.type === '普攻') mult *= 1.25;
    const hits = Math.max(1, eff.hits || 1);
    const condMult = (t) => {
      let m2 = mult;
      for (const c of (eff.cond || [])) if (condOk(this, u, t, c.if || '')) m2 *= 1 + (c.pct || 0);
      return m2;
    };
    if (hits > 1) {
      for (let i = 0; i < hits; i++) {
        const t = targets.length ? targets[this.rng.randint(0, targets.length - 1)] : null;
        if (t && t.alive) this.deal_damage(u, t, sk, condMult(t), sk.type === '普攻');
      }
    } else {
      if (['enemy_all', 'enemy_front', 'enemy_back'].includes(eff.target[0]) && targets.length > 1) mult /= Math.sqrt(targets.length);
      for (const t of targets) this.deal_damage(u, t, sk, condMult(t), sk.type === '普攻');
    }
    if (u.first_round_chase && this.round === 1 && !u.first_round_used) {
      u.first_round_used = true;
      for (const t of targets) if (t.alive) { this.deal_damage(u, t, sk, u.first_round_chase, false); break; }
    }
    if (eff.true_pct) {
      for (const t of targets) {
        const lost = Math.max(0, t.max_hp - t.hp);
        const td = Math.trunc(lost * eff.true_pct * power);
        if (td > 0 && t.alive) {
          t.hp -= td;
          this.ev('true_damage', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, dmg: td, dst_hp: Math.round(t.hp) });
          if (t.hp <= 0) this._kill(t, u, 0);
        }
      }
    }
  }
  if (eff.mark) {
    for (const t of (hitTargets.length ? hitTargets : this.targets(u, eff.target))) {
      t.mark = { turns: eff.mark.turns, src: u, hits: eff.mark.hits || 0 };
      this.ev('mark', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, turns: eff.mark.turns });
    }
  }
  if (eff.lei_burst) this.lei_burst = { turns: eff.lei_burst, src: u };
  if (sk.type === '普攻' && hitTargets.length) {
    if (u.basic_multi) {
      const [hits, per, firstCrit] = u.basic_multi;
      for (let i = 0; i < Math.max(0, hits - 1); i++) {
        if (i === 0 && firstCrit) u.forced_crit = 1;
        for (const t of hitTargets.slice()) if (t.alive) {
          this.deal_damage(u, t, sk, per, true);
          if (u.illusion && this.rng.random() < u.illusion[0] && this.units.filter(x => x.is_summon && x.side === u.side).length < 12) this.summon(u, [1, u.illusion[1], 3]);
        }
      }
      u.forced_crit = 0;
    }
    if (u.extra_hit && this.rng.random() < u.extra_hit[0]) {
      for (const t of hitTargets.slice()) if (t.alive) this.deal_damage(u, t, sk, u.extra_hit[1], false);
    }
    if (u.basic_stun) for (const t of hitTargets) if (t.alive && this.rng.random() < u.basic_stun[0]) { t.status['眩晕'] = Math.max(t.status['眩晕'] || 0, u.basic_stun[1]); this.ev('control', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, status: '眩晕' }); }
  }
  if (desc.includes('自身损失') && desc.includes('等同损失量')) {
    const m = /自身损失(\d+)%兵力/.exec(desc);
    const pct = m ? parseInt(m[1]) / 100 : 0.3;
    const loss = Math.trunc(Math.min(Math.max(0, u.hp - 1), u.max_hp * pct));
    if (loss > 0) {
      u.hp -= loss; this.ev('self_damage', { unit: u.name, side: u.side, amount: loss, hp: Math.round(u.hp) });
      const mm = /等同损失量[×xX*](\d+)/.exec(desc);
      const amt = loss * (mm ? parseInt(mm[1]) : 3) * (1 + (u.self_damage_bonus || 0)) * power;
      for (const t of targetsAll('enemy')) this.flat_damage(u, t, amt, sk);
    }
  }
  if (desc.includes('死斗') && desc.includes('互攻')) this.start_deathmatch(u, desc);
  if (desc.includes('连环') && desc.includes('传递给相邻')) {
    const m = /持续(\d+)回合/.exec(desc); const turns = m ? parseInt(m[1]) : 2;
    for (const t of targetsAll('enemy')) { t.chain = { turns, no_decay: !!u.transfer_no_decay }; this.ev('chain', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side }); }
  }
  if (eff.dispel) {
    const enemy = (eff.raw || desc).includes('敌方');
    const pool = targetsAll(enemy ? 'enemy' : 'ally');
    for (const t of pool) { if (t.buffs.length) { for (let i = 0; i < Math.min(eff.dispel, t.buffs.length); i++) t.buffs.pop(); this.ev('dispel', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side }); } if (t.mark) t.mark = null; }
  }
  if (eff.summon) this.summon(u, eff.summon, eff.summon_split || 0);
  if (eff.extra_action) u.extra_action = true;
  if (eff.heal || eff.heal_stat) {
    for (const t of this.targets(u, eff.heal_target)) {
      if (eff.heal_stat) this.heal(u, t, 0, u.stat(eff.heal_stat[0]) * eff.heal_stat[1] * power, sk.name || '');
      else this.heal(u, t, eff.heal * power, null, sk.name || '');
    }
  }
  if (eff.shield) {
    const [stat, coef] = eff.shield;
    const boost = 1 + (u.shield_boost || 0) + this.units.filter(a => a.alive && a.side === u.side).reduce((s, a) => s + (a.team_shield_aura || 0), 0);
    for (const t of this.targets(u, eff.heal_target)) {
      const add = u.stat(stat) * coef * power * boost; t.shield += add;
      this.ev('shield', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, amount: Math.round(add), skill: sk.name || '' });
    }
  }
  if (eff.rage_steal) {
    const pool = eff.damage ? this.targets(u, ['enemy_single', 0]) : targetsAll('enemy');
    for (const t of pool) { const take = Math.min(t.rage, eff.rage_steal); t.rage -= take; u.rage = Math.min(100, u.rage + take); this.ev('rage', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, amount: -Math.round(take) }); }
  }
  if (eff.rage) for (const t of this.targets(u, eff.heal_target)) {
    const before = t.rage; t.rage = Math.max(0, Math.min(100, t.rage + eff.rage));
    if (Math.abs(t.rage - before) >= 1) this.ev('rage_gain', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, amount: Math.round(t.rage - before), skill: sk.name || '' });
  }
  const turnsM = /持续(\d+)回合/.exec(desc); let turns = turnsM ? parseInt(turnsM[1]) : 2;
  for (const item of (eff.buffs || [])) {
    let [stat, val, tr, enemySide, targetSelf] = item;
    const targets = targetSelf ? [u] : this.targets(u, enemySide ? ['enemy_all', 0] : ['ally_all', 0]);
    const key = { '攻击': 'atk', '防御': 'dr', '暴击率': 'crit', '暴击伤害': 'crit_dmg', '速度': 'speed', '效果命中': 'effect_hit', '效果抵抗': 'dr', '效果抗性': 'dr', '控制命中': 'effect_hit', '减伤': 'dr', '受到伤害': 'dr', '治疗效果': 'heal', '兵力上限': 'hp', '策略伤害': 'strategy', '全属性': 'atk' }[stat] || 'atk';
    if (stat === '受到伤害') val = -val;
    if (u.buff_boost) { val *= 1 + u.buff_boost; tr = Math.max(1, Math.round(tr * (1 + u.buff_boost))); }
    tr += (u.buff_dur || 0);
    for (const t of targets) {
      t.add_buff(key, val, tr, u);
      this.ev('buff', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, stat, amount: Math.round(val * 100), turns: tr, skill: sk.name || '' });
      if (key === 'speed' && val < 0 && t.side !== u.side) t.slow_count++;
    }
  }
  for (const item of (eff.control || [])) {
    let kind, stacks, tr, enemySide;
    if (item.length === 4) [kind, stacks, tr, enemySide] = item; else { [kind, tr, enemySide] = item; stacks = 1; }
    const targets = this.targets(u, enemySide ? ['enemy_all', 0] : ['ally_all', 0]);
    for (const t of targets) {
      if (['灼烧', '剧毒', '雷印', '流血'].includes(kind)) {
        const cap = kind === '雷印' ? u.lei_stack_max : u.dot_stack_max;
        const old = t.dots[kind];
        let dur = Math.max(1, tr + (u.dot_dur || 0));
        if (old) { stacks = cap ? Math.min(cap, old.stacks + stacks) : Math.max(old.stacks, stacks); dur = Math.max(dur, old.turns || 0); }
        t.dots[kind] = { stacks, turns: dur, src: u, crit: !!u.dot_crit, burn: u.burn_dot_bonus || 0, lei_dr: u.lei_stack_max ? 0.05 : 0 };
        if (kind === '剧毒' && u.poison_detonate && t.dots[kind].stacks >= 8) {
          const det = Math.trunc(u.stat('智谋') * 0.4 * t.dots[kind].stacks);
          delete t.dots[kind];
          this.flat_damage(u, t, det, sk);
        }
        if (kind === '灼烧') for (const a of this.units) if (a.alive && a.side === u.side && a.burn_rage) a.rage = Math.min(100, a.rage + a.burn_rage);
        if (kind === '灼烧' && u.dot_spread) {
          const others = this.units.filter(x => x.alive && x.side === t.side && x !== t);
          if (others.length && this.rng.random() < u.dot_spread) {
            const o = this.rng.choice(others); const od = o.dots['灼烧'];
            if (od) od.stacks += 1; else o.dots['灼烧'] = { stacks: 1, turns: dur, src: u, crit: !!u.dot_crit, burn: u.burn_dot_bonus || 0, lei_dr: 0 };
          }
        }
      } else {
        if (t.immune_control || (t.control_immune_extra || []).includes(kind)) continue;
        if (t.immune_control_once) { t.immune_control_once = false; this.ev('immune_control', { unit: t.name, side: t.side }); continue; }
        let resist = t.control_resist_value();
        for (const a of this.units) if (a.alive && a.side === t.side) resist += a.team_effect_resist || 0;
        if (this.rng.random() <= Math.max(0, u.effect_hit() - resist)) {
          let dur = tr + (u.control_dur_plus || 0) - (t.control_dur_reduce || 0);
          if (desc.includes('随机')) dur += (u.random_control_dur || 0);
          dur = Math.max(1, dur);
          t.status[kind] = Math.max(t.status[kind] || 0, dur);
          if (kind === '嘲讽') { t.taunt_source = u; if (u.team_taunt_rage) for (const a of this.units.filter(x => x.alive && x.side === u.side)) a.rage = Math.min(100, a.rage + u.team_taunt_rage); }
        } else if (u.resist_refund) u.rage = Math.min(100, u.rage + 50 * u.resist_refund);
      }
    }
  }
  if (eff.heal_block) {
    const pool = eff.damage ? this.targets(u, ['enemy_single', 0]) : targetsAll('enemy');
    for (const t of pool) { t.status['禁疗'] = Math.max(t.status['禁疗'] || 0, eff.heal_block); this.ev('debuff', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, status: '禁疗' }); }
  }
  if (desc.includes('不死') && desc.includes('免控')) { u.no_death_rounds = Math.max(u.no_death_rounds || 0, 2); u.immune_control = true; }
  const bm = /(?:破甲\d+%|\d+%破甲)/.exec(desc);
  if (bm) for (const t of targetsAll('enemy')) {
    t.status['破甲'] = Math.max(t.status['破甲'] || 0, 2);
    t.armor_stacks = (t.armor_stacks || 0) + 1;
    if (u.break3 || eff.break3) {
      if (t.armor_stacks >= 3) {
        u.forced_crit = 1; t.armor_stacks = 0;
        t.next_time += 1000 * 0.2 / Math.max(1, t.speed());
        this.ev('delay', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, amount: 20 });
      }
    }
  }
  if (desc.includes('转移') && desc.includes('控制')) {
    const allies = targetsAll('ally'), enemies = targetsAll('enemy');
    const carrier = allies.find(a => Object.keys(a.status).length);
    if (carrier && enemies.length) {
      const key = Object.keys(carrier.status)[0], tr = carrier.status[key]; delete carrier.status[key];
      const tgt = this.rng.choice(enemies); tgt.status[key] = Math.max(tgt.status[key] || 0, tr);
      this.ev('transfer', { src: u.name, src_side: u.side, dst: tgt.name, dst_side: tgt.side, status: key });
      if (u.transfer_slow) for (const e of enemies) e.add_buff('speed', -u.transfer_slow, 2, u);
    }
  }
  if (desc.includes('复制') && desc.includes('增益')) {
    const allies = targetsAll('ally'), donors = allies.filter(a => a.buffs.length);
    if (donors.length) { const src = this.rng.choice(donors), snap = src.buffs.map(b => Object.assign({}, b)); for (const a of allies) for (const b of snap) a.add_buff(b.stat, b.value, b.turns, u); }
  }
  // 机制补充
  const rm = /反弹\s*(\d+)%/.exec(desc) || /(\d+)%\s*反弹/.exec(desc);
  if (rm) u.reflect_pct = Math.max(u.reflect_pct || 0, parseInt(rm[1]) / 100);
  if (desc.includes('护盾被击破时')) {
    const dm = /防御[×xX*]\s*(\d+(?:\.\d+)?)/.exec(desc); if (dm) u.shield_break_reflect = parseFloat(dm[1]);
    if (desc.includes('眩晕')) u.shield_break_stun = true;
    const am = /护盾被击破时[^。；]*?攻击[-－]\s*(\d+)%/.exec(desc); if (am) u.shield_break_atkdown = parseInt(am[1]) / 100;
  }
  if (desc.includes('击退') && desc.includes('行动条')) {
    const am = /行动条(\d+)%/.exec(desc);
    if (am) {
      const pool = targetsAll('enemy');
      if (pool.length) { const t = pool.reduce((a, b) => (a.hp >= b.hp ? a : b)); t.next_time += 1000 * (parseInt(am[1]) / 100) / Math.max(1, t.speed()); this.ev('delay', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, amount: parseInt(am[1]) }); }
    }
  }
  if (desc.includes('不可选中') || desc.includes('不可被选中') || desc.includes('隐匿') || desc.includes('装死')) {
    const tm = /(\d+)回合/.exec(desc); const rounds = tm ? parseInt(tm[1]) : 1;
    u.untargetable = Math.max(u.untargetable || 0, rounds); this.ev('untargetable', { unit: u.name, side: u.side, rounds });
  }
  if (desc.includes('引爆') && (desc.includes('持续伤害') || desc.includes('灼烧') || desc.includes('剧毒'))) {
    const pm = /每层(\d+)%/.exec(desc); const pct = pm ? parseInt(pm[1]) / 100 : 0.6;
    for (const t of targetsAll('enemy')) {
      let total = 0;
      for (const k of Object.keys(t.dots)) { total += t.dots[k].stacks * pct; delete t.dots[k]; }
      if (total > 0) this.flat_damage(u, t, Math.trunc(u.stat('智谋') * total), sk);
    }
  }
  if ((desc.includes('夺取') || desc.includes('偷取') || desc.includes('掠夺')) && desc.includes('增益')) {
    for (const t of targetsAll('enemy')) if (t.buffs.length) { u.buffs.push(t.buffs.pop()); this.ev('steal', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side }); break; }
  }
  if (sk.type === '战法') if (u.after_skill_extra) u.extra_action = true;
};

function condOk(battle, u, t, cond) {
  cond = cond || '';
  if (cond.includes('后排')) return t.row === 'back';
  if (cond.includes('前排')) return t.row === 'front';
  if (cond.includes('剧毒') || cond.includes('中毒')) return !!t.dots['剧毒'];
  if (cond.includes('灼烧')) return !!t.dots['灼烧'];
  if (cond.includes('雷印')) return !!t.dots['雷印'];
  if (cond.includes('眩晕')) return !!t.status['眩晕'];
  if (cond.includes('虚弱')) return !!t.status['虚弱'];
  if (cond.includes('负面')) return Object.keys(t.status).length > 0 || Object.keys(t.dots).length > 0;
  if (cond.includes('已受伤')) return t.hp < t.max_hp;
  if (cond.includes('有护盾')) return t.shield > 0;
  let m = /兵力低于(\d+)%/.exec(cond); if (m) return t.hp / Math.max(1, t.max_hp) < parseInt(m[1]) / 100;
  m = /兵力高于(\d+)%/.exec(cond); if (m) return t.hp / Math.max(1, t.max_hp) >= parseInt(m[1]) / 100;
  if (cond.includes('兵力高于自身')) return t.hp > u.hp;
  if (cond.includes('有骑兵')) return battle.units.some(x => x.alive && x.side !== u.side && x.troop === '骑兵');
  if (cond.includes('有魏将')) return battle.units.some(x => x.alive && x.side !== u.side && x.faction === '魏');
  if (cond.includes('有蜀将')) return battle.units.some(x => x.alive && x.side !== u.side && x.faction === '蜀');
  if (cond.includes('有吴将')) return battle.units.some(x => x.alive && x.side !== u.side && x.faction === '吴');
  if (cond.includes('人数劣势') || cond.includes('少于敌方')) {
    const a = battle.units.filter(x => x.alive && x.side === u.side && !x.is_summon).length;
    const b = battle.units.filter(x => x.alive && x.side !== u.side && !x.is_summon).length;
    return a < b;
  }
  if (cond.includes('首回合')) return battle.round === 1;
  if (cond.includes('速度快于目标')) return u.speed() > t.speed();
  if (cond.includes('速度低于自己')) return t.speed() < u.speed();
  m = /目标为([\u4e00-\u9fa5]{2,4})/.exec(cond);
  if (m) return t.name === m[1];
  return false;
}

Battle.prototype._counter_dr = function (u) {
  return Math.min(0.8, (getattrTeam(u) || []).reduce((s, a) => s + (a.alive ? (a.team_counter_dr || 0) : 0), 0));
};
function getattrTeam(u) { return u.team_units || []; }

Battle.prototype.deal_damage = function (src, dst, sk, mult, is_basic, depth, chain) {
  depth = depth || 0; chain = chain !== false;
  if (!dst.alive || !src.alive) return;
  if ((dst.invuln_rounds || 0) > 0) { this.ev('immune', { unit: dst.name, side: dst.side }); return; }
  if (this.rng.random() < dst.dodge_chance()) {
    this.ev('dodge', { src: src.name, src_side: src.side, dst: dst.name, dst_side: dst.side });
    if (dst.on_dodge_heal) this.heal(dst, dst, dst.on_dodge_heal, null, '');
    if (dst.on_dodge_counter && src.alive) {
      const base = Math.max(1, Math.trunc(dst.stat('武勇') * dst.on_dodge_counter));
      src.hp -= Math.max(1, Math.trunc(base * (1 - this._counter_dr(src))));
      if (src.hp <= 0) this._kill(src, dst, depth);
    }
    return;
  }
  const main = sk.main || '武勇', sub = sk.sub || '机变';
  const atk = src.stat(main) * (1 + src.atk_bonus());
  let raw = atk * mult * (1 + (src.stats0[main] || 0) * 0.0065 + (src.stats0[sub] || 0) * 0.0026);
  const tc = TROOP_COUNTER[src.troop];
  if (tc === dst.troop) raw *= 1.12; else if (TROOP_COUNTER[dst.troop] === src.troop) raw *= 0.92;
  if ((sk.desc || '').includes('策略')) raw *= 1 + src.perm.strategy_dmg + src.buff_sum('strategy') + src.team_bonus('strategy');
  const f = src.flags || {};
  if (f['斩弱'] && dst.hp / Math.max(1, dst.max_hp) < 0.5) raw *= 1 + f['斩弱'][0] / 100;
  if (f['先声夺人'] && this.round === 1) raw *= 1 + f['先声夺人'][0] / 100;
  if (f['乘隙']) raw *= 1 + f['乘隙'][0] / 100 * (Object.keys(dst.dots).length + (dst.status['虚弱'] ? 1 : 0));
  if (f['破虚'] && dst.is_debuffed()) raw *= 1 + f['破虚'][0] / 100;
  if (src.chengsheng_turn) raw *= 1 + ((f['乘胜追击'] || [0])[0]) / 100;
  if (src.kill_damage && src.chengsheng_turn) raw *= 1 + src.kill_damage[0] / 100;
  if (src.late_atk && this.round > src.late_atk[0]) raw *= 1 + src.late_atk[1];
  if (src.low_hp && src.hp / Math.max(1, src.max_hp) < src.low_hp[0] / 100 && (src.low_hp[1] === '攻击' || src.low_hp[1] === '全属性')) raw *= 1 + src.low_hp[2] / 100;
  if (src.high_hp && src.hp / Math.max(1, src.max_hp) > src.high_hp[0] / 100) raw *= 1 + src.high_hp[1] / 100;
  if (src.deathmatch_bonus && src.in_deathmatch) raw *= 1 + src.deathmatch_bonus;
  if (src.backline_bonus && dst.row === 'back') raw *= 1 + src.backline_bonus;
  if (src.multi_hit_bonus && ((sk.desc || '').includes('次') || (sk.desc || '').includes('段'))) raw *= 1 + src.multi_hit_bonus;
  if (src.per_status) {
    const cnt = this.units.filter(x => x.alive && x.side !== src.side && (src.per_status[0] in x.status || src.per_status[0] in x.dots)).length;
    raw *= 1 + src.per_status[1] * cnt;
  }
  if (src.first_round_bonus && this.round === 1) raw *= 1 + src.first_round_bonus;
  const desc = sk.desc || '';
  const allies = this.units.filter(x => x.alive && x.side === src.side);
  if (dst.row === 'back' && allies.length) raw *= 1 + allies.reduce((s, a) => s + (a.team_backline_bonus || 0), 0);
  if (dst.status['破甲'] && allies.length) raw *= 1 + allies.reduce((s, a) => s + (a.team_armor_break_bonus || 0), 0);
  if ((Object.keys(dst.status).length || Object.keys(dst.dots).length) && allies.length) raw *= 1 + allies.reduce((s, a) => s + (a.team_control_bonus || 0), 0);
  if (dst.hp / Math.max(1, dst.max_hp) < 0.5) raw *= 1 + Math.max(0, ...allies.filter(a => a.team_low_bonus).map(a => a.team_low_bonus[1]));
  if (this.round === 1) raw *= 1 + allies.reduce((s, a) => s + (a.team_first_round_bonus || 0), 0);
  if (desc.includes('策略')) {
    const ramps = allies.filter(a => a.team_strat_ramp).map(a => a.team_strat_ramp);
    if (ramps.length) { const [per, cap] = ramps.reduce((a, b) => (a[1] >= b[1] ? a : b)); raw *= 1 + Math.min(cap, per * (this.round - 1)); }
  }
  if (desc.includes('连射') && allies.length) raw *= 1 + allies.reduce((s, a) => s + (a.team_chain_bonus || 0), 0);
  if ((desc.includes('段') || desc.includes('次')) && allies.length) raw *= 1 + allies.reduce((s, a) => s + (a.team_multiseg || 0), 0);
  if (src.consecutive_bonus) {
    if (src.last_target === dst) src.consecutive_stacks++; else src.consecutive_stacks = 0;
    raw *= 1 + Math.min(src.consecutive_bonus[1], src.consecutive_bonus[0] * src.consecutive_stacks);
  }
  if (src.per_debuff_bonus) raw *= 1 + src.per_debuff_bonus * (Object.keys(dst.dots).length + Object.keys(dst.status).length);
  for (const a of allies) {
    if (a.team_bonus_vs && a.team_bonus_vs[0].includes(dst.name)) raw *= 1 + a.team_bonus_vs[1];
    if (a.team_troop_vs && src.troop === a.team_troop_vs[0][0] && dst.troop === a.team_troop_vs[0][1]) raw *= 1 + a.team_troop_vs[1];
  }
  if (desc.includes('策略')) {
    const per = allies.reduce((s, a) => s + (a.per_summon_strat || 0), 0);
    if (per) raw *= 1 + per * this.units.filter(x => x.alive && x.side === src.side && x.is_summon).length;
  }
  if (src.dmg_vs_status) {
    const [key, val] = src.dmg_vs_status;
    const hit = (key === 'controlled' && (Object.keys(dst.status).length || Object.keys(dst.dots).length)) || (key in dst.status) || (key in dst.dots);
    if (hit) raw *= 1 + val;
  }
  if (src.dmg_vs_role && dst.role.startsWith(src.dmg_vs_role[0])) raw *= 1 + src.dmg_vs_role[1];
  if (src.dmg_vs_low && dst.hp / Math.max(1, dst.max_hp) < src.dmg_vs_low[0] / 100) raw *= 1 + src.dmg_vs_low[1];
  if (src.dmg_vs_full && dst.hp >= dst.max_hp) raw *= 1 + src.dmg_vs_full;
  if (src.dmg_vs_high && dst.hp / Math.max(1, dst.max_hp) >= src.dmg_vs_high[0] / 100) raw *= 1 + src.dmg_vs_high[1];
  if (src.mark_bonus && dst.mark) raw *= 1 + Math.min(src.mark_bonus[1], src.mark_bonus[0] * this.round);
  if (src.armor_break_bonus && dst.status['破甲']) raw *= 1 + src.armor_break_bonus;
  if (src.chase_bonus && (desc.includes('追击') || desc.includes('连射') || desc.includes('次'))) raw *= 1 + src.chase_bonus;
  if (src.chain_bonus && desc.includes('连射')) raw *= 1 + src.chain_bonus;
  if (src.charge_bonus && src.troop === '骑兵') raw *= 1 + src.charge_bonus;
  if (src.ambush_bonus && dst.row === 'back') raw *= 1 + src.ambush_bonus;
  if (src.slow_strategy_vuln && desc.includes('策略') && dst.slow_count) raw *= 1 + src.slow_strategy_vuln * dst.slow_count;
  const ramp_start = this.units.filter(x => !x.is_summon).length <= 2 ? 6 : 7;
  if (this.round > ramp_start) raw *= 1 + 0.14 * (this.round - ramp_start);
  if (src.side !== dst.side) { for (const a of this.units) if (a.alive && a.side === src.side && a.backline_vuln && dst.row === 'back') { raw *= 1 + a.backline_vuln; break; } }
  else { for (const a of this.units) if (a.alive && a.side !== src.side && a.friendly_fire_bonus) { raw *= 1 + a.friendly_fire_bonus; break; } }
  const COUNTER = { '魏': '蜀', '蜀': '吴', '吴': '魏' };
  if (COUNTER[src.faction] === dst.faction) raw *= 1.25; else if (COUNTER[dst.faction] === src.faction) raw *= 0.85;
  const isFirst = src.first_attack_used !== this.round;
  let isCrit = this.rng.random() < src.crit() || (src.forced_crit || 0) > 0;
  if (src.first_attack_crit && isFirst) { src.first_attack_used = this.round; isCrit = true; }
  if (isFirst && allies.some(a => a.team_first_attack_crit)) isCrit = true;
  if (src.crit_vs_leiyin && sk.type === '战法' && dst.dots['雷印']) isCrit = true;
  if (isCrit) raw *= src.crit_dmg();
  if (isCrit && dst.crit_reduce) raw *= 1 - dst.crit_reduce;
  const dtype = desc.includes('真实伤害') ? 'true' : (desc.includes('策略') ? 'strategy' : 'physical');
  let dr = dtype === 'true' ? 0 : dst.damage_reduction(dtype);
  if (dst.status['虚弱'] && allies.some(a => a.team_ignores_weak)) dr -= 0.15;
  let pen = src.perm.pen || 0;
  if (desc.includes('混合')) pen += src.mixed_pen || 0;
  if (desc.includes('单体')) pen += src.single_pen || 0;
  if (src.last_target === dst) pen += src.consecutive_pen || 0;
  if (isFirst) pen += src.first_attack_pen || 0;
  if (this.round === 1) pen += src.first_round_pen || 0;
  if (dst.row === 'back') pen += src.backline_pen || 0;
  dr -= pen;
  for (const a of this.units) {
    if (!a.alive || a.side !== dst.side) continue;
    if (a.team_faction_dr && dst.faction === a.team_faction_dr[0]) dr += a.team_faction_dr[1];
    if (a.team_troop_dr && dst.troop === a.team_troop_dr[0]) dr += a.team_troop_dr[1];
    if (a.team_dr_first5) { const [rounds, val] = Array.isArray(a.team_dr_first5) ? a.team_dr_first5 : [5, a.team_dr_first5]; if (this.round <= rounds) dr += val; }
  }
  if (isCrit && dst.flags['抗暴']) raw *= 1 - dst.flags['抗暴'][0] / 100;
  raw *= 1 - Math.min(0.9, dr);
  let dmg = Math.max(1, Math.trunc(raw));
  src.last_target = dst;
  const shieldBefore = dst.shield;
  if (dst.shield > 0) {
    const absorb = Math.min(dst.shield, dmg); dst.shield -= absorb; dmg -= absorb;
    if (shieldBefore > 0 && dst.shield <= 0) {
      for (const a of this.units) if (a.alive && a.side === dst.side && a.shield_break_heal) { this.heal(a, dst, a.shield_break_heal, null, ''); break; }
      if (dst.shield_break_reflect && src.alive) {
        const back = Math.max(1, Math.trunc(dst.stat('统御') * dst.shield_break_reflect));
        src.hp -= back; this.ev('reflect', { src: dst.name, src_side: dst.side, dst: src.name, dst_side: src.side, dmg: back });
        if (src.hp <= 0) this._kill(src, dst, depth);
      }
      if (dst.shield_break_stun && src.alive) { src.status['眩晕'] = Math.max(src.status['眩晕'] || 0, 1); this.ev('control', { src: dst.name, src_side: dst.side, dst: src.name, dst_side: src.side, status: '眩晕' }); }
      for (const a of this.units) if (a.alive && a.side === dst.side && a.shield_break_dr) {
        const [per, cap] = a.shield_break_dr;
        a.dr_stacks = (a.dr_stacks || 0) + 1;
        if (a.dr_stacks <= cap) a.perm.dr += per;
      }
      if (dst.shield_break_atkdown && src.alive) { src.add_buff('atk', -dst.shield_break_atkdown, 2, dst); this.ev('buff', { src: dst.name, src_side: dst.side, dst: src.name, dst_side: src.side, stat: '攻击', amount: -Math.trunc(dst.shield_break_atkdown * 100), turns: 2 }); }
    }
  }
  const mainU = (dst.team_units || [dst])[0];
  if (dmg >= dst.hp && dst === mainU) {
    const guard = this.units.find(a => a.alive && a.side === dst.side && a.bodyguard && !a.bodyguard_used);
    if (guard) {
      const half = Math.trunc(dmg / 2); guard.bodyguard_used = true; guard.hp -= half; dmg -= half;
      this.ev('bodyguard', { src: src.name, src_side: src.side, dst: dst.name, dst_side: dst.side, guard: guard.name, guard_side: guard.side, dmg: half });
      if (guard.bodyguard_heal) this.heal(guard, dst, guard.bodyguard_heal, null, '');
      if (guard.hp <= 0) this._kill(guard, src, 0);
    }
  }
  const sharer = this.units.find(a => a.alive && a.side === dst.side && a !== dst && (a.share_pct || 0) > 0);
  if (sharer && dmg > 1) {
    const part = Math.trunc(dmg * sharer.share_pct);
    if (part > 0) { dmg -= part; sharer.hp -= part; this.ev('share', { src: src.name, src_side: src.side, dst: dst.name, dst_side: dst.side, guard: sharer.name, guard_side: sharer.side, dmg: part }); if (sharer.hp <= 0) this._kill(sharer, src, 0); }
  }
  dst.hp -= dmg;
  this.ev('damage', { src: src.name, src_side: src.side, dst: dst.name, dst_side: dst.side, skill: sk.name, dmg, crit: isCrit, dst_hp: Math.round(dst.hp) });
  if (dmg > 0 && (dst.reflect_pct || 0) > 0 && src.alive) {
    const back = Math.max(1, Math.trunc(dmg * dst.reflect_pct)); src.hp -= back;
    this.ev('reflect', { src: dst.name, src_side: dst.side, dst: src.name, dst_side: src.side, dmg: back });
    if (src.hp <= 0) this._kill(src, dst, depth);
  }
  if (dst.alive && (src.execute_below || 0) > 0 && dst.hp / Math.max(1, dst.max_hp) < src.execute_below) {
    dst.hp = 0; this.ev('execute', { src: src.name, src_side: src.side, dst: dst.name, dst_side: dst.side }); this._kill(dst, src, depth);
  }
  if (isCrit && src.crit_rage) src.rage = Math.min(100, src.rage + src.crit_rage);
  if (dst.hit_atk_ramp) dst.hit_atk_stacks++;
  if (chain && dmg > 0 && dst.chain) this.transfer_chain(src, dst, dmg);
  if (dst.dr_ramp) dst.hit_dr_stacks++;
  if (dst.counter_ramp) dst.counter_stacks++;
  if (dst.on_hit_weaken && this.rng.random() < dst.on_hit_weaken[0] && src.alive) src.add_buff('atk', -dst.on_hit_weaken[1], 1, dst);
  const rageGain = 1 + allies.reduce((s, a) => s + (a.team_rage_gain || 0), 0);
  dst.rage = Math.min(100, dst.rage + 20 * rageGain);
  if (is_basic) src.rage = Math.min(100, src.rage + 40 * rageGain);
  if (src.perm.lifesteal > 0) src.hp = Math.min(src.max_hp, src.hp + dmg * src.perm.lifesteal);
  if (src.low_hp_lifesteal && src.hp / Math.max(1, src.max_hp) < src.low_hp_lifesteal[0] / 100) src.hp = Math.min(src.max_hp, src.hp + dmg * src.low_hp_lifesteal[1]);
  let counterPct = (dst.flags['反震'] || [0])[0];
  if (dst.counter_ramp && dst.counter_stacks) counterPct += Math.min(dst.counter_ramp[1], dst.counter_ramp[0] * dst.counter_stacks) * 100;
  if (counterPct) src.hp -= Math.max(1, Math.trunc(dmg * counterPct / 100 * (1 - this._counter_dr(src))));
  if (dst.flags['反击之势'] && this.rng.random() < dst.flags['反击之势'][0] / 100 && src.alive) {
    const base = Math.max(1, Math.trunc(src.stat('武勇') * dst.flags['反击之势'][1] / 100));
    src.hp -= Math.max(1, Math.trunc(base * (1 - this._counter_dr(src))));
  }
  if (src.hp <= 0) this._kill(src, dst, depth);
  if (dst.hp <= 0) this._kill(dst, src, depth);
  if (!dst.alive && src.alive) this.on_kill(src, dst);
};

Battle.prototype.on_kill = function (src, dst) {
  const f = src.flags || {};
  if (f['凯旋']) src.hp = Math.min(src.max_hp, src.hp + src.max_hp * f['凯旋'][0] / 100);
  if (f['乘胜追击']) { src.chengsheng_turn = 1; src.next_time -= 1000 * (f['乘胜追击'][1] / 100) / src.speed(); }
  if ('连破' in f) src.extra_action = true;
  if (src.kill_damage) { src.chengsheng_turn = 1; src.next_time -= 1000 * (src.kill_damage[1] / 100) / src.speed(); }
  if (src.kill_advance) src.next_time -= 1000 * src.kill_advance / src.speed();
  if (src.kill_heal) { src.hp = Math.min(src.max_hp, src.hp + src.max_hp * src.kill_heal[0] / 100); for (let i = 0; i < Math.min(src.kill_heal[1], src.buffs.length); i++) src.buffs.pop(); }
  if (src.kill_permanent) { src.perm.atk += src.kill_permanent[0] / 100; src.kill_permanent = [src.kill_permanent[0], Math.max(0, src.kill_permanent[1] - 1)]; }
  if (src.extra_action_on_kill) src.extra_action = true;
  if (src.kill_crit) src.forced_crit = 1;
  if (src.kill_atk) src.perm.atk += src.kill_atk;
  if (src.kill_confuse) {
    const foes = this.units.filter(a => a.alive && a.side !== src.side);
    if (foes.length) { const tgt = foes.reduce((a, b) => (a.stats['武勇'] * (1 + a.perm.atk) >= b.stats['武勇'] * (1 + b.perm.atk) ? a : b)); tgt.status['混乱'] = Math.max(tgt.status['混乱'] || 0, 1); tgt.friendly_fire_bonus = Math.max(tgt.friendly_fire_bonus || 0, 0.30); this.ev('confuse', { unit: tgt.name, side: tgt.side }); }
  }
  if (src.kill_steal) {
    src.hp = Math.min(src.max_hp, src.hp + src.max_hp * 0.10);
    const foes = this.units.filter(a => a.alive && a.side !== src.side && a.buffs.length);
    if (foes.length) { const don = foes.reduce((a, b) => (a.buffs.length >= b.buffs.length ? a : b)); src.buffs.push(don.buffs.pop()); }
  }
};

Battle.prototype.heal = function (src, tgt, pct, flat, skill) {
  if (!tgt.alive) return;
  const base = flat !== null && flat !== undefined ? flat : tgt.max_hp * (pct || 0);
  const outAura = (src.team_units || []).filter(a => a.alive).reduce((s, a) => s + (a.team_heal_out || 0), 0);
  const inAura = (tgt.team_units || []).filter(a => a.alive).reduce((s, a) => s + (a.team_heal_in || 0), 0);
  let amount = tgt.status['禁疗'] ? 0 : base * (1 + src.perm.heal + src.buff_sum('heal') + (src.heal_boost || 0) + outAura + inAura);
  const red = Math.max(0, ...this.units.filter(a => a.alive && a.side !== tgt.side).map(a => a.poison_heal_reduce || 0));
  if (red && tgt.dots['剧毒']) amount *= Math.max(0, 1 - Math.min(0.5, red * tgt.dots['剧毒'].stacks));
  if (src.flags['回春']) amount *= 1 + src.flags['回春'][0] / 100;
  const healed = Math.max(0, Math.trunc(Math.min(amount, tgt.max_hp - tgt.hp)));
  this.ev('heal', { src: src.name, src_side: src.side, dst: tgt.name, dst_side: tgt.side, amount: healed, skill: skill || '', dst_hp: Math.round(tgt.hp + healed) });
  tgt.hp = Math.min(tgt.max_hp, tgt.hp + amount);
  if (src.flags['护佑']) tgt.add_buff('dr', src.flags['护佑'][0] / 100, 1, src);
};

/* ================= kill / end_round / summon ================= */
Battle.prototype._kill = function (u, killer, depth) {
  if ((u.no_death_rounds || 0) > 0) { u.hp = 1; return; }
  if (u.undeath_first && !this.any_death) { u.hp = 1; return; }
  if ('不屈' in (u.flags || {}) && !u.unyielding_used) { u.unyielding_used = true; u.hp = 1; return; }
  if (u.survive_lethal && !u.used_survive) { u.used_survive = true; u.hp = Math.max(1, Math.trunc(u.max_hp * (u.survive_lethal > 0.05 ? u.survive_lethal : 0))); this.ev('survive', { unit: u.name, side: u.side }); return; }
  for (const a of this.units) if (a !== u && a.alive && a.side === u.side && a.team_revive) {
    u.hp = Math.max(1, Math.trunc(u.max_hp * a.team_revive)); u.shield += a.stat('威仪') * Math.max(1, a.team_revive * 5); a.team_revive = null;
    this.ev('revive', { src: a.name, src_side: a.side, dst: u.name, dst_side: u.side }); return;
  }
  for (const a of this.units) if (a !== u && a.alive && a.side === u.side && a.ally_death_heal && !a.ally_death_heal_used) {
    u.hp = Math.max(1, Math.trunc(u.max_hp * a.ally_death_heal)); a.ally_death_heal_used = true;
    this.ev('revive', { src: a.name, src_side: a.side, dst: u.name, dst_side: u.side }); return;
  }
  u.hp = 0; u.alive = false; this.any_death = true; this.ev('death', { unit: u.name, side: u.side });
  for (const a of this.units.filter(x => x.alive && x.side === u.side && x.ally_death_allstats)) {
    const [faction, per, cap] = a.ally_death_allstats;
    if (u.faction === faction && a._ally_death_gain < cap - 1e-9) {
      const gain = Math.min(per, cap - a._ally_death_gain); a._ally_death_gain += gain;
      for (const k of SIX) a.perm['stat_' + k] += gain;
    }
  }
  if (u.death_team_allstats) {
    const [val, surv] = u.death_team_allstats;
    for (const a of this.units.filter(x => x.alive && x.side === u.side)) { for (const k of SIX) a.perm['stat_' + k] += val; if (surv) a.survive_lethal = Math.max(a.survive_lethal || 0, 0.01); }
  }
  const mainU = (u.team_units || [u])[0];
  if (u === mainU) for (const a of this.units.filter(x => x.alive && x.side === u.side && x.main_death_atk)) a.perm.atk += a.main_death_atk;
  if (u.is_summon) {
    for (const a of this.units.filter(x => x.alive && x.side === u.side && x.summon_death_aoe)) {
      for (const e of this.units.filter(x => x.alive && x.side !== u.side)) {
        const dmg = Math.max(1, Math.trunc(a.stat('智谋') * a.summon_death_aoe));
        e.hp -= dmg; this.ev('damage', { src: a.name, src_side: a.side, dst: e.name, dst_side: e.side, skill: '雷伤', dmg, crit: false, dst_hp: Math.round(e.hp) });
        if (e.hp <= 0) this._kill(e, a, 0);
      }
    }
    for (const a of this.units.filter(x => x.alive && x.side === u.side && (x.summon_resummon || 0) > 0)) { a.summon_resummon--; this.summon(a, [1, 0.3, 3]); }
  }
  for (const a of this.units.filter(x => x.alive && x.side === u.side && x.ally_death_strike)) {
    const pool = this.units.filter(x => x.alive && x.side !== u.side);
    const backs = pool.filter(x => x.row === 'back').length ? pool.filter(x => x.row === 'back') : pool;
    if (backs.length) { const sk = a.skills['普攻'] || { name: '突入', type: '普攻', main: '武勇', sub: '机变', desc: '', mult: '100%', cd: 0 }; this.deal_damage(a, this.rng.choice(backs), sk, a.ally_death_strike); }
  }
  for (const a of this.units) if (a.alive && a.side === u.side && a.ally_death_action_faction === u.faction) a.extra_action = true;
  for (const a of this.units) if (a.alive && a.side !== u.side && a.enemy_death_allstats) { a.perm.atk += a.enemy_death_allstats; a.perm.dr += a.enemy_death_allstats; a.immune_control_once = true; }
  if (u.death_damage) for (const e of this.units.filter(x => x.alive && x.side !== u.side)) { e.hp -= Math.max(1, Math.trunc(u.stat('武勇') * u.death_damage)); if (e.hp <= 0) this._kill(e, u, 0); }
  if (u.death_team_atk) for (const a of this.units.filter(x => x.alive && x.side === u.side)) a.perm.atk += u.death_team_atk;
  if (u.team_survive) for (const a of this.units.filter(x => x.alive && x.side === u.side)) a.survive_lethal = Math.max(a.survive_lethal || 0, 0.01);
  if (u.death_dot) {
    const [kind, stacks] = u.death_dot;
    for (const e of this.units.filter(x => x.alive && x.side !== u.side)) e.dots[kind] = { stacks, turns: 2, src: u, crit: false, burn: u.burn_dot_bonus || 0, lei_dr: 0 };
  }
  if (u.death_rage) for (const a of this.units.filter(x => x.alive && x.side === u.side)) a.rage = Math.min(100, a.rage + u.death_rage);
  if (u.death_summon) {
    const [cnt, _n, coef] = u.death_summon; const before = this.units.length;
    this.summon(u, [cnt, coef, 99]);
    for (const m of this.units.slice(before)) { m.summoner = null; m.duration = 99; }
  }
  if (!u.summoner) for (const m of this.units) if (m.summoner === u) m.alive = false;
  u.buffs = []; u.status = {}; u.dots = {}; u.chain = null; u.in_deathmatch = false;
};

Battle.prototype.summon = function (u, spec, split) {
  let [count, coef, duration] = spec;
  if (u.summon_boost) { coef = Math.max(coef, u.summon_boost[0]); duration += u.summon_boost[1]; }
  for (let i = 0; i < count; i++) {
    const name = `${u.name}·召唤物${i + 1}`;
    const rec = { '姓名': name, '阵营': u.faction, '稀有度': u.rarity, '定位': u.role, '兵种': '步兵' };
    for (const k of SIX) rec[k] = Math.trunc(u.stats[k] * coef);
    const basic = { name: '召唤物攻击', type: '普攻', main: (u.skills['普攻'] || {}).main || '武勇', sub: (u.skills['普攻'] || {}).sub || '机变', mult: '100%', desc: '对单体造成100%物理伤害', cd: 0 };
    const fields = {};
    for (const k of ['perm', 'flags', 'team_flags']) fields[k] = deepCopy(u[k] || {});
    fields.perm = { atk: 0, dr: 0, crit: 0, crit_dmg: 0, hp: 0, strategy_dmg: 0, heal: 0, speed: 0, effect_hit: 0, lifesteal: 0, dodge: 0, pen: 0, resist: 0 };
    const m = new Unit({ rec, fields, skills: { 普攻: basic }, talents: [] }, u.side);
    m.stats = {}; m.stats0 = {};
    for (const k of SIX) { m.stats[k] = u.stats[k] * coef; m.stats0[k] = u.stats0[k] * coef; }
    m.level = u.level; m.is_summon = true; m.summoner = u; m.duration = duration; m.side = u.side; m.row = 'back';
    m.split = split || 0; m.split_coef = coef; m.split_duration = duration;
    m.max_hp = Math.max(1, Math.trunc(u.max_hp * coef)); m.hp = m.max_hp; m.next_time = u.next_time; m.battle = this;
    m.team_units = this.units.filter(x => x.side === u.side);
    this.units.push(m);
    this.ev('summon', { src: u.name, src_side: u.side, unit: m.name, side: u.side });
  }
};

Battle.prototype.transfer_chain = function (src, dst, dmg) {
  const info = dst.chain; if (!info || dmg <= 0) return;
  const team = this.units.filter(x => x.alive && x.side === dst.side); if (team.length < 2) return;
  const i = team.indexOf(dst); if (i < 0) return;
  const amt = Math.max(1, Math.trunc(dmg * (info.no_decay ? 1.0 : 0.5)));
  const neighbors = [];
  if (i > 0) neighbors.push(team[i - 1]);
  if (i + 1 < team.length) neighbors.push(team[i + 1]);
  for (const t of neighbors) {
    if (t === dst || !t.alive || !t.chain) continue;
    t.hp -= amt; t.rage = Math.min(100, t.rage + 15);
    this.ev('chain_damage', { src: src.name, src_side: src.side, dst: t.name, dst_side: t.side, dmg: amt, dst_hp: Math.round(t.hp) });
    if (t.hp <= 0) { this._kill(t, src, 0); if (t.alive === false && src.alive) this.on_kill(src, t); }
  }
};

Battle.prototype.copy_strategy = function (u) {
  const hist = this.strategy_history[u.side] || [];
  for (let i = hist.length - 1; i >= 0; i--) {
    const [caster, sk] = hist[i];
    if (caster === u) continue;
    this.cast(u, sk, u.copy_power || 0.7);
    return;
  }
};

Battle.prototype.start_deathmatch = function (u, desc) {
  const enemies = this.units.filter(x => x.alive && x.side !== u.side);
  if (!enemies.length) return;
  const target = enemies.reduce((a, b) => (a.hp >= b.hp ? a : b));
  this.deathmatch = { a: u, b: target, turns: 2 };
  u.in_deathmatch = true; target.in_deathmatch = true;
  this.ev('deathmatch', { src: u.name, src_side: u.side, dst: target.name, dst_side: target.side });
};
Battle.prototype.resolve_deathmatch = function () {
  if (!this.deathmatch) return;
  const d = this.deathmatch;
  if (!d.a.alive || !d.b.alive) { this.deathmatch = null; return; }
  const sk = { name: '死斗', type: '普攻', main: '武勇', sub: '机变', desc: '', mult: '100%', cd: 0 };
  this.deal_damage(d.a, d.b, sk, 1.0, true, 0, false);
  this.deal_damage(d.b, d.a, sk, 1.0, true, 0, false);
  d.turns -= 1;
  if (d.turns <= 0) { d.a.in_deathmatch = false; d.b.in_deathmatch = false; this.deathmatch = null; }
};

Battle.prototype.flat_damage = function (src, dst, amount, sk) {
  if (!dst.alive || amount <= 0) return;
  const rampStart = this.units.filter(x => !x.is_summon).length <= 2 ? 6 : 7;
  if (this.round > rampStart) amount *= 1 + 0.14 * (this.round - rampStart);
  let dmg = Math.max(1, Math.trunc(amount * (1 - Math.min(0.9, dst.damage_reduction()))));
  if (dst.shield > 0) { const absorb = Math.min(dst.shield, dmg); dst.shield -= absorb; dmg -= absorb; if (dmg <= 0) return; }
  dst.hp -= dmg; dst.rage = Math.min(100, dst.rage + 15);
  this.ev('damage', { src: src.name, src_side: src.side, dst: dst.name, dst_side: dst.side, skill: (sk && sk.name) || '', dmg, crit: false, dst_hp: Math.round(dst.hp) });
  if (dst.hp <= 0) { this._kill(dst, src, 0); if (!dst.alive && src.alive) this.on_kill(src, dst); }
};

Battle.prototype.check_end = function () {
  const a = this.units.some(u => u.alive && !u.is_summon && u.side === 0);
  const b = this.units.some(u => u.alive && !u.is_summon && u.side === 1);
  if (!a || !b) { this.done = true; this.winner = a ? 0 : 1; return true; }
  return false;
};
Battle.prototype.judge = function () {
  this.timeout = true;
  const hp0 = this.units.filter(u => u.side === 0 && u.alive && !u.is_summon).reduce((s, u) => s + u.hp / Math.max(1, u.max_hp), 0);
  const hp1 = this.units.filter(u => u.side === 1 && u.alive && !u.is_summon).reduce((s, u) => s + u.hp / Math.max(1, u.max_hp), 0);
  this.winner = Math.abs(hp0 - hp1) < 1e-9 ? null : (hp0 > hp1 ? 0 : 1);
  this.done = true;
};

Battle.prototype.end_round = function () {
  this.round += 1; this.acted.clear();
  if (this.round > MAX_ROUNDS) { this.judge(); return; }
  if (this.lei_burst) {
    this.lei_burst.turns -= 1;
    if (this.lei_burst.turns <= 0) {
      const src = this.lei_burst.src;
      const es = this.units.filter(x => x.alive && x.side !== (src ? src.side : 0));
      const stacks = es.reduce((s, x) => s + ((x.dots['雷印'] && x.dots['雷印'].stacks) || 0), 0);
      for (const x of es) delete x.dots['雷印'];
      if (src && src.alive && stacks && es.length) {
        const t = es.reduce((a, b) => (a.hp >= b.hp ? a : b));
        this.flat_damage(src, t, Math.trunc(src.stat('智谋') * 0.6 * stacks), { name: '雷印爆发' });
      }
      this.lei_burst = null;
    }
  }
  for (const m of this.units.slice()) if (m.is_summon) {
    m.duration -= 1;
    if (m.duration <= 0 || (m.summoner && !m.summoner.alive)) {
      if ((m.split || 0) && m.summoner && m.summoner.alive && this.units.filter(x => x.is_summon && x.side === m.side).length < 24) {
        this.units = this.units.filter(x => x !== m);
        for (let i = 0; i < m.split; i++) this.summon(m.summoner, [1, m.split_coef || 0.3, m.split_duration || 3], m.split);
      } else { m.alive = false; this.units = this.units.filter(x => x !== m); }
    }
  }
  for (const u of this.units) {
    if (!u.alive) continue;
    u.battle_round = this.round;
    if (u.chain) { u.chain.turns -= 1; if (u.chain.turns <= 0) u.chain = null; }
    if (u.untargetable > 0) u.untargetable -= 1;
    if (u.invuln_rounds > 0) u.invuln_rounds -= 1;
    if (u.round_random_buff) { const [stat, val] = this.rng.choice(u.round_random_buff); u.add_buff(stat, val, 2, u); }
    if (u.round_allstats_ramp) { const [per, cap] = u.round_allstats_ramp; if (u.round_ramp_stacks * per < cap - 1e-9) { for (const k of SIX) u.perm['stat_' + k] += per; u.round_ramp_stacks++; } }
    if (u.team_regen) for (const a of this.units.filter(x => x.alive && x.side === u.side)) this.heal(u, a, u.team_regen, null, '');
    if (u.self_regen) this.heal(u, u, u.self_regen, null, '');
    if (u.round_summon) {
      const [cnt, _nm, coef] = u.round_summon;
      if (this.units.filter(x => x.is_summon && x.side === u.side).length < 12) this.summon(u, [cnt, coef, 3]);
    }
    if (u.team_rage_round) for (const a of this.units.filter(x => x.alive && x.side === u.side)) a.rage = Math.min(100, a.rage + u.team_rage_round);
    if (u.enemy_rage_round) for (const e of this.units.filter(x => x.alive && x.side !== u.side)) e.rage = Math.max(0, e.rage - u.enemy_rage_round);
    if (u.round_start_confuse && this.rng.random() < u.round_start_confuse) {
      const es = this.units.filter(x => x.alive && x.side !== u.side);
      if (es.length) { const t = this.rng.choice(es); t.status['混乱'] = Math.max(t.status['混乱'] || 0, 1); this.ev('control', { src: u.name, src_side: u.side, dst: t.name, dst_side: t.side, status: '混乱' }); }
    }
    if (u.round_start_shield) {
      const team = this.units.filter(x => x.alive && x.side === u.side);
      const boost = 1 + (u.shield_boost || 0) + team.reduce((s, a) => s + (a.team_shield_aura || 0), 0);
      for (const a of team) a.shield += u.stat('威仪') * u.round_start_shield * boost;
    }
    if (u.round_start_heal) {
      const [pct, dis] = u.round_start_heal;
      for (const a of this.units.filter(x => x.alive && x.side === u.side)) {
        a.hp = Math.min(a.max_hp, a.hp + a.max_hp * pct / 100);
        for (let i = 0; i < Math.min(dis, a.buffs.length); i++) if (a.buffs.length && a.buffs[a.buffs.length - 1].value < 0) a.buffs.pop();
      }
    }
    if (u.round_start_rage) for (const a of this.units.filter(x => x.alive && x.side === u.side)) a.rage = Math.min(100, a.rage + u.round_start_rage);
    if (u.rage_zero && this.rng.random() < u.rage_zero) {
      const es = this.units.filter(x => x.alive && x.side !== u.side);
      if (es.length) es.reduce((a, b) => (a.rage >= b.rage ? a : b)).rage = 0;
    }
    if (u.ally_dr) { const team = this.units.filter(x => x.alive && x.side === u.side); if (team.length) this.rng.choice(team).add_buff('dr', u.ally_dr, 1, u); }
    if (u.round_end_damage) {
      const [n, pct] = u.round_end_damage;
      const es = this.units.filter(x => x.alive && x.side !== u.side);
      for (const t of this.rng.sample(es, Math.min(n, es.length))) { t.hp -= Math.max(1, Math.trunc(u.stat('智谋') * pct / 100)); if (t.hp <= 0) this._kill(t, u, 0); }
    }
    const team = this.units.filter(x => x.alive && x.side === u.side);
    if (team.length) {
      if (u.regen_lowest) this.heal(u, team.reduce((a, b) => (a.hp / a.max_hp <= b.hp / b.max_hp ? a : b)), u.regen_lowest / 100, null, '');
      if (u.lowest_hot) {
        const [pct, turns] = u.lowest_hot;
        const low = team.reduce((a, b) => (a.hp / a.max_hp <= b.hp / b.max_hp ? a : b));
        low.hots = (low.hots || []).filter(h => h.src !== u.name); low.hots.push({ pct: pct / 100, turns, src: u.name });
      }
    }
    if (u.hots && u.hots.length) for (const h of u.hots.slice()) { this.heal(u, u, h.pct, null, ''); h.turns--; if (h.turns <= 0) u.hots = u.hots.filter(x => x !== h); }
    if (u.team_taunt_rage && this.units.some(x => x.alive && x.side !== u.side && x.status['嘲讽'])) for (const a of this.units.filter(x => x.alive && x.side === u.side)) a.rage = Math.min(100, a.rage + u.team_taunt_rage);
    for (const dot of Object.keys(u.dots)) {
      const info = u.dots[dot]; if (!info) continue;
      let amount = u.max_hp * 0.05 * info.stacks;
      if (dot === '灼烧' && info.burn) amount *= 1 + info.burn;
      const src = info.src;
      if (dot === '灼烧' && src) {
        amount *= 1 + this.units.filter(a => a.alive && a.side === src.side).reduce((s, a) => s + (a.team_burn_bonus || 0), 0);
        const stacks = info.stacks || 1;
        for (const a of this.units) if (a.alive && a.side !== u.side && a.enemy_burn_vuln && stacks >= a.enemy_burn_vuln[0]) { amount *= 1 + a.enemy_burn_vuln[1]; break; }
      }
      if (info.crit && src && this.rng.random() < src.crit()) amount *= src.crit_dmg();
      for (const a of this.units) if (a.alive && a.side === u.side && a.team_dot_reduce) { amount *= 1 - a.team_dot_reduce; break; }
      const dmg = Math.max(1, Math.trunc(amount));
      u.hp -= dmg;
      this.ev('dot_damage', { src: src ? src.name : '', src_side: src ? src.side : -1, dst: u.name, dst_side: u.side, dmg, dot, dst_hp: Math.round(u.hp) });
      info.turns -= 1; if (info.turns <= 0) delete u.dots[dot];
      if (u.hp <= 0) { this._kill(u, null, 0); break; }
    }
    const f = u.flags || {};
    if (f['运筹']) { const t = this.units.filter(x => x.alive && x.side === u.side); if (t.length) { const c = this.rng.choice(t); c.rage = Math.min(100, c.rage + f['运筹'][0]); } }
    if (f['悬壶']) { const t = this.units.filter(x => x.alive && x.side === u.side); if (t.length) { const low = t.reduce((a, b) => (a.hp / a.max_hp <= b.hp / b.max_hp ? a : b)); low.hp = Math.min(low.max_hp, low.hp + low.max_hp * f['悬壶'][0] / 100); } }
    if (f['庇护']) { const t = this.units.filter(x => x.alive && x.side === u.side); if (t.length) t.reduce((a, b) => (a.hp / a.max_hp <= b.hp / b.max_hp ? a : b)).shield += u.stats['威仪'] * f['庇护'][0]; }
    if (f['护盾']) u.shield += u.stats['统御'] * f['护盾'][0];
    if (f['蓄势']) u.rage = Math.min(100, u.rage + f['蓄势'][0]);
    if (f['策略追击']) { const es = this.units.filter(x => x.alive && x.side !== u.side); if (es.length) { const t = this.rng.choice(es); t.hp -= Math.max(1, Math.trunc(u.stat('智谋') * f['策略追击'][0] / 100)); if (t.hp <= 0) this._kill(t, u, 0); } }
  }
  for (const u of this.units.slice()) {
    const mk = u.mark;
    if (!mk) continue;
    mk.turns -= 1;
    if (mk.turns <= 0) {
      const src = mk.src;
      if (src && src.alive && mk.hits && u.alive) {
        const sk = src.skills['普攻'] || { name: '印记追击', type: '普攻', main: '武勇', sub: '机变', desc: '', mult: '100%', cd: 0 };
        for (let i = 0; i < mk.hits; i++) if (u.alive) this.deal_damage(src, u, sk, 1.0);
      }
      u.mark = null;
    }
  }
  this.resolve_deathmatch();
  this.check_end();
};

Battle.prototype.use_combo = function (side) {
  side = side || 0;
  if (this.done || this.combo_used || !this.combos_a || !this.combos_a.length) return null;
  const allies = this.units.filter(u => u.alive && u.side === side); if (!allies.length) return null;
  if (this.round < 2) return { error: '第 2 回合后才能释放合击' };
  const combo = this.combos_a[0]; const start = this.events.length;
  const main = combo.main || '武勇';
  const src = allies.reduce((a, b) => (a.stat(main) >= b.stat(main) ? a : b));
  const sk = { name: combo.name || '合击', main, sub: combo.sub || '机变', mult: '0%', desc: combo.desc || '' };
  const enemies = this.units.filter(u => u.alive && u.side !== side);
  const kind = combo.effect;
  if (kind === 'heal') for (const a of allies) { this.heal(src, a, 0.25, null, combo.name || '合击'); a.add_buff('dr', 0.10, 2); }
  else if (kind === 'damage_all') for (const e of enemies.slice()) { if (!e.alive) continue; this.deal_damage(src, e, sk, 0.8, false, 0, false); if (e.alive && this.rng.random() < 0.30) { e.status['眩晕'] = Math.max(e.status['眩晕'] || 0, 1); this.ev('status', { src: src.name, src_side: side, dst: e.name, dst_side: e.side, status: '眩晕' }); } }
  else if (kind === 'strategy_all') { const smart = allies.reduce((a, b) => (a.stat('智谋') >= b.stat('智谋') ? a : b)); const ssk = { name: combo.name || '合击', main: '智谋', sub: '机变', mult: '0%', desc: '策略合击' }; for (const e of enemies.slice()) { if (!e.alive) continue; this.deal_damage(smart, e, ssk, 0.8, false, 0, false); if (e.alive) { e.status['虚弱'] = Math.max(e.status['虚弱'] || 0, 1); this.ev('status', { src: smart.name, src_side: side, dst: e.name, dst_side: e.side, status: '虚弱' }); } } }
  else if (kind === 'damage_single') { if (enemies.length) { const e = enemies.reduce((a, b) => (a.hp >= b.hp ? a : b)); this.deal_damage(src, e, sk, 2.2, false, 0, false); if (e.alive) { e.status['眩晕'] = Math.max(e.status['眩晕'] || 0, 1); this.ev('status', { src: src.name, src_side: side, dst: e.name, dst_side: e.side, status: '眩晕' }); } } }
  else if (kind === 'buff_team') for (const a of allies) { a.add_buff('atk', 0.15, 2); this.heal(src, a, 0.15, null, combo.name || '合击'); }
  else if (kind === 'shield_team') for (const a of allies) { a.shield += a.max_hp * 0.15; a.add_buff('dr', 0.10, 2); }
  for (const a of allies) a.rage = Math.max(0, a.rage - 30);
  this.combo_used = true;
  this.ev('combo', { name: combo.name || '合击', side, desc: combo.desc || '' });
  if (!this.units.some(u => u.alive && u.side !== side)) this.judge();
  return { done: this.done, winner: this.winner, round: this.round, events: this.events.slice(start), units: this.state_units(), prompt: null, combo_used: true };
};

/* ================= API / battle construction ================= */
let COMBAT = null;
function loadCombat(obj) { COMBAT = obj; }

const PERM_KEYS = ['atk','dr','crit','crit_dmg','hp','strategy_dmg','heal','speed','effect_hit','lifesteal','dodge','pen'];
const ARTIFACT_EFFECTS = {
  '青龙偃月刀': { stats: { atk: 0.10 }, special: 'first_crit' }, '丈八蛇矛': { stats: { crit: 0.08, hp: 0.08 }, special: 'counter' },
  '方天画戟': { stats: { atk: 0.08, crit_dmg: 0.15 }, special: 'kill_action' }, '八卦阵图': { stats: { dr: 0.08 }, special: 'shield' },
  '孙子兵法': { stats: { strategy_dmg: 0.12 }, special: 'strat_ramp' }, '传国玉玺': { stats: { hp: 0.12 }, special: 'rage' },
  '诸葛连弩': { stats: { speed: 0.08, pen: 0.06 }, special: 'chase' }, '青釭剑': { stats: { crit: 0.10 }, special: 'pen' },
  '古锭刀': { stats: { lifesteal: 0.08 }, special: 'drain' }, '鹤氅': { stats: { strategy_dmg: 0.08, dr: 0.05 }, special: 'regen' },
  '试炼虎符': { stats: { atk: 0.06, crit: 0.06 }, special: 'rage' }, '秘境玄珠': { stats: { strategy_dmg: 0.10, dr: 0.05 }, special: 'strat_ramp' }
};
const EQUIP_SETS = {
  '破军': { two: { atk: 0.10 }, four: 'kill_action' }, '玄甲': { two: { dr: 0.10 }, four: 'survive' },
  '疾风': { two: { speed: 0.10 }, four: 'first_untarget' }, '回春': { two: { heal: 0.12 }, four: 'regen' },
  '奇谋': { two: { strategy_dmg: 0.12 }, four: 'strat_ramp' }, '破甲': { two: { pen: 0.10 }, four: 'chase' },
  '磐石': { two: { hp: 0.12 }, four: 'shield' }, '虎贲': { two: { atk: 0.08, crit: 0.06 }, four: 'counter' },
  '青囊': { two: { heal: 0.12, hp: 0.08 }, four: 'revive' }, '军阵': { two: { dr: 0.12 }, four: 'dr5' }
};
const BRANCHES = {
  wushen: { perm: { atk: 0.12, crit: 0.10 }, special: 'kill_action' }, junshen: { perm: { dr: 0.10, hp: 0.12 }, special: 'survive' },
  mousheng: { perm: { strategy_dmg: 0.15 }, special: 'cc_once', rage: 15 }, renxin: { perm: { heal: 0.20 }, special: 'regen' },
  jiying: { perm: { speed: 0.10, pen: 0.10 }, special: 'chase' }, panshi: { perm: { hp: 0.15, dr: 0.08 }, special: 'counter' },
  guimou: { perm: { effect_hit: 0.12, strategy_dmg: 0.10 }, special: 'stun' }, yisheng: { perm: { heal: 0.15, hp: 0.10 }, special: 'revive' }
};
function apply_bond(u, bond) {
  const eff = bond && typeof bond === 'object' ? bond.effect : bond;
  if (!eff) return;
  if (eff === 'shield') u.round_start_shield = Math.max(u.round_start_shield || 0, 0.12);
  else if (eff === 'rage') u.round_start_rage = Math.max(u.round_start_rage || 0, 15);
  else if (eff === 'regen') u.self_regen = (u.self_regen || 0) + 0.04;
  else if (eff === 'dodge') u.perm.dodge += 0.08;
  else if (eff === 'pen') u.perm.pen += 0.10;
  else if (eff === 'burn') u.team_burn_bonus = (u.team_burn_bonus || 0) + 0.08;
  else if (eff === 'first_crit') u.team_first_attack_crit = true;
  else if (eff === 'dr5') u.team_dr_first5 = [5, 0.10];
  else if (eff === 'cc_once') u.immune_control_once = true;
  else if (eff === 'chase') u.extra_hit = [0.30, 0.60];
  else if (eff === 'stun') u.basic_stun = [0.12, 1];
  else if (eff === 'kill_action') u.extra_action_on_kill = true;
  else if (eff === 'counter') u.counter_ramp = [0.10, 0.50];
  else if (eff === 'revenge') u.ally_death_strike = Math.max(u.ally_death_strike || 0, 0.40);
  else if (eff === 'survive') u.survive_lethal = Math.max(u.survive_lethal || 0, 0.20);
  else if (eff === 'revive') u.team_revive = Math.max(u.team_revive || 0, 0.25);
  else if (eff === 'first_untarget') u.first_round_untargetable = true;
  else if (eff === 'round_buff') u.round_random_buff = [['atk', 0.08], ['effect_hit', 0.08]];
  else if (eff === 'low_hp') u.low_hp = [50, '攻击', 20];
  else if (eff === 'first_speed') u.first_round_speed = (u.first_round_speed || 0) + 0.15;
  else if (eff === 'strat_ramp') u.team_strat_ramp = [0.06, 0.30];
  else if (eff === 'drain') u.perm.lifesteal += 0.05;
}
function apply_buffs(u, buffs) {
  if (!buffs) return;
  for (const b of buffs) {
    const e = (b && b.effect) || b || {};
    for (const k of ['atk','dr','crit','heal','speed','effect_hit','lifesteal','hp','strategy_dmg','pen','dodge']) if (e[k]) u.perm[k === 'strategy_dmg' ? 'strategy_dmg' : k] += Number(e[k]);
  }
  u._finalize();
}
function apply_formation(units, fid) {
  if (!fid || fid === '无') return;
  units.forEach((u, i) => {
    const lead = i === 0;
    if (fid === '鱼鳞阵') { if (u.row === 'front') u.perm.dr += 0.15; else u.perm.atk += 0.10; u.perm.hp += 0.05; }
    else if (fid === '长蛇阵') { u.perm.speed += 0.12; u.first_round_speed = (u.first_round_speed || 0) + 0.20; if (lead) u.round_start_rage = Math.max(u.round_start_rage || 0, 10); }
    else if (fid === '锋矢阵') { u.perm.atk += 0.15; u.perm.pen += 0.10; u.perm.dr -= 0.06; }
    else if (fid === '鹤翼阵') { u.ignore_row_first = true; if (lead) u.team_backline_bonus = (u.team_backline_bonus || 0) + 0.25; }
    else if (fid === '方圆阵') { u.perm.dr += 0.15; u.perm.speed -= 0.08; if (lead) u.round_start_shield = Math.max(u.round_start_shield || 0, 0.15); }
    else if (fid === '雁行阵') { u.perm.dodge += 0.12; u.on_dodge_counter = Math.max(u.on_dodge_counter || 0, 0.80); }
    else if (fid === '锥形阵') { u.perm.atk += 0.10; u.extra_action_on_kill = true; u.kill_atk = (u.kill_atk || 0) + 0.05; }
    else if (fid === '衡轭阵') { u.perm.strategy_dmg += 0.15; u.perm.speed -= 0.05; if (lead) u.round_start_rage = Math.max(u.round_start_rage || 0, 20); }
    u._finalize();
  });
}
function apply_stratagem(u, strat, tier) {
  const t = Math.max(1, Math.min(6, Number(tier) || 1));
  const P = applyBondBind(u);
  if (strat === '瞒天过海') { u.first_round_untargetable = true; u.self_dr = (u.self_dr || 0) + 0.03 * t; }
  else if (strat === '围魏救赵') { u.ignore_row_first = true; u.backline_bonus = (u.backline_bonus || 0) + 0.03 * t; }
  else if (strat === '借刀杀人') { u.kill_permanent = [Math.trunc(2 * t), 99]; if (t >= 3) u.kill_confuse = true; }
  else if (strat === '以逸待劳') { u.self_regen = (u.self_regen || 0) + 0.02 * t; u.self_dr = (u.self_dr || 0) + 0.02 * t; }
  else if (strat === '趁火打劫') u.dmg_vs_low = [50, 0.04 * t];
  else if (strat === '声东击西') u.first_attack_crit = true;
  else if (strat === '无中生有') u.start_summon = [1, '伏兵', 0.30 + 0.05 * t, 3];
  else if (strat === '暗度陈仓') { u.first_round_untargetable = true; u.first_attack_pen = (u.first_attack_pen || 0) + 0.05 * t; }
  else if (strat === '隔岸观火') u.team_burn_bonus = (u.team_burn_bonus || 0) + 0.05 * t;
  else if (strat === '笑里藏刀') u.perm.lifesteal += 0.02 * t;
  else if (strat === '李代桃僵') u.survive_lethal = Math.max(u.survive_lethal || 0, 0.01);
  else if (strat === '顺手牵羊') { u.kill_heal = [8 + 2 * t, 1]; if (t >= 3) u.kill_steal = true; }
  else if (strat === '打草惊蛇') u.basic_stun = [0.08 + 0.03 * t, 1];
  else if (strat === '借尸还魂') u.death_summon = [1, '残兵', 0.30 + 0.05 * t];
  else if (strat === '调虎离山') u.team_control_bonus = (u.team_control_bonus || 0) + 0.04 * t;
  else if (strat === '欲擒故纵') u.dmg_vs_full = 0.04 * t;
  else if (strat === '抛砖引玉') u.first_round_bonus = (u.first_round_bonus || 0) + 0.05 * t;
  else if (strat === '擒贼擒王') { u.perm.crit += 0.02 * t; u.single_pen = (u.single_pen || 0) + 0.01 * t; }
  else if (strat === '釜底抽薪') u.dmg_vs_role = ['医者', 0.05 * t];
  else if (strat === '混水摸鱼') u.perm.dodge += 0.02 * t;
  else if (strat === '金蝉脱壳') { u.survive_lethal = Math.max(u.survive_lethal || 0, 0.01); u.low_hp = [30, '闪避', 5 * t]; }
  else if (strat === '关门捉贼') u.dmg_vs_low = [40, 0.05 * t];
  else if (strat === '远交近攻') u.perm.atk += 0.02 * t;
  else if (strat === '假道伐虢') u.perm.pen += 0.03 * t;
  else if (strat === '偷梁换柱') u.immune_control_once = true;
  else if (strat === '指桑骂槐') u.perm.effect_hit += 0.03 * t;
  else if (strat === '假痴不癫') { u.self_dr = (u.self_dr || 0) + 0.04 * t; u.immune_control_once = true; }
  else if (strat === '上屋抽梯') u.kill_advance = (u.kill_advance || 0) + 0.10 * t;
  else if (strat === '树上开花') u.round_start_shield = 0.3 + 0.1 * t;
  else if (strat === '反客为主') u.counter_ramp = [0.01 * t, 0.06 * t];
  else if (strat === '美人计') { u.control_dur_plus = (u.control_dur_plus || 0) + 1; u.perm.effect_hit += 0.02 * t; }
  else if (strat === '空城计') u.low_hp = [50, '闪避', 5 * t];
  else if (strat === '反间计') u.start_confuse = [1, 0.05 * t];
  else if (strat === '苦肉计') { u.self_damage_bonus = (u.self_damage_bonus || 0) + 0.05 * t; u.low_hp = [50, '攻击', 3 * t]; }
  else if (strat === '连环计') { u.transfer_no_decay = true; u.dot_spread = (u.dot_spread || 0) + 0.05 * t; }
  else if (strat === '走为上') { u.perm.speed += 0.02 * t; u.first_round_untargetable = true; }
}
function applyBondBind(u) { return null; }

const BOOK_ADD_FIELDS = ['kill_advance','team_dr','team_heal_out','team_heal_in','team_rage_gain','team_regen','self_regen','team_dr_phys','team_dr_strat','team_dr_shield','team_dr_disadvantage','team_counter_dr','team_aoe_bonus','team_effect_resist','team_control_resist','team_rage_round','team_atk','team_speed','team_crit','team_strategy_dmg','team_backline_bonus','team_armor_break_bonus','team_control_bonus','team_first_round_bonus','team_chain_bonus','team_multiseg','team_burn_bonus'];
function applyBookPatch(u, patch) {
  if (!patch) return;
  for (const k in patch) {
    const v = patch[k];
    if (k === 'perm') { for (const p in v) u.perm[p] = (u.perm[p] || 0) + Number(v[p] || 0); }
    else if (k === 'flags') { u.flags = Object.assign({}, u.flags, v); }
    else if (k === 'team_flags') { for (const n in v) u.team_flags[n] = (u.team_flags[n] || []).concat(v[n]); }
    else if (k === 'team_rules') { u.team_rules = (u.team_rules || []).concat(v); }
    else if (typeof v === 'number' && typeof u[k] === 'number') {
      if (k === 'survive_lethal') u[k] = Math.max(u[k] || 0, v);
      else if (BOOK_ADD_FIELDS.includes(k)) u[k] += v;
      else u[k] = v;
    } else u[k] = v;
  }
  u._finalize();
}

function apply_progress(u, prog) {
  if (!prog) return;
  for (const typ in (prog.skills || {})) {
    if (!u.skills[typ] || typ === '特色' || typ === '被动') continue;
    let lv; try { lv = Math.max(1, Math.min(15, parseInt(prog.skills[typ]))); } catch (e) { continue; }
    const sk = Object.assign({}, u.skills[typ]);
    if (sk.mult && sk.mult !== '—' && lv > 1) { const base = parseFloat(String(sk.mult).replace('%', '')); if (!isNaN(base)) sk.mult = Math.round(base * (1 + 0.06 * (lv - 1))) + '%'; }
    if (sk.cd && sk.cd !== '—' && sk.cd !== 0 && lv > 1) { const c = parseFloat(sk.cd); if (!isNaN(c)) sk.cd = Math.max(1, Math.round(c - 0.1 * Math.floor((lv - 1) / 3))); }
    u.skills[typ] = sk;
  }
  const eq = prog.equip || {}; const slots = ['武器','甲胄','坐骑','兵符']; const levels = slots.map(s => { try { return Math.max(0, Math.min(8, parseInt(eq[s] || 0))); } catch (e) { return 0; } });
  const total = levels.reduce((a, b) => a + b, 0);
  let bt = 0, aw = 0, star = 0, dupstar = 0;
  try { bt = Math.max(0, Math.min(8, parseInt(prog.bt || 0))); aw = Math.max(0, Math.min(10, parseInt(prog.aw || 0))); star = Math.max(0, Math.min(6, parseInt(prog.star || 0))); dupstar = Math.max(0, Math.min(10, parseInt(prog.dupStar || 0))); } catch (e) {}
  const mult = 1 + 0.10 * dupstar + 0.02 * total + (levels.every(x => x > 0) ? 0.15 : 0) + 0.06 * bt + 0.04 * aw + 0.03 * star;
  if (mult !== 1) for (const k of SIX) u.stats[k] *= mult;
  const affixes = prog.affixes || {};
  for (const key in affixes) for (const a of (affixes[key] || [])) if (a && PERM_KEYS.includes(a.k)) { const v = Number(a.value || 0); if (!isNaN(v)) u.perm[a.k] += v; }
  const eset = EQUIP_SETS[prog.equipSet]; const pieces = levels.filter(x => x > 0).length;
  if (eset) { if (pieces >= 2) for (const k in eset.two) if (PERM_KEYS.includes(k)) u.perm[k] += eset.two[k]; if (pieces >= 4) apply_bond(u, { effect: eset.four }); }
  const br = BRANCHES[prog.branch];
  if (br) { for (const k in (br.perm || {})) if (PERM_KEYS.includes(k)) u.perm[k] += br.perm[k]; apply_bond(u, { effect: br.special }); if (br.rage) u.round_start_rage = Math.max(u.round_start_rage || 0, br.rage); }
  const sb = prog.skillBook;
  if (sb && sb.skill && COMBAT.books && COMBAT.books[sb.skill]) applyBookPatch(u, COMBAT.books[sb.skill]);
  const tb = prog.tacticBook;
  if (tb && tb.skill && tb.name && COMBAT.tactics && COMBAT.tactics[tb.name]) {
    const t = deepCopy(COMBAT.tactics[tb.name]);
    t.type = '战法';
    if (tb.mult) t.mult = tb.mult;
    if (tb.cd !== undefined && tb.cd !== null && tb.cd !== '') t.cd = tb.cd;
    u.skills['战法'] = t;
  } else if (tb && tb.strat) apply_stratagem(u, tb.strat, tb.tier || 1);
  const eff = ARTIFACT_EFFECTS[prog.artifact];
  if (eff) {
    let alv = 0; try { alv = Math.max(0, Math.min(5, parseInt(prog.artifactLv || 0))); } catch (e) {}
    const scale = 1 + 0.30 * alv;
    for (const k in (eff.stats || {})) u.perm[k] += eff.stats[k] * scale;
    apply_bond(u, { effect: eff.special });
    if (alv >= 3) u.perm.dr += 0.03; if (alv >= 5) u.perm.atk += 0.05;
  }
  const rel = prog.relic;
  if (rel && typeof rel === 'object') { for (const k in (rel.stats || {})) if (PERM_KEYS.includes(k)) u.perm[k] += Number(rel.stats[k]); apply_special(u, rel.special); }
  const sigs = (prog.sigils || []).filter(s => s && typeof s === 'object');
  for (const sg of sigs) { for (const k in (sg.stats || {})) if (PERM_KEYS.includes(k)) u.perm[k] += Number(sg.stats[k]); apply_special(u, sg.special); }
  if (sigs.length >= 3) for (const k of ['atk','dr','hp']) u.perm[k] += 0.05;
  if (sigs.length >= 5) for (const k of ['atk','dr','hp']) u.perm[k] += 0.04;
  u._finalize();
}
function apply_special(u, special) {
  const sid = special && typeof special === 'object' ? special.id : special;
  if (!sid) return;
  if (sid === 'regen') u.self_regen = (u.self_regen || 0) + 0.04;
  else if (sid === 'shield') u.round_start_shield = Math.max(u.round_start_shield || 0, 0.15);
  else if (sid === 'rage') u.round_start_rage = Math.max(u.round_start_rage || 0, 20);
  else if (sid === 'opening') u.first_round_bonus = (u.first_round_bonus || 0) + 0.15;
  else if (sid === 'dodge') u.perm.dodge += 0.08;
  else if (sid === 'survive') u.survive_lethal = Math.max(u.survive_lethal || 0, 0.20);
  else if (sid === 'pen') u.perm.pen += 0.10;
  else if (sid === 'crit') u.perm.crit += 0.06;
  else if (sid === 'burn') u.team_burn_bonus = (u.team_burn_bonus || 0) + 0.08;
  else if (sid === 'drain') u.perm.lifesteal += 0.05;
}
function assign_rows(team) {
  const n = team.length;
  const front = n <= 1 ? 1 : Math.ceil(n / 2);
  team.forEach((u, i) => { u.row = i < front ? 'front' : 'back'; });
}
function create_battle(teamA, teamB, opts) {
  opts = opts || {};
  const units = [];
  const make = (names, side, cfg) => {
    for (const n of names) {
      const spec = COMBAT.units[n]; if (!spec) throw new Error('缺将 ' + n);
      const u = new Unit(spec, side);
      u.level = cfg.level; u.bt = cfg.bt; u.aw = cfg.aw; u.equip = cfg.equip;
      const rec = spec.rec;
      for (const k of SIX) { u.stats[k] = rec[k] || 0; u.stats0[k] = rec[k] || 0; }
      units.push(u);
    }
    assign_rows(units.filter(u => u.side === side));
  };
  const ca = { level: opts.level || 1, bt: opts.bt || 0, aw: opts.aw || 0, equip: opts.equip || 0 };
  if (opts.config_a) Object.assign(ca, opts.config_a);
  const cb = Object.assign({}, ca); if (opts.config_b) Object.assign(cb, opts.config_b);
  make(teamA, 0, ca); make(teamB, 1, cb);
  if (opts.progress_a) for (const u of units) if (u.side === 0 && opts.progress_a[u.name]) apply_progress(u, opts.progress_a[u.name]);
  if (opts.progress_b) for (const u of units) if (u.side === 1 && opts.progress_b[u.name]) apply_progress(u, opts.progress_b[u.name]);
  if (opts.buffs_a) for (const u of units) if (u.side === 0) apply_buffs(u, opts.buffs_a);
  if (opts.buffs_b) for (const u of units) if (u.side === 1) apply_buffs(u, opts.buffs_b);
  if (opts.bonds_a) for (const u of units) if (u.side === 0) { for (const b of opts.bonds_a) apply_bond(u, b); u._finalize(); }
  if (opts.bonds_b) for (const u of units) if (u.side === 1) { for (const b of opts.bonds_b) apply_bond(u, b); u._finalize(); }
  if (opts.formation_a) apply_formation(units.filter(u => u.side === 0 && !u.is_summon), opts.formation_a);
  const bt = new Battle(units, opts.seed || 1);
  bt.combos_a = opts.combos_a || [];
  return bt;
}
function run_battle(teamA, teamB, opts) {
  opts = opts || {};
  const bt = create_battle(teamA, teamB, opts);
  const state = bt.state_units();
  const winner = bt.run();
  return { winner, rounds: bt.round, timeout: bt.timeout, units: state, events: bt.events };
}

const SESSIONS = {};
function handle(path, query, body) {
  body = body || {};
  if (path === '/api/battle/start') {
    const a = body.a || [], b = body.b || [];
    if (!a.length || !b.length || a.length > 8 || b.length > 8) return [400, { error: '阵容人数不合法' }];
    let enemies = b, cfgB = body.enemy_config;
    if (body.trial_id) {
      const tr = null; // 试炼数据由前端静态日历提供；缺省走普通阵容
    }
    const bt = create_battle(a, enemies, {
      seed: body.seed || 1, level: body.level || 1, bt: body.bt || 0, aw: body.aw || 0, equip: body.equip || 0,
      config_b: cfgB, progress_a: body.player_progress, buffs_a: body.player_buffs, buffs_b: body.enemy_buffs,
      bonds_a: body.bonds || body.active_bonds, formation_a: body.formation, combos_a: body.combos
    });
    const sid = 'js' + Math.random().toString(36).slice(2);
    if (Object.keys(SESSIONS).length > 64) for (const k in SESSIONS) delete SESSIONS[k];
    SESSIONS[sid] = bt;
    return [200, { session: sid, units: bt.state_units(), round: bt.round, done: false, winner: null, events: [], prompt: null, bonds: [], combos: bt.combos_a }];
  }
  if (path === '/api/battle/step' || path === '/api/battle/choose') {
    const bt = SESSIONS[body.session]; if (!bt) return [400, { error: '战斗会话不存在或已过期' }];
    const res = path === '/api/battle/choose' ? bt.step(false, body.skill) : bt.step(body.auto !== false);
    res.session = body.session; if (res.done) delete SESSIONS[body.session];
    return [200, res];
  }
  if (path === '/api/battle/combo') {
    const bt = SESSIONS[body.session]; if (!bt) return [400, { error: '战斗会话不存在或已过期' }];
    const res = bt.use_combo(0); if (!res) return [400, { error: '合击不可用' }]; if (res.error) return [400, res];
    res.session = body.session; if (res.done) delete SESSIONS[body.session]; return [200, res];
  }
  if (path === '/api/battle/auto') {
    const bt = SESSIONS[body.session]; if (!bt) return [400, { error: '战斗会话不存在或已过期' }];
    let guard = 0; while (!bt.done && guard++ < 5000) bt.step(true);
    if (!bt.done) bt.judge(); delete SESSIONS[body.session];
    return [200, { session: body.session, done: true, winner: bt.winner, round: bt.round, events: bt.events, units: bt.state_units(), prompt: null }];
  }
  if (path === '/api/battle') {
    const a = body.a || [], b = body.b || [];
    if (!a.length || !b.length || a.length > 8 || b.length > 8) return [400, { error: '阵容人数不合法' }];
    return [200, run_battle(a, b, {
      seed: body.seed || 1, level: body.level || 1, bt: body.bt || 0, aw: body.aw || 0, equip: body.equip || 0,
      config_b: body.enemy_config, progress_a: body.player_progress, buffs_a: body.player_buffs, buffs_b: body.enemy_buffs,
      bonds_a: body.bonds || body.active_bonds, formation_a: body.formation
    })];
  }
  return [404, { error: 'not found' }];
}

if (typeof module !== 'undefined') module.exports = { loadCombat, create_battle, run_battle, handle, Unit, Battle, COMBAT: () => COMBAT };
