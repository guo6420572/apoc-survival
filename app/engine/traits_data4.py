# -*- coding: utf-8 -*-
"""人物特性数据（四）：群雄。写法见 traits.py 顶部说明。"""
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


def _foe_leader(b, u):
    for x in b.units:
        if x.side != u.side and not x.is_summon:
            return x
    return None


def _dots_of(a):
    return sum(v.get('stacks', 1) for k, v in a.dots.items() if k in ('剧毒', '灼烧', '雷印'))


# ---------------------------------------------------------------- 群

T('祝融夫人', '被动', '五口飞刀',
  '背后插五口飞刀：每次出手掷出一口，追加100%伤害并附加1层灼烧（每场5口）；五口掷尽后飞刀已空，攻击-15%',
  after=lambda b, u: _feidao(b, u))


def _feidao(b, u):
    if n(u, 'fd') >= 5:
        return
    st(u)['fd'] = n(u, 'fd') + 1
    t = pick(b, foes(b, u))
    if t is None:
        return
    hit(b, u, t, 1.0, '飞刀')
    t.alive and dot(b, u, t, '灼烧', 1, 2)
    if n(u, 'fd') == 5:
        P(u, 'atk', -0.15)
    say(b, u, f'掷出第{n(u, "fd")}口飞刀', t)

T('华雄', '被动', '连斩',
  '每斩一将，提头来见：攻击+15%、怒气+20；此后连续2回合无人可斩，锐气便堕：攻击-10%（最多3次）',
  kill=lambda b, u, t: (P(u, 'atk', 0.15), rage(u, 20), st(u).__setitem__('kr', b.round),
                        say(b, u, f'斩{t.name}于马下：攻击+15%')),
  round=lambda b, u: (b.round - st(u).get('kr', 0) >= 2 and n(u, 'drop') < 3
                      and (st(u).__setitem__('drop', n(u, 'drop') + 1), P(u, 'atk', -0.10),
                           say(b, u, '两回合无人可斩，锐气渐堕：攻击-10%'))))

T('沮授', '被动', '缓兵疲敌',
  '敌方每有一人怒气达到80，沮授便劝主上缓战：每回合开始敌方每人怒气-5，收来的怒气全给我方怒气最低者；敌方无人蓄势时，沮授调度落空：自己怒气-10',
  round=lambda b, u: _pindi(b, u))


def _pindi(b, u):
    fs = foes(b, u)
    if not fs:
        return
    if max(x.rage for x in fs) >= 80:
        got = 0
        for e in fs:
            got += -rage(e, -5)
        a = min(team(b, u), key=lambda x: x.rage)
        rage(a, got)
        say(b, u, '缓兵疲敌：敌方怒气-5，转给我方', a)
    else:
        rage(u, -10)

T('田丰', '被动', '谏而不从',
  '每回合直谏：50%被采纳，我方武勇最高者攻击+12%（1回合）；50%被斥退，田丰怒气+20，但刚而犯上：自身受到的伤害+10%（1回合）。主将是袁绍时，被斥的概率升到70%',
  round=lambda b, u: _jian(b, u))


def _jian(b, u):
    m = _foe_leader
    leader = None
    ts = team(b, u)
    if ts:
        leader = ts[0]
    p_bad = 0.7 if (leader is not None and leader.name == '袁绍') else 0.5
    if rg(b, p_bad):
        rage(u, 20)
        bf(b, u, u, 'dr', -0.10, 1)
        say(b, u, '直谏被斥退：怒气+20')
    else:
        a = max(ts, key=lambda x: x.stat('武勇')) if ts else None
        a is not None and bf(b, u, a, 'atk', 0.12, 1)
        say(b, u, '谏言被采纳', a)

T('公孙瓒', '被动', '白马义从',
  '开战时我方全体速度+12%，骑兵再攻击+15%；公孙瓒眼里只有白马：非骑兵友军减伤-5%；每有一名我方骑兵阵亡，公孙瓒攻击-10%',
  start=lambda b, u: ([P(a, 'speed', 0.12) for a in team(b, u)]
                     + [P(a, 'atk', 0.15) if a.troop == '骑兵' else P(a, 'dr', -0.05) for a in team(b, u)]
                     + [say(b, u, '白马义从：我方速度+12%')]),
  ally_death=lambda b, u, x: (x.troop == '骑兵' and P(u, 'atk', -0.10)
                              and say(b, u, f'义骑兵折损：攻击-10%')))

T('马腾', '被动', '结好羌胡',
  '每回合开始与随机一名友军约为兄弟：二人各回复5%兵力、各+6怒气；30%对方是羌胡性子、说翻脸就翻脸：反偷走马腾10点怒气',
  round=lambda b, u: _qianghu(b, u))


def _qianghu(b, u):
    a = pick(b, mates(b, u))
    if a is None:
        return
    if rg(b, 0.3):
        got = -rage(u, -10)
        rage(a, got)
        say(b, u, f'与{a.name}反目：被夺{int(got)}点怒气', a)
    else:
        heal(b, u, u, 0.05, '约为兄弟')
        heal(b, u, a, 0.05, '约为兄弟')
        rage(u, 6)
        rage(a, 6)
        say(b, u, f'与{a.name}约为兄弟', a)

T('张梁', '奇谋', '妖雷阵',
  '布下妖雷阵：对敌方全体造成120%策略伤害并附加1层雷印；每命中一人有25%天雷反噬，张梁自损4%兵力',
  cast={'full': lambda b, u, sk, p: [_yaolei(b, u, e) for e in list(foes(b, u))]})


def _yaolei(b, u, e):
    hit(b, u, e, 1.2, '妖雷阵', strategy=True)
    e.alive and dot(b, u, e, '雷印', 1, 2)
    if rg(b, 0.25) and u.hp > u.max_hp * 0.08:
        u.hp -= int(u.max_hp * 0.04)
        say(b, u, '天雷反噬')

T('张梁', '被动', '聚雷',
  '敌方身上的雷印每有一层，张梁策略伤害+3%（随层数增减）',
  round=lambda b, u: delta(u, 'jl', 'strategy_dmg', 0.03,
                           sum(v.get('stacks', 1) for e in foes(b, u) for k, v in e.dots.items() if k == '雷印')))

