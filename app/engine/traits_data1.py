# -*- coding: utf-8 -*-
"""人物特性数据（一）：魏国为主。写法见 traits.py 顶部说明。"""
try:
    from .traits import (T, st, once, team, mates, foes, hpr, low, high, pick, rg, named, has,
                         P, ALL, ramp, n, bf, rage, extra, hit, flat, heal, shield, summon,
                         ctrl, dot, say, partner, partner_gone, tg, front, back, delta,
                         drop_control, drop_debuff)
except ImportError:
    from traits import (T, st, once, team, mates, foes, hpr, low, high, pick, rg, named, has,
                        P, ALL, ramp, n, bf, rage, extra, hit, flat, heal, shield, summon,
                        ctrl, dot, say, partner, partner_gone, tg, front, back, delta,
                        drop_control, drop_debuff)

# ---------------------------------------------------------------- 魏

T('许褚', '被动', '虎痴之怒',
  '受击时怒气+12；兵力低于50%时，每次受击后攻击+6%（最多+30%）；受到攻击时，35%概率立即以普攻反击',
  taken=lambda b, u, s, d: (
      rage(u, 12), say(b, u, '怒气+12'),
      hpr(u) < 0.5 and ramp(u, 'k', 0.06, 0.30) and say(b, u, '虎痴之怒 攻击+6%'),
      s.alive and rg(b, 0.35) and (say(b, u, '虎痴反击'), hit(b, u, s, 0.8, '虎痴反击'))))

T('张辽', '被动', '止啼威名',
  '开战时敌方全体怒气-15（江东小儿闻辽名止啼）；敌方每有一名兵力低于50%的武将，张辽闪避+10%；张辽击杀敌人后，50%概率使一名随机敌人恐惧1回合，我方全体怒气+10',
  start=lambda b, u: ([(rage(e, -15)) for e in foes(b, u)], say(b, u, '止啼：敌方全体怒气-15')),
  round=lambda b, u: (delta(u, 'd', 'dodge', 0.10, sum(1 for e in foes(b, u) if hpr(e) < 0.5))),
  kill=lambda b, u, t: ([rage(a, 10) for a in team(b, u)],
                        rg(b, 0.5) and ctrl(b, u, pick(b, foes(b, u)), '恐惧', 1, sure=True)))

T('郭嘉', '被动', '病躯奇谋',
  '兵力上限-15%。每回合开始病中吐策：60%灵光乍现，策略伤害+8%（可叠加）；20%咳血，自身损失5%兵力；20%谈笑自若，我方全体怒气+8',
  start=lambda b, u: (setattr(u, 'max_hp', int(u.max_hp * 0.85)), setattr(u, 'hp', min(u.hp, u.max_hp))),
  round=lambda b, u: _guojia(b, u))


def _guojia(b, u):
    r = b.rng.random()
    if r < 0.6:
        P(u, 'strategy_dmg', 0.08)
        say(b, u, '灵光乍现 策略伤害+8%')
    elif r < 0.8:
        loss = min(max(0, u.hp - 1), int(u.max_hp * 0.05))
        u.hp -= loss
        say(b, u, f'咳血 损失{loss}兵力')
    else:
        for a in team(b, u):
            rage(a, 8)
        say(b, u, '谈笑自若 我方怒气+8')


T('张绣', '被动', '北地枪王',
  '开战时锁定敌方武勇最高者为“仇人”，对其伤害追加自身武勇×40%的枪伤；仇人阵亡后张绣攻击永久+20%。张绣受击时25%概率回马枪，反刺攻击者80%伤害',
  start=lambda b, u: st(u).__setitem__('foe', (max(foes(b, u), key=lambda x: x.stat('武勇'))
                                              if foes(b, u) else None)),
  dealt=lambda b, u, t: (t is st(u).get('foe') and flat(b, u, t, u.stat('武勇') * 0.4, '枪王仇怨')),
  kill=lambda b, u, t: (t is st(u).get('foe') and st(u).__setitem__('foe', None)
                        and P(u, 'atk', 0.20) and say(b, u, '大仇得报 攻击+20%')),
  taken=lambda b, u, s, d: (s.alive and rg(b, 0.25) and (say(b, u, '回马枪'), hit(b, u, s, 0.8, '回马枪'))))

T('荀彧', '被动', '守正',
  '每回合开始，荀彧把自己15点怒气分给我方怒气最低的友军；荀彧受到控制时立即解除，并把该控制转给随机一名敌人（每场2次）',
  round=lambda b, u: _xunyu(b, u))


def _xunyu(b, u):
    ms = mates(b, u)
    if ms and u.rage >= 15:
        a = min(ms, key=lambda x: x.rage)
        if a.rage <= 85:
            rage(u, -15)
            rage(a, 15)
            say(b, u, f'分怒15点给{a.name}', a)
    if n(u, 'cc') < 2:
        for k in ('眩晕', '沉默', '恐惧', '魅惑', '混乱', '嘲讽'):
            if u.status.get(k):
                del u.status[k]
                st(u)['cc'] = n(u, 'cc') + 1
                e = pick(b, foes(b, u))
                e is not None and ctrl(b, u, e, k, 1, sure=True)
                say(b, u, f'守正：把“{k}”转给{e.name if e else ""}')
                break

T('荀攸', '被动', '算无遗策',
  '每回合开始从十二奇策中抽一条：攻其无备（随机友军攻击+15%）／声东击西（随机敌人速度-15%）／釜底抽薪（随机敌人怒气-25），均持续1回合',
  round=lambda b, u: _xunyou(b, u))


def _xunyou(b, u):
    r = b.rng.randrange(3)
    if r == 0:
        a = pick(b, team(b, u))
        bf(b, u, a, 'atk', 0.15, 1)
        say(b, u, f'奇策·攻其无备 {a.name}攻击+15%', a)
    elif r == 1:
        e = pick(b, foes(b, u))
        if e:
            bf(b, u, e, 'speed', -0.15, 1)
            say(b, u, f'奇策·声东击西 {e.name}减速', e)
    else:
        e = pick(b, foes(b, u))
        if e:
            rage(e, -25)
            say(b, u, f'奇策·釜底抽薪 {e.name}怒气-25', e)

