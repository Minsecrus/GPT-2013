"""PyTorch checkpoint interop, without PyTorch: the zip layout must match
what torch.save() produces, and a roundtrip must be bit-faithful. If a real
torch happens to be installed, it is used as a cross-check."""

import os
import unittest
import zipfile

import rimegrad as rg
from rimegrad import interop, nn

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "build")


class TestInterop(unittest.TestCase):
    def test_roundtrip_and_layout(self):
        rg.manual_seed(99)
        net = nn.Sequential(nn.Conv2d(1, 3, 3, padding=1), nn.BatchNorm2d(3),
                            nn.ReLU(), nn.Flatten(), nn.Linear(3 * 4 * 4, 5))
        sd = net.state_dict()
        sd["extra.double"] = rg.randn(7, dtype="f64")

        path = os.path.join(WORK, "interop_test.pt")
        os.makedirs(WORK, exist_ok=True)
        interop.save_pt(sd, path)

        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
        self.assertIn("archive/data.pkl", names)
        self.assertIn("archive/version", names)
        self.assertIn("archive/byteorder", names)
        self.assertIn("archive/data/0", names)

        back = interop.load_pt(path)
        self.assertEqual(set(back), set(sd))
        for k in sd:
            self.assertEqual(back[k].shape, sd[k].shape, k)
            self.assertEqual(back[k].dtype, sd[k].dtype, k)
            self.assertEqual(back[k].tolist(), sd[k].tolist(), k)

        # and the loaded dict drops straight back into a model
        net2 = nn.Sequential(nn.Conv2d(1, 3, 3, padding=1), nn.BatchNorm2d(3),
                             nn.ReLU(), nn.Flatten(), nn.Linear(3 * 4 * 4, 5))
        del back["extra.double"]
        net2.load_state_dict(back)
        x = rg.randn(2, 1, 4, 4)
        net.eval()
        net2.eval()
        self.assertEqual(net(x).tolist(), net2(x).tolist())

    def test_torch_cross_check_if_available(self):
        try:
            import torch
        except ImportError:
            self.skipTest("real PyTorch not installed (expected on this machine)")
        sd = {"w": rg.randn(3, 4), "b": rg.randn(4)}
        path = os.path.join(WORK, "interop_torch.pt")
        interop.save_pt(sd, path)
        loaded = torch.load(path, weights_only=True)
        self.assertEqual(list(loaded["w"].shape), [3, 4])
        self.assertEqual(loaded["w"].reshape(-1).tolist(),
                         [v for row in sd["w"].tolist() for v in row])


if __name__ == "__main__":
    unittest.main()