T('鞠义', '被动', '先登克骑',
  '先登死士伏于盾后：对骑兵伤害+50%，受到骑兵伤害-40%；对非骑兵伤害-15%；每有一名敌方骑兵阵亡，鞠义攻击+12%',
  predmg=lambda b, u, t, sk: (1.5 if t.troop == '骑兵' else 0.85),
  taken=lambda b, u, s, d: (s.alive and s.troop == '骑兵' and u.hp > 0 and heal(b, u, u, d * 0.4 / max(1, u.max_hp), '拒马')),
  foe_death=lambda b, u, s, d: (d.troop == '骑兵' and P(u, 'atk', 0.12) and say(b, u, '破敌骑兵：攻击+12%')))

T('沙摩柯', '奇谋', '毒箭',
  '一箭射去：对敌方单体造成170%伤害并附加2层剧毒；射的是甘宁则这一箭又准又狠：伤害+150%；25%只擦破皮：只附加1层',
  cast={'full': lambda b, u, sk, p: _dujian(b, u)})


def _dujian(b, u):
    t = tg(b, u)
    if t is None:
        return
    hit(b, u, t, 1.7 * (2.5 if t.name == '甘宁' else 1.0), '毒箭')
    t.alive and dot(b, u, t, '剧毒', 1 if rg(b, 0.25) else 2, 3)

T('沙摩柯', '被动', '嗜血',
  '每次击杀敌人回复20%兵力、暴击率+10%（最多+30%）；但兵力高于80%时蛮王懈怠：攻击-15%',
  kill=lambda b, u, t: (heal(b, u, u, 0.20, '嗜血'), ramp(u, 'sx', 0.10, 0.30, 'crit')),
  round=lambda b, u: delta(u, 'xd', 'atk', -0.15, 1 if hpr(u) > 0.8 else 0))

T('纪灵', '奇谋', '三尖刀硬撼',
  '抡起五十斤三尖刀硬撼敌方单体：260%伤害，自己也要挨目标一记反击（80%）；对手若是关羽，三十合不分胜负：二人各再补一刀（各120%）',
  cast={'full': lambda b, u, sk, p: _yinghan(b, u)})


def _yinghan(b, u):
    t = tg(b, u)
    if t is None:
        return
    hit(b, u, t, 2.6, '硬撼')
    if t.alive:
        hit(b, t, u, 0.8, '硬撼反击')
    if t.name == '关羽' and t.alive and u.alive:
        hit(b, u, t, 1.2, '三十合')
        t.alive and hit(b, t, u, 1.2, '三十合')
        say(b, u, '与关羽三十合不分胜负', t)

T('纪灵', '被动', '重刀',
  '三尖刀重：攻击+15%、速度-10%；兵力低于一半时情急拼命：速度改为+20%、攻击+5%',
  start=lambda b, u: (P(u, 'atk', 0.15), P(u, 'speed', -0.10)),
  round=lambda b, u: delta(u, 'zd', 'speed', 0.30, 1 if hpr(u) < 0.5 else 0))


T('张宝', '奇谋', '撒豆成兵',
  '撒豆成兵：召唤2名黄巾力士（50%属性，3回合）；30%法术失灵，豆子只是豆子：只召来1名，张宝被敌方嘲笑：嘲讽1回合',
  cast={'full': lambda b, u, sk, p: _sadou(b, u)})


def _sadou(b, u):
    if rg(b, 0.3):
        summon(b, u, 1, 0.50, 3, '黄巾力士')
        u.status['嘲讽'] = 1
        u.taunt_source = None
        say(b, u, '豆子只是豆子：法术失灵')
    else:
        summon(b, u, 2, 0.50, 3, '黄巾力士')
        say(b, u, '撒豆成兵')

T('张宝', '被动', '贴符',
  '每回合开始给随机友军贴一张符：40%灵验，护盾（威仪×1.2）；40%平常，效果抗性+10%（1回合）；20%贴反了，其攻击-8%（1回合）',
  round=lambda b, u: _tiefu(b, u))


def _tiefu(b, u):
    a = pick(b, team(b, u))
    if a is None:
        return
    r = b.rng.random()
    if r < 0.4:
        shield(b, u, a, 1.2, '灵符')
        t = '灵验'
    elif r < 0.8:
        bf(b, u, a, 'resist', 0.10, 1)
        t = '平常'
    else:
        bf(b, u, a, 'atk', -0.08, 1)
        t = '贴反了'
    say(b, u, f'给{a.name}贴符：{t}', a)

T('朱儁', '被动', '擒贼斩帅',
  '敌方主将兵力首次低于30%时，朱儁挥军斩帅：立即对其造成250%伤害（每场1次）；没斩掉便是纵虎归山，朱儁减伤-15%',
  round=lambda b, u: _zhanhuai(b, u))


def _zhanhuai(b, u):
    e = _foe_leader(b, u)
    if e is not None and e.alive and hpr(e) < 0.30 and once(u, 'zs'):
        hit(b, u, e, 2.5, '斩帅')
        if e.alive:
            P(u, 'dr', -0.15)
            say(b, u, '纵虎归山：减伤-15%')

T('徐荣', '奇谋', '汴水伏兵',
  '在汴水设伏：对敌方后排造成190%伤害并眩晕1回合；敌军主将是曹操时，这一战刻骨铭心：伤害翻倍；50%伏兵被斥候识破：伤害减半',
  cast={'full': lambda b, u, sk, p: _bianshui(b, u)})


def _bianshui(b, u):
    m = 1.9 * (2.0 if (named(b, u, '曹操') and _foe_leader(b, u) is not None
                       and _foe_leader(b, u).name == '曹操') else 1.0)
    if rg(b, 0.5):
        m *= 0.5
        say(b, u, '伏兵被识破')
    for e in back(b, u):
        hit(b, u, e, m, '汴水伏兵')
        e.alive and ctrl(b, u, e, '眩晕', 1, sure=True)

T('徐荣', '被动', '凉州悍卒',
  '每回合首次受到攻击时35%反冲：反击110%；自身兵力高于70%时，久经战阵：减伤+10%',
  taken=lambda b, u, s, d: _hanzu(b, u, s),
  round=lambda b, u: delta(u, 'hz', 'dr', 0.10, 1 if hpr(u) > 0.7 else 0))


