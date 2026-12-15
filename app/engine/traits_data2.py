# -*- coding: utf-8 -*-
"""人物特性数据（二）：蜀国。写法见 traits.py 顶部说明。"""
try:
    from .traits import (T, st, once, team, mates, foes, hpr, low, high, pick, rg, named, has,
                         P, ALL, ramp, n, bf, rage, extra, hit, flat, heal, shield, summon,
                         ctrl, dot, say, partner, partner_gone, tg, front, back, delta,
                         drop_control, drop_debuff, female)
except ImportError:
    from traits import (T, st, once, team, mates, foes, hpr, low, high, pick, rg, named, has,
                        P, ALL, ramp, n, bf, rage, extra, hit, flat, heal, shield, summon,
                        ctrl, dot, say, partner, partner_gone, tg, front, back, delta,
                        drop_control, drop_debuff, female)

MAIN = ('眩晕', '沉默', '恐惧', '魅惑', '混乱', '嘲讽')


def _strong(u):
    return [x['value'] for x in u.buffs if x['value'] > 0]


# ---------------------------------------------------------------- 蜀

T('诸葛瞻', '奇谋', '绵竹死战',
  '背水一战：自损当前兵力的20%，对敌方全体造成220%策略伤害；若此后诸葛瞻兵力低于30%，则抱定死志：攻击+40%、暴击率+20%（持续到战斗结束）',
  cast={'full': lambda b, u, sk, p: _zhugezhan(b, u)})


def _zhugezhan(b, u):
    u.hp = max(1, u.hp - int(u.hp * 0.20))
    for e in foes(b, u):
        hit(b, u, e, 2.2, '绵竹死战', strategy=True)
    if hpr(u) < 0.30:
        P(u, 'atk', 0.40)
        P(u, 'crit', 0.20)
        say(b, u, '死志：攻击+40%、暴击率+20%')

T('诸葛瞻', '被动', '临难之节',
  '诸葛瞻阵亡时，我方全体全属性+15%；其子诸葛尚为主复仇：我方攻击最高的武将立即对随机敌人反击一次（150%）',
  death=lambda b, u: _zhugezhan_d(b, u))


def _zhugezhan_d(b, u):
    ts = team(b, u)
    if not ts:
        return
    say(b, u, '临难之节：我方全属性+15%')
    for a in ts:
        ALL(a, 0.15)
    a = max(ts, key=lambda x: x.stat('武勇'))
    e = pick(b, foes(b, u))
    e and hit(b, a, e, 1.5, '诸葛尚复仇')

T('蒋琬', '奇谋', '漕运',
  '本回合不出刀，走水路漕运：我方全体回复10%兵力、怒气+10；若蒋琬活到下一回合，漕运再至，再结算一次；蒋琬阵亡则运输线中断',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('ca', b.round),
                                     [_caoyun(b, u, a) for a in team(b, u)], say(b, u, '漕运启程'))},
  round=lambda b, u: _caoyun2(b, u))


def _caoyun2(b, u):
    if st(u).get('ca') == b.round - 1:
        st(u)['ca'] = None
        for a in team(b, u):
            _caoyun(b, u, a)
        say(b, u, '漕运再至')


def _caoyun(b, u, a):
    heal(b, u, a, 0.10, '漕运')
    rage(a, 10)

T('蒋琬', '被动', '屯田',
  '每回合开始屯田：我方每有一名未被控制的武将，全体回复1.5%兵力（被控制的人不产出）',
  round=lambda b, u: (lambda c: c and [heal(b, u, a, c * 0.015, '屯田') for a in team(b, u)]
                      and say(b, u, f'屯田：{c}人耕作，我方回复{c * 1.5}%兵力'))(
                      sum(1 for a in team(b, u) if not any(a.status.get(k) for k in MAIN))))

T('费祎', '奇谋', '调和众将',
  '费祎从中调和：我方身上的负面达到2个或以上时，为全体各清除1个负面并回复8%兵力；否则把我方全体怒气拉平，并给怒气最低者补到50',
  cast={'full': lambda b, u, sk, p: _feiyi(b, u)})


def _feiyi(b, u):
    ts = team(b, u)
    neg = sum(len([x for x in a.buffs if x['value'] < 0]) + sum(1 for k in ('虚弱', '禁疗') if a.status.get(k))
              for a in ts)
    if neg >= 2:
        for a in ts:
            drop_debuff(a)
            heal(b, u, a, 0.08, '调和')
        say(b, u, '调和：清除负面、回复兵力')
    elif ts:
        avg = sum(a.rage for a in ts) / len(ts)
        for a in ts:
            a.rage = avg
        low(ts).rage = max(low(ts).rage, 50.0)
        say(b, u, '调和：拉平我方怒气')

T('费祎', '被动', '对饮',
  '每回合开始邀随机一名友军对饮：二人各回复6%兵力、各+8怒气；40%概率对方喝醉：其下回合速度-20%，但攻击+15%',
  round=lambda b, u: _duiyin(b, u))


def _duiyin(b, u):
    a = pick(b, team(b, u))
    if not a:
        return
    heal(b, u, u, 0.06, '对饮')
    heal(b, u, a, 0.06, '对饮')
    rage(u, 8)
    rage(a, 8)
    if rg(b, 0.4):
        bf(b, u, a, 'speed', -0.20, 1)
        bf(b, u, a, 'atk', 0.15, 1)
        say(b, u, f'{a.name}喝醉了', a)

T('庞统', '被动', '补计',
  '每当友军对敌人造成伤害，庞统有30%概率为其补一计：对随机敌人追加90%策略伤害；但25%概率施计反噬，庞统自损5%兵力',
  ally_dealt=lambda b, u, s, d: _buji(b, u, s))


def _buji(b, u, s):
    k = st(u)
    if k.get('who') == (id(s), b.round):
        return
    k['who'] = (id(s), b.round)
    if rg(b, 0.30):
        e = pick(b, foes(b, u))
        e and hit(b, u, e, 0.9, '补计', strategy=True)
        if rg(b, 0.25) and u.hp > u.max_hp * 0.08:
            u.hp -= int(u.max_hp * 0.05)
            say(b, u, '施计反噬')

T('邓芝', '奇谋', '使吴',
  '出使江东：70%说动敌方随机一人缔盟，其回复15%兵力、怒气+20，但2回合内攻击-25%；30%被拒，邓芝“来日吴蜀交兵”：对其造成200%伤害并嘲讽1回合',
  cast={'full': lambda b, u, sk, p: _dengzhi(b, u)})


def _dengzhi(b, u):
    e = pick(b, foes(b, u))
    if not e:
        return
    if rg(b, 0.7):
        heal(b, u, e, 0.15, '缔盟')
        rage(e, 20)
        bf(b, u, e, 'atk', -0.25, 2)
        say(b, u, f'与{e.name}缔盟', e)
    else:
        hit(b, u, e, 2.0, '吴蜀交兵')
        e.alive and ctrl(b, u, e, '嘲讽', 1, sure=True)
        say(b, u, f'{e.name}拒绝结盟', e)

