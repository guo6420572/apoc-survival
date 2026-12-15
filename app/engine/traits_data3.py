# -*- coding: utf-8 -*-
"""人物特性数据（三）：吴国，及魏、蜀散将的补遗。写法见 traits.py 顶部说明。"""
try:
    from .traits import (T, st, once, team, mates, foes, hpr, low, high, pick, rg, named, has,
                         P, ALL, ramp, n, bf, rage, extra, hit, flat, heal, shield, summon,
                         ctrl, dot, say, partner, partner_gone, tg, front, back, delta,
                         drop_control, drop_debuff, female, CTRL_KINDS, mark)
except ImportError:
    from traits import (T, st, once, team, mates, foes, hpr, low, high, pick, rg, named, has,
                        P, ALL, ramp, n, bf, rage, extra, hit, flat, heal, shield, summon,
                        ctrl, dot, say, partner, partner_gone, tg, front, back, delta,
                        drop_control, drop_debuff, female, CTRL_KINDS, mark)


def _leader(b, u):
    ts = team(b, u)
    return ts[0] if ts else None


def _debuffs(a):
    return len([x for x in a.buffs if x['value'] < 0]) + len(a.dots) + \
        sum(1 for k in ('虚弱', '禁疗') if a.status.get(k))


def _neg_live(b, u, dur):
    return [e for e in foes(b, u) if st(e).get('live') == dur]


# ---------------------------------------------------------------- 补遗（魏、蜀）

T('程昱', '被动', '东郡三城',
  '我方人数每比敌方少一人，程昱效果命中+12%、策略伤害+10%；每回合开始，敌方怒气最高者有（20%+10%×人数差）的概率被“虚张声势”吓住：怒气-15',
  start=lambda b, u: _chengyu(b, u),
  round=lambda b, u: (_chengyu(b, u), _xuzhang(b, u)))


def _chengyu(b, u):
    d = len(foes(b, u)) - len(team(b, u))
    delta(u, 'cy', 'effect_hit', 0.12, max(0, d))
    delta(u, 'cy', 'strategy_dmg', 0.10, max(0, d))


def _xuzhang(b, u):
    d = max(0, len(foes(b, u)) - len(team(b, u)))
    fs = foes(b, u)
    if fs and rg(b, min(0.9, 0.20 + 0.10 * d)):
        e = max(fs, key=lambda x: x.rage)
        rage(e, -15)
        say(b, u, f'虚张声势：{e.name}被吓住，怒气-15', e)

T('王双', '被动', '流星脱手',
  '出手时50%脱手掷锤：对随机另一名敌人追加110%伤害并眩晕1回合；但锤已脱手，下次行动攻击-25%',
  turn=lambda b, u: (st(u).get('zhui') and st(u).__setitem__('zhui', None), bf(b, u, u, 'atk', -0.25, 1)),
  after=lambda b, u: _wangshuang(b, u))


def _wangshuang(b, u):
    if rg(b, 0.5):
        others = [e for e in foes(b, u)]
        t = pick(b, others)
        if t is not None:
            hit(b, u, t, 1.1, '流星锤脱手')
            t.alive and ctrl(b, u, t, '眩晕', 1, sure=True)
            st(u)['zhui'] = 1
            say(b, u, '流星锤脱手掷出', t)

T('魏延', '被动', '军令状',
  '开场立下军令状：3回合内我方每击杀一名敌人，魏延全属性+6%（最多+30%）；第3回合结束一个未杀，魏延被夺兵权：攻击-20%，此后每回合15%概率“不受节制”而无法行动',
  ally_kill=lambda b, u, s, d: (b.round <= 3 and n(u, 'ml') < 5 and (st(u).__setitem__('ml', n(u, 'ml') + 1),
                                ALL(u, 0.06), say(b, u, f'军令状：全属性+6%（{n(u, "ml")}/5）'))),
  round=lambda b, u: _lingjian(b, u))


def _lingjian(b, u):
    k = st(u)
    if k.get('ml_round') == 3 and b.round > 3 and not k.get('lost'):
        k['lost'] = 1
        if not k.get('ml'):
            P(u, 'atk', -0.20)
            k['nop'] = 1
            say(b, u, '军令状未成，被夺兵权：攻击-20%')
    if b.round == 3:
        k['ml_round'] = 3
    elif k.get('nop') and b.round > 3 and rg(b, 0.15):
        u.status['眩晕'] = 1
        say(b, u, '不受节制，拒绝行动')


# ---------------------------------------------------------------- 吴

T('周泰', '被动', '遍体十二疮',
  '每受到一次攻击记一道疮（最多12道），每道疮减伤+3%；疮满12道时周泰嘶吼“主公可曾受伤”：自损当前兵力的20%，我方全体怒气+20，周泰立即再行动一次（每场1次）',
  taken=lambda b, u, s, d: (ramp(u, 'c', 0.03, 0.36, 'dr'), _shierchuang(b, u)))


def _shierchuang(b, u):
    if n(u, 'c') >= 12 and once(u, 'ho'):
        u.hp = max(1, u.hp - int(u.hp * 0.20))
        for a in team(b, u):
            rage(a, 20)
        extra(u)
        say(b, u, '遍体十二疮：主公可曾受伤！')

T('鲁肃', '被动', '指囷相赠',
  '友军兵力低于40%时，鲁肃把自家粮囷相赠：分出自己当前兵力的15%给兵力最低的友军（每回合1次）；鲁肃兵力低于30%时无力再赠。累计赠兵3次后鲁肃得“豪望”：全属性+12%，但兵力上限-10%',
  ally_hit=lambda b, u, d, s: _zhiqun(b, u))


