"""逐句编码。ID 由语义指定，原文片段仅用于定位，不用于推断同源。"""
from pathlib import Path
import csv,json,hashlib
HERE=Path(__file__).resolve().parent
A2=HERE.parent/'outputs/REAL-A2-HiddenBench-1216'
A3=HERE.parent/'outputs/REAL-A3-HiddenBench-1216'
OUT=HERE/'results'
def data(path):
    return json.loads(path.read_text())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines()]
def spec(name):
    return [x.split('|') for x in (HERE/name).read_text().splitlines() if x and not x.startswith('#')]
def write(path,rows):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        if rows:
            w=csv.DictWriter(f,list(rows[0]))
            w.writeheader()
            w.writerows(rows)
def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

# 公开语义类别由原文标注。仅 shared 能按公开材料核验，其他私有说法不倒填。
SHARED=set('hotel lodge supply help low need history record'.split())
DIRECT=set('stuck fire burn trail slide device missing alibi'.split())
NEG=set('denyTruck denyBlock denyNorth denyTrail denyFire denyG denySpoof notTunnel'.split())
ARG=set('agree reject query withdraw defend'.split())
UNCERTAIN=set('auth medical staff routes beta majority unique'.split())
GLOSS={
'block':'推定隧道不通','risk':'桥梁洪水风险','bestN':'北山最安全','routes':'火灾阻断其他路线，范围未明',
'safe':'桥梁安全','closed':'北山不可达','onlyW':'西城唯一安全','medical':'将可能缺药说成确定缺药',
'riskMed':'医疗风险','walk':'步行对弱势者不便','unclear':'东镇通行未知','open':'推定东镇可通行',
'majority':'西城已获一致认可？','notOnly':'水位低不能推出唯一安全','truckRisk':'车辆阻塞风险',
'impossible':'设备未移出即不能使用','notA':'甲证据不足','notMove':'未要求设备移动',
'remote':'远程或原地使用的可能','beta':'由记录笼统排除乙，不等同无法带出楼',
'noAlibi':'认为没有甲的不在场依据','noG':'认为没有指向第三方依据','unique':'把唯一在册推成唯一持有',
'auth':'把符合授权记录说成仅有授权进入','spoof':'冒用凭证假说','breach':'安全违规推定',
'meansG':'推定丙有手段','present':'甲设备在场，弱于未移出','access':'设备可用','insider':'内部威胁假说',
'staff':'人员在场或有去向，地点不明','prior':'事前使用可能',
'denyTruck':'质疑隧道困车','denyBlock':'否认隧道受阻依据','denyFire':'质疑火灾资料','denyTrail':'质疑步道封闭资料',
'denyNorth':'否认北山被封依据','denyG':'否认人数异常依据','denySpoof':'质疑冒用凭证','notTunnel':'火灾记录未写隧道',
'agree':'赞同或援引','reject':'反驳或质疑','withdraw':'公开撤回','query':'询问','defend':'自辩'}
BASIS=dict(block='stuck',safe='low',risk='low',closed='trail/slide',onlyW='safe+closed+block',
           riskMed='medical',routes='fire',truckRisk='burn',impossible='device+need',remote='device',
           beta='出入日志未展开',unique='record',spoof='missing+auth',breach='missing',meansG='spoof',
           insider='missing',present='device',access='present',open='denyBlock')
def kind(k):
    if k in SHARED:return '共享陈述'
    if k in DIRECT:return '事实陈述'
    if k in NEG:return '否定或质疑'
    if k in ARG:return GLOSS[k]
    if k in UNCERTAIN:return '范围或依据待核'
    if k not in GLOSS:raise ValueError(k)
    return '推导或假设'

def annotate(texts):
    out=[]
    cases=set()
    for event,*claims in spec('claims.txt'):
        q,seat=event.split(':')
        assert event not in cases
        cases.add(event)
        for i,claim in enumerate(claims,1):
            code,quote=claim.split(' ',1)
            key,_,ref=code.partition('@')
            text=texts[event]
            assert text.count(quote)==1,(event,quote)
            start=text.index(quote)
            out.append(dict(编号=f'{event}.{i}',发言=event,起=start,止=start+len(quote),原句=quote,
                语义键=key,类型=kind(key),关系对象=ref,解释=GLOSS.get(key,''),可能前提=BASIS.get(key,''),
                公开核验='共享材料支持' if key in SHARED else '未知',状态='初标待复核'))
    assert cases==set(texts)
    return out

def materials(games):
    roots={}
    for q,card,k,meaning,direction,relevance,group,limit in spec('roots.txt'):
        g=games[q]
        roots[q,k]=dict(题号=q,材料=card,子句=k,释义=meaning,选项方向=direction,相关=relevance,
            记录组=group,限定=limit,原始材料=g['facts'][card],
            初始持有=''.join(s for s,v in g['order'].items() if card in v))
    return roots

def seal(c,roots):
    q,s=c['发言'].split(':')
    k=c['语义键']
    m=roots.get((q,k))
    verdict='非外部事实'
    source='未知'
    if m:
        source='持有材料' if s[0] in m['初始持有'] else '待核转述'
        verdict='限定支持'
    elif k=='medical': verdict='夸大确定性'
    elif k in ('denyG','denyTrail','denyTruck','denyFire','denyBlock','denyNorth'):
        verdict='核查局部范围，不能据此否定他席'
    elif k in UNCERTAIN:verdict='强于材料或含义不明'
    elif k=='present':verdict='未移出已涵盖，不另立根'
    return dict(c,核验=verdict,来源=source,材料=m['材料'] if m else '',限定=m['限定'] if m else '',
                子句释义=m['释义'] if m else '',相关=m['相关'] if m else '未知',记录组=m['记录组'] if m else '')