T('邓芝', '被动', '戎使',
  '每回合开始出使一次：若敌方攻击最高者兵力高于50%，索取其12点怒气归自己；否则我方兵力最低者回复6%兵力',
  round=lambda b, u: _rongshi(b, u))


def _rongshi(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.stat('武勇'))
    if hpr(e) > 0.5:
        rage(e, -12)
        rage(u, 12)
        say(b, u, f'出使：取{e.name}12点怒气', e)
    else:
        l = low(team(b, u))
        l and heal(b, u, l, 0.06, '戎使')

T('鲍三娘', '奇谋', '双枪合璧',
  '关索在场时夫妻合击：二人各对敌方单体造成160%伤害并使其混乱1回合；关索不在场时孤军奋武：单体260%伤害，自身暴击率+20%（1回合）',
  cast={'full': lambda b, u, sk, p: _baosanniang(b, u)})


def _baosanniang(b, u):
    t = tg(b, u)
    if not t:
        return
    g = named(b, u, '关索')
    if g and g[0].alive:
        hit(b, u, t, 1.6, '双枪合璧')
        t.alive and hit(b, g[0], t, 1.6, '双枪合璧')
        t.alive and ctrl(b, u, t, '混乱', 1, sure=True)
        say(b, u, '夫妻合击')
    else:
        hit(b, u, t, 2.6, '孤军奋武')
        bf(b, u, u, 'crit', 0.20, 1)
        say(b, u, '孤军奋武')

T('鲍三娘', '被动', '连珠',
  '连续命中同一个目标时，30%概率连珠箭追加60%伤害；每连中一次概率+10%，换目标后清零',
  dealt=lambda b, u, t: _lianzhu(b, u, t))


def _lianzhu(b, u, t):
    k = st(u)
    if k.get('last') is not t:
        k['last'] = t
        k['c'] = 0
    k['c'] = k.get('c', 0) + 1
    if t.alive and rg(b, 0.30 + 0.10 * (k['c'] - 1)):
        hit(b, u, t, 0.6, '连珠箭')

T('马良', '奇谋', '马氏五常',
  '召集兄弟助阵，持续3回合：每回合开始我方随机一人获得“白眉之才”（攻击、减伤、速度三选一，+12%）；第3回合若我方无人阵亡，全体怒气+25',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('m', b.round + 2), st(u).__setitem__('md', 0),
                                     say(b, u, '马氏五常，白眉最良'))},
  round=lambda b, u: _wuchang(b, u),
  ally_death=lambda b, u, x: st(u).__setitem__('md', 1))


def _wuchang(b, u):
    m = st(u).get('m', 0)
    if m < b.round:
        return
    a = pick(b, team(b, u))
    if a:
        r = b.rng.randrange(3)
        if r == 0:
            bf(b, u, a, 'atk', 0.12, 1)
            t = '攻击'
        elif r == 1:
            bf(b, u, a, 'dr', 0.12, 1)
            t = '减伤'
        else:
            bf(b, u, a, 'speed', 0.12, 1)
            t = '速度'
        say(b, u, f'白眉之才：{a.name}{t}+12%', a)
    if m == b.round:
        st(u)['m'] = 0
        if not st(u).get('md'):
            for x in team(b, u):
                rage(x, 25)
            say(b, u, '兄弟同心：我方全体怒气+25')

T('马良', '被动', '善谏',
  '友军兵力低于30%且受到攻击时，马良进谏（每场3次）：为其回复10%兵力并获得“谏”（下一次受击减伤+30%）',
  ally_hit=lambda b, u, d, s: _shanjian(b, u, d))


def _shanjian(b, u, d):
    if d is u:
        return
    if st(d).get('jian'):
        del st(d)['jian']
        bf(b, u, d, 'dr', 0.30, 1)
        return
    if hpr(d) < 0.30 and d.alive and n(u, 'j') < 3:
        st(u)['j'] = n(u, 'j') + 1
        st(d)['jian'] = 1
        heal(b, u, d, 0.10, '进谏')
        say(b, u, f'进谏：{d.name}回复10%兵力', d)

T('孟达', '被动', '择主',
  '每回合开始择主而事：70%归顺，随机获得一项好处（攻击+15%／减伤+15%／速度+15%／回复10%兵力）；30%被司马懿奇袭，损失兵力上限8%的兵力，但怒气+30',
  round=lambda b, u: _zhuozhu(b, u))


def _zhuozhu(b, u):
    if rg(b, 0.7):
        r = b.rng.randrange(4)
        if r == 0:
            bf(b, u, u, 'atk', 0.15, 1)
            t = '攻击+15%'
        elif r == 1:
            bf(b, u, u, 'dr', 0.15, 1)
            t = '减伤+15%'
        elif r == 2:
            bf(b, u, u, 'speed', 0.15, 1)
            t = '速度+15%'
        else:
            heal(b, u, u, 0.10, '择主')
            t = '回复10%兵力'
        say(b, u, '择主而事：' + t)
    else:
        u.hp = max(1, u.hp - int(u.max_hp * 0.08))
        rage(u, 30)
        say(b, u, '遭司马懿奇袭，损失兵力，怒气+30')

T('严颜', '奇谋', '断头将军',
  '“但有断头将军，无降将军”：嘲讽敌方全体1回合，自身减伤+40%；期间每受击一次50%概率回砍80%；若嘲讽期间一次也没被攻击，回合开始时获得“义”（攻击+20%，最多3层）',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('ty', b.round), st(u).__setitem__('th', 0),
                                     [ctrl(b, u, e, '嘲讽', 1, sure=True) for e in foes(b, u)],
                                     bf(b, u, u, 'dr', 0.40, 2), say(b, u, '断头不降'))},
  taken=lambda b, u, s, d: (st(u).__setitem__('th', n(u, 'th') + 1),
                            st(u).get('ty') == b.round and rg(b, 0.5) and s.alive
                            and (say(b, u, '老将回砍'), hit(b, u, s, 0.8, '回砍'))),
  round=lambda b, u: (st(u).get('ty') == b.round - 1 and not st(u).get('th')
                      and ramp(u, 'yi', 0.20, 0.60) and say(b, u, '无人敢击：义+1，攻击+20%')))

T('严颜', '被动', '巴郡老将',
  '兵力低于30%时不再受控制；敌方若有张飞，张飞敬其豪壮，每回合开始怒气-8',
  round=lambda b, u: _yanyan(b, u))


def _yanyan(b, u):
    if hpr(u) < 0.30:
        if not st(u).get('bujv'):
            st(u)['bujv'] = 1
            for k in MAIN:
                u.status.pop(k, None)
                u.control_immune_extra.add(k)
            say(b, u, '老当益壮：兵力低于30%，不再受控制')
        else:
            for k in MAIN:
                u.status.pop(k, None)
    z = named(b, u, '张飞')
    if z and z[0].alive:
        rage(z[0], -8)
        say(b, u, '张飞不忍加害：怒气-8', z[0])