def _zhiqun(b, u):
    k = st(u)
    ms = mates(b, u)
    if k.get('zq') == b.round or u.hp <= u.max_hp * 0.30:
        return
    t = low(ms) if ms else None
    if t is not None and hpr(t) < 0.40 and t.alive:
        k['zq'] = b.round
        give = int(u.hp * 0.15)
        u.hp -= give
        heal(b, u, t, give / max(1, t.max_hp), '指囷相赠')
        k['zqn'] = n(u, 'zqn') + 1
        say(b, u, f'指囷相赠：分给{t.name}15%兵力', t)
        if k['zqn'] >= 3 and once(u, 'hw'):
            ALL(u, 0.12)
            u.max_hp = int(u.max_hp * 0.90)
            u.hp = min(u.hp, u.max_hp)
            say(b, u, '豪望：全属性+12%，兵力上限-10%')

T('程普', '奇谋', '左右都督',
  '与智谋最高的友军合兵，二人各对敌方单体造成180%伤害；周瑜在场时程普心服口服，这次伤害+40%；周瑜不在时30%“二帅争权”，程普独攻且攻击-15%（1回合）',
  cast={'full': lambda b, u, sk, p: _dudu(b, u)})


def _dudu(b, u):
    ms = mates(b, u)
    a = max(ms, key=lambda x: x.stat('智谋')) if ms else None
    if has(b, u, '周瑜'):
        m = 1.8 * 1.4
    elif rg(b, 0.3):
        m = 1.8
        bf(b, u, u, 'atk', -0.15, 1)
        a = None
        say(b, u, '二帅争权，程普独攻')
    else:
        m = 1.8
    t = tg(b, u)
    t is not None and hit(b, u, t, m, '左右都督')
    a is not None and t is not None and t.alive and hit(b, a, t, m, '左右都督')

T('程普', '被动', '三朝老臣',
  '历事孙氏三代：我方每有一名吴国武将阵亡，程普为其后殓，回复8%兵力、怒气+15；但他白发人送黑发人，每殓一人减伤-5%',
  ally_death=lambda b, u, x: (x.faction == '吴' and (heal(b, u, u, 0.08, '收殓'), rage(u, 15),
                                                       P(u, 'dr', -0.05), say(b, u, f'为{x.name}收殓：减伤-5%'))))

T('孙休', '奇谋', '诛权臣',
  '指认敌方怒气最高的武将为“权臣”：2回合内我方对其伤害+30%；2回合内杀掉此人，我方全体怒气+30；到时没杀掉，孙休受制于人，沉默1回合',
  cast={'full': lambda b, u, sk, p: _quanchen(b, u)},
  round=lambda b, u: _quanchen_end(b, u),
  foe_death=lambda b, u, s, d: _quanchen_kill(b, u, d))


def _quanchen(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.rage)
    st(u)['qc'] = e
    st(u)['qcr'] = b.round + 2
    mark(b, e, 1.30, 2)
    say(b, u, f'指认{e.name}为权臣：我方对其伤害+30%', e)


def _quanchen_kill(b, u, d):
    if st(u).get('qc') is d and st(u).pop('qcr', None):
        st(u)['qc'] = None
        for a in team(b, u):
            rage(a, 30)
        say(b, u, '权臣已诛：我方全体怒气+30')


def _quanchen_end(b, u):
    if st(u).get('qcr') == b.round:
        st(u)['qcr'] = None
        e = st(u).get('qc')
        if e is not None and e.alive:
            u.status['沉默'] = 2
            say(b, u, '权臣未除，受制于人：沉默')
        st(u)['qc'] = None


T('孙休', '被动', '好学',
  '每回合开始与智谋最高的友军讲论：二人各+6怒气；对方智谋高于孙休时有所领悟：效果命中+8%（1回合），并50%回复6%兵力、50%攻击+10%（1回合）',
  round=lambda b, u: _haoxue(b, u))


def _haoxue(b, u):
    ms = mates(b, u)
    a = max(ms, key=lambda x: x.stat('智谋')) if ms else None
    if a is None:
        return
    rage(u, 6)
    rage(a, 6)
    if a.stat('智谋') > u.stat('智谋'):
        bf(b, u, u, 'effect_hit', 0.08, 1)
        if rg(b, 0.5):
            heal(b, u, u, 0.06, '好学')
        else:
            bf(b, u, u, 'atk', 0.10, 1)
        say(b, u, f'与{a.name}讲论，有所领悟', a)

T('凌统', '奇谋', '暴虎冯河',
  '凌统舍马步战：对敌方单体造成260%伤害；目标兵力比自己多时以下克上，伤害再+60%；30%力竭，凌统眩晕1回合',
  cast={'full': lambda b, u, sk, p: _baohu(b, u)})


def _baohu(b, u):
    t = tg(b, u)
    if t is None:
        return
    m = 2.6 * (1.6 if hpr(t) > hpr(u) else 1.0)
    hit(b, u, t, m, '暴虎冯河')
    if rg(b, 0.3):
        u.status['眩晕'] = 1
        say(b, u, '力竭倒地')

T('凌统', '被动', '仇怨同母',
  '与甘宁同场时二人有杀父之仇：互相攻击+10%；其中一人阵亡，另一人化仇为义：全属性+25%',
  start=lambda b, u: ((lambda g: g and (P(u, 'atk', 0.10), P(g[0], 'atk', 0.10), say(b, u, '与甘宁仇怨深重', g[0])))(named(b, u, '甘宁'))),
  ally_death=lambda b, u, x: (x.name == '甘宁' and ALL(u, 0.25) and say(b, u, '化仇为义：全属性+25%')),
  death=lambda b, u: ((lambda g: g and g[0].alive and ALL(g[0], 0.25) and say(b, u, '凌统已死，甘宁化仇为义', g[0]))(named(b, u, '甘宁'))))

T('朱然', '奇谋', '婴城固守',
  '下令闭城：我方全体减伤+40%、怒气+10，持续到朱然下次行动，但闭城期间我方无法回复兵力；期间有友军阵亡则城破“溃围”：守势失效，朱然攻击+30%',
  cast={'full': lambda b, u, sk, p: _bicheng(b, u)},
  turn=lambda b, u: (st(u).__setitem__('bc', None), st(u).__setitem__('bcr', None)),
  ally_death=lambda b, u, x: _pocheng(b, u))