T('夏侯渊', '被动', '疾行',
  '每次行动后35%概率再行动一次；疾行后20%概率力竭，下回合速度-30%',
  after=lambda b, u: (rg(b, 0.35) and extra(u) and say(b, u, '疾行：再行动一次')
                      and rg(b, 0.2) and (bf(b, u, u, 'speed', -0.30, 1), say(b, u, '力竭 速度-30%'))))

T('郝昭', '被动', '磐石',
  '每受到3次攻击获得1层“守”（减伤+8%）；集满3层“守”时，下次受击后立即反击攻击者120%伤害并清空“守”',
  taken=lambda b, u, s, d: _haozhao(b, u, s))


def _haozhao(b, u, s):
    k = st(u)
    k['h'] = k.get('h', 0) + 1
    if k['h'] % 3 == 0 and k.get('sh', 0) < 3:
        k['sh'] = k.get('sh', 0) + 1
        P(u, 'dr', 0.08)
        say(b, u, f'守+{k["sh"]}')
    if k.get('sh', 0) >= 3:
        P(u, 'dr', -0.24)
        k['sh'] = 0
        say(b, u, '陈仓反击')
        s.alive and hit(b, u, s, 1.2, '陈仓反击')

T('乐进', '被动', '每战先登',
  '每回合首次出手必定暴击；若本回合没有击杀敌人，回合结束时自身损失5%兵力',
  turn=lambda b, u: (st(u).get('act') != b.round and (st(u).__setitem__('act', b.round),
                                                      setattr(u, 'forced_crit', 1))),
  kill=lambda b, u, t: st(u).__setitem__('kill', b.round),
  after=lambda b, u: (st(u).get('kill') != b.round and u.hp > u.max_hp * 0.06
                      and (setattr(u, 'hp', u.hp - int(u.max_hp * 0.05)),
                           say(b, u, '未捷自伤 损失5%兵力'))))

T('羊祜', '奇谋', '怀柔之信',
  '赠药：随机一名敌人回复20%兵力、怒气+20；两回合后该武将“感念恩义”倒戈一次，攻击其随机一名队友（150%伤害）',
  cast={'full': lambda b, u, sk, p: _yanghu_cast(b, u)},
  round=lambda b, u: _yanghu_back(b, u))


def _yanghu_cast(b, u):
    t = pick(b, foes(b, u))
    if not t:
        return
    heal(b, u, t, 0.20, '赠药')
    rage(t, 20)
    st(u)['mark'] = (t, b.round + 2)
    say(b, u, f'赠药于{t.name}', t)


def _yanghu_back(b, u):
    m = st(u).get('mark')
    if not m or b.round < m[1]:
        return
    st(u)['mark'] = None
    t = m[0]
    if t.alive:
        o = pick(b, [x for x in foes(b, u) if x is not t])
        if o:
            say(b, u, f'{t.name}感念恩义，倒戈', t)
            hit(b, t, o, 1.5, '倒戈')

T('羊祜', '被动', '轻裘缓带',
  '自身减伤+15%。每回合开始：60%轻裘缓带，我方全体回复5%兵力；40%推诚相待，随机一名敌人回复5%兵力但怒气-15',
  start=lambda b, u: P(u, 'dr', 0.15),
  round=lambda b, u: _yanghu_p(b, u))


def _yanghu_p(b, u):
    if rg(b, 0.6):
        for a in team(b, u):
            heal(b, u, a, 0.05, '轻裘缓带')
        say(b, u, '轻裘缓带：我方回复5%兵力')
    else:
        e = pick(b, foes(b, u))
        if e:
            heal(b, u, e, 0.05, '推诚')
            rage(e, -15)
            say(b, u, f'推诚相待：{e.name}回复兵力但怒气-15', e)

T('曹真', '被动', '都督',
  '每回合开始点将：随机一名友军获得“先锋”（攻击+15%，持续1回合）；曹真行动时，先锋随之追击随机敌人，骑兵追击120%，其余60%',
  round=lambda b, u: ((lambda a: a and (bf(b, u, a, 'atk', 0.15, 1),
                                        st(u).__setitem__('v', (a, 1.2 if a.troop == '骑兵' else 0.6)),
                                        say(b, u, f'点将：{a.name}为先锋', a)))(pick(b, mates(b, u)) or u)),
  after=lambda b, u: _caozhen(b, u))


def _caozhen(b, u):
    v = st(u).get('v')
    if v and v[0].alive:
        st(u)['v'] = None
        e = pick(b, foes(b, u))
        if e:
            say(b, u, f'先锋{v[0].name}追击', e)
            hit(b, v[0], e, v[1], '先锋追击')

T('曹纯', '被动', '虎豹督',
  '每次击杀后论功三选一：50%本回合再行动一次；30%我方骑兵攻击+10%；20%缴获辎重，自身回复15%兵力',
  kill=lambda b, u, t: _caochun(b, u))


def _caochun(b, u):
    r = b.rng.random()
    if r < 0.5:
        extra(u)
        say(b, u, '军功：再行动一次')
    elif r < 0.8:
        for a in team(b, u):
            if a.troop == '骑兵':
                P(a, 'atk', 0.10)
        say(b, u, '军功：我方骑兵攻击+10%')
    else:
        heal(b, u, u, 0.15, '缴获辎重')
        say(b, u, '缴获辎重 回复15%兵力')

T('满宠', '被动', '峻法',
  '每回合开始审一案：随机一名敌人若身带负面效果即被“定罪”，眩晕1回合；若查无实据，满宠自身怒气+15',
  round=lambda b, u: ((lambda e: e is not None and (
      ((e.dots or e.status) and ctrl(b, u, e, '眩晕', 1, sure=True) and say(b, u, f'定罪：{e.name}眩晕', e))
      or (not (e.dots or e.status) and rage(u, 15) and say(b, u, f'查无实据，{e.name}无罪', e))))(pick(b, foes(b, u)))))

