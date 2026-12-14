import unittest
import numpy as np
from alpha import feature_at,matured,predict,choose,regime
class AlphaTests(unittest.TestCase):
    def test_future(self):
        ds=[str(i) for i in range(22)]; s={d:100+i for i,d in enumerate(ds)}; a=feature_at(s,ds,20);s['21']=99999;np.testing.assert_equal(a,feature_at(s,ds,20))
    def test_maturity(self):
        p=[{'exit':'2022-01-01','y':[0,0]},{'exit':'2022-01-02','y':[1,1]},{'exit':'2022-01-01','y':None}];self.assertEqual(len(matured(p,'2022-01-02')),1)
    def test_constant(self):
        p=[{'x':np.ones(5),'y':[.1,-.2]} for _ in range(20)];np.testing.assert_allclose(predict(p,np.ones(5)),[.1,-.2])
    def test_pass(self): self.assertIsNone(choose([-.1,0]));self.assertEqual(choose([.1,.2]),'P')
    def test_regime(self):self.assertEqual(regime([0,-1,-2,0,0]),'P');self.assertIsNone(regime([0,-1,2,0,0]))