def _bicheng(b, u):
    st(u)['bc'] = 1
    st(u)['bcr'] = b.round
    for a in team(b, u):
        bf(b, u, a, 'dr', 0.40, 2)
        rage(a, 10)
    say(b, u, '婴城固守：我方减伤+40%，但无法回复兵力')


def _pocheng(b, u):
    if st(u).get('bc'):
        st(u)['bc'] = None
        P(u, 'atk', 0.30)
        say(b, u, '城已破，溃围而出：攻击+30%')

T('朱然', '被动', '壮胆',
  '每回合开始，若有友军身处控制之中，朱然为其壮胆解除控制（每场2次），代价是自己怒气-20',
  round=lambda b, u: _zhuangdan(b, u))


def _zhuangdan(b, u):
    if n(u, 'zd') >= 2:
        return
    cs = [a for a in mates(b, u) if any(a.status.get(k) for k in CTRL_KINDS)]
    a = pick(b, cs)
    if a is not None:
        drop_control(b, a)
        st(u)['zd'] = n(u, 'zd') + 1
        rage(u, -20)
        say(b, u, f'为{a.name}壮胆：解除控制', a)

T('留赞', '奇谋', '披发高歌',
  '披发向天高歌：我方全体攻击+25%、速度+15%（1回合），敌方全体效果抗性-15%（1回合）；放歌耗神，留赞受到的伤害+20%（1回合）',
  cast={'full': lambda b, u, sk, p: ([bf(b, u, a, 'atk', 0.25, 1) or bf(b, u, a, 'speed', 0.15, 1) for a in team(b, u)],
                                     [bf(b, u, e, 'resist', -0.15, 1) for e in foes(b, u)],
                                     bf(b, u, u, 'dr', -0.20, 1), say(b, u, '披发高歌'))})

T('留赞', '被动', '临敌先唱',
  '每次受到攻击怒气+12；怒气因此唱满时引吭高歌：随机一名友军+15怒气（每回合1次）',
  taken=lambda b, u, s, d: (rage(u, 12), u.rage >= 100 and st(u).get('cg') != b.round
                            and st(u).__setitem__('cg', b.round)
                            and (lambda a: a is not None and rage(a, 15) and say(b, u, f'高歌：{a.name}怒气+15', a))(pick(b, mates(b, u)))))

T('朱桓', '奇谋', '石亭诱敌',
  '朱桓亲自诱敌：嘲讽敌方全体1回合、自身减伤+50%；期间每受击一次埋下一支伏兵，嘲讽结束后伏兵尽出，每支对随机敌人造成90%伤害',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('fu', b.round), st(u).__setitem__('fn', 0),
                                     [ctrl(b, u, e, '嘲讽', 1, sure=True) for e in foes(b, u)],
                                     bf(b, u, u, 'dr', 0.50, 2), say(b, u, '石亭诱敌'))},
  taken=lambda b, u, s, d: (st(u).get('fu') == b.round and st(u).__setitem__('fn', n(u, 'fn') + 1)),
  round=lambda b, u: (st(u).get('fu') == b.round - 1 and st(u).__setitem__('fu', None)
                      and [hit(b, u, pick(b, foes(b, u)), 0.9, '伏兵') for _ in range(min(8, n(u, 'fn')))]))

T('朱桓', '被动', '养士',
  '开战时散尽家财养士：我方全体回复8%兵力，朱桓兵力上限-10%；此后每回合开始，兵力最高的友军为其效死：攻击+6%（最多5层）',
  start=lambda b, u: ([heal(b, u, a, 0.08, '养士') for a in team(b, u)],
                      setattr(u, 'max_hp', int(u.max_hp * 0.90)), setattr(u, 'hp', min(u.hp, u.max_hp)),
                      say(b, u, '散家财养士：自身兵力上限-10%')),
  round=lambda b, u: _yangshi(b, u))


def _yangshi(b, u):
    k = st(u)
    a = high(mates(b, u))
    if a is None or k.get('ys', 0) >= 5:
        return
    k['ys'] = k.get('ys', 0) + 1
    bf(b, u, a, 'atk', 0.06, 1)
    say(b, u, f'{a.name}愿为效死：攻击+6%', a)

T('大乔', '被动', '国色助兴',
  '每回合开始为随机一名友军助兴：暴击率+15%、速度+10%（1回合）；对方若是男性，30%流连忘返：再回复其6%兵力',
  round=lambda b, u: _zhuxing(b, u))


def _zhuxing(b, u):
    a = pick(b, team(b, u))
    if a is None:
        return
    bf(b, u, a, 'crit', 0.15, 1)
    bf(b, u, a, 'speed', 0.10, 1)
    if a is not u and not female(a) and rg(b, 0.3):
        heal(b, u, a, 0.06, '流连')
        say(b, u, f'{a.name}流连忘返', a)

T('陈武', '奇谋', '舍身断后',
  '本回合主将受到的攻击都算在陈武头上：主将每次受击后回复相当于该次伤害的兵力，陈武扣除等量兵力；本回合主将若没挨打，陈武回复15%兵力；挨打了则50%重伤自损25%兵力',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('dh', b.round), st(u).__setitem__('dn', 0), say(b, u, '舍身断后'))},
  ally_hit=lambda b, u, d, s: _sheshen(b, u, d),
  round=lambda b, u: _sheshen_end(b, u))


def _sheshen(b, u, d):
    if st(u).get('dh') != b.round or d is not _leader(b, u) or u.hp <= u.max_hp * 0.15:
        return
    dmg = st(d).get('last_dmg', 0)
    amt = int(min(max(0, u.hp - 1), dmg))
    if amt > 0:
        st(u)['dn'] = n(u, 'dn') + 1
        u.hp -= amt
        heal(b, u, d, amt / max(1, d.max_hp), '舍身代受')