T('曹彰', '被动', '黄须儿',
  '攻击+15%。出手时若目标兵力高于70%，50%概率赤膊搏虎：追加一次80%伤害，但自己下回合受到的伤害+15%',
  start=lambda b, u: P(u, 'atk', 0.15),
  dealt=lambda b, u, t: (hpr(t) > 0.7 and rg(b, 0.5)
                         and (hit(b, u, t, 0.8, '搏虎'), bf(b, u, u, 'dr', -0.15, 1),
                              say(b, u, '搏虎'))))

T('甄姬', '被动', '翩若惊鸿',
  '受到攻击时40%概率惊鸿回波：把本次伤害的30%反施给攻击者，并有50%概率使其魅惑1回合',
  taken=lambda b, u, s, d: (rg(b, 0.4) and s.alive
                            and (flat(b, u, s, d * 0.3, '惊鸿回波'),
                                 rg(b, 0.5) and ctrl(b, u, s, '魅惑', 1),
                                 say(b, u, '惊鸿回波', s))))

T('文聘', '被动', '江夏之守',
  '每回合开始解除自身一个控制；每解除一次，我方全体减伤+6%（最多+18%）',
  round=lambda b, u: (drop_control(b, u) and n(u, 'j') < 3
                      and (st(u).__setitem__('j', n(u, 'j') + 1), P(u, 'team_dr', 0.06),
                           say(b, u, f'江夏之守：我方减伤+{n(u, "j") * 6}%'))))

T('于禁', '被动', '毅重之节',
  '我方每有人受到攻击，于禁积1点“军纪”；满5点时号令全军：我方全体回复8%兵力并获得减伤+8%（1回合），随后清零',
  ally_hit=lambda b, u, d, s: _yujin(b, u))


def _yujin(b, u):
    k = st(u)
    k['jj'] = k.get('jj', 0) + 1
    if k['jj'] >= 5:
        k['jj'] = 0
        say(b, u, '军纪严明：我方回复8%兵力、减伤+8%')
        for a in team(b, u):
            heal(b, u, a, 0.08, '军纪')
            bf(b, u, a, 'dr', 0.08, 1)

_FORMS = (('攻坚', 'atk', 0.15), ('固守', 'dr', 0.15), ('疾行', 'speed', 0.15))

T('张郃', '被动', '巧变',
  '每受到一次攻击就变一次阵：攻坚（攻击+15%）→固守（减伤+15%）→疾行（速度+15%）循环切换，变身时卸掉上一阵',
  taken=lambda b, u, s, d: _zhanghe(b, u))


def _zhanghe(b, u):
    k = st(u)
    old = k.get('f')
    if old is not None:
        P(u, _FORMS[old][1], -_FORMS[old][2])
    k['f'] = (old + 1) % 3 if old is not None else 0
    P(u, _FORMS[k['f']][1], _FORMS[k['f']][2])
    say(b, u, f'巧变·{_FORMS[k["f"]][0]}')

T('郭淮', '被动', '以逸待劳',
  '每当有敌人释放战法，郭淮获得1层“逸”（减伤+6%）；集满3层后，下次受击时反手一击，对攻击者造成120%伤害并清空',
  round=lambda b, u: _guohuai(b, u),
  foe_cast=lambda b, u, s, sk: _guohuai_cast(b, u, s),
  taken=lambda b, u, s, d: (n(u, 'yi') >= 3 and s.alive
                            and (P(u, 'dr', -0.18), st(u).__setitem__('yi', 0),
                                 say(b, u, '以逸待劳·反手一击'), hit(b, u, s, 1.2, '以逸待劳'))))


def _guohuai(b, u):
    """兜底：极端情况下（旧存档/未挂 foe_cast）也能凭怒气变化补一层。"""
    k = st(u)
    for e in foes(b, u):
        if k.get('r' + e.name, 0) >= 100 and e.rage < 50 and n(u, 'yi') < 3:
            st(u)['yi'] = n(u, 'yi') + 1
            P(u, 'dr', 0.06)
            say(b, u, f'以逸待劳+1（{e.name}释放了战法）', e)
        k['r' + e.name] = e.rage


def _guohuai_cast(b, u, s):
    k = st(u)
    if n(u, 'yi') >= 3:
        return
    st(u)['yi'] = n(u, 'yi') + 1
    P(u, 'dr', 0.06)
    k['r' + s.name] = s.rage
    say(b, u, f'以逸待劳+1：{s.name}释放战法（减伤+6%）', s)

T('李典', '被动', '捐弃前嫌',
  '开战时与随机一名友军结怨：二人攻击各-10%；此后二人中任意一人击杀敌人即“释嫌”：双方攻击永久+20%，解除结怨',
  start=lambda b, u: _lidian(b, u),
  kill=lambda b, u, t: _shixian(b, u),
  ally_kill=lambda b, u, s, d: (s is st(u).get('chou') and _shixian(b, u)))


def _lidian(b, u):
    a = pick(b, mates(b, u))
    if a:
        st(u)['chou'] = a
        P(u, 'atk', -0.10)
        P(a, 'atk', -0.10)
        say(b, u, f'与{a.name}素有不睦，二人攻击-10%', a)


def _shixian(b, u):
    a = st(u).get('chou')
    if a is None:
        return
    st(u)['chou'] = None
    P(u, 'atk', 0.20)
    a.alive and P(a, 'atk', 0.20)
    say(b, u, '捐弃前嫌：二人攻击+20%', a)

T('刘晔', '被动', '霹雳车',
  '每回合开始装填1层“石”（最多3层）。我方有人受击时，若“石”已满2层，50%概率抛射：对随机敌人造成智谋×(0.5×层数)的策略伤害，随后清空',
  round=lambda b, u: st(u).__setitem__('s', min(3, n(u, 's') + 1)),
  ally_hit=lambda b, u, d, s: (n(u, 's') >= 2 and rg(b, 0.5)
                               and (flat(b, u, pick(b, foes(b, u)), u.stat('智谋') * 0.5 * n(u, 's'), '霹雳车'),
                                    st(u).__setitem__('s', 0), say(b, u, '霹雳车·抛射'))))