def _hanzu(b, u, s):
    if st(u).get('hz') != b.round:
        st(u)['hz'] = b.round
        if rg(b, 0.35):
            s.alive and hit(b, u, s, 1.1, '反冲')

T('文丑', '被动', '延津奋武',
  '敌众我寡时奋武：敌方每比我方多一人，攻击+10%、暴击率+8%；敌方主将阵亡时文丑争功冒进：速度+25%，但减伤-15%',
  round=lambda b, u: (delta(u, 'yc', 'atk', 0.10, max(0, len(foes(b, u)) - len(team(b, u)))),
                      delta(u, 'yc', 'crit', 0.08, max(0, len(foes(b, u)) - len(team(b, u))))),
  foe_death=lambda b, u, s, d: (d is _foe_leader(b, u) and P(u, 'speed', 0.25) and P(u, 'dr', -0.15)
                                and say(b, u, '争功冒进：速度+25%，减伤-15%')))

T('李儒', '被动', '催毒',
  '每回合开始催动毒火：敌方身上每一层持续伤害有20%立即发作一次（60%策略伤害）；敌方无人中毒带火时，李儒无计可施：自己怒气-10',
  round=lambda b, u: _cuidu(b, u))


def _cuidu(b, u):
    fs = foes(b, u)
    total = sum(_dots_of(e) for e in fs)
    if total == 0:
        rage(u, -10)
        return
    for e in list(fs):
        for _ in range(_dots_of(e)):
            if e.alive and rg(b, 0.2):
                hit(b, u, e, 0.6, '催毒', strategy=True)

T('张燕', '奇谋', '来去如风',
  '率黑山军掠阵而过：对敌方全体造成100%伤害，顺手劫掠：敌方每人-6怒气，全归张燕；20%归路被截，张燕眩晕1回合',
  cast={'full': lambda b, u, sk, p: _rufeng(b, u)})


def _rufeng(b, u):
    got = 0
    for e in list(foes(b, u)):
        hit(b, u, e, 1.0, '来去如风')
        got += -rage(e, -6)
    rage(u, got)
    say(b, u, f'劫掠：共夺{int(got)}点怒气')
    if rg(b, 0.2):
        u.status['眩晕'] = 1
        say(b, u, '归路被截：眩晕')

T('张燕', '被动', '聚众',
  '每回合开始30%有山贼来投：召唤1名黑山贼（40%属性，2回合，同时最多3具）；张燕一死，贼众即散',
  round=lambda b, u: (rg(b, 0.3) and len([x for x in b.units if x.is_summon and x.alive and x.side == u.side]) < 3
                      and summon(b, u, 1, 0.40, 2, '黑山贼') is None and say(b, u, '山贼来投')))

T('颜良', '被动', '慑其锐气',
  '开战时横刀立马，敌方全体怒气-20；但颜良自恃勇武、轻敌无备：首回合减伤-15%。每斩一将攻击+10%',
  start=lambda b, u: ([rage(e, -20) for e in foes(b, u)], bf(b, u, u, 'dr', -0.15, 1), say(b, u, '横刀立马：敌方怒气-20')),
  kill=lambda b, u, t: ramp(u, 'yl', 0.10, 0.50))

T('张鲁', '被动', '施符水',
  '每回合开始施符水：我方兵力最低者回复8%兵力；30%符水显灵，再清除其1个负面；10%违了戒律，张鲁自罚：怒气-15',
  round=lambda b, u: _fushui(b, u))


def _fushui(b, u):
    a = low(team(b, u))
    if a is None:
        return
    heal(b, u, a, 0.08, '符水')
    r = b.rng.random()
    if r < 0.10:
        rage(u, -15)
        say(b, u, '违戒自罚：怒气-15')
    elif r < 0.40:
        drop_debuff(a)
        say(b, u, f'符水显灵：{a.name}清除一个负面', a)

T('刘表', '被动', '坐谈之客',
  '开战时设宴慰问：我方全体回复10%兵力、怒气+15；但刘表只宜坐谈不宜临阵：自身攻击-15%，我方全体2回合内速度-8%',
  start=lambda b, u: ([(heal(b, u, a, 0.10, '慰问'), rage(a, 15)) for a in team(b, u)],
                      P(u, 'atk', -0.15), [bf(b, u, a, 'speed', -0.08, 2) for a in team(b, u)],
                      say(b, u, '开宴慰问：我方回复兵力、怒气+15')))

T('李傕', '被动', '困兽犹斗',
  '兵力低于40%时反扑：攻击+30%，每次受击怒气+15；与郭汜同场时将帅失和，每回合30%内讧：二人互相砍一刀（各80%）',
  round=lambda b, u: _kunshou(b, u),
  taken=lambda b, u, s, d: (hpr(u) < 0.4 and rage(u, 15)))


def _kunshou(b, u):
    if hpr(u) < 0.4 and once(u, 'fp'):
        P(u, 'atk', 0.30)
        say(b, u, '困兽犹斗：攻击+30%')
    g = named(b, u, '郭汜')
    if g and g[0].alive and rg(b, 0.3) and u.alive:
        hit(b, u, g[0], 0.8, '内讧')
        g[0].alive and hit(b, g[0], u, 0.8, '内讧')
        say(b, u, '李郭内讧', g[0])

T('木鹿大王', '奇谋', '驱兽冲阵',
  '驱赶猛兽冲阵：对敌方全体造成130%伤害并30%恐惧1回合；15%猛兽反噬，咬伤我方随机一人（150%）',
  cast={'full': lambda b, u, sk, p: _qushou(b, u)})


def _qushou(b, u):
    for e in list(foes(b, u)):
        hit(b, u, e, 1.3, '猛兽冲阵')
        e.alive and rg(b, 0.3) and ctrl(b, u, e, '恐惧', 1, sure=True)
    if rg(b, 0.15):
        a = pick(b, team(b, u))
        a is not None and hit(b, u, a, 1.5, '猛兽反噬')
        say(b, u, '猛兽反噬', a)

