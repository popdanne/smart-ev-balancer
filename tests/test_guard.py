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

    def test_critical(self):
        for k in ['trip','error','cancel','ok']:
            self.assertEqual(bool(payload(dict(stage=k,message='test'))['data']),k in ('trip','error'))