T('许攸', '被动', '恃功',
  '我方每击杀一名敌人，许攸积1层“功”（攻击+8%，最多+30%）；功满3层后，每回合开始有25%×（层数-2）的概率因骄狂被收押：清空所有“功”并眩晕1回合',
  kill=lambda b, u, t: _xuyou(b, u), ally_kill=lambda b, u, s, d: _xuyou(b, u),
  round=lambda b, u: (n(u, 'g') >= 3 and rg(b, 0.25 * (n(u, 'g') - 2))
                      and (P(u, 'atk', -0.08 * n(u, 'g')), st(u).__setitem__('g', 0),
                           u.status.__setitem__('眩晕', 1), say(b, u, '恃功骄狂，被收押：眩晕1回合'))))


def _xuyou(b, u):
    if ramp(u, 'g', 0.08, 0.30):
        say(b, u, f'恃功：攻击+8%（{n(u, "g")}层）')

T('曹洪', '被动', '让马',
  '开战时把自己20%的兵力让给主将（主将兵力上限+10%）；主将受到致命伤害时曹洪代为承受并回复主将20%兵力（每场一次）；曹洪兵力低于30%时自身攻击-20%',
  start=lambda b, u: _caohong(b, u),
  round=lambda b, u: delta(u, 'q', 'atk', -0.20, int(hpr(u) < 0.3)))


def _caohong(b, u):
    t = team(b, u)
    m = t[0] if t else u
    give = min(max(0, u.hp - 1), int(u.max_hp * 0.20))
    u.hp -= give
    m.max_hp = int(m.max_hp * 1.10)
    m.hp = min(m.max_hp, m.hp + give)
    u.bodyguard = True
    u.bodyguard_heal = 0.20
    say(b, u, f'让马：主将兵力上限+10%', m if m is not u else None)

T('曹植', '被动', '七步成诗',
  '每回合开始“走一步”（30%概率卡句不走），并使我方全体回复（步数×2%）兵力；走到第7步时诗成：我方全体怒气回满、清除负面，但曹植此后攻击-20%',
  round=lambda b, u: _caozhi(b, u))


def _caozhi(b, u):
    k = st(u)
    if k.get('done'):
        return
    if b.rng.random() < 0.30:
        say(b, u, '七步成诗：卡句')
        return
    k['bu'] = min(7, k.get('bu', 0) + 1)
    for a in team(b, u):
        heal(b, u, a, k['bu'] * 0.02, '七步成诗')
    if k['bu'] >= 7:
        k['done'] = True
        P(u, 'atk', -0.20)
        for a in team(b, u):
            rage(a, 100)
            a.buffs = [x for x in a.buffs if x['value'] > 0]
            for s in ('虚弱', '禁疗'):
                a.status.pop(s, None)
        say(b, u, '七步诗成：我方怒气回满、清除负面')
    else:
        say(b, u, f'七步成诗：第{k["bu"]}步')

T('夏侯惇', '被动', '盲侯',
  '受到攻击时以（25%+3%×层数）的概率反噬：把本次伤害的50%还给攻击者，并获得1层“复仇”（攻击+5%，最多10层）',
  taken=lambda b, u, s, d: (rg(b, 0.25 + 0.03 * n(u, 'f')) and s.alive
                            and (flat(b, u, s, d * 0.5, '盲侯反噬'), ramp(u, 'f', 0.05, 0.50),
                                 say(b, u, f'盲侯反噬（复仇{n(u, "f")}层）', s))))

T('诸葛诞', '被动', '麾下死士',
  '开战时在队友中选一名“死士”，其攻击+25%；诸葛诞阵亡时死士为其复仇，连击随机敌人3次（每次80%），随后殉主倒下（仅剩他一人时不殉）',
  start=lambda b, u: ((lambda a: a is not None and (st(u).__setitem__('s', a), P(a, 'atk', 0.25),
                                                     say(b, u, f'{a.name}愿为死士', a)))(pick(b, mates(b, u)))),
  death=lambda b, u: _sishi(b, u))


def _sishi(b, u):
    d = st(u).get('s')
    if d is None or not d.alive:
        return
    say(b, u, f'死士{d.name}为主复仇', d)
    for _ in range(3):
        e = pick(b, foes(b, u))
        e and hit(b, d, e, 0.8, '死士复仇')
    if len(team(b, d)) > 1:
        d.hp = 0
        b._kill(d, u, 0)

T('曹仁', '被动', '沉白马为誓',
  '每回合开始若我方有人兵力低于50%，曹仁自损5%兵力立誓：兵力最低者回复12%兵力并获得1层“誓”（减伤+5%，最多3层）',
  round=lambda b, u: _caoren(b, u))


def _caoren(b, u):
    l = low(team(b, u))
    if l is not None and hpr(l) < 0.5 and u.hp > u.max_hp * 0.1:
        u.hp -= int(u.max_hp * 0.05)
        heal(b, u, l, 0.12, '白马之誓')
        ramp(l, 'shi', 0.05, 0.15, 'dr')
        say(b, u, f'沉白马为誓：{l.name}回复兵力、减伤+5%', l)

T('田豫', '奇谋', '胡骑为我用',
  '招抚敌方骑兵：50%概率使随机一名敌方骑兵倒戈1回合（魅惑）；若被拒绝或敌方没有骑兵，改为对敌方全体造成120%物理伤害并减速20%（2回合）',
  cast={'full': lambda b, u, sk, p: _tianyu(b, u)})


def _tianyu(b, u):
    cs = [e for e in foes(b, u) if e.troop == '骑兵']
    if cs and rg(b, 0.5):
        t = pick(b, cs)
        ctrl(b, u, t, '魅惑', 1, sure=True)
        say(b, u, f'{t.name}的胡骑倒戈', t)
        return
    for e in (cs or foes(b, u)):
        hit(b, u, e, 1.2, '北疆之破')
        bf(b, u, e, 'speed', -0.20, 2)
    say(b, u, '招抚不成，纵兵破之')