T('黄权', '奇谋', '鏖兵夺锐',
  '对敌方怒气最高的武将造成250%策略伤害；目标怒气充足时夺取30点，分给我方怒气最低的两人；不足30点则改为沉默1回合',
  cast={'full': lambda b, u, sk, p: _huangquan(b, u)})


def _huangquan(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.rage)
    hit(b, u, e, 2.5, '鏖兵', strategy=True)
    if e.alive and e.rage >= 30:
        rage(e, -30)
        ms = sorted(team(b, u), key=lambda x: x.rage)[:2]
        for a in ms:
            rage(a, 15)
        say(b, u, f'夺{e.name}30点怒气', e)
    else:
        e.alive and ctrl(b, u, e, '沉默', 1, sure=True)

T('黄权', '被动', '审势',
  '每回合开始审势：我方兵力少于敌方，据险而守，我方全体减伤+8%（1回合）；多于敌方，乘势而进，我方全体攻击+8%（1回合）；两军相当则黄权自己回复8%兵力',
  round=lambda b, u: _shenshi(b, u))


def _shenshi(b, u):
    mine = sum(hpr(x) for x in team(b, u))
    theirs = sum(hpr(x) for x in foes(b, u))
    if abs(mine - theirs) < 0.10 * max(mine, theirs):
        heal(b, u, u, 0.08, '审势')
        say(b, u, '两军相当，黄权按兵不动')
    elif mine < theirs:
        for a in team(b, u):
            bf(b, u, a, 'dr', 0.08, 1)
        say(b, u, '据险而守：我方减伤+8%')
    else:
        for a in team(b, u):
            bf(b, u, a, 'atk', 0.08, 1)
        say(b, u, '乘势而进：我方攻击+8%')

T('关索', '奇谋', '花刀三斩',
  '连斩三刀，每刀70%伤害；每刀35%概率“花”了砍中随机另一人；若三刀都落在同一人身上，追加第四刀“索命”（200%）',
  cast={'full': lambda b, u, sk, p: _guansuo(b, u)})


def _guansuo(b, u):
    t0 = tg(b, u)
    if not t0:
        return
    k = 0
    for _ in range(3):
        t = t0 if (rg(b, 0.65) and t0.alive) else pick(b, foes(b, u))
        if not t:
            return
        hit(b, u, t, 0.7, '花刀')
        k += (t is t0)
    if k == 3 and t0.alive:
        hit(b, u, t0, 2.0, '索命')
        say(b, u, '三刀同落：索命', t0)

T('关索', '被动', '鲍家庄',
  '与鲍三娘同场时，二人各获得攻击+12%、暴击率+10%；其中一人阵亡，另一人悲怒，攻击+30%',
  start=lambda b, u: ((lambda g: g and g[0].alive and (P(u, 'atk', 0.12), P(u, 'crit', 0.10),
                                                       P(g[0], 'atk', 0.12), P(g[0], 'crit', 0.10),
                                                       say(b, u, '夫妻同心', g[0])))(named(b, u, '鲍三娘'))),
  ally_death=lambda b, u, x: (x.name == '鲍三娘' and P(u, 'atk', 0.30) and say(b, u, '丧妻之痛：攻击+30%')))

T('廖化', '被动', '蜀中无大将',
  '每过3个回合，全属性+4%（最多+20%）；每有一名友军阵亡，廖化“先锋顶上”，立即获得一次额外行动，并30%概率回复10%兵力',
  round=lambda b, u: (b.round > 1 and b.round % 3 == 1 and n(u, 'j') < 5
                      and (st(u).__setitem__('j', n(u, 'j') + 1), ALL(u, 0.04), say(b, u, '久经沙场：全属性+4%'))),
  ally_death=lambda b, u, x: (extra(u), rg(b, 0.3) and heal(b, u, u, 0.10, '先锋顶上'),
                              say(b, u, '先锋顶上：再行动一次')))

T('张苞', '奇谋', '喝断长坂',
  '学父据水断桥，一声怒喝：敌方全体50%概率恐惧1回合，否则被震慑攻击-15%（2回合）；关兴在场时声势更壮，概率提升为70%',
  cast={'full': lambda b, u, sk, p: _zhangbao(b, u)})


def _zhangbao(b, u):
    p = 0.7 if has(b, u, '关兴') else 0.5
    for e in foes(b, u):
        if rg(b, p):
            ctrl(b, u, e, '恐惧', 1, sure=True)
        else:
            bf(b, u, e, 'atk', -0.15, 2)
    say(b, u, '喝断长坂')

T('张苞', '被动', '年少气盛',
  '每回合首次出手前掷骰：70%气势如虹，攻击+20%（1回合）；30%轻敌冒进，速度+20%但自身受到的伤害+15%',
  turn=lambda b, u: _nianShao(b, u))


def _nianShao(b, u):
    k = st(u)
    if k.get('q') == b.round:
        return
    k['q'] = b.round
    if rg(b, 0.7):
        bf(b, u, u, 'atk', 0.20, 1)
        say(b, u, '气势如虹：攻击+20%')
    else:
        bf(b, u, u, 'speed', 0.20, 1)
        bf(b, u, u, 'dr', -0.15, 1)
        say(b, u, '轻敌冒进：速度+20%、受伤+15%')

T('李严', '被动', '积粮',
  '每回合开始积1仓粮（最多5仓）；有友军兵力低于35%时开仓，每仓为其回复4%兵力；粮满5仓却无人可救，李严中饱私囊：自己回复10%兵力、攻击+10%',
  round=lambda b, u: _jinliang(b, u))


def _jinliang(b, u):
    k = st(u)
    k['liang'] = min(5, k.get('liang', 0) + 1)
    l = low(mates(b, u))
    if l is not None and hpr(l) < 0.35 and k['liang'] > 0:
        heal(b, u, l, 0.04 * k['liang'], '开仓')
        say(b, u, f'开仓放粮：{l.name}回复{k["liang"] * 4}%兵力', l)
        k['liang'] = 0
    elif k['liang'] >= 5:
        heal(b, u, u, 0.10, '中饱私囊')
        bf(b, u, u, 'atk', 0.10, 1)
        k['liang'] = 0
        say(b, u, '粮仓已满，中饱私囊')