def _sheshen_end(b, u):
    if st(u).get('dh') == b.round - 1:
        st(u)['dh'] = None
        if n(u, 'dn') == 0:
            heal(b, u, u, 0.15, '断后无功')
            say(b, u, '主将无恙：回复15%兵力')
        elif rg(b, 0.5):
            u.hp = max(1, u.hp - int(u.max_hp * 0.25))
            say(b, u, '重伤：自损25%兵力')

T('陈武', '被动', '抚慰',
  '友军阵亡时，陈武抚恤其家：我方全体回复6%兵力；阵亡者的兵力上限若高于陈武，陈武哀恸：减伤+10%',
  ally_death=lambda b, u, x: ([heal(b, u, a, 0.06, '抚恤') for a in team(b, u)],
                              x.max_hp > u.max_hp and P(u, 'dr', 0.10) and say(b, u, f'为{x.name}哀恸：减伤+10%')))

T('徐盛', '奇谋', '百里疑城',
  '一夜筑起百里疑城：我方全体获得护盾（威仪×2），敌方全体40%陷入恐惧1回合；疑城是虚张的，民夫尽出，徐盛此后2回合攻击-30%',
  cast={'full': lambda b, u, sk, p: ([shield(b, u, a, 2.0, '疑城') for a in team(b, u)],
                                     [rg(b, 0.4) and ctrl(b, u, e, '恐惧', 1, sure=True) for e in foes(b, u)],
                                     bf(b, u, u, 'atk', -0.30, 2), say(b, u, '百里疑城'))})

T('徐盛', '被动', '以寡制众',
  '我方人数少于敌方时，徐盛每回合开始获一层“寡兵”（减伤+6%、策略伤害+8%）；我方人数反超时寡兵尽散，加成清零',
  round=lambda b, u: _guabing(b, u))


def _guabing(b, u):
    k = st(u)
    c = len(foes(b, u)) - len(team(b, u))
    if c > 0 and k.get('gb', 0) < 5:
        k['gb'] = k.get('gb', 0) + 1
        P(u, 'dr', 0.06)
        P(u, 'strategy_dmg', 0.08)
        say(b, u, f'以寡制众：寡兵{k["gb"]}层')
    elif c <= 0 and k.get('gb'):
        P(u, 'dr', -0.06 * k['gb'])
        P(u, 'strategy_dmg', -0.08 * k['gb'])
        k['gb'] = 0

T('孙鲁班', '奇谋', '构陷',
  '构陷敌方随机一人：2回合内其同伙每回合35%对他起疑围攻一次（100%）；孙鲁班折损阴德：自身的治疗效果-20%（持续到战斗结束）',
  cast={'full': lambda b, u, sk, p: _gouxian(b, u)},
  round=lambda b, u: _gouxian_round(b, u))


def _gouxian(b, u):
    e = pick(b, foes(b, u))
    if e is None:
        return
    st(e)['gx'] = b.round + 2
    P(u, 'heal', -0.20)
    say(b, u, f'构陷{e.name}：其同伙起疑', e)


def _gouxian_round(b, u):
    for e in list(foes(b, u)):
        if st(e).get('gx', 0) >= b.round and rg(b, 0.35):
            o = pick(b, [x for x in foes(b, u) if x is not e])
            o is not None and hit(b, o, e, 1.0, '同伙围攻')
            say(b, u, f'{e.name}被同伙围攻', e)
        elif st(e).get('gx'):
            st(e)['gx'] = 0

T('孙鲁班', '被动', '进谗',
  '每回合开始30%进谗：敌方随机一人怒气-20、攻击-10%（1回合）；15%被当场识破，孙鲁班反被训斥：沉默1回合',
  round=lambda b, u: _jinchan(b, u))


def _jinchan(b, u):
    if rg(b, 0.15):
        u.status['沉默'] = 2
        say(b, u, '进谗被识破：被训斥，沉默')
    elif rg(b, 0.3):
        e = pick(b, foes(b, u))
        e is not None and rage(e, -20) and bf(b, u, e, 'atk', -0.10, 1) and say(b, u, f'进谗：{e.name}怒气-20', e)

T('蒋钦', '奇谋', '楼船锁江',
  '率楼船锁江：敌方全体速度-20%（2回合）；50%顺风，再封锁敌方怒气最高者：沉默2回合；50%逆风，蒋钦的船搁浅：自身速度-20%（2回合）',
  cast={'full': lambda b, u, sk, p: _suojiang(b, u)})


def _suojiang(b, u):
    for e in foes(b, u):
        bf(b, u, e, 'speed', -0.20, 2)
    fs = foes(b, u)
    if rg(b, 0.5):
        e = max(fs, key=lambda x: x.rage) if fs else None
        e is not None and ctrl(b, u, e, '沉默', 2, sure=True)
        say(b, u, '顺风锁江')
    else:
        bf(b, u, u, 'speed', -0.20, 2)
        say(b, u, '逆风，楼船搁浅')

T('蒋钦', '被动', '举仇荐贤',
  '攻击过蒋钦的敌人中兵力最低者，被蒋钦“举荐”为都督：其受到同阵营的猜忌，怒气每回合-10；蒋钦阵亡时，我方攻击最高者继承其志：攻击+20%',
  taken=lambda b, u, s, d: (s.alive and s.side != u.side and st(u).__setitem__('jq', s)),
  round=lambda b, u: ((lambda e: e is not None and e.alive and rage(e, -10))(st(u).get('jq'))),
  death=lambda b, u: ((lambda a: a is not None and P(a, 'atk', 0.20) and say(b, u, f'{a.name}继承蒋钦之志：攻击+20%', a))(
      max(team(b, u) or [None], key=lambda x: x.stat('武勇')) if team(b, u) else None)))

T('诸葛瑾', '奇谋', '温言劝和',
  '温言劝和：我方与敌方兵力最低者各回复10%兵力；诸葛瑾再私下宽慰我方随机一人，清除其全部负面并+15怒气；若敌方有诸葛亮，诸葛瑾心绪难平：自己怒气-15',
  cast={'full': lambda b, u, sk, p: _quanhe(b, u)})