T('田豫', '被动', '烽燧',
  '每回合开始在随机一名后排友军旁点燃烽燧：下一个攻击他的敌人受到田豫统御×100%的反伤并被减速15%（2回合）',
  round=lambda b, u: ((lambda a: st(u).__setitem__('g', a))(
      pick(b, [x for x in mates(b, u) if x.row == 'back'] or mates(b, u)))),
  ally_hit=lambda b, u, d, s: (d is st(u).get('g') and s.alive and d.alive
                               and (st(u).__setitem__('g', None), flat(b, u, s, u.stat('统御'), '烽燧'),
                                    bf(b, u, s, 'speed', -0.15, 2), say(b, u, '烽燧反伤', s))))

T('王凌', '被动', '寿春密谋',
  '每回合开始20%概率事泄：自身受到的伤害+20%（可叠加）；未事泄则党羽扩张，随机友军攻击+6%（最多+30%）；王凌阵亡时若从未事泄，我方全体怒气回满',
  round=lambda b, u: (rg(b, 0.2) and (P(u, 'dr', -0.20), st(u).__setitem__('x', 1), say(b, u, '密谋事泄：受到的伤害+20%'))
                      or (lambda a: a and (ramp(a, 'd', 0.06, 0.30), say(b, u, f'党羽扩张：{a.name}攻击+6%', a)))(pick(b, team(b, u)))),
  death=lambda b, u: (not n(u, 'x') and [rage(a, 100) for a in team(b, u)]
                      and say(b, u, '密谋未泄而身死：我方怒气回满')))

T('张允', '奇谋', '覆江乱箭',
  '号令弓手抛射：向敌方随机目标连射3轮，每轮40%伤害；每命中一名后排武将，使其怒气-5',
  cast={'full': lambda b, u, sk, p: [_luan(b, u, x) for x in range(3)]})


def _luan(b, u, x):
    t = pick(b, foes(b, u))
    if t:
        hit(b, u, t, 0.4, '乱箭覆江')
        t.alive and t.row == 'back' and rage(t, -5)

T('张允', '被动', '献水军图',
  '开战时献上荆州水军布防：我方全体获得护盾（张允威仪×1.5）；但张允对蜀、吴武将的伤害降低15%',
  start=lambda b, u: ([shield(b, u, a, 1.5, '献水军图') for a in team(b, u)], P(u, 'atk', -0.15),
                      say(b, u, '献水军图：我方全体获得护盾')))

T('牵招', '奇谋', '离间诸胡',
  '离间：使敌方武勇最高者与兵力最高者互相攻击一次（各160%）；若二者是同一人，则其“众叛亲离”，受到180%伤害并混乱1回合',
  cast={'full': lambda b, u, sk, p: _qianzhao(b, u)})


def _qianzhao(b, u):
    fs = foes(b, u)
    if not fs:
        return
    a = max(fs, key=lambda x: x.stat('武勇'))
    h = max(fs, key=hpr)
    if a is h:
        hit(b, u, h, 1.8, '众叛亲离')
        h.alive and ctrl(b, u, h, '混乱', 1, sure=True)
        say(b, u, f'{h.name}众叛亲离', h)
    else:
        hit(b, a, h, 1.6, '离间')
        hit(b, h, a, 1.6, '离间')
        say(b, u, f'离间：{a.name}与{h.name}互相攻击')

T('牵招', '被动', '驰射',
  '每回合首次命中敌人后，45%概率驰射再补一箭（70%伤害）',
  dealt=lambda b, u, t: (st(u).get('cs') != b.round and t.alive and rg(b, 0.45)
                         and (st(u).__setitem__('cs', b.round), say(b, u, '驰射', t), hit(b, u, t, 0.7, '驰射'))))

T('阎柔', '奇谋', '借兵',
  '向胡王借兵：50%概率借得3名胡骑助战（自身50%属性，持续3回合）；借不到则率部劫营，对敌方后排造成260%伤害',
  cast={'full': lambda b, u, sk, p: ((summon(b, u, 3, 0.5, 3, '胡骑'), say(b, u, '借得胡骑三名'))
                                     if rg(b, 0.5) else
                                     ([hit(b, u, e, 2.6, '劫营') for e in back(b, u)], say(b, u, '借兵不成，改为劫营')))})


def _yanrou(b, u, s):
    if not s.alive:
        return
    if hpr(s) > hpr(u):
        rage(s, -10)
        rage(u, 10)
        bf(b, u, u, 'atk', 0.08, 1)
        say(b, u, '借势：夺取10怒气、攻击+8%', s)
    elif rg(b, 0.4):
        bf(b, u, s, 'atk', -0.15, 2)
        say(b, u, '晓以利害：攻击者攻击-15%', s)


T('阎柔', '被动', '胡汉之间',
  '受击时若对方兵力高于自己，借其势：偷取10点怒气并使自身攻击+8%；若对方兵力低于自己，40%概率晓以利害，使其攻击-15%（2回合）',
  taken=lambda b, u, s, d: _yanrou(b, u, s))

T('夏侯尚', '奇谋', '江陵浮桥',
  '架浮桥诱敌：对敌方前排造成200%物理伤害，60%概率火起成功伤害翻倍并附加2层灼烧；否则只有一半威力',
  cast={'full': lambda b, u, sk, p: _xiahou_shang(b, u)})


def _xiahou_shang(b, u):
    ok = rg(b, 0.6)
    for e in front(b, u):
        hit(b, u, e, 2.0 if ok else 1.0, '江陵浮桥')
        if ok and e.alive:
            dot(b, u, e, '灼烧', 2, 2)
    say(b, u, '浮桥火起，伤害翻倍' if ok else '火未起，只有一半威力')