T('木鹿大王', '被动', '呼兽',
  '每回合开始掷骰唤兽：掷出1-5，唤来1只野兽（40%属性，2回合）；掷出6，唤出巨象（80%属性，3回合）',
  round=lambda b, u: _hushou(b, u))


def _hushou(b, u):
    r = b.rng.randrange(6) + 1
    if r == 6:
        summon(b, u, 1, 0.80, 3, '巨象')
        say(b, u, '掷出6：唤出巨象')
    else:
        summon(b, u, 1, 0.40, 2, '野兽')
        say(b, u, f'掷出{r}：唤出一只野兽')

T('兀突骨', '奇谋', '藤甲裹身',
  '令藤甲军裹甲而进：我方全体减伤+35%（2回合）；但藤甲遇火即燃：这2回合我方全体效果抗性-20%',
  cast={'full': lambda b, u, sk, p: ([(bf(b, u, a, 'dr', 0.35, 2), bf(b, u, a, 'resist', -0.20, 2)) for a in team(b, u)],
                                     say(b, u, '藤甲裹身'))})

T('兀突骨', '被动', '刀枪不入',
  '藤甲护体：减伤+25%，但每带着灼烧过一回合，藤甲就被烧焦一层：减伤-5%（最多-25%），烧焦时兀突骨疼痛狂怒：攻击+10%（最多+50%）',
  start=lambda b, u: P(u, 'dr', 0.25),
  round=lambda b, u: (u.dots.get('灼烧') and n(u, 'jiao') < 5 and st(u).__setitem__('jiao', n(u, 'jiao') + 1)
                      and P(u, 'dr', -0.05) and P(u, 'atk', 0.10) and say(b, u, '藤甲烧焦：减伤-5%，狂怒攻击+10%')))

T('高览', '奇谋', '挺枪直取',
  '挺枪直取敌方后排的智谋最高者：230%伤害；若赵云在场，五虎之威迎面而来：50%被一枪截杀，高览挨一记250%反击',
  cast={'full': lambda b, u, sk, p: _tingqiang(b, u)})


def _tingqiang(b, u):
    bs = back(b, u)
    if not bs:
        return
    t = max(bs, key=lambda x: x.stat('智谋'))
    hit(b, u, t, 2.3, '挺枪直取')
    z = named(b, u, '赵云')
    if z and z[0].alive and rg(b, 0.5) and u.alive:
        hit(b, z[0], u, 2.5, '龙胆截杀')
        say(b, u, '被赵云截杀', z[0])

T('高览', '被动', '四庭柱',
  '与张郃同队时，河北四庭柱并立：二人各减伤+10%；张郃阵亡后高览兔死狐悲：攻击+20%',
  start=lambda b, u: ((lambda z: z and z[0].alive and (P(u, 'dr', 0.10), P(z[0], 'dr', 0.10),
                                                      say(b, u, '与张郃并立：各减伤+10%', z[0])))(named(b, u, '张郃'))),
  ally_death=lambda b, u, x: (x.name == '张郃' and P(u, 'atk', 0.20) and say(b, u, '张郃已亡：悲而再战，攻击+20%')))

T('审配', '奇谋', '坚守邺城',
  '据邺城死守：2回合内我方全体减伤+20%，每回合开始向随机敌人投掷矢石（120%）；每回合20%侄儿审荣开城门献城：守势立止，审配眩晕1回合',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('yc', b.round + 2), say(b, u, '坚守邺城'))},
  round=lambda b, u: _yecheng(b, u))


def _yecheng(b, u):
    if not st(u).get('yc') or st(u)['yc'] < b.round:
        return
    if rg(b, 0.2):
        st(u)['yc'] = None
        u.status['眩晕'] = 1
        say(b, u, '审荣开城门献城：守势已破')
        return
    for a in team(b, u):
        bf(b, u, a, 'dr', 0.20, 1)
    hit(b, u, pick(b, foes(b, u)), 1.2, '矢石')

T('审配', '被动', '执法如山',
  '我方每有一人兵力低于30%，审配执法愈严：减伤+10%；审配阵亡时面北而跪，以臣节激励全军：我方全体回复10%兵力、减伤+10%（2回合）',
  round=lambda b, u: delta(u, 'zf', 'dr', 0.10, sum(1 for a in mates(b, u) if hpr(a) < 0.30)),
  death=lambda b, u: ([(heal(b, u, a, 0.10, '面北'), bf(b, u, a, 'dr', 0.10, 2)) for a in team(b, u)],
                      say(b, u, '面北而死：我方回复10%兵力、减伤+10%')))

T('高顺', '被动', '清白陷阵',
  '高顺为人清白、不饮酒、不受馈：攻击+25%，免疫魅惑与混乱；但也从不领赏——自己无法回复兵力',
  start=lambda b, u: (P(u, 'atk', 0.25), u.control_immune_extra.update(('魅惑', '混乱')),
                      say(b, u, '陷阵营：攻击+25%，免疫魅惑混乱')),
  round=lambda b, u: u.status.__setitem__('禁疗', 2))

T('吕旷', '战法', '兄弟合力',
  '与吕翔合力夹击敌方单体：二人各造成180%伤害；吕翔不在场时吕旷独木难支：只造成150%伤害，自身减伤-10%（1回合）',
  cast={'full': lambda b, u, sk, p: _heli(b, u, '吕翔', 1.8)})


def _heli(b, u, bro, mult):
    t = tg(b, u)
    if t is None:
        return
    g = named(b, u, bro)
    if g and g[0].alive:
        hit(b, u, t, mult, '兄弟合力')
        t.alive and hit(b, g[0], t, mult, '兄弟合力')
        say(b, u, f'与{bro}合力夹击', g[0])
    else:
        hit(b, u, t, mult - 0.3, '独木难支')
        bf(b, u, u, 'dr', -0.10, 1)

T('吕旷', '奇谋', '绕后',
  '绕到敌后突袭：对敌方后排造成200%伤害；50%迎面撞上敌方武勇最高者，被一记150%反击',
  cast={'full': lambda b, u, sk, p: _raohou(b, u)})


