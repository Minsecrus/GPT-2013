"""The Go board: captures, ko, suicide, scoring. Rules only - strength is
the demo's business (build.py demo-go)."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "examples", "go9"))

import rimegrad as rg
from goboard import BLACK, EMPTY, PASS, WHITE, Board, is_true_eye, random_move


def pt(board, x, y):
    return y * board.size + x


class TestGoRules(unittest.TestCase):
    def test_single_stone_capture(self):
        b = Board(5)
        #  . X .      black surrounds the white stone at (1,1)
        #  X O X
        #  . X .
        seq = [pt(b, 1, 0), pt(b, 1, 1), pt(b, 0, 1), pt(b, 4, 4),
               pt(b, 2, 1), pt(b, 4, 3)]
        for mv in seq:
            b.play(mv)
        self.assertEqual(b.grid[pt(b, 1, 1)], WHITE)
        b.play(pt(b, 1, 2))                       # the capturing move
        self.assertEqual(b.grid[pt(b, 1, 1)], EMPTY)

    def test_suicide_is_illegal(self):
        b = Board(5)
        for mv, who in ((pt(b, 1, 0), BLACK), (pt(b, 4, 4), WHITE),
                        (pt(b, 0, 1), BLACK), (pt(b, 4, 3), WHITE),
                        (pt(b, 2, 1), BLACK), (pt(b, 4, 2), WHITE),
                        (pt(b, 1, 2), BLACK)):
            self.assertEqual(b.to_move, who)
            b.play(mv)
        # white playing into the surrounded point is suicide
        self.assertFalse(b.legal(pt(b, 1, 1)))

    def test_ko_retake_is_forbidden(self):
        b = Board(5)
        # classic ko shape around (1,1)/(2,1)
        black = [pt(b, 1, 0), pt(b, 0, 1), pt(b, 1, 2)]
        white = [pt(b, 2, 0), pt(b, 3, 1), pt(b, 2, 2)]
        for bm, wm in zip(black, white):
            b.play(bm)
            b.play(wm)
        b.play(pt(b, 2, 1))                       # black takes the ko point
        self.assertEqual(b.to_move, WHITE)
        b.play(pt(b, 1, 1))                       # white captures one stone back
        self.assertEqual(b.grid[pt(b, 2, 1)], EMPTY)
        # black may not retake immediately: the position would repeat
        self.assertFalse(b.legal(pt(b, 2, 1)))
        b.play(PASS)
        b.play(PASS)
        self.assertTrue(b.game_over())

    def test_area_scoring(self):
        b = Board(5, komi=2.0)
        # black wall on column 2; black owns columns 0-1, white columns 3-4
        for y in range(5):
            b.play(pt(b, 2, y))                   # black
            if y < 4:
                b.play(pt(b, 4, y))               # white
        # black: 5 stones + columns 0-1 as territory (10) = 15.
        # white: 4 stones; column 3 touches both colors -> dame.
        # 15 - 4 - komi(2) = 9.
        self.assertEqual(b.score(), 9.0)

    def test_random_player_fills_board_legally(self):
        rnd = random.Random(3)
        b = Board(9)
        for _ in range(200):
            if b.game_over():
                break
            b.play(random_move(b, rnd))
        self.assertTrue(b.game_over() or b.moves == 200)

    def test_eye_detection(self):
        b = Board(5)
        for mv in (pt(b, 1, 0), pt(b, 0, 1), pt(b, 1, 1)):
            b.play(mv)
            b.play(pt(b, 4, 4) if b.grid[pt(b, 4, 4)] == EMPTY else PASS)
        self.assertTrue(is_true_eye(b, pt(b, 0, 0), BLACK))
        self.assertFalse(is_true_eye(b, pt(b, 3, 3), BLACK))

    def test_selfplay_wiring(self):
        from selfplay import PolicyValue, features, play_games
        rg.manual_seed(1)
        net = PolicyValue(4)
        f = features(Board(9))
        self.assertEqual((len(f), len(f[0]), len(f[0][0])), (4, 9, 9))
        samples, results = play_games(net, 2, random.Random(1), max_moves=30)
        self.assertEqual(len(results), 2)
        self.assertGreater(len(samples), 20)
        feat, mv, z = samples[0]
        self.assertEqual(len(feat), 4)
        self.assertTrue(0 <= mv <= 81)
        self.assertIn(z, (-1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
