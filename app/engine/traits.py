# -*- coding: utf-8 -*-
"""人物特性引擎（2026-12-12）

每个武将的被动/特色/战法/奇谋不再是“多少伤害 + 附带什么效果”的句式，
而是一条只属于他的规则：有代价、有随机、有取舍，由本文件里的代码真正执行。

数据侧（见 traits_data1.py / traits_data2.py）每个条目形如：

    T('刘封', '被动', '勇而刚', '攻击+18%；受到的伤害+15%；……',
      start=..., round=..., taken=..., dealt=..., kill=..., death=...,
      ally_death=..., healed=..., turn=..., cast=...)

钩子（第一个参数永远是 battle，第二个是该武将）：
    start(b,u)            开战时（选伙伴、押注、立誓）
    round(b,u)            每回合开始
    turn(b,u)             该武将行动前
    taken(b,u,src,dmg)    受到攻击之后
    dealt(b,u,dst)        对敌人造成伤害之后
    kill(b,u,dst)         击杀敌人之后
    death(b,u)            自身阵亡时
    ally_death(b,u,dead)  友军阵亡时
    healed(b,u,src,amt)   被治疗之后
    cast(b,u,sk[,power])  主动技，三种写法：
                          {'full': f}            整个技能自己实现
                          {'base': 文本, 'post': f}  文本交给原引擎结算，再追加 f
                          {'base': 文本}             只是把“给引擎看的那部分”和玩家看到的文案分开
    predmg(b,u,dst,sk)     出手造成伤害之前，返回倍率修正（如“对骑兵伤害+50%”返回 1.5）
    ally_hit(b,u,dst,src)  友军受击之后（dst 的 tr['last_dmg'] 是这次掉的兵力）
    ally_dealt(b,u,src,dst) / ally_kill(b,u,src,dst) / foe_hit(b,u,dst,src,dmg) / foe_death(b,u,src,dst)
"""
import sys

REG = {}          # (武将, 技能位) -> {'name':..., 'desc':..., 钩子...}
SIX = ['武勇', '智谋', '统御', '机变', '威仪', '天命']
REPORTED = set()
CORE = None


def T(unit, slot, name, desc, **hooks):
    REG[(unit, slot)] = dict(name=name, desc=desc, **hooks)


# ---------------------------------------------------------------- 取数
def st(u):
    s = getattr(u, 'tr', None)
    if s is None:
        s = {}
        u.tr = s
    return s


def once(u, key):
    if st(u).get(key):
        return False
    st(u)[key] = True
    return True


def team(b, u):
    """同队存活的真人武将（不含召唤物），含自己。"""
    return [x for x in b.units if x.alive and x.side == u.side and not x.is_summon]


def mates(b, u):
    return [x for x in team(b, u) if x is not u]


def foes(b, u):
    return [x for x in b.units if x.alive and x.side != u.side]


def hpr(x):
    return x.hp / max(1, x.max_hp)


def low(ls):
    return min(ls, key=hpr) if ls else None


def high(ls):
    return max(ls, key=hpr) if ls else None


def pick(b, ls):
    return b.rng.choice(ls) if ls else None


def rg(b, p):
    return b.rng.random() < p


def named(b, u, *names):
    return [x for x in b.units if x.name in names and not x.is_summon]


def has(b, u, name, alive_only=True):
    return any(x.name == name and (x.alive or not alive_only) and not x.is_summon for x in b.units)


# ---------------------------------------------------------------- 改数值
def P(u, key, v):
    """永久属性：atk / dr / crit / crit_dmg / speed / dodge / hp / strategy_dmg /
    effect_hit / lifesteal / heal / resist / pen"""
    u.perm[key] += v


def ALL(u, v):
    for k in SIX:
        u.perm['stat_' + k] += v


def ramp(u, key, per, cap, stat='atk'):
    """叠一层，没到上限就加数值；返回是否加成。"""
    n = st(u).get(key, 0) + 1
    st(u)[key] = n
    if (n - 1) * abs(per) < abs(cap) - 1e-9:
        P(u, stat, per)
        return True
    return False


def n(u, key):
    return st(u).get(key, 0)


_LABEL = {'atk': '攻击', 'dr': '减伤', 'crit': '暴击率', 'crit_dmg': '暴击伤害', 'speed': '速度',
          'effect_hit': '效果命中', 'strategy': '策略伤害', 'dodge': '闪避', 'heal': '治疗效果',
          'hp': '兵力上限'}