def _raohou(b, u):
    for e in back(b, u):
        hit(b, u, e, 2.0, '绕后突袭')
    fs = foes(b, u)
    if fs and rg(b, 0.5) and u.alive:
        e = max(fs, key=lambda x: x.stat('武勇'))
        hit(b, e, u, 1.5, '迎面撞上')
        say(b, u, f'撞上了{e.name}', e)

T('吕旷', '被动', '并进',
  '与吕翔同队时兄弟并进：二人各攻击+12%；一人阵亡，另一人孤掌难鸣：减伤-15%',
  start=lambda b, u: _bingjin(b, u, '吕翔'),
  ally_death=lambda b, u, x: _guzhang(b, u, x))


def _bingjin(b, u, bro):
    if st(u).get('bj'):
        return
    g = named(b, u, bro)
    if g and g[0].alive:
        st(u)['bj'] = 1
        st(g[0])['bj'] = 1
        P(u, 'atk', 0.12)
        P(g[0], 'atk', 0.12)
        say(b, u, f'与{bro}并进：各攻击+12%', g[0])


def _guzhang(b, u, x):
    if st(u).get('bj') and x.name in ('吕翔', '吕旷'):
        P(u, 'dr', -0.15)
        say(b, u, f'{x.name}已亡，孤掌难鸣：减伤-15%')


T('吕翔', '战法', '夜袭',
  '趁夜突袭敌方后排：190%伤害并沉默1回合；吕旷在场时跟进补上一刀（80%）',
  cast={'full': lambda b, u, sk, p: _yexi(b, u)})


def _yexi(b, u):
    for e in back(b, u):
        hit(b, u, e, 1.9, '夜袭')
        e.alive and ctrl(b, u, e, '沉默', 2, sure=True)
    g = named(b, u, '吕旷')
    if g and g[0].alive:
        hit(b, g[0], pick(b, foes(b, u)), 0.8, '跟进补刀')

T('吕翔', '奇谋', '夹击',
  '与吕旷夹击敌方单体：二人各造成170%伤害；只剩一人时威力减半',
  cast={'full': lambda b, u, sk, p: _heli(b, u, '吕旷', 1.7)})

T('吕翔', '被动', '再驰',
  '每次行动之后25%拨马再驰：追加一次50%的攻击；是骑兵时改为35%',
  after=lambda b, u: (rg(b, 0.35 if u.troop == '骑兵' else 0.25) and hit(b, u, pick(b, foes(b, u)), 0.5, '再驰')))


T('牛辅', '战法', '弃辎走',
  '牛辅抛下辎重逃命：把自己当前兵力的30%均分给友军，轻装之后立即再行动一次；若没有友军可分，这30%兵力就白白流失',
  cast={'full': lambda b, u, sk, p: _qizhong(b, u)})


def _qizhong(b, u):
    ms = mates(b, u)
    give = int(u.hp * 0.30)
    if u.hp - give < 1:
        return
    u.hp -= give
    if ms:
        for a in ms:
            heal(b, u, a, give / len(ms) / max(1, a.max_hp), '分辎重')
        extra(u)
    say(b, u, '弃辎走：分兵与众人，再行动一次')

T('牛辅', '奇谋', '夜惊',
  '半夜惊营：敌方全体各有40%恐惧1回合；25%惊的其实是自己——虚惊一场，我方全体攻击-10%（1回合）',
  cast={'full': lambda b, u, sk, p: ([rg(b, 0.4) and ctrl(b, u, e, '恐惧', 1, sure=True) for e in foes(b, u)],
                                     rg(b, 0.25) and [bf(b, u, a, 'atk', -0.10, 1) for a in team(b, u)]
                                     and say(b, u, '虚惊一场：我方攻击-10%'))})

T('牛辅', '被动', '怯战',
  '牛辅胆小：兵力不足60%时每次行动前30%畏缩不前——这次不出手，改为回复8%兵力；兵力高于80%时狐假虎威：攻击+15%',
  turn=lambda b, u: _qiezhan(b, u),
  round=lambda b, u: delta(u, 'nh', 'atk', 0.15, 1 if hpr(u) > 0.8 else 0))


def _qiezhan(b, u):
    if hpr(u) < 0.6 and rg(b, 0.3):
        heal(b, u, u, 0.08, '畏缩')
        u.status['眩晕'] = 1
        say(b, u, '畏缩不前：回复8%兵力')

T('胡轸', '战法', '布阵',
  '排兵布阵：我方前排减伤+25%、后排减伤+10%（2回合）；吕布若在队中，不肯听调度：这2回合吕布速度-15%',
  cast={'full': lambda b, u, sk, p: _buzhen(b, u)})


def _buzhen(b, u):
    for a in team(b, u):
        bf(b, u, a, 'dr', 0.25 if a.row == 'front' else 0.10, 2)
    g = named(b, u, '吕布')
    if g and g[0].alive:
        bf(b, u, g[0], 'speed', -0.15, 2)
        say(b, u, '吕布不肯听调度：速度-15%', g[0])
    say(b, u, '布阵：前排减伤+25%、后排+10%')

T('胡轸', '奇谋', '夺路',
  '夺路而走：对敌方单体造成230%伤害并使其速度-20%（2回合）；目标兵力比自己多时胡轸先怯了：伤害-30%',
  cast={'full': lambda b, u, sk, p: _duolu(b, u)})


def _duolu(b, u):
    t = tg(b, u)
    if t is None:
        return
    hit(b, u, t, 2.3 * (0.7 if hpr(t) > hpr(u) else 1.0), '夺路')
    t.alive and bf(b, u, t, 'speed', -0.20, 2)

T('胡轸', '被动', '躁进',
  '性子急躁：速度+15%；每回合首次出手前25%躁进——这次攻击+30%，但到下次行动前受到的伤害+20%',
  start=lambda b, u: P(u, 'speed', 0.15),
  turn=lambda b, u: (st(u).get('zj') != b.round and st(u).__setitem__('zj', b.round)
                     and rg(b, 0.25) and (bf(b, u, u, 'atk', 0.30, 1), bf(b, u, u, 'dr', -0.20, 1),
                                          say(b, u, '躁进：攻击+30%，受到的伤害+20%'))))