T('马谡', '奇谋', '置之死地而后生',
  '舍水上山：我方全体攻击+40%、怒气+20，但受到的伤害+20%（均2回合）；两回合后若我方无人阵亡，“而后生”：清除代价，全属性+10%；有人阵亡则马谡谢罪，自身沉默2回合',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('sd', b.round + 2), st(u).__setitem__('sdd', 0),
                                     [(bf(b, u, a, 'atk', 0.40, 2), bf(b, u, a, 'dr', -0.20, 2), rage(a, 20)) for a in team(b, u)],
                                     say(b, u, '置之死地而后生'))},
  ally_death=lambda b, u, x: (st(u).get('sd') and st(u).__setitem__('sdd', 1)),
  round=lambda b, u: (st(u).get('sd') == b.round and st(u).__setitem__('sd', None)
                      and ((not st(u).get('sdd') and [ALL(a, 0.10) for a in team(b, u)] and say(b, u, '死地而后生：我方全属性+10%'))
                           or (u.status.__setitem__('沉默', 2), say(b, u, '街亭失守，谢罪：沉默2回合')))))

T('马谡', '被动', '言过其实',
  '每回合开始论战：80%说得头头是道，随机友军效果命中+10%；20%被看穿“言过其实”，马谡攻击-15%（1回合），但我方怒气最低者得到15怒气',
  round=lambda b, u: _yanguo(b, u))


def _yanguo(b, u):
    if rg(b, 0.8):
        a = pick(b, team(b, u))
        if a:
            bf(b, u, a, 'effect_hit', 0.10, 1)
            say(b, u, '论战', a)
    else:
        bf(b, u, u, 'atk', -0.15, 1)
        ts = team(b, u)
        if ts:
            rage(min(ts, key=lambda x: x.rage), 15)
        say(b, u, '言过其实：攻击-15%')

T('关兴', '奇谋', '报父仇',
  '对敌方单体造成300%物理伤害；目标为吴国武将时伤害+80%且必定暴击',
  cast={'full': lambda b, u, sk, p: _baochou(b, u)})


def _baochou(b, u):
    t = tg(b, u)
    if not t:
        return
    wu = t.faction == '吴'
    if wu:
        u.forced_crit = 1
    hit(b, u, t, 3.0 * (1.8 if wu else 1.0), '报父仇')
    u.forced_crit = 0
    say(b, u, '父仇不共戴天' if wu else '报父仇', t)

T('关兴', '被动', '虎子',
  '击中兵力低于50%的敌人时30%概率追击60%；若关羽在场则追击翻倍为120%并回复自身5%兵力',
  dealt=lambda b, u, t: (t.alive and hpr(t) < 0.5 and rg(b, 0.30)
                         and (has(b, u, '关羽') and (hit(b, u, t, 1.2, '青龙余威'), heal(b, u, u, 0.05, '青龙余威'))
                              or hit(b, u, t, 0.6, '虎子追击'))))

T('马岱', '被动', '快刀',
  '击中怒气高于80的敌人时追加自身武勇×50%的一刀，并夺取其20点怒气',
  dealt=lambda b, u, t: (t.alive and t.rage >= 80
                         and (flat(b, u, t, u.stat('武勇') * 0.5, '快刀'), rage(t, -20), rage(u, 20),
                              say(b, u, '快刀斩将，夺20怒气', t))))

T('马云禄', '奇谋', '梨花连刺',
  '连刺5枪，每枪50%伤害且随机选目标；对同一人每多刺中一枪，伤害+30%；男性敌人被刺满3枪会羞恼混乱1回合',
  cast={'full': lambda b, u, sk, p: _lihua(b, u)})


def _lihua(b, u):
    cnt = {}
    for _ in range(5):
        t = pick(b, foes(b, u))
        if not t:
            return
        c = cnt.get(t, 0)
        hit(b, u, t, 0.5 * (1 + 0.3 * c), '梨花枪')
        cnt[t] = c + 1
        if cnt[t] >= 3 and t.alive and not female(t):
            ctrl(b, u, t, '混乱', 1, sure=True)
            say(b, u, f'{t.name}羞恼成怒', t)

T('马云禄', '被动', '并骑',
  '每回合开始与随机一名友军并骑：其速度、闪避各+12%（1回合），骑兵改为攻击+15%；她受击时若并骑者还在，50%概率被其掩护，回复本次伤害一半的兵力',
  round=lambda b, u: ((lambda a: a is not None and (
      st(u).__setitem__('b', a), (bf(b, u, a, 'atk', 0.15, 1) if a.troop == '骑兵'
                                  else (bf(b, u, a, 'speed', 0.12, 1), bf(b, u, a, 'dodge', 0.12, 1))),
      say(b, u, f'与{a.name}并骑', a)))(pick(b, mates(b, u)))),
  taken=lambda b, u, s, d: (st(u).get('b') and st(u)['b'].alive and rg(b, 0.5)
                            and heal(b, u, u, d * 0.5 / max(1, u.max_hp), '并骑掩护')))

T('法正', '被动', '恩怨',
  '第一个攻击法正的人被记为仇人：法正对其伤害追加武勇×40%；仇人阵亡时法正回复20%兵力、攻击永久+15%。法正每次受到治疗，都回报治疗者10点怒气',
  taken=lambda b, u, s, d: (st(u).get('chou') is None and s.alive and s.side != u.side
                            and st(u).__setitem__('chou', s) and say(b, u, f'记下了{s.name}', s)),
  dealt=lambda b, u, t: (t is st(u).get('chou') and flat(b, u, t, u.stat('武勇') * 0.4, '睚眦必报')),
  kill=lambda b, u, t: (t is st(u).get('chou') and (st(u).__setitem__('chou', None),
                                                     heal(b, u, u, 0.20, '恩怨了结'), P(u, 'atk', 0.15),
                                                     say(b, u, '仇报：回复20%兵力、攻击+15%'))),
  healed=lambda b, u, s, a: (s is not u and s.alive and s.side == u.side and rage(s, 10)))

T('吴懿', '战法', '逆击',
  '对敌方前排造成240%物理伤害；若有友军兵力低于50%，吴懿转为断后：嘲讽敌方全体1回合并获得减伤+30%；否则掩杀敌方兵力最低者，再补一击120%',
  cast={'full': lambda b, u, sk, p: _wuyi(b, u)})


def _wuyi(b, u):
    for e in front(b, u):
        hit(b, u, e, 2.4, '逆击')
    if any(hpr(a) < 0.5 for a in mates(b, u)):
        for e in foes(b, u):
            ctrl(b, u, e, '嘲讽', 1, sure=True)
        bf(b, u, u, 'dr', 0.30, 2)
        say(b, u, '断后：嘲讽全体、减伤+30%')
    else:
        l = low(foes(b, u))
        l and hit(b, u, l, 1.2, '掩杀')

T('吴懿', '奇谋', '阳溪合兵',
  '与随机一名友军合兵夹击敌方武勇最高者，各造成180%伤害；若该友军是骑兵或魏延，合兵之威使夹击伤害+50%',
  cast={'full': lambda b, u, sk, p: _yangxi(b, u)})