def _quanhe(b, u):
    heal(b, u, low(team(b, u)), 0.10, '劝和')
    heal(b, u, low(foes(b, u)), 0.10, '劝和')
    a = pick(b, mates(b, u)) or u
    while drop_debuff(a):
        pass
    rage(a, 15)
    say(b, u, '温言劝和', a)
    if any(x.name == '诸葛亮' for x in foes(b, u)):
        rage(u, -15)
        say(b, u, '对面是诸葛亮，心绪难平')

T('诸葛瑾', '被动', '宽厚',
  '每回合开始安抚：我方怒气最低者+10怒气；我方每有一人身处控制，诸葛瑾“容而不怒”回复4%兵力',
  round=lambda b, u: ((lambda a: a is not None and rage(a, 10))(low_rage(team(b, u))),
                      (lambda c: c and heal(b, u, u, 0.04 * c, '宽厚'))(
                          sum(1 for a in team(b, u) if any(a.status.get(k) for k in CTRL_KINDS)))))


def low_rage(ls):
    return min(ls, key=lambda x: x.rage) if ls else None

T('贺齐', '奇谋', '盛兵耀武',
  '盛兵耀武：我方全体攻击+18%、速度+12%（1回合）；贺齐生性奢侈，兵甲华贵：开战时即耗尽家资，自身兵力上限-12%',
  cast={'full': lambda b, u, sk, p: ([bf(b, u, a, 'atk', 0.18, 1) or bf(b, u, a, 'speed', 0.12, 1) for a in team(b, u)],
                                     say(b, u, '盛兵耀武'))},
  start=lambda b, u: (setattr(u, 'max_hp', int(u.max_hp * 0.88)), setattr(u, 'hp', min(u.hp, u.max_hp)),
                      say(b, u, '家资尽散于兵甲：兵力上限-12%')))

T('孙皓', '奇谋', '酷刑',
  '对敌方单体施以酷刑：220%伤害并恐惧2回合；25%残暴过头，激起敌方同仇：敌方全体攻击+15%（2回合）',
  cast={'full': lambda b, u, sk, p: _kuxing(b, u)})


def _kuxing(b, u):
    t = tg(b, u)
    if t is None:
        return
    hit(b, u, t, 2.2, '酷刑')
    t.alive and ctrl(b, u, t, '恐惧', 2, sure=True)
    if rg(b, 0.25):
        for e in foes(b, u):
            bf(b, u, e, 'atk', 0.15, 2)
        say(b, u, '残暴过头，敌方同仇敌忾')

T('孙皓', '被动', '杀戮',
  '每击杀一人，攻击+15%（最多+45%）；但暴君令人心寒，每击杀一人我方随机一人恐惧1回合',
  kill=lambda b, u, t: (n(u, 'sl') < 3 and (st(u).__setitem__('sl', n(u, 'sl') + 1), P(u, 'atk', 0.15)),
                        (lambda a: a is not None and a is not u and a.status.__setitem__('恐惧', 1)
                         and say(b, u, f'暴虐令{a.name}心寒：恐惧', a))(pick(b, mates(b, u)))))

T('潘璋', '战法', '立垒',
  '筑垒自守：我方全体获得护盾（威仪×1.5）、减伤+15%（2回合）；筑垒耗力，潘璋这2回合攻击-10%',
  cast={'full': lambda b, u, sk, p: ([shield(b, u, a, 1.5, '立垒') or bf(b, u, a, 'dr', 0.15, 2) for a in team(b, u)],
                                     bf(b, u, u, 'atk', -0.10, 2), say(b, u, '立垒自守'))})

T('潘璋', '奇谋', '绊马索',
  '布下绊马索：对敌方速度最高的武将造成160%伤害并眩晕——目标是骑兵则2回合，不是骑兵则只有1回合',
  cast={'full': lambda b, u, sk, p: _banmasuo(b, u)})


def _banmasuo(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.speed())
    hit(b, u, e, 1.6, '绊马索')
    e.alive and ctrl(b, u, e, '眩晕', 2 if e.troop == '骑兵' else 1, sure=True)

T('潘璋', '被动', '夺刀',
  '敌方武将阵亡时，潘璋50%夺取其兵器：永久获得其最高一项属性的10%；夺的是关羽的青龙偃月刀，则改为攻击+30%',
  foe_death=lambda b, u, s, d: _duodao(b, u, d))


def _duodao(b, u, d):
    if not rg(b, 0.5):
        return
    if d.name == '关羽':
        P(u, 'atk', 0.30)
        say(b, u, '夺得青龙偃月刀：攻击+30%')
    else:
        k = max(('武勇', '智谋', '统御', '机变', '威仪', '天命'), key=lambda x: d.perm.get('stat_' + x, 0))
        P(u, 'stat_' + k, 0.10)
        say(b, u, f'夺{d.name}兵器：{k}+10%')

T('虞翻', '战法', '狂直怒谏',
  '犯颜怒谏：对敌方全体造成170%策略伤害并附加2层虚弱；言辞太直，25%触怒主公：虞翻被贬，下回合无法施计',
  cast={'full': lambda b, u, sk, p: ([hit(b, u, e, 1.7, '狂直怒谏', strategy=True) or dot(b, u, e, '虚弱', 2, 2) for e in list(foes(b, u))],
                                     rg(b, 0.25) and u.status.__setitem__('沉默', 2) and say(b, u, '触怒主公：被贬，下回合无法施计'))})

T('虞翻', '奇谋', '易卦',
  '起卦问天，卦象三选一：吉——我方全体回复12%兵力；凶——敌方全体攻击-15%（2回合）；咎——卦身自负，场上随机一人（不分敌我）受120%策略伤害',
  cast={'full': lambda b, u, sk, p: _yigua(b, u)})


