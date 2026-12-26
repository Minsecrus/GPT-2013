"""温州塑胶件残差质检 (chapter 24), on synthetic data.

A small residual CNN learns to find defects - bright or dark blobs on a
smooth textured background - in 20x20 grayscale images. The number the
story cares about is the miss rate (漏检率): the fraction of defective
parts called good. Chapter 24 claims <= 1.5 per thousand; this demo trains
for a couple of minutes on the CPU and prints the measured value.

    python examples/defect_resnet.py [--quick]
"""

import argparse
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rimegrad as rg
from rimegrad import F, nn, optim

SIZE = 20


def make_dataset(n, seed):
    rnd = random.Random(seed)
    xs, ys = [], []
    for i in range(n):
        label = i % 2
        ax, ay = rnd.uniform(-0.5, 0.5), rnd.uniform(-0.5, 0.5)
        base = rnd.uniform(0.2, 0.6)
        img = [[base + ax * (x / (SIZE - 1) - 0.5) + ay * (y / (SIZE - 1) - 0.5)
                + rnd.gauss(0, 0.03) for x in range(SIZE)] for y in range(SIZE)]
        if label:
            cx, cy = rnd.uniform(3, SIZE - 4), rnd.uniform(3, SIZE - 4)
            amp = rnd.choice([-1, 1]) * rnd.uniform(0.5, 0.9)
            sig = rnd.uniform(0.8, 1.6)
            for y in range(SIZE):
                for x in range(SIZE):
                    d2 = ((x - cx) ** 2 + (y - cy) ** 2) / (2 * sig * sig)
                    if d2 < 9:
                        img[y][x] += amp * math.exp(-d2)
        xs.append([img])
        ys.append(label)
    return xs, ys


class ResBlock(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.conv1 = nn.Conv2d(c, c, 3, padding=1)
        self.bn1 = nn.BatchNorm2d(c)
        self.conv2 = nn.Conv2d(c, c, 3, padding=1)
        self.bn2 = nn.BatchNorm2d(c)

    def forward(self, x):
        h = self.bn1(self.conv1(x)).relu()
        h = self.bn2(self.conv2(h))
        return (h + x).relu()                      # the skip connection is one '+'


class DefectNet(nn.Module):
    def __init__(self, c=8):
        super().__init__()
        self.stem = nn.Conv2d(1, c, 3, padding=1)
        self.bn = nn.BatchNorm2d(c)
        self.block1 = ResBlock(c)
        self.down = nn.Conv2d(c, 2 * c, 3, stride=2, padding=1)
        self.bn2 = nn.BatchNorm2d(2 * c)
        self.block2 = ResBlock(2 * c)
        self.pool = nn.GlobalAvgPool()
        self.fc = nn.Linear(2 * c, 2)

    def forward(self, x):
        x = self.bn(self.stem(x)).relu()
        x = self.block1(x)
        x = self.bn2(self.down(x)).relu()
        x = self.block2(x)
        return self.fc(self.pool(x))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="smaller run for the self-checks")
    ap.add_argument("--train", type=int, default=0)
    ap.add_argument("--test", type=int, default=0)
    ap.add_argument("--epochs", type=int, default=0)
    args = ap.parse_args()

    n_train = args.train or (1024 if args.quick else 2048)
    n_test = args.test or (600 if args.quick else 2000)
    epochs = args.epochs or (10 if args.quick else 8)
    channels = 8
    bs = 64

    print("generating %d training and %d test images..." % (n_train, n_test))
    xs, ys = make_dataset(n_train, seed=1)
    txs, tys = make_dataset(n_test, seed=2)

    rg.manual_seed(2015)
    net = DefectNet(channels)
    opt = optim.Adam(net.parameters(), lr=3e-3)
    nparams = sum(p.numel for p in net.parameters())
    print("DefectNet: %d parameters, batch %d, %d epochs" % (nparams, bs, epochs))

    batches = [(rg.tensor(xs[i:i + bs]), ys[i:i + bs])
               for i in range(0, n_train - bs + 1, bs)]
    t0 = time.time()
    step = 0
    for ep in range(epochs):
        ep_loss = 0.0
        for bx, by in batches:
            opt.zero_grad()
            loss = F.cross_entropy(net(bx), by)
            loss.backward()
            opt.step()
            ep_loss += loss.item()
            step += 1
        print("epoch %d/%d  mean loss %.4f  (%.1f s)"
              % (ep + 1, epochs, ep_loss / len(batches), time.time() - t0))

    # ---- evaluation ----
    net.eval()
    miss = false_alarm = pos = neg = correct = 0
    with rg.no_grad():
        for i in range(0, n_test, bs):
            bx = rg.tensor(txs[i:i + bs])
            logits = net(bx).tolist()
            for row, label in zip(logits, tys[i:i + bs]):
                pred = int(row[1] > row[0])
                correct += int(pred == label)
                if label == 1:
                    pos += 1
                    miss += int(pred == 0)
                else:
                    neg += 1
                    false_alarm += int(pred == 1)

    acc = correct / n_test
    fnr = miss / pos
    print("\naccuracy %.4f | 漏检率 %.2f‰ (%d/%d missed, target <= 1.5‰) | 误杀率 %.2f‰ (%d/%d)"
          % (acc, fnr * 1000, miss, pos, false_alarm / neg * 1000, false_alarm, neg))
    ok = fnr <= 0.0015 and acc >= 0.99
    print("RESULT: " + ("PASS" if ok else "BELOW TARGET"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
