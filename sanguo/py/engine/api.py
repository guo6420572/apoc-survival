# -*- coding: utf-8 -*-
"""战斗引擎对外 API：给游戏客户端/工具链调用的稳定入口。

用法：
    from engine.api import run_battle, compile_game_data
    r = run_battle(['张飞','许褚'], ['曹操','典韦'], seed=7)
    print(r['winner'], r['rounds'])

编译数据：
    python -m engine.api compile --out data/game_data.json
"""
import argparse
import functools
import json
import os
import random

from . import core


# 数据表只读：openpyxl 解析 130KB xlsx 约 130~180ms，而战斗核心计算仅数十毫秒。
# 按 (绝对路径, mtime) 缓存，改表后 mtime 变化即自动重载。
# 安全性依据：Unit 只通过 rec.get() 读取，skills 已 dict 浅拷贝，talents 列表仅读取 name/desc。
@functools.lru_cache(maxsize=4)
def _load_data_cached(path, mtime):
    return core.load_data(path)


# 战法书按技能名反查原始技能数据（专属战法书替换战法时用）
_SKILL_INDEX = {}


def _build_skill_index(skills):
    idx = {}
    for by_type in (skills or {}).values():
        for sk in (by_type or {}).values():
            name = sk.get('name')
            if name and name not in idx:
                idx[name] = sk
    return idx


def load_game_data(path=None):
    p = os.path.abspath(path or core.DEFAULT_DATA)
    try:
        mtime = os.path.getmtime(p)
    except OSError:
        mtime = 0.0
    data = _load_data_cached(p, mtime)
    global _SKILL_INDEX
    _SKILL_INDEX = _build_skill_index(data[1])
    return data


def _apply_buffs(u, buffs):
    if not buffs:
        return
    for b in buffs:
        eff = b.get('effect', b) if isinstance(b, dict) else {}
        for k, key in (('atk', 'atk'), ('dr', 'dr'), ('crit', 'crit'),
                       ('heal', 'heal'), ('speed', 'speed'),
                       ('effect_hit', 'effect_hit'), ('lifesteal', 'lifesteal'),
                       ('hp', 'hp'), ('strategy_dmg', 'strategy_dmg'),
                       ('pen', 'pen'), ('dodge', 'dodge')):
            if eff.get(k):
                u.perm[key] += float(eff[k])
    u._finalize()


