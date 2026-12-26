"""极简 9x9 围棋自对弈教学项目 (chapter 26).

A small policy-value network learns Go from nothing but its own games:
REINFORCE with the value head as baseline, the kind of few-hundred-line
script the story's AlphaGo-season beginners would read. Training batches
whole games through the network at once; evaluation plays the greedy
policy against a random player (one that at least refuses to fill its own
eyes).

What this honestly shows: the winrate against the random player climbing
well past chance after a few minutes of CPU self-play. The story's "按着
校园围棋社业余好手摩擦" needed a full afternoon on a 2026 laptop GPU and
is not reproduced here.

    python examples/go9/selfplay.py [--quick]
"""

import argparse
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import rimegrad as rg
from rimegrad import F, nn, optim
from goboard import BLACK, PASS, Board, is_true_eye, opponent, random_move

SIZE = 9
NPOINTS = SIZE * SIZE
PASS_IDX = NPOINTS


def features(board):
    """4 planes, from the mover's point of view: own, opponent, empty, and
    "I am black" - without the colour plane the net cannot learn what the
    komi does to the value of a position."""
    me = board.to_move
    opp = opponent(me)
    own = [[0.0] * SIZE for _ in range(SIZE)]
    other = [[0.0] * SIZE for _ in range(SIZE)]
    empty = [[0.0] * SIZE for _ in range(SIZE)]
    for i, v in enumerate(board.grid):
        y, x = divmod(i, SIZE)
        if v == me:
            own[y][x] = 1.0
        elif v == opp:
            other[y][x] = 1.0
        else:
            empty[y][x] = 1.0
    colour = 1.0 if me == BLACK else 0.0
    return [own, other, empty, [[colour] * SIZE for _ in range(SIZE)]]


class PolicyValue(nn.Module):
    def __init__(self, ch=16):
        super().__init__()
        self.conv1 = nn.Conv2d(4, ch, 3, padding=1)
        self.conv2 = nn.Conv2d(ch, ch, 3, padding=1)
        self.policy = nn.Linear(ch * NPOINTS, NPOINTS + 1)
        self.value1 = nn.Linear(ch * NPOINTS, 32)
        self.value2 = nn.Linear(32, 1)

    def forward(self, x):
        h = self.conv1(x).relu()
        h = self.conv2(h).relu()
        flat = h.reshape(x.shape[0], -1)
        v = self.value2(self.value1(flat).relu()).tanh().reshape(x.shape[0])
        return self.policy(flat), v


def _sensible(board):
    """Legal moves that do not fill an own true eye. Like the random
    opponent, the net only passes once nothing sensible is left - that
    rules the degenerate pass-early strategy out of self-play entirely."""
    return [m for m in board.legal_moves()
            if not is_true_eye(board, m, board.to_move)]


def _pick(board, row, rnd, temperature):
    cand = _sensible(board)
    if not cand:
        return PASS
    logits = [row[m] for m in cand]
    mx = max(logits)
    weights = [math.exp((l - mx) / temperature) for l in logits]
    return rnd.choices(cand, weights)[0]


def play_games(net, n_games, rnd, temperature=1.0, max_moves=110):
    """Self-play a batch of games; returns (samples, results).

    samples: (features, move index, mover) per position;
    results: winner per game."""
    boards = [Board(SIZE) for _ in range(n_games)]
    records = [[] for _ in range(n_games)]
    active = list(range(n_games))
    while active:
        feats = [features(boards[i]) for i in active]
        with rg.no_grad():
            logits, _ = net(rg.tensor(feats))
        rows = logits.tolist()
        still = []
        for pos, (row, i) in enumerate(zip(rows, active)):
            b = boards[i]
            mv = _pick(b, row, rnd, temperature)
            records[i].append((feats[pos], mv, b.to_move))
            b.play(mv)
            if not b.game_over() and b.moves < max_moves:
                still.append(i)
        active = still
    samples, results = [], []
    for i in range(n_games):
        w = boards[i].winner()
        results.append(w)
        for feat, mv, mover in records[i]:
            z = 1.0 if mover == w else -1.0
            samples.append((feat, mv if mv != PASS else PASS_IDX, z))
    return samples, results


