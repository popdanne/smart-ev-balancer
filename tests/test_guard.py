import unittest
from custom_components.smart_ev_balancer.guard import Guard
from custom_components.smart_ev_balancer.watch_alert import payload


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.guard=Guard()

    def evaluate(self,t,value,phase='l2',old=0,charging=True):
        v=dict(l1=1,l2=2,l3=3,connected=1,contactor=int(charging),power=6*int(charging))
        v[phase]=value
        return self.guard.evaluate(dict(sample=t,values=v,times=dict.fromkeys(v,t-old)),t)[0]

    def test_idle(self):
        self.assertEqual(self.evaluate(0,18,charging=False),'idle')

    def test_each_phase(self):
        for k in ('l1','l2','l3'):
            self.assertEqual(self.evaluate(0,16.01,k),'trip')

    def test_stale(self):
        self.assertEqual(self.evaluate(100,17,old=16),'stale')

    def test_hold(self):
        self.assertEqual(self.evaluate(0,16),'charging')
        self.assertEqual(self.evaluate(9,15.5),'charging')
        self.assertEqual(self.evaluate(10,15.5),'trip')

    def test_phase_swap(self):
        self.evaluate(0,15.6)
        self.assertEqual(self.evaluate(10,15.6,'l1'),'charging')

    def test_cached_report_and_gap(self):
        self.assertEqual(self.evaluate(100,15.9),'charging')
        self.assertEqual(self.evaluate(110,15.9,old=10),'charging')
        self.assertEqual(self.evaluate(116,15.9),'charging')
        self.assertEqual(self.evaluate(126,15.9),'trip')

    def test_dip_resets_hold(self):
        self.evaluate(100,16)
        self.evaluate(109,15.49)
        self.assertEqual(self.evaluate(110,16),'charging')

    def test_partial_and_old_box(self):
        v=dict(l1=17,l3=1,connected=1,contactor=1,power=5)
        p=dict(sample=100,values=v,times=dict.fromkeys(v,100))
        self.assertEqual(self.guard.evaluate(p,100)[0],'trip')
        p['times']['power']=64
        self.assertEqual(self.guard.evaluate(p,100)[0],'stale')

    def test_critical(self):
        for k in ['trip','error','cancel','ok']:
            self.assertEqual(bool(payload(dict(stage=k,message='test'))['data']),k in ('trip','error'))