# 神器：基础属性 + 专属机制；精炼 0–5 星，每星基础属性 +30%
ARTIFACT_EFFECTS = {
    '青龙偃月刀': {'rarity': '绝世', 'stats': { 'atk': 0.1 }, 'special': 'first_crit',
               'desc': '武圣之刃：首击必定暴击，暴击伤害+40%；击杀后回复15%兵力。'},
    '丈八蛇矛': {'rarity': '传奇', 'stats': { 'crit': 0.08, 'hp': 0.08 }, 'special': 'counter',
               'desc': '燕人蛇矛：受击后反击伤害+15%（最多5层）；反击时25%概率恐惧1回合。'},
    '方天画戟': {'rarity': '绝世', 'stats': { 'atk': 0.08, 'crit_dmg': 0.15 }, 'special': 'kill_action',
               'desc': '飞将之戟：击杀后立即再次行动（每回合1次），并对新目标无视20%防御。'},
    '八卦阵图': {'rarity': '传奇', 'stats': { 'dr': 0.08 }, 'special': 'shield',
               'desc': '八阵图：开战全军获得20%兵力护盾；护盾存在时效果抗性+20%。'},
    '孙子兵法': {'rarity': '绝世', 'stats': { 'strategy_dmg': 0.12 }, 'special': 'strat_ramp',
               'desc': '兵家至圣：策略伤害每回合+8%（最多+40%）；第4回合起战法附带沉默1回合。'},
    '传国玉玺': {'rarity': '传奇', 'stats': { 'hp': 0.12 }, 'special': 'rage',
               'desc': '受命于天：每回合开始回复15怒气；怒气满时全体减伤+10%。'},
    '诸葛连弩': {'rarity': '传奇', 'stats': { 'speed': 0.08, 'pen': 0.06 }, 'special': 'chase',
               'desc': '元戎连弩：普攻50%概率追加一次60%伤害；对后排改为必定追加。'},
    '青釭剑': {'rarity': '传奇', 'stats': { 'crit': 0.1 }, 'special': 'pen',
               'desc': '削铁如泥：攻击无视30%防御；对护盾目标伤害+30%。'},
    '古锭刀': {'rarity': '精良', 'stats': { 'lifesteal': 0.08 }, 'special': 'drain',
               'desc': '古锭刀：造成伤害时吸血15%；击杀后吸血效果翻倍，持续2回合。'},
    '鹤氅': {'rarity': '精良', 'stats': { 'strategy_dmg': 0.08, 'dr': 0.05 }, 'special': 'regen',
               'desc': '仙风鹤氅：每回合回复5%兵力；受到策略伤害时反弹20%。'},
    '试炼虎符': {'rarity': '传奇', 'stats': { 'atk': 0.06, 'crit': 0.06 }, 'special': 'rage',
               'desc': '调兵虎符：每回合回怒12；击杀后全体怒气+10。'},
    '秘境玄珠': {'rarity': '传奇', 'stats': { 'strategy_dmg': 0.1, 'dr': 0.05 }, 'special': 'strat_ramp',
               'desc': '玄珠蕴策：策略伤害每回合+6%（最多+30%）；满层时策略技能必定命中。'},
}
def apply_stratagem(u, strat, tier):
    """三十六计战法书：按计策给单位附加特殊机制，强度随阶提升。"""
    t = max(1, min(6, int(tier or 1)))
    if strat == '瞒天过海':
        u.first_round_untargetable = True; u.self_dr += 0.03 * t
    elif strat == '围魏救赵':
        u.ignore_row_first = True; u.backline_bonus += 0.03 * t
    elif strat == '借刀杀人':
        u.kill_permanent = (int(2 * t), 99)
        if t >= 3:
            u.kill_confuse = True
    elif strat == '以逸待劳':
        u.self_regen += 0.02 * t; u.self_dr += 0.02 * t
    elif strat == '趁火打劫':
        u.dmg_vs_low = (50, 0.04 * t)
    elif strat == '声东击西':
        u.first_attack_crit = True
    elif strat == '无中生有':
        u.start_summon = (1, '伏兵', 0.30 + 0.05 * t, 3)
    elif strat == '暗度陈仓':
        u.first_round_untargetable = True; u.first_attack_pen += 0.05 * t
    elif strat == '隔岸观火':
        u.team_burn_bonus += 0.05 * t
    elif strat == '笑里藏刀':
        u.perm['lifesteal'] += 0.02 * t
    elif strat == '李代桃僵':
        u.survive_lethal = max(u.survive_lethal, 0.01)
    elif strat == '顺手牵羊':
        u.kill_heal = (8 + 2 * t, 1)
        if t >= 3:
            u.kill_steal = True
    elif strat == '打草惊蛇':
        u.basic_stun = (0.08 + 0.03 * t, 1)
    elif strat == '借尸还魂':
        u.death_summon = (1, '残兵', 0.30 + 0.05 * t)
    elif strat == '调虎离山':
        u.team_control_bonus += 0.04 * t
    elif strat == '欲擒故纵':
        u.dmg_vs_full = 0.04 * t
    elif strat == '抛砖引玉':
        u.first_round_bonus += 0.05 * t
    elif strat == '擒贼擒王':
        u.perm['crit'] += 0.02 * t; u.single_pen += 0.01 * t
    elif strat == '釜底抽薪':
        u.dmg_vs_role = ('医者', 0.05 * t)
    elif strat == '混水摸鱼':
        u.perm['dodge'] += 0.02 * t
    elif strat == '金蝉脱壳':
        u.survive_lethal = max(u.survive_lethal, 0.01); u.low_hp = (30, '闪避', 5 * t)
    elif strat == '关门捉贼':
        u.dmg_vs_low = (40, 0.05 * t)
    elif strat == '远交近攻':
        u.perm['atk'] += 0.02 * t
    elif strat == '假道伐虢':
        u.perm['pen'] += 0.03 * t
    elif strat == '偷梁换柱':
        u.immune_control_once = True
    elif strat == '指桑骂槐':
        u.perm['effect_hit'] += 0.03 * t
    elif strat == '假痴不癫':
        u.self_dr += 0.04 * t; u.immune_control_once = True
    elif strat == '上屋抽梯':
        u.kill_advance += 0.10 * t
    elif strat == '树上开花':
        u.round_start_shield = 0.3 + 0.1 * t
    elif strat == '反客为主':
        u.counter_ramp = (0.01 * t, 0.06 * t)
    elif strat == '美人计':
        u.control_dur_plus += 1; u.perm['effect_hit'] += 0.02 * t
    elif strat == '空城计':
        u.low_hp = (50, '闪避', 5 * t)
    elif strat == '反间计':
        u.start_confuse = (1, 0.05 * t)
    elif strat == '苦肉计':
        u.self_damage_bonus += 0.05 * t; u.low_hp = (50, '攻击', 3 * t)
    elif strat == '连环计':
        u.transfer_no_decay = True; u.dot_spread += 0.05 * t
    elif strat == '走为上':
        u.perm['speed'] += 0.02 * t; u.first_round_untargetable = True


PERM_KEYS = ('atk', 'dr', 'crit', 'crit_dmg', 'hp', 'strategy_dmg',
             'heal', 'speed', 'effect_hit', 'lifesteal', 'dodge', 'pen')