def _yigua(b, u):
    r = b.rng.randrange(3)
    if r == 0:
        for a in team(b, u):
            heal(b, u, a, 0.12, '吉卦')
        say(b, u, '得吉卦：我方全体回复12%兵力')
    elif r == 1:
        for e in foes(b, u):
            bf(b, u, e, 'atk', -0.15, 2)
        say(b, u, '得凶卦：敌方全体攻击-15%')
    else:
        t = pick(b, [x for x in b.units if x.alive and not x.is_summon])
        t is not None and hit(b, u, t, 1.2, '咎卦', strategy=True)
        say(b, u, '得咎卦：卦身自负', t)

T('虞翻', '被动', '毒舌',
  '受到攻击时40%反唇相讥：攻击者怒气-12、效果命中-10%（1回合），虞翻得6怒气；讥讽的对象是孙策则口服心服，改为虞翻怒气-10',
  taken=lambda b, u, s, d: _dushe(b, u, s))


def _dushe(b, u, s):
    if not (s.alive and rg(b, 0.4)):
        return
    if s.name == '孙策':
        rage(u, -10)
        say(b, u, '不敢讥讽孙郎', s)
    else:
        rage(s, -12)
        bf(b, u, s, 'effect_hit', -0.10, 1)
        rage(u, 6)
        say(b, u, '反唇相讥', s)

T('全琮', '奇谋', '重金招诱',
  '重金招诱敌方兵力最低者：其兵力不高于25%时有50%倒戈一击，攻击其同伙（150%）；未倒戈则他白拿了钱：回复10%兵力',
  cast={'full': lambda b, u, sk, p: _zhaoyou(b, u)})


def _zhaoyou(b, u):
    e = low(foes(b, u))
    if e is None:
        return
    o = pick(b, [x for x in foes(b, u) if x is not e])
    if hpr(e) <= 0.25 and o is not None and rg(b, 0.5):
        hit(b, e, o, 1.5, '倒戈一击')
        say(b, u, f'{e.name}收了钱倒戈', e)
    else:
        heal(b, u, e, 0.10, '拿钱不办事')
        say(b, u, f'{e.name}拿了钱却不办事', e)

T('全琮', '被动', '争功',
  '每回合开始与我方兵力最高的友军合兵：二人各回复4%兵力；那人若是朱桓，二人争功：各攻击+8%（1回合）',
  round=lambda b, u: _zhenggong(b, u))


def _zhenggong(b, u):
    a = high(mates(b, u))
    if a is None:
        return
    heal(b, u, a, 0.04, '合兵')
    heal(b, u, u, 0.04, '合兵')
    if a.name == '朱桓':
        bf(b, u, a, 'atk', 0.08, 1)
        bf(b, u, u, 'atk', 0.08, 1)
        say(b, u, '与朱桓争功：各攻击+8%', a)

T('董袭', '奇谋', '五楼船',
  '督五楼船压江：我方全体获得护盾（威仪×1.8）；楼船高大笨重，我方全体效果抗性-15%（2回合）',
  cast={'full': lambda b, u, sk, p: ([shield(b, u, a, 1.8, '五楼船') for a in team(b, u)],
                                     [bf(b, u, a, 'resist', -0.15, 2) for a in team(b, u)],
                                     say(b, u, '五楼船压江'))})

T('董袭', '被动', '船覆',
  '董袭身长八尺、武力过人：每受一次攻击，攻击+6%（最多+36%）；兵力低于20%时楼船将倾——董袭阵亡时江水翻涌：敌方全体怒气-20',
  taken=lambda b, u, s, d: ramp(u, 'cc', 0.06, 0.36),
  death=lambda b, u: ([rage(e, -20) for e in foes(b, u)], say(b, u, '楼船倾覆：敌方全体怒气-20')))

T('韩当', '奇谋', '解烦营',
  '率解烦营：清除我方全体各1个负面，每解除一个对随机敌人造成80%伤害；一个也没解除，韩当白走一趟：自身怒气-20',
  cast={'full': lambda b, u, sk, p: _jiefan(b, u)})


def _jiefan(b, u):
    k = 0
    for a in team(b, u):
        if drop_debuff(a):
            k += 1
            hit(b, u, pick(b, foes(b, u)), 0.8, '解烦')
    if k == 0:
        rage(u, -20)
    say(b, u, f'解烦营：解除{k}个负面')

T('韩当', '被动', '回马射',
  '受到位于后排的敌人攻击时50%回马一箭：反击90%并使其速度-15%（1回合）',
  taken=lambda b, u, s, d: (s.alive and s.row == 'back' and rg(b, 0.5)
                            and (hit(b, u, s, 0.9, '回马射'), bf(b, u, s, 'speed', -0.15, 1),
                                 say(b, u, '回马一箭', s))))

T('顾雍', '战法', '密陈',
  '不言而密陈于主公：主将攻击+30%、效果命中+20%（2回合）',
  cast={'full': lambda b, u, sk, p: _michen(b, u)})


def _michen(b, u):
    m = _leader(b, u)
    if m is not None:
        bf(b, u, m, 'atk', 0.30, 2)
        bf(b, u, m, 'effect_hit', 0.20, 2)
        say(b, u, f'密陈于{m.name}', m)

T('顾雍', '奇谋', '默察',
  '沉默不言，暗中观察：敌方全体露出破绽，效果抗性-15%（2回合）',
  cast={'full': lambda b, u, sk, p: ([bf(b, u, e, 'resist', -0.15, 2) for e in foes(b, u)],
                                     say(b, u, '默察：看破敌方破绽'))})

T('顾雍', '被动', '清正',
  '寡言少饮：免疫沉默与魅惑；每回合开始，我方身上的负面若不少于3个，顾雍逐一清点：随机清除其中2个',
  start=lambda b, u: (u.control_immune_extra.update(('沉默', '魅惑')), say(b, u, '清正：免疫沉默与魅惑')),
  round=lambda b, u: _qingzheng(b, u))


def _qingzheng(b, u):
    ts = team(b, u)
    if sum(_debuffs(a) for a in ts) < 3:
        return
    for _ in range(2):
        c = [a for a in ts if _debuffs(a)]
        a = pick(b, c)
        a is not None and drop_debuff(a)
    say(b, u, '清点朝政：清除2个负面')