def bf(b, u, t, stat, val, turns=2):
    t.add_buff(stat, val, turns, src=u)
    b.ev('buff', src=u.name, src_side=u.side, dst=t.name, dst_side=t.side,
         stat=_LABEL.get(stat, stat), amount=int(round(val * 100)), turns=turns)


def rage(u, v):
    before = u.rage
    u.rage = max(0.0, min(100.0, u.rage + v))
    return u.rage - before


def extra(u):
    u.extra_action = True


# ---------------------------------------------------------------- 战斗动作
def SK(name, strategy=False, typ='奇谋'):
    return {'name': name, 'type': typ, 'main': '智谋' if strategy else '武勇', 'sub': '机变',
            'mult': '—', 'desc': '策略伤害' if strategy else '', 'cd': 0}


def hit(b, s, t, mult, name='特性', strategy=False):
    if s.alive and t is not None and t.alive:
        b.deal_damage(s, t, SK(name, strategy), mult)


def flat(b, s, t, amount, name='特性'):
    if s.alive and t is not None and t.alive and amount > 0:
        b.flat_damage(s, t, int(amount), SK(name))


def heal(b, s, t, pct, name='特性'):
    if t is not None and t.alive:
        b.heal(s, t, pct=pct, skill=name)


def shield(b, s, t, coef, name='特性'):
    if t is not None and t.alive:
        add = s.stat('威仪') * coef
        t.shield += add
        b.ev('shield', src=s.name, src_side=s.side, dst=t.name, dst_side=t.side,
             amount=int(add), skill=name)


def summon(b, u, count, coef, turns, label=None):
    """召唤；label 给召唤物起名（如“骷髅兵”），否则沿用引擎默认名。"""
    before = set(id(x) for x in b.units)
    b.summon(u, (count, coef, turns))
    if label:
        k = 0
        for x in b.units:
            if id(x) not in before:
                k += 1
                x.name = f'{u.name}的{label}{k if k > 1 else ""}'


def ctrl(b, s, t, kind, turns=1, sure=False):
    """施加控制，走抗性判定；返回是否生效。"""
    if t is None or not t.alive or t.immune_control or kind in t.control_immune_extra:
        return False
    if t.immune_control_once:
        t.immune_control_once = False
        b.ev('immune_control', unit=t.name, side=t.side)
        return False
    resist = t.control_resist_value() + sum(a.team_effect_resist for a in b.units
                                            if a.alive and a.side == t.side)
    if not sure and b.rng.random() > max(0.0, s.effect_hit() - resist):
        return False
    dur = max(1, turns + s.control_dur_plus - t.control_dur_reduce)
    t.status[kind] = max(t.status.get(kind, 0), dur)
    if kind == '嘲讽':
        t.taunt_source = s
    return True


def dot(b, s, t, kind, stacks=1, turns=2):
    if t is None or not t.alive:
        return
    old = t.dots.get(kind)
    t.dots[kind] = {'stacks': (old['stacks'] if old else 0) + stacks, 'turns': turns, 'src': s,
                    'crit': False, 'burn': 0.0, 'lei_dr': 0.0}


def say(b, u, text, dst=None):
    """战斗日志里飘一条“某某：特性说明”，让玩家看得懂刚才发生了什么。"""
    kw = {'unit': u.name, 'side': u.side, 'text': text}
    if dst is not None:
        kw.update(dst=dst.name, dst_side=dst.side)
    b.ev('trait', **kw)


def partner(b, u):
    """开场与随机一名队友结为伙伴，返回伙伴（没有队友则为 None）。"""
    p = pick(b, mates(b, u))
    st(u)['伙伴'] = p
    if p:
        say(b, u, f'与{p.name}结为伙伴')
    return p


def partner_gone(u):
    p = st(u).get('伙伴')
    return p is not None and not p.alive


def tg(b, u, kind='enemy_single'):
    """按引擎的选人规则（嘲讽/站位/不可选中等）取目标。"""
    return (b.targets(u, (kind, 0)) or [None])[0]


def front(b, u):
    return [x for x in foes(b, u) if x.row == 'front'] or foes(b, u)


def back(b, u):
    return [x for x in foes(b, u) if x.row == 'back'] or foes(b, u)


def delta(u, key, stat, val, cnt):
    """随某个数量变化而增减的属性（如“敌方每多一人攻击+X%”）。"""
    k = st(u)
    new = val * cnt
    old = k.get(key + stat, 0.0)
    if abs(new - old) > 1e-9:
        P(u, stat, new - old)
        k[key + stat] = new


