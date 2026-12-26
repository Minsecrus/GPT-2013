"""Modules, optimizers, and that the whole stack actually learns."""

import unittest

import rimegrad as rg
from rimegrad import F, nn, optim


class TestModules(unittest.TestCase):
    def test_state_dict_names_and_roundtrip(self):
        net = nn.Sequential(nn.Conv2d(1, 4, 3, padding=1), nn.BatchNorm2d(4),
                            nn.ReLU(), nn.Flatten(), nn.Linear(4 * 4 * 4, 2))
        sd = net.state_dict()
        self.assertIn("0.weight", sd)
        self.assertIn("1.running_mean", sd)
        self.assertIn("4.bias", sd)
        self.assertEqual(sd["0.weight"].shape, (4, 1, 3, 3))
        self.assertEqual(sd["4.weight"].shape, (2, 64))

        other = nn.Sequential(nn.Conv2d(1, 4, 3, padding=1), nn.BatchNorm2d(4),
                              nn.ReLU(), nn.Flatten(), nn.Linear(4 * 4 * 4, 2))
        other.load_state_dict(sd)
        x = rg.randn(2, 1, 4, 4)
        net.eval()
        other.eval()
        a, b = net(x).tolist(), other(x).tolist()
        self.assertEqual(a, b)

    def test_batchnorm_normalises_and_tracks(self):
        bn = nn.BatchNorm2d(3)
        x = rg.randn(8, 3, 5, 5) * 4.0 + 2.0
        y = bn(x)
        m = y.mean(axis=(0, 2, 3)).tolist()
        v = (y * y).mean(axis=(0, 2, 3)).tolist()
        for c in range(3):
            self.assertLess(abs(m[c]), 1e-4)
            self.assertLess(abs(v[c] - 1), 1e-2)
        # eval mode must use the running statistics, not the batch
        bn.eval()
        z = bn(rg.zeros(2, 3, 5, 5))
        self.assertNotAlmostEqual(z.tolist()[0][0][0][0], 0.0)

    def test_layernorm(self):
        ln = nn.LayerNorm(16)
        y = ln(rg.randn(4, 16) * 3 + 1)
        row = y.tolist()[0]
        self.assertLess(abs(sum(row) / 16), 1e-5)

    def test_xor_training_converges(self):
        rg.manual_seed(7)
        net = nn.Sequential(nn.Linear(2, 16), nn.ReLU(), nn.Linear(16, 2))
        opt = optim.Adam(net.parameters(), lr=0.02)
        X = rg.tensor([[0, 0], [0, 1], [1, 0], [1, 1]])
        T = [0, 1, 1, 0]
        first = None
        for _ in range(300):
            opt.zero_grad()
            loss = F.cross_entropy(net(X), T)
            if first is None:
                first = loss.item()
            loss.backward()
            opt.step()
        self.assertLess(loss.item(), 0.01)
        self.assertLess(loss.item(), first / 10)
        probs = rg.softmax(net(X)).tolist()
        self.assertEqual([int(p[1] > p[0]) for p in probs], T)

    def test_sgd_momentum_runs(self):
        rg.manual_seed(1)
        lin = nn.Linear(4, 2)
        opt = optim.SGD(lin.parameters(), lr=0.1, momentum=0.9, weight_decay=1e-4)
        x = rg.randn(8, 4)
        first = None
        for _ in range(60):
            opt.zero_grad()
            loss = F.cross_entropy(lin(x), [i % 2 for i in range(8)])
            if first is None:
                first = loss.item()
            loss.backward()
            opt.step()
        self.assertEqual(loss.item(), loss.item(), "loss went NaN")
        self.assertLess(loss.item(), first * 0.7)

    def test_attention_module_shapes(self):
        att = nn.MultiheadSelfAttention(24, heads=4)
        x = rg.randn(2, 7, 24)
        self.assertEqual(att(x).shape, (2, 7, 24))
        att.eval()
        with rg.no_grad():
            self.assertEqual(att(x).shape, (2, 7, 24))


if __name__ == "__main__":
    unittest.main()