T('陈宫', '被动', '谋定后动',
  '陈宫之计慢半拍：上一回合若没有出手伤人（一直在谋划），这一回合效果命中+15%、怒气+15；一旦出手，谋划重新开始',
  dealt=lambda b, u, t: st(u).__setitem__('hr', b.round),
  round=lambda b, u: (b.round > 1 and st(u).get('hr', 0) < b.round - 1
                      and (bf(b, u, u, 'effect_hit', 0.15, 1), rage(u, 15), say(b, u, '谋定而后动：效果命中+15%，怒气+15'))))

T('陈兰', '战法', '据山径',
  '据险而守：我方全体闪避+18%（2回合）；山路狭窄施展不开：我方全体速度-10%（2回合）',
  cast={'full': lambda b, u, sk, p: ([(bf(b, u, a, 'dodge', 0.18, 2), bf(b, u, a, 'speed', -0.10, 2)) for a in team(b, u)],
                                     say(b, u, '据山径：我方闪避+18%、速度-10%'))})

T('陈兰', '奇谋', '落石',
  '从山上推下落石：砸敌方前排各160%伤害，30%被砸晕1回合；50%石头滚偏：改为随机一名敌人独自承受全部（240%）',
  cast={'full': lambda b, u, sk, p: _luoshi(b, u)})


def _luoshi(b, u):
    if rg(b, 0.5):
        t = pick(b, foes(b, u))
        t is not None and hit(b, u, t, 2.4, '落石滚偏')
        say(b, u, '石头滚偏了', t)
        return
    for e in front(b, u):
        hit(b, u, e, 1.6, '落石')
        e.alive and rg(b, 0.3) and ctrl(b, u, e, '眩晕', 1, sure=True)

T('陈兰', '被动', '抄掠',
  '每击杀一人便劫得粮草：我方全体回复6%兵力，陈兰自己攻击+8%（最多+40%）',
  kill=lambda b, u, t: ([heal(b, u, a, 0.06, '抄掠') for a in team(b, u)], ramp(u, 'cl', 0.08, 0.40)))

T('郭图', '战法', '阿谀逢迎',
  '逢迎主将：主将攻击+25%（2回合）、怒气+20；郭图因此得势：自身减伤+10%（2回合），其余同僚对他侧目：我方其他武将攻击-5%（2回合）',
  cast={'full': lambda b, u, sk, p: _ayu(b, u)})


def _ayu(b, u):
    ts = team(b, u)
    if not ts:
        return
    m = ts[0]
    bf(b, u, m, 'atk', 0.25, 2)
    rage(m, 20)
    bf(b, u, u, 'dr', 0.10, 2)
    for a in ts:
        if a is not u and a is not m:
            bf(b, u, a, 'atk', -0.05, 2)
    say(b, u, f'逢迎{m.name}：主将攻击+25%', m)

T('郭图', '奇谋', '谗害',
  '进谗言让敌方武勇最高者被自家主公猜忌：怒气-30、攻击-20%（2回合）；25%谗言被当面戳穿，郭图心虚气短：自己怒气-20、效果命中-15%（1回合）',
  cast={'full': lambda b, u, sk, p: _chanhai(b, u)})


def _chanhai(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.stat('武勇'))
    rage(e, -30)
    bf(b, u, e, 'atk', -0.20, 2)
    say(b, u, f'谗害{e.name}：被猜忌', e)
    if rg(b, 0.25):
        rage(u, -20)
        bf(b, u, u, 'effect_hit', -0.15, 1)
        say(b, u, '谗言被戳穿：心虚气短')

T('郭图', '被动', '甩锅',
  '我方有人阵亡时郭图立刻甩锅：随机一名存活友军“督办不力”减伤-8%（1回合）；他自己撇清了责任：减伤+10%（1回合）',
  ally_death=lambda b, u, x: ((lambda a: a is not None and (bf(b, u, a, 'dr', -0.08, 1), rage(a, -10),
                                                            say(b, u, f'甩锅给{a.name}', a)))(pick(b, mates(b, u))),
                              bf(b, u, u, 'dr', 0.10, 1)))

T('樊稠', '战法', '铁骑冲杀',
  '率西凉铁骑冲杀敌方前排：210%伤害，每冲倒一人速度+8%（1回合）；冲得太深脱了队：到下次行动前受到的伤害+15%',
  cast={'full': lambda b, u, sk, p: ([_chongsha(b, u, e) for e in front(b, u)], bf(b, u, u, 'dr', -0.15, 1),
                                     say(b, u, '铁骑冲杀'))})


def _chongsha(b, u, e):
    hit(b, u, e, 2.1, '铁骑冲杀')
    e.alive and bf(b, u, u, 'speed', 0.08, 1)

T('樊稠', '奇谋', '追亡逐北',
  '追杀敌方兵力最低者：250%伤害；追的若是韩遂，念着旧日情分放他一条生路——不出手，韩遂怒气-40，樊稠却因此被李傕猜忌：减伤-10%',
  cast={'full': lambda b, u, sk, p: _zhuiwang(b, u)})


def _zhuiwang(b, u):
    t = low(foes(b, u))
    if t is None:
        return
    if t.name == '韩遂':
        rage(t, -40)
        P(u, 'dr', -0.10)
        say(b, u, '念旧放走韩遂，被猜忌：减伤-10%', t)
    else:
        hit(b, u, t, 2.5, '追亡逐北')

T('樊稠', '被动', '血战',
  '每损失20%兵力，暴击率+8%；兵力低于30%时拼死血战：攻击+25%',
  round=lambda b, u: (delta(u, 'xz', 'crit', 0.08, int((1 - hpr(u)) * 5)),
                      delta(u, 'xq', 'atk', 0.25, 1 if hpr(u) < 0.3 else 0)))

T('淳于琼', '被动', '嗜酒',
  '每回合开始掷骰决定喝不喝：掷到1-2，烂醉如泥，眩晕1回合；掷到3-4，微醺上头，攻击+20%但受到的伤害+10%；掷到5-6，军中无酒，憋着一股劲：怒气+25',
  round=lambda b, u: _shijiu(b, u))