CTRL_KINDS = ('眩晕', '沉默', '恐惧', '魅惑', '混乱', '嘲讽')


def drop_control(b, u):
    """解除自身一个控制，返回是否解掉。"""
    for k in CTRL_KINDS:
        if u.status.get(k):
            del u.status[k]
            return True
    return False


def drop_debuff(a):
    """清掉一个负面（数值减益或虚弱/禁疗），返回是否清掉。"""
    for i, b in enumerate(a.buffs):
        if b['value'] < 0:
            a.buffs.pop(i)
            return True
    for k in ('虚弱', '禁疗'):
        if a.status.get(k):
            del a.status[k]
            return True
    return False


# ---------------------------------------------------------------- 接入引擎
def _err(b, u, slot, hook, e):
    key = (u.name, slot, hook)
    if key not in REPORTED:
        REPORTED.add(key)
        print(f'[traits] {u.name} {slot} {hook} 出错: {e!r}', file=sys.stderr)
    try:
        b.trait_errors.append(f'{u.name}.{slot}.{hook}: {e!r}')
    except Exception:
        pass


def _get(u, slot, hook):
    tr = REG.get((u.name, slot))
    if tr and tr.get(hook) and (u.skills.get(slot) or {}).get('name') == tr['name']:
        return tr[hook]
    return None


def _fire_side(self, side, hook, *a):
    """让某一侧所有带该钩子的武将都收到一次通知（友军受击 / 友军出手 / 敌人受击）。"""
    for x in getattr(self, '_tr_side' + str(side), ()):
        if x.alive:
            fire(self, x, hook, *a)


def fire(b, u, hook, *a):
    if not u.alive and hook not in ('death', 'ally_death'):
        return
    for slot in ('被动', '特色', '奇谋', '战法'):
        f = _get(u, slot, hook)
        if f:
            try:
                f(b, u, *a)
            except Exception as e:
                _err(b, u, slot, hook, e)

HOOK_SLOTS = ('被动', '特色', '奇谋', '战法')


def _pre(b, src, dst, sk):
    """出手前修正倍率：武将自己的 predmg 钩子（可返回倍率）。"""
    m = 1.0
    if src.is_summon:
        return m
    for slot in HOOK_SLOTS:
        f = _get(src, slot, 'predmg')
        if f:
            try:
                r = f(b, src, dst, sk)
                if r:
                    m *= r
            except Exception as e:
                _err(b, src, slot, 'predmg', e)
    return m


def mark(b, dst, mult, rounds=2):
    """给某人挂“受到我方伤害±X%”的印记。"""
    if dst is not None:
        b.__dict__.setdefault('_tr_mark', {})[id(dst)] = (mult, b.round + rounds - 1)