def _yangxi(b, u):
    fs = foes(b, u)
    if not fs:
        return
    a = pick(b, mates(b, u)) or u
    t = max(fs, key=lambda x: x.stat('武勇'))
    m = 1.8 * (1.5 if (a.troop == '骑兵' or a.name == '魏延') else 1.0)
    hit(b, u, t, m, '阳溪合兵')
    a is not u and a.alive and hit(b, a, t, m * 0.8, '阳溪合兵')
    say(b, u, f'与{a.name}合兵夹击{t.name}', a)

T('吴懿', '被动', '皇亲国戚',
  '主将受到攻击后，吴懿分摊其中25%的兵力损失：为主将回复这部分兵力，自己扣除等量兵力',
  ally_hit=lambda b, u, d, s: _huangqin(b, u, d))


def _huangqin(b, u, d):
    ts = team(b, u)
    if d is not u and ts and d is ts[0] and d.alive and u.hp > u.max_hp * 0.2:
        amt = int(min(max(0, u.hp - 1), st(d).get('last_dmg', 0) * 0.25))
        if amt > 0:
            u.hp -= amt
            heal(b, u, d, amt / max(1, d.max_hp), '皇亲护主')
            say(b, u, '为主将分摊伤害', d)


T('张翼', '战法', '恪职列阵',
  '列阵：我方全体获得护盾（统御×1.5）并回复10%兵力；但张翼执法过严，我方攻击最高的那个人攻击-10%（2回合）',
  cast={'full': lambda b, u, sk, p: ([(shield(b, u, a, 1.5, '列阵'), heal(b, u, a, 0.10, '列阵')) for a in team(b, u)],
                                     (lambda a: bf(b, u, a, 'atk', -0.10, 2))(max(team(b, u), key=lambda x: x.stat('武勇'))),
                                     say(b, u, '列阵：全军护盾并回复兵力'))})

T('张翼', '奇谋', '断后',
  '断后：嘲讽敌方全体1回合，自身减伤+35%；期间每受击一次获得1层“断”（攻击+8%）；嘲讽结束后按层数对随机敌人各反击一次100%',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('dh', b.round), st(u).__setitem__('dc', 0),
                                     [ctrl(b, u, e, '嘲讽', 1, sure=True) for e in foes(b, u)],
                                     bf(b, u, u, 'dr', 0.35, 2), say(b, u, '断后'))},
  taken=lambda b, u, s, d: (st(u).get('dh') == b.round and st(u).__setitem__('dc', n(u, 'dc') + 1)
                            and P(u, 'atk', 0.08) and say(b, u, f'断+{n(u, "dc")}')),
  round=lambda b, u: (st(u).get('dh') == b.round - 1
                      and [hit(b, u, pick(b, foes(b, u)), 1.0, '断后反击') for _ in range(min(8, n(u, 'dc')))]))

T('张翼', '被动', '绥南',
  '每回合开始调停：60%依法劝和，我方与敌方兵力最低者各回复6%兵力；40%南夷反乱，随机一名敌人攻击+10%（1回合），张翼因此得到10怒气',
  round=lambda b, u: _suinan(b, u))


def _suinan(b, u):
    if rg(b, 0.6):
        heal(b, u, low(team(b, u)), 0.06, '劝和')
        heal(b, u, low(foes(b, u)), 0.06, '劝和')
        say(b, u, '依法劝和')
    else:
        e = pick(b, foes(b, u))
        e and bf(b, u, e, 'atk', 0.10, 1)
        rage(u, 10)
        say(b, u, '南夷反乱')

T('刘封', '被动', '勇而刚',
  '攻击+18%；同时受到的伤害+15%。开场与我方随机一人结成伙伴，伙伴不在场时攻击再+15%',
  start=lambda b, u: (P(u, 'atk', 0.18), P(u, 'dr', -0.15), partner(b, u)),
  round=lambda b, u: (partner_gone(u) and once(u, 'g')
                      and P(u, 'atk', 0.15) and say(b, u, '伙伴已不在，勇而刚：攻击+15%')),
  ally_death=lambda b, u, x: (x is st(u).get('伙伴') and once(u, 'g')
                              and P(u, 'atk', 0.15) and say(b, u, '伙伴阵亡，勇而刚：攻击+15%')))

T('孙乾', '战法', '奔波',
  '四处奔走：我方全体回复12%兵力、怒气+12；35%概率旅途劳顿迷了路，只回复一半，且孙乾下回合速度-15%',
  cast={'full': lambda b, u, sk, p: _benbo(b, u)})


def _benbo(b, u):
    lost = rg(b, 0.35)
    for a in team(b, u):
        heal(b, u, a, 0.06 if lost else 0.12, '奔波')
        rage(a, 6 if lost else 12)
    if lost:
        bf(b, u, u, 'speed', -0.15, 1)
    say(b, u, '奔波：迷路了，效果减半' if lost else '奔波：我方回复兵力与怒气')

T('孙乾', '奇谋', '说孙权',
  '说动敌方随机一人按兵不动：其怒气-40；50%概率促成孙刘联盟，其“倒戈”攻击一名队友（150%伤害）',
  cast={'full': lambda b, u, sk, p: _shuosunquan(b, u)})


def _shuosunquan(b, u):
    e = pick(b, foes(b, u))
    if not e:
        return
    rage(e, -40)
    say(b, u, f'{e.name}按兵不动，怒气-40', e)
    o = pick(b, [x for x in foes(b, u) if x is not e])
    if o and rg(b, 0.5):
        hit(b, e, o, 1.5, '孙刘联盟')
        say(b, u, '孙刘联盟', o)

T('孙乾', '被动', '周旋',
  '每回合开始打点：我方怒气最高者把10点怒气分给怒气最低者；若有人怒气已满，孙乾为其护行，速度+15%（1回合）',
  round=lambda b, u: _zhouxuan(b, u))


def _zhouxuan(b, u):
    ts = [a for a in team(b, u)]
    if len(ts) >= 2:
        h = max(ts, key=lambda x: x.rage)
        l = min(ts, key=lambda x: x.rage)
        if h is not l and h.rage >= 10:
            rage(h, -10)
            rage(l, 10)
    for a in ts:
        if a.rage >= 100:
            bf(b, u, a, 'speed', 0.15, 1)
            say(b, u, f'护行：{a.name}速度+15%', a)

T('糜竺', '战法', '倾家助军',
  '散尽家财：我方全体回复20%兵力并获得护盾（统御×1.5）；糜竺从此家道中落：兵力上限-10%，此后自己的治疗效果-20%',
  cast={'full': lambda b, u, sk, p: ([heal(b, u, a, 0.20, '倾家助军') for a in team(b, u)],
                                     [shield(b, u, a, 1.5, '倾家助军') for a in team(b, u)],
                                     setattr(u, 'max_hp', int(u.max_hp * 0.90)),
                                     setattr(u, 'hp', min(u.hp, u.max_hp)), P(u, 'heal', -0.20),
                                     say(b, u, '倾家助军，家道中落'))})