# 套装：2 件属性 / 4 件特殊机制（机制走 apply_bond 的效果 id）
# 觉醒分支（觉醒满 6 星后转职，二选一）
BRANCHES = {
    'wushen': {'perm': { 'atk': 0.12, 'crit': 0.1 }, 'special': 'kill_action'},
    'junshen': {'perm': { 'dr': 0.1, 'hp': 0.12 }, 'special': 'survive'},
    'mousheng': {'perm': { 'strategy_dmg': 0.15 }, 'special': 'cc_once', 'rage': 15},
    'renxin': {'perm': { 'heal': 0.2 }, 'special': 'regen'},
    'jiying': {'perm': { 'speed': 0.1, 'pen': 0.1 }, 'special': 'chase'},
    'panshi': {'perm': { 'hp': 0.15, 'dr': 0.08 }, 'special': 'counter'},
    'guimou': {'perm': { 'effect_hit': 0.12, 'strategy_dmg': 0.1 }, 'special': 'stun'},
    'yisheng': {'perm': { 'heal': 0.15, 'hp': 0.1 }, 'special': 'revive'},
}
EQUIP_SETS = {
    '破军': {'two': { 'atk': 0.1 }, 'four': 'kill_action'},
    '玄甲': {'two': { 'dr': 0.1 }, 'four': 'survive'},
    '疾风': {'two': { 'speed': 0.1 }, 'four': 'first_untarget'},
    '回春': {'two': { 'heal': 0.12 }, 'four': 'regen'},
    '奇谋': {'two': { 'strategy_dmg': 0.12 }, 'four': 'strat_ramp'},
    '破甲': {'two': { 'pen': 0.1 }, 'four': 'chase'},
    '磐石': {'two': { 'hp': 0.12 }, 'four': 'shield'},
    '虎贲': {'two': { 'atk': 0.08, 'crit': 0.06 }, 'four': 'counter'},
    '青囊': {'two': { 'heal': 0.12, 'hp': 0.08 }, 'four': 'revive'},
    '军阵': {'two': { 'dr': 0.12 }, 'four': 'dr5'},
}
def apply_special(u, special):
    """章节秘宝 / 将星印记的附加机制。special 可为 {'id': ...} 或字符串 id。"""
    sid = special.get('id') if isinstance(special, dict) else special
    if not sid:
        return
    if sid == 'regen':
        u.self_regen += 0.04
    elif sid == 'shield':
        u.round_start_shield = max(u.round_start_shield or 0, 0.15)
    elif sid == 'rage':
        u.round_start_rage = max(u.round_start_rage or 0, 20)
    elif sid == 'opening':
        u.first_round_bonus += 0.15
    elif sid == 'dodge':
        u.perm['dodge'] += 0.08
    elif sid == 'survive':
        u.survive_lethal = max(u.survive_lethal, 0.20)
    elif sid == 'pen':
        u.perm['pen'] += 0.10
    elif sid == 'crit':
        u.perm['crit'] += 0.06
    elif sid == 'burn':
        u.team_burn_bonus += 0.08
    elif sid == 'drain':
        u.perm['lifesteal'] += 0.05


def apply_bond(u, bond):
    """羁绊效果：只给特殊机制，不做单纯加属性。bonds 由服务端计算后传入。"""
    eff = bond.get('effect') if isinstance(bond, dict) else bond
    if not eff:
        return
    if eff == 'shield':
        u.round_start_shield = max(u.round_start_shield or 0, 0.12)
    elif eff == 'rage':
        u.round_start_rage = max(u.round_start_rage or 0, 15)
    elif eff == 'regen':
        u.self_regen += 0.04
    elif eff == 'dodge':
        u.perm['dodge'] += 0.08
    elif eff == 'pen':
        u.perm['pen'] += 0.10
    elif eff == 'burn':
        u.team_burn_bonus += 0.08
    elif eff == 'first_crit':
        u.team_first_attack_crit = True
    elif eff == 'dr5':
        u.team_dr_first5 = (5, 0.10)
    elif eff == 'cc_once':
        u.immune_control_once = True
    elif eff == 'chase':
        u.extra_hit = (0.30, 0.60)
    elif eff == 'stun':
        u.basic_stun = (0.12, 1)
    elif eff == 'kill_action':
        u.extra_action_on_kill = True
    elif eff == 'counter':
        u.counter_ramp = (0.10, 0.50)
    elif eff == 'revenge':
        u.ally_death_strike = max(u.ally_death_strike, 0.40)
    elif eff == 'survive':
        u.survive_lethal = max(u.survive_lethal, 0.20)
    elif eff == 'revive':
        u.team_revive = max(u.team_revive or 0, 0.25)
    elif eff == 'first_untarget':
        u.first_round_untargetable = True
    elif eff == 'round_buff':
        u.round_random_buff = [('atk', 0.08), ('effect_hit', 0.08)]
    elif eff == 'low_hp':
        u.low_hp = (50, '攻击', 20)
    elif eff == 'first_speed':
        u.first_round_speed += 0.15
    elif eff == 'strat_ramp':
        u.team_strat_ramp = (0.06, 0.30)
    elif eff == 'drain':
        u.perm['lifesteal'] += 0.05