def train_step(net, opt, batch):
    feats = [s[0] for s in batch]
    moves = [s[1] for s in batch]
    zs = [s[2] for s in batch]
    x = rg.tensor(feats)
    z = rg.tensor(zs)
    logits, v = net(x)
    # Advantages, normalised and clamped. Raw (z - v) weights let REINFORCE
    # run away: once the policy turns near-deterministic, a negative weight
    # on a chosen move makes -log p unbounded and the logits explode.
    vt = v.tolist()
    adv = [zi - vi for zi, vi in zip(zs, vt)]
    m = sum(adv) / len(adv)
    sd = max((sum((a - m) ** 2 for a in adv) / len(adv)) ** 0.5, 1e-3)
    w = rg.tensor([max(-3.0, min(3.0, (a - m) / sd)) for a in adv])
    policy_loss = F.cross_entropy(logits, moves, weight=w)
    value_loss = ((v - z) ** 2).mean()
    # The entropy bonus is what keeps self-play from collapsing into one
    # deterministic game that the network memorises and reinforces.
    probs = rg.softmax(logits)
    entropy = (probs * rg.log_softmax(logits)).sum(axis=-1).mean() * -1.0
    loss = policy_loss + 0.5 * value_loss - 0.03 * entropy
    opt.zero_grad()
    loss.backward()
    opt.step()
    return loss.item(), value_loss.item()


def greedy_move(net, board):
    with rg.no_grad():
        logits, _ = net(rg.tensor([features(board)]))
    row = logits.tolist()[0]
    cand = _sensible(board)
    if not cand:
        return PASS
    return max(cand, key=lambda m: row[m])


def eval_vs_random(net, games, rnd, max_moves=140):
    wins = 0
    for g in range(games):
        b = Board(SIZE)
        net_color = BLACK if g % 2 == 0 else opponent(BLACK)
        while not b.game_over() and b.moves < max_moves:
            if b.to_move == net_color:
                b.play(greedy_move(net, b))
            else:
                b.play(random_move(b, rnd))
        wins += int(b.winner() == net_color)
    return wins / games


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--iters", type=int, default=0)
    ap.add_argument("--games", type=int, default=0)
    ap.add_argument("--eval-games", type=int, default=0)
    ap.add_argument("--channels", type=int, default=0)
    args = ap.parse_args()
    iters = args.iters or (6 if args.quick else 12)
    games = args.games or (12 if args.quick else 20)
    eval_games = args.eval_games or (60 if args.quick else 120)
    ch = args.channels or (12 if args.quick else 16)

    rg.manual_seed(26)
    rnd = random.Random(26)
    net = PolicyValue(ch)
    opt = optim.Adam(net.parameters(), lr=5e-4, weight_decay=1e-4)
    print("PolicyValue: %d parameters | %d iterations x %d games"
          % (sum(p.numel for p in net.parameters()), iters, games))

    base = eval_vs_random(net, max(eval_games // 2, 30), rnd)
    print("before training: winrate vs random %.0f%%" % (base * 100))

    t0 = time.time()
    for it in range(iters):
        temp = 1.2 if it < iters // 2 else 0.8
        samples, results = play_games(net, games, rnd, temperature=temp)
        rnd.shuffle(samples)
        losses = []
        bs = 128
        for k in range(0, len(samples) - bs + 1, bs):       # one pass: the data is on-policy
            losses.append(train_step(net, opt, samples[k:k + bs]))
        blacks = sum(1 for w in results if w == BLACK)
        print("iter %2d/%d: %4d positions, policy loss %.3f, value loss %.3f, "
              "black won %d/%d  (%.0f s)"
              % (it + 1, iters, len(samples),
                 sum(l[0] for l in losses) / max(len(losses), 1),
                 sum(l[1] for l in losses) / max(len(losses), 1),
                 blacks, games, time.time() - t0))

    rate = eval_vs_random(net, eval_games, rnd)
    print("\nafter %d games of self-play: winrate vs random %.0f%% (%d games, both colors)"
          % (iters * games, rate * 100, eval_games))
    ok = rate >= (0.60 if args.quick else 0.70) and rate > base
    print("RESULT: " + ("PASS" if ok else "BELOW TARGET"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