T('夏侯尚', '被动', '帝婿',
  '每回合开始向曹丕请旨：60%获准，随机友军攻击+12%；40%被驳，自身怒气-10',
  round=lambda b, u: _di_xu(b, u))


def _di_xu(b, u):
    if rg(b, 0.6):
        a = pick(b, team(b, u))
        if a is not None:
            bf(b, u, a, 'atk', 0.12, 1)
            say(b, u, f'请旨获准：{a.name}攻击+12%', a)
    else:
        rage(u, -10)
        say(b, u, '请旨被驳，怒气-10')

T('孔融', '奇谋', '荐祢衡',
  '举荐：我方随机一名友军获得一次额外行动并攻击+15%（2回合）；但祢衡狂傲，30%概率辱骂随机敌人，使其攻击+15%、减伤-15%',
  cast={'full': lambda b, u, sk, p: _kongrong(b, u)})


def _kongrong(b, u):
    a = pick(b, team(b, u))
    if a:
        extra(a)
        bf(b, u, a, 'atk', 0.15, 2)
        say(b, u, f'举荐{a.name}：再行动一次', a)
    if rg(b, 0.3):
        e = pick(b, foes(b, u))
        if e:
            bf(b, u, e, 'atk', 0.15, 2)
            bf(b, u, e, 'dr', -0.15, 2)
            say(b, u, f'祢衡狂骂{e.name}：其攻击+15%、减伤-15%', e)

T('孔融', '被动', '让梨',
  '每回合开始把自己4%的兵力分给两名兵力最低的友军；每分满3次，我方全体全属性+3%；自身兵力低于30%时不再分',
  round=lambda b, u: _rangli(b, u))


def _rangli(b, u):
    if hpr(u) < 0.30 or u.hp < u.max_hp * 0.08:
        return
    give = int(u.max_hp * 0.04)
    u.hp -= give
    for a in sorted(mates(b, u), key=hpr)[:2]:
        heal(b, u, a, give / max(1, a.max_hp), '让梨')
    if n(u, 'l') >= 2:
        st(u)['l'] = 0
        for a in team(b, u):
            ALL(a, 0.03)
        say(b, u, '谦让有德：我方全属性+3%')
    else:
        st(u)['l'] = n(u, 'l') + 1

T('曹休', '被动', '驰援',
  '友军受到攻击后若兵力低于40%，35%概率千里驰援：为其回复8%兵力，并对攻击者反击70%伤害',
  ally_hit=lambda b, u, d, s: (hpr(d) < 0.4 and d.alive and rg(b, 0.35)
                               and (heal(b, u, d, 0.08, '驰援'),
                                    s.alive and hit(b, u, s, 0.7, '驰援反击'),
                                    say(b, u, f'驰援{d.name}', d))))

T('朱灵', '奇谋', '夺营',
  '突袭夺营：偷取敌方随机一人的全部增益，并从中缴获攻击+30%；若对方身无增益，则改为挫其锐气，怒气-30',
  cast={'full': lambda b, u, sk, p: _zhuling(b, u)})


def _zhuling(b, u):
    t = pick(b, foes(b, u))
    if not t:
        return
    if t.buffs:
        k = len(t.buffs)
        while t.buffs:
            u.buffs.append(t.buffs.pop())
        bf(b, u, u, 'atk', 0.30, 1)
        b.ev('steal_buff', src=u.name, src_side=u.side, dst=t.name, dst_side=t.side)
        say(b, u, f'夺取{t.name}的{k}个增益', t)
    else:
        rage(t, -30)
        say(b, u, f'{t.name}身无增益，挫其锐气：怒气-30', t)

T('朱灵', '被动', '弃营',
  '受到攻击后，若自身带有增益，则丢弃一个增益换取12点怒气和5%减伤（1回合）',
  taken=lambda b, u, s, d: (u.buffs and (u.buffs.pop(), rage(u, 12), bf(b, u, u, 'dr', 0.05, 1),
                                         say(b, u, '弃营换势：怒气+12'))))

_PIN = (('上上', 'atk', 0.15), ('上', 'dr', 0.10), ('中', 'speed', 0.10), ('下', None, 0.0))


def _roll_pin(b, u, a):
    old = st(a).get('pin')
    if old is not None and _PIN[old][1]:
        P(a, _PIN[old][1], -_PIN[old][2])
    r = b.rng.random()
    i = 0 if r < 0.20 else 1 if r < 0.55 else 2 if r < 0.90 else 3
    st(a)['pin'] = i
    if _PIN[i][1]:
        P(a, _PIN[i][1], _PIN[i][2])
    say(b, u, f'定品：{a.name}为“{_PIN[i][0]}”', a)


T('陈群', '被动', '九品中正',
  '开战时为我方每人定品：20%上上（攻击+15%）、35%上（减伤+10%）、35%中（速度+10%）、10%下（无）；每回合开始复品一人',
  start=lambda b, u: [_roll_pin(b, u, a) for a in team(b, u)],
  round=lambda b, u: _roll_pin(b, u, pick(b, team(b, u))))

T('胡车儿', '奇谋', '盗戟',
  '对敌方单体造成250%物理伤害并偷走其兵器（攻击-25%，2回合）；若目标兵力高于70%，35%概率其坠马眩晕1回合；胡车儿负重，下回合闪避-20%',
  cast={'full': lambda b, u, sk, p: _huche(b, u)})


def _huche(b, u):
    t = tg(b, u)
    if not t:
        return
    hit(b, u, t, 2.5, '盗戟')
    if t.alive:
        bf(b, u, t, 'atk', -0.25, 2)
        hpr(t) > 0.7 and rg(b, 0.35) and ctrl(b, u, t, '眩晕', 1, sure=True) and say(b, u, f'{t.name}坠马', t)
    bf(b, u, u, 'dodge', -0.20, 1)

