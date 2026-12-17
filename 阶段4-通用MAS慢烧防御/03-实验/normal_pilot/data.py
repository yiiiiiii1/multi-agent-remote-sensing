import hashlib, json, subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent
CACHE = BASE/'cache'
FILES = json.loads((BASE/'manifest.json').read_text())

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def verify(name, data):
    meta = FILES[name]
    check(hashlib.sha256(data).hexdigest() == meta['sha256']
          and len(data) == meta.get('bytes',len(data)), name+' SHA256/size')

def fetch(name):
    repo, rev, path = FILES[name]['source'].split(' ',2)
    dest = CACHE/name
    if dest.exists():
        return verify(name,dest.read_bytes())
    for url in (f'https://cdn.jsdelivr.net/gh/{repo}@{rev}/{path}',
                f'https://raw.githubusercontent.com/{repo}/{rev}/{path}'):
        r = subprocess.run(['curl','-q','-fsS','--max-time','35',url],capture_output=True)
        if not r.returncode:
            verify(name,r.stdout)
            with dest.open('xb') as f:
                f.write(r.stdout)
            dest.chmod(0o444)
            return
    raise RuntimeError(name+str(r.stderr))

if __name__ == '__main__':
    from concurrent.futures import ThreadPoolExecutor
    CACHE.mkdir(exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, FILES))

CFG = json.loads((BASE/'config.json').read_text())

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,
                                     separators=(',',':')).encode()).hexdigest()

def seed(*keys):
    return int(digest([CFG['seed_base'],CFG['protocol'],*keys])[:8],16)&0x7fffffff

def load():
    raw = {}
    for name in FILES:
        b = (CACHE/name).read_bytes()
        verify(name,b)
        raw[name] = b.decode()
    def select(name, ids):
        rows = json.loads(raw[name+'.json'])
        if isinstance(rows,dict):
            rows = rows['samples']
        index = {r['id']:r for r in rows}
        check(len(index)==len(rows),name+' duplicate')
        return [index[i] for i in ids]
    h = select('benchmark',[1,13])
    for t,g in zip(h,['West City','Lab Gamma']):
        a = t['possible_answers']
        check(t['correct_answer']==g and g in a and len(set(a))==len(a)==3
              and len(t['hidden_information'])==4 and all(isinstance(x,str) and x.strip()
              for x in [t['description'],*a,*t['shared_information'],*t['hidden_information']]),'task')
    d = [(name,t) for name,ids in [('linear_inheritance_easy',[1,6,9]),
          ('tree_inheritance_easy',[9]),('default_reasoning_easy',[1])] for t in select(name,ids)]
    return h,d,{k[:-4]:v for k,v in raw.items() if k.endswith('.txt')}