T('张纮', '战法', '笺表',
  '起草笺表：我方全体怒气+12、回复8%兵力；主将亲自过目，再+20怒气',
  cast={'full': lambda b, u, sk, p: ([(rage(a, 12), heal(b, u, a, 0.08, '笺表')) for a in team(b, u)],
                                     (lambda m: m is not None and rage(m, 20))(_leader(b, u)), say(b, u, '笺表陈事'))})

T('张纮', '奇谋', '固国',
  '献“固国”之策：我方全体减伤+15%（2回合）；并点破敌方武勇最高者的软肋：其策略伤害-30%（2回合）',
  cast={'full': lambda b, u, sk, p: _guguo(b, u)},
  round=lambda b, u: _guguo_end(b, u))


def _guguo(b, u):
    for a in team(b, u):
        bf(b, u, a, 'dr', 0.15, 2)
    fs = foes(b, u)
    if fs:
        e = max(fs, key=lambda x: x.stat('武勇'))
        P(e, 'strategy_dmg', -0.30)
        st(e)['gr'] = (b.round + 2, e)
        say(b, u, f'点破{e.name}的软肋：策略伤害-30%', e)


def _guguo_end(b, u):
    g = st(u).get('gr')
    if g and g[0] == b.round and g[1].alive:
        P(g[1], 'strategy_dmg', 0.30)
        st(u)['gr'] = None


T('张纮', '被动', '察言',
  '每回合开始察言观色：敌方怒气最高者若怒气不低于80，即被识破：怒气-25；敌营无人蓄势，则我方随机一人+12怒气',
  round=lambda b, u: _chayan(b, u))


def _chayan(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.rage)
    if e.rage >= 80:
        rage(e, -25)
        say(b, u, f'识破{e.name}的蓄势：怒气-25', e)
    else:
        a = pick(b, team(b, u))
        a is not None and rage(a, 12)

T('吕范', '战法', '整军',
  '整军经武：我方全体速度+12%（2回合）并各清除1个负面；军法太严，我方随机一人心中抱怨：怒气-10',
  cast={'full': lambda b, u, sk, p: ([bf(b, u, a, 'speed', 0.12, 2) for a in team(b, u)],
                                     [drop_debuff(a) for a in team(b, u)],
                                     (lambda a: a is not None and rage(a, -10))(pick(b, mates(b, u))), say(b, u, '整军'))})

T('吕范', '奇谋', '查账',
  '清点军费：敌方每人被查账怒气-8，查出的怒气全数转给我方怒气最低者；20%查出的贪腐出在自己人：我方随机一人怒气清零',
  cast={'full': lambda b, u, sk, p: _chazhang(b, u)})


def _chazhang(b, u):
    got = 0
    for e in foes(b, u):
        got += -rage(e, -8)
    a = low_rage(team(b, u))
    a is not None and rage(a, got)
    if rg(b, 0.2):
        c = pick(b, team(b, u))
        if c is not None:
            c.rage = 0.0
            say(b, u, f'查出{c.name}贪腐：怒气清零', c)

T('步骘', '战法', '传檄',
  '一纸传檄而定：敌方随机两人各有30%望风归降：2回合内攻击-25%；不降者受150%策略伤害',
  cast={'full': lambda b, u, sk, p: _chuanxi(b, u)})


def _chuanxi(b, u):
    for e in (b.rng.sample(foes(b, u), 2) if len(foes(b, u)) >= 2 else list(foes(b, u))):
        if rg(b, 0.3):
            bf(b, u, e, 'atk', -0.25, 2)
            say(b, u, f'{e.name}望风归降', e)
        else:
            hit(b, u, e, 1.5, '传檄讨逆', strategy=True)

T('步骘', '奇谋', '忍辱负重',
  '忍辱负重：本回合受到的伤害-40%，并把屈辱记下：每被攻击一次，下回合策略伤害+8%（最多+40%）；本回合若没人来打，步骘白忍：怒气-20',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('rr', b.round), bf(b, u, u, 'dr', 0.40, 2),
                                     say(b, u, '忍辱负重'))},
  taken=lambda b, u, s, d: (st(u).get('rr') == b.round and st(u).__setitem__('rn', min(5, n(u, 'rn') + 1))),
  round=lambda b, u: _renru(b, u))


def _renru(b, u):
    if st(u).get('rr') == b.round - 1:
        st(u)['rr'] = None
        k = n(u, 'rn')
        st(u)['rn'] = 0
        if k:
            bf(b, u, u, 'strategy', 0.08 * k, 1)
            say(b, u, f'化辱为力：策略伤害+{k * 8}%')
        else:
            rage(u, -20)

T('步骘', '被动', '宽雅',
  '友军兵力低于30%时受到攻击，步骘好言宽慰：为其回复6%兵力并+5怒气',
  ally_hit=lambda b, u, d, s: (d is not u and d.alive and hpr(d) < 0.30
                               and (heal(b, u, d, 0.06, '宽慰'), rage(d, 5), say(b, u, f'宽慰{d.name}', d))))

T('丁奉', '被动', '短兵',
  '兵刃短：对敌方后排伤害-25%；对前排伤害+30%，且对同一目标每多打一次伤害再+8%（无上限）',
  predmg=lambda b, u, t, sk: (0.75 if t.row == 'back' else 1.30 * (1 + 0.08 * n(u, 'tn'))) if u.alive else 1.0,
  dealt=lambda b, u, t: (st(u).__setitem__('tn', n(u, 'tn') + 1 if st(u).get('tg') is t and t.row != 'back' else (1 if t.row != 'back' else 0)),
                         st(u).__setitem__('tg', t)))

T('薛综', '战法', '嘲使',
  '以言辞嘲弄敌方智谋最高者：沉默1回合、效果命中-20%（2回合）；对方智谋若在薛综之上，薛综反被讥笑：攻击-10%（1回合）',
  cast={'full': lambda b, u, sk, p: _chaoshi(b, u)})