def _apply_bonds(u, bonds):
    for bond in bonds or []:
        apply_bond(u, bond)


def _apply_formation(units, fid):
    """阵法：按阵型给全队施加机制，位置效果在 assign_rows 之后生效。"""
    if not fid or fid == '无':
        return
    for i, u in enumerate(units):
        lead = (i == 0)
        if fid == '鱼鳞阵':
            if u.row == 'front':
                u.perm['dr'] += 0.15
            else:
                u.perm['atk'] += 0.10
            u.perm['hp'] += 0.05
        elif fid == '长蛇阵':
            u.perm['speed'] += 0.12
            u.first_round_speed += 0.20
            if lead:
                u.round_start_rage = max(u.round_start_rage or 0, 10)
        elif fid == '锋矢阵':
            u.perm['atk'] += 0.15
            u.perm['pen'] += 0.10
            u.perm['dr'] -= 0.06
        elif fid == '鹤翼阵':
            u.ignore_row_first = True
            if lead:
                u.team_backline_bonus += 0.25
        elif fid == '方圆阵':
            u.perm['dr'] += 0.15
            u.perm['speed'] -= 0.08
            if lead:
                u.round_start_shield = max(u.round_start_shield or 0, 0.15)
        elif fid == '雁行阵':
            u.perm['dodge'] += 0.12
            u.on_dodge_counter = max(u.on_dodge_counter, 0.80)
        elif fid == '锥形阵':
            u.perm['atk'] += 0.10
            u.extra_action_on_kill = True
            u.kill_atk += 0.05
        elif fid == '衡轭阵':
            u.perm['strategy_dmg'] += 0.15
            u.perm['speed'] -= 0.05
            if lead:
                u.round_start_rage = max(u.round_start_rage or 0, 20)
        u._finalize()


EQ_SLOTS = ('武器', '甲胄', '坐骑', '兵符')


def prog_mult(prog):
    """玩家养成带来的六维总倍率（星级/重复星/装备强化/突破/觉醒）。
    独立成函数，供 '敌阵随练度同步' 复用，避免只在一处生效。"""
    if not prog:
        return 1.0
    eq = prog.get('equip') or {}
    levels = []
    for slot in EQ_SLOTS:
        try:
            levels.append(max(0, min(8, int(eq.get(slot, 0)))))
        except Exception:
            levels.append(0)
    total = sum(levels)
    try:
        bt = max(0, min(8, int(prog.get('bt', 0) or 0)))
        aw = max(0, min(10, int(prog.get('aw', 0) or 0)))
        star = max(0, min(6, int(prog.get('star', 0) or 0)))
        dupstar = max(0, min(10, int(prog.get('dupStar', 0) or 0)))
    except Exception:
        bt = aw = star = dupstar = 0
    return (1 + 0.10 * dupstar + 0.02 * total + (0.15 if all(x > 0 for x in levels) else 0)
            + 0.06 * bt + 0.04 * aw + 0.03 * star)


def ref_mult(equip):
    """校准基准玩家（星2/重2/无突破/无觉醒，只有关卡自带装备等级）的倍率。"""
    return prog_mult({'star': 2, 'dupStar': 2, 'bt': 0, 'aw': 0,
                      'equip': {s: equip for s in EQ_SLOTS}})


def player_scale(progress, equip=0, k=1.50, lo=0.55, hi=3.40):
    """玩家练度相对校准基准的比值 ^k。用于让敌阵跟着练度走，
    而不是让高练度玩家把整条曲线打成一路秒杀。"""
    vals = [prog_mult(p) for p in (progress or {}).values() if p]
    # 完全没有养成（新号）也要按基准倍率折回去：pm=1.0，而不是当 1.0 的“已配平”。
    pm = sum(vals) / float(len(vals)) if vals else 1.0
    r = pm / max(0.5, ref_mult(equip))
    r = max(lo, min(hi, r))
    return r ** k


def expected_prog_mult(gid):
    """该关的预期养成倍率（与 calibrate_levels.py 的 expected_prog 同口径：
    550 关前线性养满，用于给“远超当前关卡预期”的账号适度加压）。"""
    try:
        g = float(gid or 0)
    except Exception:
        g = 0.0
    t = max(0.0, min(1.0, (g - 1.0) / 549.0)) if g > 0 else 0.0
    return prog_mult({
        'equip': {s: max(0, round(5 * t)) for s in EQ_SLOTS},
        'bt': max(0, round(5 * t)), 'aw': max(0, round(6 * t)),
        'star': max(0, round(5 * t)), 'dupStar': max(0, round(8 * t)),
    })


