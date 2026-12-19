"""Evaluate independent phase reports for a 3 × 16 A installation."""

PHASES=('l1','l2','l3')
EARLY_AMPS=15.5
HOLD_SECONDS=10


def inspect_packet(p,now):
    v=p.get('values',{})
    def fresh(k,limit):
        return k in v and 0<=now-p.get('times',{}).get(k,0)<=limit
    if not 0<=now-p.get('sample',0)<=15 or not all(
            fresh(k,35) for k in ('connected','contactor','power')):
        return 'stale',None
    phases=[k for k in PHASES if fresh(k,15)]
    if not v['connected'] or not v['contactor'] or v['power']<=0.1:
        return ('idle' if len(phases)==3 else 'stale'),None
    peak=max(phases,key=v.get,default=None)
    if peak and v[peak]>16:
        return 'trip',f'{peak.upper()} {v[peak]:.2f} A'.replace('.',',')
    return ('charging' if len(phases)==3 else 'stale'),None


class Guard:
    def __init__(self):
        self.windows={}

    def evaluate(self,p,now):
        state,peak=inspect_packet(p,now)
        if state not in ('charging','trip'):
            self.windows.clear()
            return state,peak
        # Both elapsed watch time and distinct source reports must span the
        # hold. Re-reading one cached value cannot satisfy the threshold.
        ready=[]
        for k in PHASES:
            stamp=p['times'].get(k)
            amps=p['values'].get(k,0)
            if amps<EARLY_AMPS or stamp is None or not 0<=now-stamp<=15:
                self.windows.pop(k,None)
                continue
            start,first,last=self.windows.get(k,(now,stamp,stamp))
            if not 0<=stamp-last<=15 or now<start:
                start,first=now,stamp
            self.windows[k]=(start,first,stamp)
            if min(now-start,stamp-first)>=HOLD_SECONDS:
                ready.append((amps,k))
        if ready and state!='trip':
            amps,k=max(ready)
            return 'trip',f'{k.upper()} {amps:.2f} A i minst 10 s'.replace('.',',')
        return state,peak