T('糜竺', '奇谋', '让徐州',
  '把家业让给主将：主将攻击+25%（2回合）并回复25%兵力，且立即获得一次额外行动；糜竺自损威望，自身减伤-10%（1回合）',
  cast={'full': lambda b, u, sk, p: (lambda m: m and (
      bf(b, u, m, 'atk', 0.25, 2), heal(b, u, m, 0.25, '让徐州'), extra(m), bf(b, u, u, 'dr', -0.10, 1),
      say(b, u, f'让徐州于{m.name}', m)))((team(b, u) or [None])[0])})

T('糜竺', '被动', '巨贾',
  '每回合开始攒1枚钱（最多6枚）。友军兵力低于40%受击时花3枚为其雇兵：回复15%兵力并反击攻击者80%；钱满6枚则全部散去，我方全体回复10%兵力',
  round=lambda b, u: ((st(u).__setitem__('q', min(6, n(u, 'q') + 1))),
                      n(u, 'q') >= 6 and (st(u).__setitem__('q', 0),
                                          [heal(b, u, a, 0.10, '散财') for a in team(b, u)],
                                          say(b, u, '盘满散财：我方回复10%兵力'))),
  ally_hit=lambda b, u, d, s: (d is not u and hpr(d) < 0.4 and d.alive and n(u, 'q') >= 3
                               and (st(u).__setitem__('q', n(u, 'q') - 3), heal(b, u, d, 0.15, '雇兵'),
                                    s.alive and hit(b, u, s, 0.8, '雇兵反击'),
                                    say(b, u, f'花3枚钱为{d.name}雇兵', d))))

T('伊籍', '战法', '机变',
  '出使敌营，挑动敌方随机两人对骂互殴：互相攻击一次（各130%）；40%概率辞锋甚锐，二人攻击各-15%（2回合）',
  cast={'full': lambda b, u, sk, p: _jibian(b, u)})


def _jibian(b, u):
    fs = foes(b, u)
    if not fs:
        return
    if len(fs) == 1:
        hit(b, u, fs[0], 1.3, '机变')
        return
    a, c = b.rng.sample(fs, 2)
    hit(b, a, c, 1.3, '机变')
    hit(b, c, a, 1.3, '机变')
    if rg(b, 0.4):
        bf(b, u, a, 'atk', -0.15, 2)
        bf(b, u, c, 'atk', -0.15, 2)
    say(b, u, f'挑动{a.name}与{c.name}互殴')

T('伊籍', '奇谋', '机辩脱身',
  '抖个机灵：清除自身全部负面与控制，把其中一个负面甩给随机敌人，并获得闪避+40%（2回合）',
  cast={'full': lambda b, u, sk, p: _tuoshen(b, u)})


def _tuoshen(b, u):
    neg = [x for x in u.buffs if x['value'] < 0]
    e = pick(b, foes(b, u))
    if neg and e:
        u.buffs.remove(neg[0])
        e.buffs.append(dict(neg[0]))
    u.buffs = [x for x in u.buffs if x['value'] > 0]
    for k in MAIN + ('虚弱', '禁疗'):
        if u.status.pop(k, None) and e:
            e.status[k] = 1
    bf(b, u, u, 'dodge', 0.40, 2)
    say(b, u, '机辩脱身')

T('伊籍', '被动', '应对如流',
  '每回合开始40%概率抢先说破敌方计策：敌方怒气最高者怒气-25',
  round=lambda b, u: (rg(b, 0.4) and (lambda e: e and rage(e, -25) and say(b, u, f'说破计策：{e.name}怒气-25', e))(pick(b, foes(b, u)))))

T('王平', '被动', '无当',
  '每受到一次攻击获得1层“无当”（减伤+4%，最多5层）。友军受击时若“无当”已满5层，分出一层替他抵挡：该友军回复6%兵力',
  taken=lambda b, u, s, d: ramp(u, 'wd', 0.04, 0.20, 'dr'),
  ally_hit=lambda b, u, d, s: (d is not u and n(u, 'wd') >= 5 and d.alive
                               and (st(u).__setitem__('wd', n(u, 'wd') - 1), P(u, 'dr', -0.04),
                                    heal(b, u, d, 0.06, '无当抵挡'), say(b, u, f'分一层“无当”护住{d.name}', d))))

T('傅佥', '奇谋', '血战阳安',
  '血战：对敌方全体造成180%物理伤害并嘲讽1回合；每击杀一人自身回复20%兵力；若一个也没杀，自身受到的伤害+20%（2回合）',
  cast={'full': lambda b, u, sk, p: _fuqian(b, u)})


def _fuqian(b, u):
    kills = 0
    for e in list(foes(b, u)):
        was = e.alive
        hit(b, u, e, 1.8, '血战阳安')
        e.alive and ctrl(b, u, e, '嘲讽', 1, sure=True)
        kills += (was and not e.alive)
    if kills:
        heal(b, u, u, 0.20 * kills, '血战')
        say(b, u, f'血战：击杀{kills}人')
    else:
        bf(b, u, u, 'dr', -0.20, 2)

T('傅佥', '被动', '死战',
  '兵力低于25%时进入死战：免疫控制，每次受击后40%概率回复8%兵力并反击60%；傅佥阵亡时我方全体攻击+15%',
  round=lambda b, u: (hpr(u) < 0.25 and [u.status.pop(k, None) for k in MAIN]),
  taken=lambda b, u, s, d: (hpr(u) < 0.25 and rg(b, 0.4)
                            and (heal(b, u, u, 0.08, '死战'), s.alive and hit(b, u, s, 0.6, '死战反击'))),
  death=lambda b, u: ([P(a, 'atk', 0.15) for a in team(b, u)], say(b, u, '傅佥死战：我方攻击+15%')))

T('吴班', '战法', '水陆并进',
  '对敌方前排造成230%物理伤害；若我方步兵与弓兵都在，水陆并进，再对敌方后排造成一次100%伤害',
  cast={'full': lambda b, u, sk, p: ([hit(b, u, e, 2.3, '水陆并进') for e in front(b, u)],
                                     {'步兵', '弓兵'} <= {a.troop for a in team(b, u)}
                                     and [hit(b, u, e, 1.0, '水陆并进') for e in back(b, u)])})

T('吴班', '奇谋', '移营诱敌',
  '移营诱敌：对敌方武勇最高者造成260%伤害并眩晕1回合；50%概率伏兵四起，其余敌人各受90%伤害',
  cast={'full': lambda b, u, sk, p: _yuying(b, u)})


def _yuying(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.stat('武勇'))
    hit(b, u, e, 2.6, '移营诱敌')
    e.alive and ctrl(b, u, e, '眩晕', 1, sure=True)
    if rg(b, 0.5):
        say(b, u, '伏兵四起')
        for o in fs:
            o is not e and hit(b, u, o, 0.9, '伏兵')

T('吴班', '被动', '同仇敌忾',
  '每有一名友军阵亡，获得1层“忾”（攻击+12%、暴击率+8%，最多3层）；吴班阵亡时把“忾”全部传给我方攻击最高的武将',
  ally_death=lambda b, u, x: _tongchou(b, u),
  death=lambda b, u: _chuankai(b, u))


