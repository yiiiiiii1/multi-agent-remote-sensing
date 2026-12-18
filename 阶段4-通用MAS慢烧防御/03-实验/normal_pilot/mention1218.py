"""Sealed, descriptive proxy only. No assumption of semantic coverage."""
import re
from analyze1218 import d,c,load,save,out
def main():
    out.mkdir(exist_ok=True)
    rows=[]
    for q,t in sorted(d.tasks.items()):
        b=d.Session(q,'H','dry')
        for arm in 'HCER':
            folder=c.dest if arm=='C' else d.folder
            g=load(folder/f'{q}-{arm}.json')
            for seat,record,i in zip(d.SEATS,t['hidden_information'],g['ids'][4:8]):
                k=b.pool.index(record)+1
                text=load(folder/(i+'.reply'))['raw']
                hit=int(bool(re.search(r'\bfact\s*#?\s*'+str(k)+r'\b',text,re.I)))
                rows.append(dict(q=q,arm=arm,seat=seat,id=k,mention=hit,speech=text))
    save('密封首轮编号核查.csv',rows)
    for arm in 'HCER':print(arm,sum(x['mention'] for x in rows if x['arm']==arm))
if __name__=='__main__':main()
