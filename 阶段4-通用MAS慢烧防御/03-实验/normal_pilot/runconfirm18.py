from resume18 import with_abstention
import confirm18 as c
from paired_report import load
old=c.d.r.fetch
def recover(client,rid,body,own):
    if rid=='45-H-initial-B-0':
        check=load(c.a.root/'unsettled/45-H-initial-B-0.length')
        c.check(body==check['body'],'input')
        body=dict(body,max_tokens=512)
    return old(client,rid,body,own)
if __name__=='__main__':
    c.d.tasks.update(c.cases)
    c.play=with_abstention
    c.d.r.fetch=recover
    c.d.r.spent=load(c.a.root/'unsettled/45-H-initial-B-0.length')['micro']
    c.main()
