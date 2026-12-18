"""Normalize JSON keys and count out-of-set final votes as explicit abstentions."""
import json
import factorial18 as a
from data import digest
from hidden import play
def with_abstention(*args,**kwargs):
    g=play(*args,**kwargs)
    g['final']=[x or '__INVALID__' for x in g['final']]
    return g
a.play=with_abstention
a.digest=lambda x:digest(json.loads(json.dumps(x)))
if __name__=='__main__':a.main()