def _shijiu(b, u):
    r = b.rng.randrange(6) + 1
    if r <= 2:
        u.status['眩晕'] = 1
        say(b, u, f'掷出{r}：烂醉如泥')
    elif r <= 4:
        bf(b, u, u, 'atk', 0.20, 1)
        bf(b, u, u, 'dr', -0.10, 1)
        say(b, u, f'掷出{r}：微醺上头')
    else:
        rage(u, 25)
        say(b, u, f'掷出{r}：军中无酒，怒气+25')

T('管亥', '被动', '横扫',
  '每回合首次出手后横扫一刀：额外砍中随机两名敌人（各70%）；但用力过猛：这次出手之后攻击-8%（1回合）',
  after=lambda b, u: _hengsao(b, u))


def _hengsao(b, u):
    if st(u).get('hs') == b.round:
        return
    st(u)['hs'] = b.round
    for _ in range(2):
        hit(b, u, pick(b, foes(b, u)), 0.7, '横扫')
    bf(b, u, u, 'atk', -0.08, 1)

T('张勋', '战法', '合围',
  '合围敌方单体：200%伤害，目标身边每多一名存活的同伙，围得越死：伤害+10%（最多+40%）；同伙死光反而围不住：无加成',
  cast={'full': lambda b, u, sk, p: _hewei(b, u)})


def _hewei(b, u):
    t = tg(b, u)
    if t is not None:
        k = min(4, len(foes(b, u)) - 1)
        hit(b, u, t, 2.0 * (1 + 0.10 * k), '合围')

T('张勋', '奇谋', '南征',
  '挥师南征：对敌方单体造成240%伤害；对面若有吕布，张勋先怯了三分：伤害减半',
  cast={'full': lambda b, u, sk, p: _nanzheng(b, u)})


def _nanzheng(b, u):
    t = tg(b, u)
    if t is None:
        return
    m = 1.2 if named(b, u, '吕布') else 2.4
    hit(b, u, t, m, '南征')
    if m < 2:
        say(b, u, '吕布在阵，先怯了三分')

T('张勋', '被动', '久战',
  '与同一目标连续交战，每多打一回伤害+10%（最多+30%）；换了目标便从头算起',
  predmg=lambda b, u, t, sk: 1 + 0.10 * (n(u, 'jz') if st(u).get('jzt') is t else 0),
  dealt=lambda b, u, t: (st(u).__setitem__('jz', min(3, n(u, 'jz') + 1) if st(u).get('jzt') is t else 0),
                         st(u).__setitem__('jzt', t)))

T('段煨', '战法', '修农',
  '屯田修农：我方全体回复12%兵力、怒气+10；我方每有一人兵力不足一半，再多种一茬粮：回复量+3%',
  cast={'full': lambda b, u, sk, p: _xiunong(b, u)})


def _xiunong(b, u):
    k = sum(1 for a in team(b, u) if hpr(a) < 0.5)
    for a in team(b, u):
        heal(b, u, a, 0.12 + 0.03 * k, '修农')
        rage(a, 10)
    say(b, u, f'修农：我方回复{12 + 3 * k}%兵力')

T('段煨', '奇谋', '供膳',
  '供奉御膳：主将回复25%兵力并清除全部负面（每场1次）；段煨自己省吃俭用：兵力上限-5%',
  cast={'full': lambda b, u, sk, p: _gongshan(b, u)})


def _gongshan(b, u):
    ts = team(b, u)
    if not ts or not once(u, 'gs'):
        return
    m = ts[0]
    heal(b, u, m, 0.25, '供膳')
    while drop_debuff(m):
        pass
    u.max_hp = int(u.max_hp * 0.95)
    u.hp = min(u.hp, u.max_hp)
    say(b, u, f'供奉御膳：{m.name}回复25%兵力', m)

T('段煨', '被动', '保境',
  '保境安民，从不卷入争斗：自身减伤+15%；友军阵亡时段煨置身事外：回复8%兵力、怒气+10',
  start=lambda b, u: P(u, 'dr', 0.15),
  ally_death=lambda b, u, x: (heal(b, u, u, 0.08, '保境'), rage(u, 10)))

T('桥蕤', '战法', '先出阵',
  '抢先出阵叫战敌方武勇最高者：230%伤害；对方的武勇高出自己两成以上时，反被压制：桥蕤挨一记180%反击',
  cast={'full': lambda b, u, sk, p: _xianchuzhen(b, u)})


def _xianchuzhen(b, u):
    fs = foes(b, u)
    if not fs:
        return
    e = max(fs, key=lambda x: x.stat('武勇'))
    hit(b, u, e, 2.3, '先出阵')
    if e.alive and e.stat('武勇') > u.stat('武勇') * 1.2 and u.alive:
        hit(b, e, u, 1.8, '反被压制')
        say(b, u, f'被{e.name}压制', e)

T('桥蕤', '奇谋', '奋命',
  '奋不顾身：自损15%兵力，令我方全体攻击+20%（2回合）；若这一下把自己拼到兵力不足20%，众人感奋：改为+30%',
  cast={'full': lambda b, u, sk, p: _fenming(b, u)})


def _fenming(b, u):
    u.hp = max(1, u.hp - int(u.max_hp * 0.15))
    m = 0.30 if hpr(u) < 0.20 else 0.20
    for a in team(b, u):
        bf(b, u, a, 'atk', m, 2)
    say(b, u, f'奋命：我方攻击+{int(m * 100)}%')

T('桥蕤', '被动', '先登',
  '首回合抢得先登：速度+30%、暴击率+20%；首回合没能斩将，锐气便泄：攻击-10%（直到击杀一人为止）',
  start=lambda b, u: (bf(b, u, u, 'speed', 0.30, 1), bf(b, u, u, 'crit', 0.20, 1)),
  round=lambda b, u: (b.round == 2 and not st(u).get('xd_kill')
                      and (st(u).__setitem__('xd', 1), P(u, 'atk', -0.10),
                           say(b, u, '先登未果，锐气已泄：攻击-10%'))),
  kill=lambda b, u, t: (st(u).__setitem__('xd_kill', 1),
                        st(u).get('xd') and (st(u).pop('xd', None), P(u, 'atk', 0.10),
                                             say(b, u, '斩将泄愤：攻击恢复'))))