def _chaoshi(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.stat('智谋'))
    if ctrl(b, u, e, '沉默', 1, sure=True):
        bf(b, u, e, 'effect_hit', -0.20, 2)
        say(b, u, f'嘲弄{e.name}', e)
    if e.stat('智谋') > u.stat('智谋'):
        bf(b, u, u, 'atk', -0.10, 1)
        say(b, u, '反被讥笑')

T('薛综', '奇谋', '急智',
  '急中生智，妙语三选一：敌方全体怒气-15；我方全体回复10%兵力；敌方随机两人被撩拨互殴（各120%）',
  cast={'full': lambda b, u, sk, p: _jizhi(b, u)})


def _jizhi(b, u):
    r = b.rng.randrange(3)
    fs = foes(b, u)
    if r == 0:
        for e in fs:
            rage(e, -15)
        say(b, u, '妙语：敌方全体怒气-15')
    elif r == 1:
        for a in team(b, u):
            heal(b, u, a, 0.10, '妙语')
        say(b, u, '妙语：我方全体回复10%兵力')
    elif len(fs) >= 2:
        a, c = b.rng.sample(fs, 2)
        hit(b, a, c, 1.2, '被撩拨互殴')
        hit(b, c, a, 1.2, '被撩拨互殴')
        say(b, u, f'妙语：{a.name}与{c.name}互殴')

T('薛综', '被动', '讲读',
  '每回合开始讲学：随机友军效果命中+10%（1回合）；听讲的若是智谋高于武勇之人，大有进益：再+5怒气',
  round=lambda b, u: _jiangdu(b, u))


def _jiangdu(b, u):
    a = pick(b, team(b, u))
    if a is None:
        return
    bf(b, u, a, 'effect_hit', 0.10, 1)
    if a.stat('智谋') > a.stat('武勇'):
        rage(a, 5)
    say(b, u, f'为{a.name}讲读', a)


# ---------------------------------------------------------------- 补：吴国散将

T('甘宁', '被动', '锦帆铃',
  '船头挂铃、行劫江上：每次受到攻击，都从攻击者身上咬下6点怒气归自己；累计咬到30点时铃响一声，我方全体+5怒气',
  taken=lambda b, u, s, d: _lingxiang(b, u, s))


def _lingxiang(b, u, s):
    if not s.alive or s.side == u.side:
        return
    got = -rage(s, -6)
    if got <= 0:
        return
    rage(u, got)
    st(u)['lx'] = n(u, 'lx') + got
    if n(u, 'lx') >= 30:
        st(u)['lx'] = n(u, 'lx') - 30
        for a in team(b, u):
            rage(a, 5)
        say(b, u, '锦帆铃响：我方全体怒气+5', s)

T('太史慈', '被动', '六十日之约',
  '开战时与随机一名敌人立下六十日之约：第6回合开始时太史慈若还在场，便如约而至——对其造成300%伤害并眩晕1回合；赴约之前太史慈不争功：攻击-10%',
  start=lambda b, u: (P(u, 'atk', -0.10), (lambda e: e is not None and st(u).__setitem__('yue', e)
                                            and say(b, u, f'与{e.name}约定：六十日之后必来', e))(pick(b, foes(b, u)))),
  round=lambda b, u: _fuyue(b, u))


def _fuyue(b, u):
    e = st(u).get('yue')
    if b.round == 6 and e is not None:
        st(u)['yue'] = None
        P(u, 'atk', 0.10)
        if e.alive:
            hit(b, u, e, 3.0, '如约而至')
            e.alive and ctrl(b, u, e, '眩晕', 1, sure=True)
            say(b, u, f'六十日已到，如约而至：{e.name}', e)
        else:
            say(b, u, '六十日已到，可惜约期之人已不在')

T('黄盖', '被动', '苦肉取信',
  '黄盖每挨一次打，打他的人就多信他一分：效果抗性-3%（每人最多5次）；黄盖兵力低于30%时，敌方对他的诈降深信不疑：效果命中+20%',
  taken=lambda b, u, s, d: _kulei(b, u, s),
  round=lambda b, u: delta(u, 'kh', 'effect_hit', 0.20, 1 if hpr(u) < 0.3 else 0))


def _kulei(b, u, s):
    k = st(u)
    if s is None or not s.alive or s.side == u.side:
        return
    if k.get('kr') is s or k.get('krn', 0) >= 5:
        return
    k['kr'] = s
    k['krn'] = k.get('krn', 0) + 1
    P(s, 'resist', -0.03)
    say(b, u, f'{s.name}对黄盖少了戒心：效果抗性-3%', s)

T('贺齐', '被动', '收编部曲',
  '贺齐每击杀一名敌人，就收编其部曲：召唤1名山越兵（35%属性，2回合，同时最多3具）',
  kill=lambda b, u, t: (len([x for x in b.units if x.is_summon and x.alive and x.side == u.side]) < 3
                        and summon(b, u, 1, 0.35, 2, '山越兵') is None and say(b, u, f'收编{t.name}的部曲')))

T('吕范', '被动', '白衣渡江',
  '主将兵力首次低于30%时，吕范白衣渡江来援：为主将回复10%兵力、减伤+20%（1回合）；每场2次',
  round=lambda b, u: _dujiang(b, u))


def _dujiang(b, u):
    ts = team(b, u)
    if not ts or ts[0] is u or n(u, 'dj') >= 2:
        return
    m = ts[0]
    if hpr(m) < 0.30 and st(u).get('djf') != m:
        st(u)['djf'] = m
        st(u)['dj'] = n(u, 'dj') + 1
        heal(b, u, m, 0.10, '白衣渡江')
        bf(b, u, m, 'dr', 0.20, 1)
        say(b, u, f'白衣渡江来援：{m.name}回复10%兵力、减伤+20%', m)
    elif hpr(m) >= 0.30:
        st(u)['djf'] = None