def scale_enemy_cfg(cfg, progress, equip=None, k=0.90):
    """按玩家练度给敌方配置加码：返回新的 config_b，不动调用方传入的 dict。"""
    cfg = dict(cfg or {})
    equip = int(cfg.get('equip') or 0) if equip is None else equip
    s = player_scale(progress, equip=equip, k=k)
    cfg['mul'] = float(cfg.get('mul') or 1.0) * s
    return cfg


def _apply_progress(u, prog):
    """把玩家的技能等级、装备等级与技能书/战法书/神器/秘宝/印记应用到单位。"""
    if not prog:
        return
    for typ, lv in (prog.get('skills') or {}).items():
        if typ not in u.skills or typ in ('特色', '被动'):
            continue
        try:
            lv = max(1, min(15, int(lv)))
        except Exception:
            continue
        sk = dict(u.skills[typ])
        mult = sk.get('mult')
        if mult not in (None, '—') and lv > 1:
            try:
                base = float(str(mult).replace('%', ''))
                sk['mult'] = f"{base * (1 + 0.06 * (lv - 1)):.0f}%"
            except Exception:
                pass
        if sk.get('cd') not in (None, '—', 0, '0') and lv > 1:
            try:
                sk['cd'] = max(1, round(float(sk['cd']) - 0.1 * ((lv - 1) // 3)))
            except Exception:
                pass
        u.skills[typ] = sk
    eq = prog.get('equip') or {}
    slots = list(EQ_SLOTS)
    levels = []
    for slot in slots:
        try:
            levels.append(max(0, min(8, int(eq.get(slot, 0)))))
        except Exception:
            levels.append(0)
    total = sum(levels)
    try:
        bt = max(0, min(8, int(prog.get('bt', 0) or 0)))
        aw = max(0, min(10, int(prog.get('aw', 0) or 0)))
        star = max(0, min(6, int(prog.get('star', 0) or 0)))
        dupstar = max(0, min(10, int(prog.get('dupStar', 0) or 0)))
    except Exception:
        bt = aw = star = dupstar = 0
    mult = prog_mult(prog)
    if mult != 1:
        for k in core.SIX:
            u.stats[k] *= mult
    # 装备词条：随机词条直接叠加到 perm
    affixes = prog.get('affixes') or {}
    if isinstance(affixes, dict):
        for arr in affixes.values():
            for a in (arr or []):
                if not isinstance(a, dict):
                    continue
                k = a.get('k')
                if k in PERM_KEYS:
                    try:
                        u.perm[k] += float(a.get('value') or 0)
                    except (TypeError, ValueError):
                        pass
    # 套装：2 件属性、4 件特殊机制
    eset = EQUIP_SETS.get(prog.get('equipSet'))
    pieces = sum(1 for x in levels if x > 0)
    if eset:
        if pieces >= 2:
            for k, v in eset['two'].items():
                if k in PERM_KEYS:
                    u.perm[k] += v
        if pieces >= 4:
            apply_bond(u, {'effect': eset['four']})
    # 觉醒分支
    br = BRANCHES.get(prog.get('branch'))
    if br:
        for k, v in br.get('perm', {}).items():
            if k in PERM_KEYS:
                u.perm[k] += v
        apply_bond(u, {'effect': br.get('special')})
        if br.get('rage'):
            u.round_start_rage = max(u.round_start_rage or 0, br['rage'])
    sb = prog.get('skillBook')
    if isinstance(sb, dict) and sb.get('desc'):
        u.apply_extra_skill(sb['desc'])
    tb = prog.get('tacticBook')
    if isinstance(tb, dict):
        if tb.get('skill'):
            # 武将专属战法书：装备后替换该武将的战法
            sk_name = tb.get('name') or tb.get('strat') or '战法'
            src = _SKILL_INDEX.get(sk_name) or {}
            base = dict(u.skills.get('战法') or u.skills.get('奇谋') or {})
            base.update({
                'name': sk_name,
                'type': '战法',
                'main': tb.get('main') or src.get('main') or base.get('main') or '武勇',
                'sub': tb.get('sub') or src.get('sub') or base.get('sub') or '机变',
                'mult': tb.get('mult') or src.get('mult'),
                'desc': tb.get('desc') or src.get('desc') or '',
                'cd': tb.get('cd') or src.get('cd') or 0,
            })
            u.skills['战法'] = base
        elif tb.get('strat'):
            apply_stratagem(u, tb['strat'], tb.get('tier', 1))
    eff = ARTIFACT_EFFECTS.get(prog.get('artifact'))
    if eff:
        try:
            alv = max(0, min(5, int(prog.get('artifactLv', 0) or 0)))
        except Exception:
            alv = 0
        scale = 1 + 0.30 * alv
        for k, val in (eff.get('stats') or {}).items():
            u.perm[k] += val * scale
        apply_bond(u, {'effect': eff.get('special')})
        if alv >= 3:
            u.perm['dr'] += 0.03
        if alv >= 5:
            u.perm['atk'] += 0.05
    # 章节秘宝（装备位）：固定属性 + 附加机制
    rel = prog.get('relic')
    if isinstance(rel, dict):
        for k, val in (rel.get('stats') or {}).items():
            if k in PERM_KEYS:
                u.perm[k] += float(val)
        apply_special(u, rel.get('special'))
    # 将星印记：可叠加的永久增幅；3 枚共鸣 +5%，5 枚再 +4%
    sigs = [s for s in (prog.get('sigils') or []) if isinstance(s, dict)]
    for sg in sigs:
        for k, val in (sg.get('stats') or {}).items():
            if k in PERM_KEYS:
                u.perm[k] += float(val)
        apply_special(u, sg.get('special'))
    if len(sigs) >= 3:
        for k in ('atk', 'dr', 'hp'):
            u.perm[k] += 0.05
    if len(sigs) >= 5:
        for k in ('atk', 'dr', 'hp'):
            u.perm[k] += 0.04
    u._finalize()


AUTO_TABLE = [(1, 0.82), (100, 0.95), (200, 1.05), (300, 1.15),
              (400, 1.24), (500, 1.33), (620, 1.42), (700, 1.50)]
# 属性倍率的换算指数：实测"属性 ×1 时战力约 ×2.3"，所以用 1/2.3 ≈ 0.43 反解属性倍率。
AUTO_EXP = 0.43
# 全局战斗节奏：双方兵力一起放大，把"3~4 回合互秒"拉长到 7~9 回合，
# 让技能循环、控制、治疗护盾真的有机会跑起来。只放大兵力，不改任何伤害公式。
BATTLE_HP_PACE = 1.75


def auto_target(cfg, stage=None):
    """把关卡号映射成敌方目标战力倍数（线性插值；无关卡号时用敌将等级反推）。"""
    try:
        gid = float(stage or 0)
    except Exception:
        gid = 0.0
    if gid <= 0:
        try:
            lv = float((cfg or {}).get('level') or 1)
        except Exception:
            lv = 1.0
        gid = 1 + (lv - 1) * 699.0 / 99.0
    tbl = AUTO_TABLE
    if gid <= tbl[0][0]:
        return tbl[0][1]
    for (g0, v0), (g1, v1) in zip(tbl, tbl[1:]):
        if gid <= g1:
            k = (gid - g0) / float(max(1, g1 - g0))
            return v0 + (v1 - v0) * k
    return tbl[-1][1]


def prepare_enemy_cfg(cfg, stage=None, target=None, exp=None):
    """给敌方配置挂上难度倍率与随机技能/战法书参数（服务端与静态版共用一份口径）。"""
    out = dict(cfg or {})
    if not out:
        return out
    out['auto_scale'] = True
    out['auto_target'] = float(target if target is not None else auto_target(out, stage))
    out['auto_exp'] = float(exp if exp is not None else AUTO_EXP)
    out['enemy_random_books'] = True
    if stage is not None:
        out['stage'] = stage
    return out


def _enemy_random_progress(team_b, stage, skills):
    """给敌军每名武将按 (关卡, 姓名) 确定性匹配一本随机技能书 + 一本随机战法书。"""
    sk_pool, tk_pool = [], []
    seen_s, seen_t = set(), set()
    for _n, by_type in (skills or {}).items():
        for typ, sk in (by_type or {}).items():
            if not isinstance(sk, dict):
                continue
            nm = sk.get('name')
            desc = sk.get('desc') or ''
            if not nm or not desc:
                continue
            if typ in ('被动', '特色') and nm not in seen_s:
                seen_s.add(nm)
                sk_pool.append((nm, desc))
            elif typ == '战法' and nm not in seen_t:
                seen_t.add(nm)
                tk_pool.append(dict(sk))
    if not sk_pool and not tk_pool:
        return {}
    out = {}
    base = str(stage if stage is not None else 0)
    for n in list(dict.fromkeys(team_b or [])):
        rng = random.Random(f'{base}|{n}')
        prog = {}
        if sk_pool:
            _nm, desc = sk_pool[rng.randrange(len(sk_pool))]
            prog['skillBook'] = {'desc': desc}
        if tk_pool:
            t = tk_pool[rng.randrange(len(tk_pool))]
            prog['tacticBook'] = {
                'skill': 1, 'name': t.get('name'), 'desc': t.get('desc') or '',
                'main': t.get('main'), 'sub': t.get('sub'),
                'mult': t.get('mult'), 'cd': t.get('cd'),
            }
        out[n] = prog
    return out


def _unit_strength(u):
    """单个单位的"实战强度"—— 直接照着伤害公式与减伤公式算，而不是拿裸属性猜。

    伤害 ≈ 攻击 × (1 + 主属性×0.0065 + 副属性×0.0026)
    有效兵力 ≈ 兵力 / (1 - 减伤)
    两者相乘 ≈ 一个单位在互相站桩时的"能打能扛"总量，TTK 对称。
    """
    try:
        wu = u.stat('武勇')
        zh = u.stat('智谋')
        tong = u.stat('威仪')
    except Exception:
        wu = u.stats.get('武勇', 1) or 1
        zh = u.stats.get('智谋', 1) or 1
        tong = u.stats.get('威仪', 1) or 1
    main, sub = (wu, zh) if wu >= zh else (zh, wu)
    dmg = main * (1 + 0.0065 * main + 0.0026 * sub)
    dr = min(0.85, 0.15 + 0.005 * tong)
    hp = max(1.0, float(getattr(u, 'max_hp', 1) or 1))
    # 出手频率与暴击：机变决定读条（100+机变×0.8），天命决定暴击率（5%+天命×0.4%）
    try:
        ji = u.stat('机变')
        ming = u.stat('天命')
    except Exception:
        ji = u.stats.get('机变', 1) or 1
        ming = u.stats.get('天命', 1) or 1
    spd = (100 + ji * 0.8) / 100.0
    crit = 1.0 + 0.5 * min(0.6, 0.05 + 0.004 * ming)
    return max(1.0, dmg * hp / max(0.15, 1.0 - dr) * (spd ** 0.8) * crit)


def _unit_power(units):
    """单队综合战力 = Σ 实战强度（伤害口径 × 有效兵力口径）。"""
    return sum(_unit_strength(u) for u in units)


def _build_side(names, side, cfg, rec, skills, talents):
    """按给定配置造一队（含等级/突破/觉醒/装备与威压 mul）。"""
    core.LEVEL, core.BT, core.AW, core.EQUIP = cfg['level'], cfg['bt'], cfg['aw'], cfg['equip']
    core.MUL = float(cfg.get('mul') or 1.0)
    out = []
    for n in names:
        u = core.Unit(rec[n], skills[n], talents[n])
        u.side = side
        out.append(u)
    core.assign_rows(out)
    core.MUL = 1.0
    return out


def create_battle(team_a, team_b, seed=1, level=1, bt=0, aw=0, equip=0,
                  config_a=None, config_b=None, progress_a=None, progress_b=None,
                  buffs_a=None, buffs_b=None, bonds_a=None, bonds_b=None,
                  formation_a=None, combos_a=None, data_path=None):
    """创建一场未结算的战斗，供手动/单步会话使用。"""
    ca = {'level': level, 'bt': bt, 'aw': aw, 'equip': equip}
    if config_a:
        ca.update(config_a)
    cb = dict(ca)
    if config_b:
        cb.update(config_b)
    records, skills, talents, _ = load_game_data(data_path)
    rec = {r['姓名']: r for r in records}
    units = []
    for names, side, cfg in ((team_a, 0, ca), (team_b, 1, cb)):
        core.LEVEL, core.BT, core.AW, core.EQUIP = cfg['level'], cfg['bt'], cfg['aw'], cfg['equip']
        core.MUL = float(cfg.get('mul') or 1.0)
        for n in names:
            u = core.Unit(rec[n], skills[n], talents[n])
            u.side = side
            units.append(u)
        core.assign_rows([u for u in units if u.side == side])
    core.MUL = 1.0
    if progress_a:
        for u in units:
            if u.side == 0 and u.name in progress_a:
                _apply_progress(u, progress_a[u.name])
    if progress_b:
        for u in units:
            if u.side == 1 and u.name in progress_b:
                _apply_progress(u, progress_b[u.name])
    # 敌军随机技能书 + 战法书（按关卡/姓名固定，可复现）
    if cb.get('auto_scale') and cb.get('enemy_random_books'):
        try:
            erp = _enemy_random_progress(team_b, cb.get('stage'), skills)
            for u in units:
                if u.side == 1 and u.name in erp:
                    _apply_progress(u, erp[u.name])
        except Exception:
            pass
    # 难度配平：auto_target 就是敌方六维的属性倍率（由服务端按关卡曲线 × 玩家练度系数算出）。
    # 直接缩放六维而不是只加 perm.hp/perm.atk：统御同时影响兵力与减伤、天命影响暴击、
    # 机变影响速度，只拉血攻会让高练度队用控制/续航把战斗拖成站桩，难度曲线失效。
    if cb.get('auto_scale'):
        try:
            mult = float(cb.get('auto_target') or 1.0)
            mult = max(0.05, min(20.0, mult))
            if abs(mult - 1.0) > 0.005:
                for u in units:
                    if u.side != 1:
                        continue
                    for k in core.SIX:
                        u.stats[k] *= mult
                    try:
                        u._finalize()
                    except Exception:
                        pass
        except Exception:
            pass
    if buffs_a:
        for u in units:
            if u.side == 0:
                _apply_buffs(u, buffs_a)
    if buffs_b:
        for u in units:
            if u.side == 1:
                _apply_buffs(u, buffs_b)
    if bonds_a:
        for u in units:
            if u.side == 0:
                _apply_bonds(u, bonds_a)
                u._finalize()
    if bonds_b:
        for u in units:
            if u.side == 1:
                _apply_bonds(u, bonds_b)
                u._finalize()
    if formation_a:
        _apply_formation([u for u in units if u.side == 0 and not u.is_summon], formation_a)
    # 全局节奏：双方兵力一起放大（只放大兵力，不动任何伤害公式）。
    # 走 perm['hp']，因为 Battle.__init__ 会用 _finalize 重算兵力，直接改 max_hp 会被算回去。
    if BATTLE_HP_PACE and abs(BATTLE_HP_PACE - 1.0) > 0.001:
        for u in units:
            u.perm['hp'] = u.perm.get('hp', 0.0) + (BATTLE_HP_PACE - 1.0)
    bt = core.Battle(units, seed=seed)
    bt.combos_a = list(combos_a or [])
    return bt


def run_battle(team_a, team_b, seed=1, level=1, bt=0, aw=0, equip=0,
               config_a=None, config_b=None, progress_a=None, progress_b=None,
               buffs_a=None, buffs_b=None, bonds_a=None, bonds_b=None,
               formation_a=None, combos_a=None, data_path=None):
    """跑完一场战斗，返回胜方/回合/事件流。双方可分别配置等级/突破/觉醒/装备。"""
    bt_obj = create_battle(team_a, team_b, seed=seed, level=level, bt=bt, aw=aw,
                           equip=equip, config_a=config_a, config_b=config_b,
                           progress_a=progress_a, progress_b=progress_b,
                           buffs_a=buffs_a, buffs_b=buffs_b,
                           bonds_a=bonds_a, bonds_b=bonds_b,
                           formation_a=formation_a,
                           combos_a=combos_a, data_path=data_path)
    state = bt_obj.state_units()
    winner = bt_obj.run()
    return {
        'winner': winner,
        'rounds': bt_obj.round,
        'timeout': bt_obj.timeout,
        'units': state,
        'events': bt_obj.events,
    }


def compile_game_data(out_path, data_path=None):
    """把 xlsx 编译成游戏客户端可直接读的 JSON（单位/技能/天赋/羁绊）。"""
    records, skills, talents, bonds = load_game_data(data_path)
    units = {}
    for r in records:
        n = r['姓名']
        units[n] = {
            'name': n, 'faction': r['阵营'], 'rarity': r['稀有度'],
            'role': r['定位'], 'troop': r['兵种'], 'design': r['设计层级'],
            'unlock': r.get('解锁路径', ''),
            'stats': {k: r[k] for k in core.SIX},
            'growth': {k: r[k + '成长'] for k in core.SIX},
            'skills': {t: dict(sk, effect=core.parse_effect(sk)) for t, sk in skills[n].items()},
            'talents': talents[n],
        }
    bond_rows = []
    wb = core.openpyxl.load_workbook(data_path or core.DEFAULT_DATA, read_only=True)
    for row in list(wb['羁绊'].iter_rows(values_only=True))[1:]:
        seq, a, b, name, eff, note = row
        bond_rows.append({'a': a, 'b': b, 'name': name, 'effect': eff, 'note': note})
    data = {
        'version': 1,
        'config': {
            'max_rounds': core.MAX_ROUNDS,
            'hp_formula': '(统御*15+900)×(1+0.007×(等级-1))',
            'level': core.LEVEL, 'bt': core.BT, 'aw': core.AW, 'equip': core.EQUIP,
            'damage': '攻击×基础倍率×(1+一级主属性×0.0065+一级副属性×0.0026)×增伤×(1-减伤)×暴击',
            'rage': '初始20，普攻命中+40，受击+20，满100释放战法',
            'speed': '100+机变×0.8',
        },
        'units': units,
        'bonds': bond_rows,
    }
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return data


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('compile')
    c.add_argument('--out', required=True)
    c.add_argument('--data', default=None)
    b = sub.add_parser('battle')
    b.add_argument('a')
    b.add_argument('b')
    b.add_argument('--seed', type=int, default=1)
    args = ap.parse_args()
    if args.cmd == 'compile':
        compile_game_data(args.out, args.data)
        print('written', args.out)
    elif args.cmd == 'battle':
        r = run_battle(args.a.split(','), args.b.split(','), seed=args.seed)
        print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