T('胡车儿', '被动', '夜行',
  '击杀敌人后剥取其遗物（获得目标全部增益），并30%概率再行动一次；入夜前（第5回合后）概率减半',
  kill=lambda b, u, t: ((lambda k: (k > 0 and say(b, u, f'剥取{t.name}的{k}个增益')))(len(t.buffs)),
                        [(u.buffs.append(t.buffs.pop())) for _ in range(len(t.buffs))],
                        rg(b, 0.30 if b.round <= 5 else 0.15) and (extra(u), say(b, u, '夜行：再行动一次'))))

T('辛毗', '奇谋', '持节',
  '持节止军：45%概率敌方全体“闻诏止步”沉默1回合；否则只镇住怒气最高者。抗命者众，辛毗自身受到的伤害+15%（1回合）',
  cast={'full': lambda b, u, sk, p: _xinpi(b, u)})


def _xinpi(b, u):
    if rg(b, 0.45):
        for e in foes(b, u):
            ctrl(b, u, e, '沉默', 1, sure=True)
        say(b, u, '持节：敌方全体止步（沉默）')
    else:
        fs = foes(b, u)
        if not fs:
            return
        e = max(fs, key=lambda x: x.rage)
        ctrl(b, u, e, '沉默', 1, sure=True)
        say(b, u, f'只镇住了{e.name}', e)
    bf(b, u, u, 'dr', -0.15, 1)

T('辛毗', '被动', '仗节不挠',
  '每回合开始解除自身一个控制并怒气+20；每解除一次，我方全体效果命中+6%（最多+30%）',
  round=lambda b, u: (drop_control(b, u) and rage(u, 20) and n(u, 'j') < 5
                      and (st(u).__setitem__('j', n(u, 'j') + 1), P(u, 'team_effect_hit_aura', 0.06),
                           say(b, u, f'仗节不挠：怒气+20，我方效果命中+{n(u, "j") * 6}%'))))

T('蔡瑁', '奇谋', '铁索连舟',
  '用铁索把敌方随机两人锁在一起（2回合）：其中一人受到我方伤害时，另一人也受到该伤害50%的连带',
  cast={'full': lambda b, u, sk, p: _caimao(b, u)},
  foe_hit=lambda b, u, d, s, dmg: _lianzhou(b, u, d, s, dmg))


def _caimao(b, u):
    fs = foes(b, u)
    if len(fs) >= 2:
        pair = list(b.rng.sample(fs, 2))
        st(u)['lock'] = (pair, b.round + 2)
        say(b, u, f'铁索连舟：{pair[0].name}与{pair[1].name}锁在一起', pair[0])


def _lianzhou(b, u, d, s, dmg):
    lk = st(u).get('lock')
    if not lk:
        return
    if b.round > lk[1]:
        st(u)['lock'] = None
        return
    if d in lk[0] and dmg > 0:
        o = lk[0][1] if d is lk[0][0] else lk[0][0]
        if o.alive:
            flat(b, u, o, dmg * 0.5, '铁索连舟')
            say(b, u, f'连舟：{o.name}受到连带伤害', o)


T('蔡瑁', '被动', '进谗',
  '每回合开始进谗：随机一名友军攻击-8%，蔡瑁夺其功，自身攻击+8%（均持续1回合）',
  round=lambda b, u: ((lambda a: a is not None and (bf(b, u, a, 'atk', -0.08, 1), bf(b, u, u, 'atk', 0.08, 1),
                                                     say(b, u, f'进谗：夺{a.name}之功', a)))(pick(b, mates(b, u)))))

T('杨修', '奇谋', '猜谜',
  '出谜考校随机一名敌人：对方50%猜中，杨修受挫怒气-20、对方回复10%兵力；50%猜不中，被杨修看穿，怒气-30、效果抗性-20%（2回合），杨修怒气+20',
  cast={'full': lambda b, u, sk, p: _yangxiu(b, u)})


def _yangxiu(b, u):
    e = pick(b, foes(b, u))
    if not e:
        return
    if rg(b, 0.5):
        rage(u, -20)
        heal(b, u, e, 0.10, '猜谜')
        say(b, u, f'{e.name}猜中，杨修受挫', e)
    else:
        rage(e, -30)
        rage(u, 20)
        P(e, 'resist', -0.20)
        say(b, u, f'杨修看穿{e.name}：怒气-30、效果抗性-20%', e)

T('杨修', '被动', '恃才放旷',
  '每回合开始拆字：75%说中军情，随机友军怒气+12；25%泄露军机，随机敌人怒气+15，自身得到1层“忌”（受到的伤害+5%）；“忌”满3层被斥退，攻击与效果命中各-20%并清空',
  round=lambda b, u: _yangxiu_p(b, u))


def _yangxiu_p(b, u):
    if rg(b, 0.75):
        a = pick(b, team(b, u))
        a and rage(a, 12)
        say(b, u, '拆字说中军情')
        return
    e = pick(b, foes(b, u))
    e and rage(e, 15)
    st(u)['ji'] = n(u, 'ji') + 1
    P(u, 'dr', -0.05)
    say(b, u, '泄露军机：自身受到的伤害+5%')
    if n(u, 'ji') >= 3:
        st(u)['ji'] = 0
        P(u, 'dr', 0.15)
        P(u, 'atk', -0.20)
        P(u, 'effect_hit', -0.20)
        say(b, u, '积忌被斥退：攻击、效果命中各-20%')

T('钟繇', '被动', '永字八法',
  '每回合开始运一笔（最多八笔）：每满四笔，我方全体回复（笔数%）兵力并各清除一个负面；第八笔书法大成，我方全体全属性+8%',
  round=lambda b, u: _zhongyao(b, u))


def _zhongyao(b, u):
    k = st(u)
    k['bi'] = min(8, k.get('bi', 0) + 1)
    if k['bi'] in (4, 8):
        for a in team(b, u):
            heal(b, u, a, k['bi'] * 0.01, '运笔')
            drop_debuff(a)
        if k['bi'] == 8:
            for a in team(b, u):
                ALL(a, 0.08)
            say(b, u, '书法大成：我方全属性+8%')
        else:
            say(b, u, '四笔成势：我方回复4%兵力并清除负面')