T('逢纪', '战法', '献计取冀',
  '献“虚张声势”之计：我方全体攻击+15%、怒气+15（1回合）；主公若是袁绍，计策被全盘采纳：攻击加成翻倍，持续2回合',
  cast={'full': lambda b, u, sk, p: _xianji(b, u)})


def _xianji(b, u):
    ts = team(b, u)
    yuan = bool(ts) and ts[0].name == '袁绍'
    for a in ts:
        bf(b, u, a, 'atk', 0.30 if yuan else 0.15, 2 if yuan else 1)
        rage(a, 15)
    say(b, u, '献计：袁绍全盘采纳' if yuan else '献计：虚张声势')

T('逢纪', '奇谋', '借刀',
  '挑动敌方武勇最高者与智谋最高者互相猜忌，各向对方砍一刀（150%）；30%事情败露：逢纪被这二人记恨，受到的伤害+20%（2回合）',
  cast={'full': lambda b, u, sk, p: _jiedao(b, u)})


def _jiedao(b, u):
    fs = foes(b, u)
    if not fs:
        return
    a = max(fs, key=lambda x: x.stat('武勇'))
    c = max(fs, key=lambda x: x.stat('智谋'))
    if a is c:
        hit(b, u, a, 1.5, '借刀')
    else:
        hit(b, a, c, 1.5, '借刀')
        c.alive and hit(b, c, a, 1.5, '借刀')
        say(b, u, f'挑动{a.name}与{c.name}相斗')
    if rg(b, 0.3):
        bf(b, u, u, 'dr', -0.20, 2)
        say(b, u, '事情败露，被记恨：受到的伤害+20%')

T('逢纪', '被动', '揣摩',
  '每回合开始揣摩上意：我方武勇最高者攻击+8%（1回合）；20%拍马屁拍到马腿上，逢纪被主公呵斥：自己怒气-15',
  round=lambda b, u: _chuaimo(b, u))


def _chuaimo(b, u):
    ts = team(b, u)
    if not ts:
        return
    a = max(ts, key=lambda x: x.stat('武勇'))
    bf(b, u, a, 'atk', 0.08, 1)
    if rg(b, 0.2):
        rage(u, -15)
        say(b, u, '拍到马腿上：被呵斥，怒气-15')

T('郭汜', '被动', '野狼',
  '如狼掠食：每次出手伤人都从目标身上咬下10点怒气归自己；与李傕同场时将帅失和，每回合30%内讧：二人互相砍一刀（各80%）',
  dealt=lambda b, u, t: (t.alive and rage(t, -10) and rage(u, 10)),
  round=lambda b, u: _neihong(b, u))


def _neihong(b, u):
    g = named(b, u, '李傕')
    if g and g[0].alive and rg(b, 0.3) and u.alive:
        hit(b, u, g[0], 0.8, '内讧')
        g[0].alive and hit(b, g[0], u, 0.8, '内讧')
        say(b, u, '李郭内讧', g[0])

T('雷薄', '战法', '抄掠后营',
  '抄掠敌方后营：对敌方后排造成180%伤害，并从每人身上抢走8点怒气',
  cast={'full': lambda b, u, sk, p: _chaolve(b, u)})


def _chaolve(b, u):
    got = 0
    for e in back(b, u):
        hit(b, u, e, 1.8, '抄掠后营')
        got += -rage(e, -8)
    rage(u, got)

T('雷薄', '奇谋', '游斗',
  '且战且走：对敌方单体造成200%伤害，自身闪避+30%（2回合）；这一下若没能杀人，退路就被断了：自身眩晕1回合',
  cast={'full': lambda b, u, sk, p: _youdou(b, u)})


def _youdou(b, u):
    t = tg(b, u)
    if t is None:
        return
    hit(b, u, t, 2.0, '游斗')
    bf(b, u, u, 'dodge', 0.30, 2)
    if t.alive:
        u.status['眩晕'] = 1
        say(b, u, '退路被断：眩晕')

T('雷薄', '被动', '亡命',
  '亡命之徒，越伤越狠：每损失10%兵力攻击+6%；可一旦被人治了伤、缓过劲来就松懈：攻击-10%（1回合）',
  round=lambda b, u: delta(u, 'wm', 'atk', 0.06, int((1 - hpr(u)) * 10)),
  healed=lambda b, u, s, a: (s is not u and bf(b, u, u, 'atk', -0.10, 1) and say(b, u, '缓过劲来，松懈了')))

T('张济', '战法', '劫粮',
  '劫夺敌军粮草：对敌方单体造成200%伤害，抢来的粮草送给我方兵力最低者：回复12%兵力',
  cast={'full': lambda b, u, sk, p: ((lambda t: t is not None and hit(b, u, t, 2.0, '劫粮'))(tg(b, u)),
                                     heal(b, u, low(team(b, u)), 0.12, '劫来的粮草'), say(b, u, '劫粮'))})

T('张济', '奇谋', '贸入荆州',
  '贸然引兵入荆州：对敌方全体造成140%伤害；20%在穰城中了一记流矢：张济自损40%兵力',
  cast={'full': lambda b, u, sk, p: ([hit(b, u, e, 1.4, '入荆州') for e in list(foes(b, u))],
                                     rg(b, 0.2) and u.hp > u.max_hp * 0.4
                                     and setattr(u, 'hp', u.hp - int(u.max_hp * 0.40))
                                     and say(b, u, '中了一记流矢：自损40%兵力'))})

T('张济', '被动', '护侄',
  '张济护着侄儿张绣：张绣在场时减伤+20%；张绣阵亡，张济暴怒：攻击+30%；张济阵亡时把兵权交给张绣：张绣全属性+20%',
  start=lambda b, u: ((lambda z: z and z[0].alive and (P(z[0], 'dr', 0.20), say(b, u, '护着张绣：其减伤+20%', z[0])))(named(b, u, '张绣'))),
  ally_death=lambda b, u, x: (x.name == '张绣' and P(u, 'atk', 0.30) and say(b, u, '张绣已亡：暴怒，攻击+30%')),
  death=lambda b, u: ((lambda z: z and z[0].alive and ALL(z[0], 0.20)
                       and say(b, u, '兵权交给张绣：其全属性+20%', z[0]))(named(b, u, '张绣'))))