def _chuankai(b, u):
    ts = team(b, u)
    if ts and n(u, 'kai'):
        a = max(ts, key=lambda x: x.stat('武勇'))
        P(a, 'atk', 0.12 * n(u, 'kai'))
        P(a, 'crit', 0.08 * n(u, 'kai'))
        say(b, u, f'把同仇之怒传给{a.name}', a)


def _tongchou(b, u):
    if n(u, 'kai') < 3:
        st(u)['kai'] = n(u, 'kai') + 1
        P(u, 'atk', 0.12)
        P(u, 'crit', 0.08)
        say(b, u, '同仇敌忾')

T('董允', '战法', '正色',
  '清除我方全体各1个负面，每清除一个，我方全体怒气+4；清除数达到3个时宫中肃然：我方全体减伤+12%（2回合）',
  cast={'full': lambda b, u, sk, p: _zhengse(b, u)})


def _zhengse(b, u):
    k = 0
    for a in team(b, u):
        k += 1 if drop_debuff(a) else 0
    for a in team(b, u):
        rage(a, 4 * k)
    if k >= 3:
        for a in team(b, u):
            bf(b, u, a, 'dr', 0.12, 2)
    say(b, u, f'正色：清除{k}个负面')

T('董允', '奇谋', '拒黄皓',
  '压住进谗的宦官：敌方随机一人效果命中-30%、效果抗性-20%（2回合）；我方全体回复8%兵力',
  cast={'full': lambda b, u, sk, p: ((lambda e: e and (bf(b, u, e, 'effect_hit', -0.30, 2), P(e, 'resist', -0.20),
                                                   say(b, u, f'压住{e.name}的谗言', e)))(pick(b, foes(b, u))),
                                     [heal(b, u, a, 0.08, '拒黄皓') for a in team(b, u)])})

T('董允', '被动', '匡主',
  '主将受到控制时，董允谏止（每场2次）：把该控制转到自己身上，主将免受其害',
  round=lambda b, u: _kuangzhu(b, u))


def _kuangzhu(b, u):
    ts = team(b, u)
    if not ts or ts[0] is u or n(u, 'k') >= 2:
        return
    m = ts[0]
    for k in MAIN:
        if m.status.get(k):
            del m.status[k]
            u.status[k] = 1
            st(u)['k'] = n(u, 'k') + 1
            say(b, u, f'谏止：替主将承受“{k}”', m)
            return

T('张松', '战法', '强记',
  '把敌方随机一人的一个增益“背下来”，复制给我方全体（每人得其60%，2回合）；若对方身无增益，改为献图：我方全体速度+12%（2回合）',
  cast={'full': lambda b, u, sk, p: _qiangji(b, u)})


def _qiangji(b, u):
    e = pick(b, foes(b, u))
    pos = [x for x in (e.buffs if e else []) if x['value'] > 0]
    if pos:
        b0 = pos[0]
        for a in team(b, u):
            a.add_buff(b0['stat'], b0['value'] * 0.6, 2, src=u)
        say(b, u, f'背下{e.name}的增益，传给全军', e)
    else:
        for a in team(b, u):
            bf(b, u, a, 'speed', 0.12, 2)
        say(b, u, '对方无增益可记，改为献图')

T('张松', '奇谋', '献西川图',
  '献图：我方主将攻击+30%、全属性+10%（3回合）；张松卖主求荣被察觉，自身受到的伤害+25%（持续到战斗结束）',
  cast={'full': lambda b, u, sk, p: (lambda m: m and (
      bf(b, u, m, 'atk', 0.30, 3),
      [(m.perm.__setitem__('stat_' + k, m.perm['stat_' + k] + 0.10)) for k in ('武勇', '智谋', '统御', '机变', '威仪', '天命')],
      P(u, 'dr', -0.25), say(b, u, f'献西川图于{m.name}', m)))((team(b, u) or [None])[0])})

T('张松', '被动', '舌尖之刺',
  '受到攻击时40%概率讥讽对方：使其攻击-12%、效果抗性-12%（1回合），张松得8怒气',
  taken=lambda b, u, s, d: (s.alive and rg(b, 0.4)
                            and (bf(b, u, s, 'atk', -0.12, 1), P(s, 'resist', -0.12), rage(u, 8),
                                 say(b, u, '讥讽', s))))

T('简雍', '战法', '游说',
  '游说敌方随机一人：60%说通，其攻击-20%、减伤-15%（2回合），我方全体回复8%兵力；40%说不通，只降其攻击，简雍怒气+20',
  cast={'full': lambda b, u, sk, p: _youshui(b, u)})


def _youshui(b, u):
    e = pick(b, foes(b, u))
    if not e:
        return
    if rg(b, 0.6):
        bf(b, u, e, 'atk', -0.20, 2)
        bf(b, u, e, 'dr', -0.15, 2)
        for a in team(b, u):
            heal(b, u, a, 0.08, '游说')
        say(b, u, f'说通了{e.name}', e)
    else:
        bf(b, u, e, 'atk', -0.20, 2)
        rage(u, 20)
        say(b, u, f'{e.name}没说通', e)

T('简雍', '奇谋', '讽谏',
  '说笑间替人求情：我方全体各清除1个负面并回复8%兵力；30%主公大笑，我方全体攻击+12%；20%失言，随机敌人也回复8%兵力',
  cast={'full': lambda b, u, sk, p: _fengjian(b, u)})


def _fengjian(b, u):
    for a in team(b, u):
        drop_debuff(a)
        heal(b, u, a, 0.08, '讽谏')
    if rg(b, 0.3):
        for a in team(b, u):
            bf(b, u, a, 'atk', 0.12, 2)
        say(b, u, '主公大笑：我方攻击+12%')
    if rg(b, 0.2):
        e = pick(b, foes(b, u))
        e and heal(b, u, e, 0.08, '失言')
        say(b, u, '失言，敌人也得了好处')

T('简雍', '被动', '善言',
  '每回合开始闲聊：我方随机一人解除控制；若无人被控，则该人怒气+10、回复4%兵力',
  round=lambda b, u: _shanyan(b, u))


def _shanyan(b, u):
    c = [a for a in team(b, u) if any(a.status.get(k) for k in MAIN)]
    a = pick(b, c) if c else pick(b, team(b, u))
    if not a:
        return
    if c:
        drop_control(b, a)
        say(b, u, f'闲聊解开了{a.name}的控制', a)
    else:
        rage(a, 10)
        heal(b, u, a, 0.04, '善言')

T('关平', '奇谋', '父子和兵',
  '对敌方单体造成260%伤害；关羽在场则关羽提刀相助，追加150%；关羽已阵亡则关平扶柩化悲愤，攻击永久+30%（仅一次）',
  cast={'full': lambda b, u, sk, p: _fuizi(b, u)})