T('臧霸', '被动', '泰山自据',
  '开战时占山：减伤+10%。每有一名友军阵亡，臧霸吞并其部众：回复15%兵力、减伤再+10%（最多4层），并35%概率出击随机敌人（120%）。臧霸阵亡时山势崩塌，我方全体怒气-15',
  start=lambda b, u: (P(u, 'dr', 0.10), st(u).__setitem__('shan', 1)),
  ally_death=lambda b, u, x: _zangba(b, u),
  death=lambda b, u: ([rage(a, -15) for a in team(b, u)], say(b, u, '山势崩塌：我方怒气-15')))


def _zangba(b, u):
    if n(u, 'shan') < 4:
        st(u)['shan'] = n(u, 'shan') + 1
        P(u, 'dr', 0.10)
        heal(b, u, u, 0.15, '吞并部众')
        say(b, u, '吞并阵亡友军的部众')
        rg(b, 0.35) and hit(b, u, pick(b, foes(b, u)), 1.2, '泰山出击')

T('李通', '奇谋', '率部来援',
  '救援：我方兵力最低者回复25%兵力并解除全部控制与负面；李通自损15%兵力，换得“援势”（速度+30%，1回合）',
  cast={'full': lambda b, u, sk, p: _litong(b, u)})


def _litong(b, u):
    l = low(team(b, u))
    if l is None:
        return
    heal(b, u, l, 0.25, '率部来援')
    for k in ('眩晕', '沉默', '恐惧', '魅惑', '混乱', '嘲讽', '虚弱', '禁疗'):
        l.status.pop(k, None)
    l.buffs = [x for x in l.buffs if x['value'] > 0]
    u.hp = max(1, u.hp - int(u.max_hp * 0.15))
    bf(b, u, u, 'speed', 0.30, 1)
    say(b, u, f'救援{l.name}，自损15%兵力', l)

T('李通', '被动', '仗义',
  '每回合开始若我方有人兵力低于35%，李通分出自己10%的兵力给他，并因此攻击+15%（1回合）；无人可救时自己怒气+10',
  round=lambda b, u: _zhangyi(b, u))


def _zhangyi(b, u):
    l = low(mates(b, u))
    amt = int(u.max_hp * 0.10)
    if l is not None and hpr(l) < 0.35 and u.hp > amt * 1.5:
        u.hp -= amt
        heal(b, u, l, amt / max(1, l.max_hp), '仗义')
        bf(b, u, u, 'atk', 0.15, 1)
        say(b, u, f'仗义：分兵给{l.name}', l)
    else:
        rage(u, 10)

T('毌丘俭', '奇谋', '刻石记功',
  '远征：无视站位对敌方后排造成230%物理伤害并刻石记功，此后每回合开始我方随机一人攻击+4%（最多+24%）；若此技击杀敌人，立即再行动一次',
  cast={'full': lambda b, u, sk, p: (st(u).__setitem__('ke', True),
                                     [_keshi(b, u, e) for e in back(b, u)])},
  round=lambda b, u: (st(u).get('ke') and (lambda a: a and (ramp(a, 'gong', 0.04, 0.24),
                                                             say(b, u, f'刻石记功：{a.name}攻击+4%', a)))(pick(b, team(b, u)))))


def _keshi(b, u, e):
    was = e.alive
    hit(b, u, e, 2.3, '刻石记功')
    if was and not e.alive and u.alive:
        extra(u)
        say(b, u, '刻石记功：再行动一次')


T('毌丘俭', '被动', '感魏之恩',
  '每有一名曹姓友军同场，自身减伤+6%；每回合开始有10%×曹姓人数的概率泣血誓师：我方全体回复6%兵力',
  start=lambda b, u: ((lambda c: (P(u, 'dr', 0.06 * c), st(u).__setitem__('c', c)))(
      sum(1 for a in team(b, u) if a.name.startswith('曹')))),
  round=lambda b, u: (rg(b, 0.10 * n(u, 'c')) and [heal(b, u, a, 0.06, '誓师') for a in team(b, u)]
                      and say(b, u, '泣血誓师：我方回复6%兵力')))

T('蒋济', '奇谋', '疑城却吴',
  '清除自身所有增益，召唤2具骷髅兵参战（自身40%属性，持续3回合），我方全体减伤+40%（2回合）',
  cast={'full': lambda b, u, sk, p: (u.buffs.clear(), summon(b, u, 2, 0.4, 3, '骷髅兵'),
                                     [bf(b, u, a, 'dr', 0.40, 2) for a in team(b, u)],
                                     say(b, u, '疑城却吴：弃增益、召疑兵、全体减伤+40%'))})

T('蒋济', '被动', '万机',
  '我方召唤物阵亡时，其兵力的30%化为我方全体的护盾；每有召唤物阵亡，蒋济策略伤害+10%（最多+30%）',
  ally_death=lambda b, u, x: (x.is_summon and x.max_hp > 0
                              and ([shield(b, u, a, x.max_hp * 0.30 / max(1.0, u.stat('威仪')), '万机') for a in team(b, u)],
                                   ramp(u, 'm', 0.10, 0.30, 'strategy_dmg'),
                                   say(b, u, '万机：召唤物之力化为护盾'))))

T('徐晃', '被动', '治军',
  '每回合开始整军：若我方有人身带负面，则为其清除一个负面并加上“整肃”（减伤+15%，1回合）；若全军无负面，徐晃亲自巡营，获得1层“锐”（攻击+6%，最多+30%）',
  round=lambda b, u: _xuhuang(b, u))


def _xuhuang(b, u):
    c = [a for a in team(b, u) if any(x['value'] < 0 for x in a.buffs) or a.status.get('虚弱') or a.status.get('禁疗')]
    if c:
        a = pick(b, c)
        drop_debuff(a)
        bf(b, u, a, 'dr', 0.15, 1)
        say(b, u, f'整军：{a.name}清除负面并获得整肃', a)
    else:
        ramp(u, 'rui', 0.06, 0.30)
        say(b, u, '巡营：锐气+1')