def install():
    global CORE
    try:
        from . import core as CORE
    except ImportError:
        import core as CORE
    B, U = CORE.Battle, CORE.Unit

    o_pt, o_start, o_end, o_turn = U._parse_talents, B._start, B.end_round, B.take_turn
    o_cast, o_dd, o_kill, o_heal, o_ukill = B.cast, B.deal_damage, B.on_kill, B.heal, B._kill

    def _parse_talents(self):
        # 特性技能的文案由本引擎执行，不再让句式解析器重复吃一遍数值
        saved = {}
        for slot in ('被动', '特色'):
            sk = self.skills.get(slot)
            if sk and (self.name, slot) in REG:
                saved[slot] = sk['desc']
                sk['desc'] = ''
        try:
            o_pt(self)
        finally:
            for slot, d in saved.items():
                self.skills[slot]['desc'] = d

    def _fire_side(self, side, hook, *a):
        """让某一侧所有带该钩子的武将都收到一次通知（友军受击 / 友军出手 / 敌人受击）。"""
        for x in getattr(self, '_tr_side' + str(side), ()):
            if x.alive:
                fire(self, x, hook, *a)

    def _start(self):
        for u in self.units:
            u.tr = {}
        r = o_start(self)
        for side in (0, 1):
            setattr(self, '_tr_side' + str(side),
                    [x for x in self.units if x.side == side and not x.is_summon
                     and any((x.name, s) in REG for s in ('被动', '特色'))])
        for u in list(self.units):
            if u.alive:
                fire(self, u, 'start')
        return r

    def end_round(self):
        r = o_end(self)
        if not self.done:
            for u in list(self.units):
                if u.alive:
                    fire(self, u, 'round')
        return r

    def take_turn(self, u, skill_type=None):
        if u.alive:
            fire(self, u, 'turn')
        r = o_turn(self, u, skill_type)
        if u.alive and not self.done:
            fire(self, u, 'after')
        return r

    def cast(self, u, sk, power=1.0):
        tr = REG.get((u.name, sk.get('type')))
        c = tr.get('cast') if tr and (u.skills.get(sk.get('type')) or {}).get('name') == tr['name'] else None
        after_foe = sk.get('type') == '战法'
        if not c:
            r = o_cast(self, u, sk, power)
            if after_foe and not self.done:
                _fire_side(self, 1 - u.side, 'foe_cast', u, sk)
            return r
        try:
            if c.get('full'):
                r = c['full'](self, u, sk, power)
            else:
                r = None
                if c.get('base'):
                    sk2 = dict(sk)
                    sk2['desc'] = c['base']
                    sk2['mult'] = c.get('mult', '—')
                    o_cast(self, u, sk2, power)
                else:
                    o_cast(self, u, sk, power)
                if c.get('post'):
                    c['post'](self, u, sk)
            if after_foe and not self.done:
                _fire_side(self, 1 - u.side, 'foe_cast', u, sk)
            return r
        except Exception as e:
            _err(self, u, sk.get('type'), 'cast', e)
        return None

    def deal_damage(self, src, dst, sk, mult, is_basic=False, depth=0, chain=True):
        d0 = dst.hp + dst.shield
        alive0 = dst.alive
        if depth == 0 and not dst.is_summon:
            m = _pre(self, src, dst, sk)
            mk = getattr(self, '_tr_mark', {}).get(id(dst))
            if mk and mk[1] >= self.round:
                m *= mk[0]
            if m != 1.0:
                mult = mult * m
        r = o_dd(self, src, dst, sk, mult, is_basic, depth, chain)
        if getattr(self, '_trd', 0) < 2 and not self.done:
            self._trd = getattr(self, '_trd', 0) + 1
            try:
                if alive0 and dst.alive:
                    st(dst)['last_dmg'] = max(0.0, d0 - dst.hp - dst.shield)
                    fire(self, dst, 'taken', src, st(dst)['last_dmg'])
                if src.alive and dst is not src:
                    fire(self, src, 'dealt', dst)
                if not dst.is_summon:
                    _fire_side(self, dst.side, 'ally_hit', dst, src)
                if not src.is_summon:
                    dmg = max(0.0, d0 - dst.hp - dst.shield) if alive0 else 0.0
                    _fire_side(self, src.side, 'ally_dealt', src, dst)
                    _fire_side(self, src.side, 'foe_hit', dst, src, dmg)
            finally:
                self._trd -= 1
        return r

    def on_kill(self, src, dst):
        r = o_kill(self, src, dst)
        if src.alive and not dst.alive:
            fire(self, src, 'kill', dst)
            if not src.is_summon:
                _fire_side(self, src.side, 'ally_kill', src, dst)
                _fire_side(self, 1 - src.side, 'foe_death', src, dst)
        return r

    def heal(self, src, tgt, pct=None, flat=None, skill=''):
        h0 = tgt.hp
        r = o_heal(self, src, tgt, pct, flat, skill)
        if tgt.alive and tgt.hp > h0:
            fire(self, tgt, 'healed', src, tgt.hp - h0)
        return r

    def _kill(self, u, killer, depth):
        alive0 = u.alive
        r = o_ukill(self, u, killer, depth)
        if alive0 and not u.alive and not self.done:
            fire(self, u, 'death')
            for x in list(self.units):
                if x.alive and x.side == u.side and not x.is_summon:
                    fire(self, x, 'ally_death', u)
        return r

    U._parse_talents = _parse_talents
    B._start, B.end_round, B.take_turn = _start, end_round, take_turn
    B.cast, B.deal_damage, B.on_kill, B.heal, B._kill = cast, deal_damage, on_kill, heal, _kill


def entries():
    """导出用：[(武将, 技能位, 技能名, 文案)]"""
    return sorted((k[0], k[1], v['name'], v['desc']) for k, v in REG.items())


def female(x):
    return x.name in CORE.FEMALE


def all_stats(u, v):
    for k in SIX:
        u.perm['stat_' + k] += v


ALL = all_stats


def _load():
    try:
        from . import traits_data1, traits_data2, traits_data3, traits_data4   # noqa: F401
    except ImportError:
        import traits_data1, traits_data2, traits_data3, traits_data4          # noqa: F401


_load()