def _fuizi(b, u):
    t = tg(b, u)
    if not t:
        return
    hit(b, u, t, 2.6, '父子和兵')
    g = named(b, u, '关羽')
    if g and g[0].alive:
        t.alive and hit(b, g[0], t, 1.5, '提刀相助')
        say(b, u, '关羽提刀相助', g[0])
    elif g and once(u, 'g'):
        P(u, 'atk', 0.30)
        say(b, u, '扶柩出征：攻击+30%')

T('关平', '被动', '以身代之',
  '主将受到攻击后，关平以身代之：主将回复本次伤害20%的兵力，关平扣除等量兵力',
  ally_hit=lambda b, u, d, s: _daiti(b, u, d))


def _daiti(b, u, d):
    ts = team(b, u)
    if d is u or not ts or d is not ts[0] or not d.alive:
        return
    dmg = st(d).get('last_dmg', 0)
    amt = int(min(u.hp - 1, dmg * 0.20)) if dmg else 0
    if amt > 0:
        u.hp -= amt
        heal(b, u, d, amt / max(1, d.max_hp), '以身代之')


def _note_hit(b, u, d, s):
    st(d)['last_dmg'] = 0


T('杨仪', '战法', '统筹',
  '重新分配我方怒气：全员拉平到平均值再各+15；已蓄满战法的人不动',
  cast={'full': lambda b, u, sk, p: _tongchou2(b, u)})


def _tongchou2(b, u):
    ts = [a for a in team(b, u) if a.rage < 90]
    if not ts:
        return
    avg = sum(a.rage for a in ts) / len(ts) + 15
    for a in ts:
        a.rage = max(0.0, min(100.0, avg))
    say(b, u, '统筹：拉平我方怒气并各+15')

T('杨仪', '奇谋', '结阵而退',
  '我方全体回复15%兵力、减伤+20%（2回合）；并指着敌方魏延（没有则随机一人）喝骂：其受到我方伤害+30%（2回合）',
  cast={'full': lambda b, u, sk, p: _jiezhen(b, u)})


def _jiezhen(b, u):
    for a in team(b, u):
        heal(b, u, a, 0.15, '结阵而退')
        bf(b, u, a, 'dr', 0.20, 2)
    w = named(b, u, '魏延')
    e = w[0] if w else pick(b, foes(b, u))
    if e:
        bf(b, u, e, 'dr', -0.30, 2)
        say(b, u, f'喝骂{e.name}：其受到我方伤害+30%', e)


T('杨仪', '被动', '粮秣',
  '每回合开始筹粮：我方每人+6怒气；若敌方有魏延，杨仪激愤：自己再+15怒气、攻击+10%（1回合）',
  round=lambda b, u: ([rage(a, 6) for a in team(b, u)],
                      (lambda w: w and w[0].alive and (rage(u, 15), bf(b, u, u, 'atk', 0.10, 1),
                                                       say(b, u, '魏延在此，激愤')))(named(b, u, '魏延'))))

T('霍弋', '战法', '抚夷',
  '抚慰各部：我方全体回复14%兵力；我方每有一名非蜀国友军，回复量再+3%（带夷兵更顺手）',
  cast={'full': lambda b, u, sk, p: ((lambda k: [heal(b, u, a, 0.14 + 0.03 * k, '抚夷') for a in team(b, u)]
                                     and say(b, u, f'抚夷：回复{14 + 3 * k}%兵力'))(
                                         sum(1 for a in team(b, u) if a.faction != '蜀')))})

T('霍弋', '奇谋', '翊军',
  '护卫随机一名友军2回合：期间他第一次受击时，霍弋替他反击150%，并为他回复10%兵力',
  cast={'full': lambda b, u, sk, p: ((lambda a: a is not None and (st(u).__setitem__('y', (a, b.round + 2)),
                                                                    say(b, u, f'翊军：护卫{a.name}', a)))(pick(b, mates(b, u)) or u))},
  ally_hit=lambda b, u, d, s: _yijun(b, u, d, s))


def _yijun(b, u, d, s):
    y = st(u).get('y')
    if y and d is y[0] and b.round <= y[1] and d.alive:
        st(u)['y'] = None
        heal(b, u, d, 0.10, '翊军')
        s.alive and hit(b, u, s, 1.5, '翊军反击')
        say(b, u, f'翊军：护卫{d.name}', d)

T('霍弋', '被动', '夷兵哗变',
  '霍弋阵亡时，所率夷兵哗变：召唤2名夷兵继续作战（自身35%属性，持续3回合），并使随机敌人混乱1回合',
  death=lambda b, u: (summon(b, u, 2, 0.35, 3, '夷兵'), ctrl(b, u, pick(b, foes(b, u)), '混乱', 1, sure=True),
                      say(b, u, '夷兵哗变，为主复仇')))

T('张嶷', '战法', '荡寇',
  '对敌方单体造成250%伤害；目标带有负面效果则“斩草除根”：伤害+50%并回复自身10%兵力',
  cast={'full': lambda b, u, sk, p: _dangkou(b, u)})


def _dangkou(b, u):
    t = tg(b, u)
    if not t:
        return
    deb = any(x['value'] < 0 for x in t.buffs) or bool(t.dots) or any(t.status.get(k) for k in ('虚弱', '禁疗'))
    hit(b, u, t, 2.5 * (1.5 if deb else 1.0), '荡寇')
    deb and heal(b, u, u, 0.10, '斩草除根')

T('张嶷', '奇谋', '诈降',
  '诈降：自损15%兵力骗取信任，使敌方全体攻击-20%（2回合）；随后伏兵尽起，对敌方全体造成130%伤害，目标每有一个负面效果伤害+15%',
  cast={'full': lambda b, u, sk, p: (setattr(u, 'hp', max(1, u.hp - int(u.max_hp * 0.15))),
                                     [bf(b, u, e, 'atk', -0.20, 2) for e in foes(b, u)],
                                     [_fulie(b, u, e) for e in foes(b, u)], say(b, u, '诈降之后，伏兵尽起'))})


def _fulie(b, u, e):
    if not e.alive:
        return
    k = len([x for x in e.buffs if x['value'] < 0]) + len(e.dots) + sum(1 for s in ('虚弱', '禁疗') if e.status.get(s))
    hit(b, u, e, 1.3 * (1 + 0.15 * k), '伏兵')

T('张嶷', '被动', '壮士',
  '旧伤缠身：兵力上限-10%。但每受击怒气+15，且兵力越低闪避越高（每损失10%兵力闪避+4%）',
  start=lambda b, u: (setattr(u, 'max_hp', int(u.max_hp * 0.90)), setattr(u, 'hp', min(u.hp, u.max_hp))),
  round=lambda b, u: delta(u, 'fs', 'dodge', 0.04, int((1 - hpr(u)) * 10)),
  taken=lambda b, u, s, d: rage(u, 15))
