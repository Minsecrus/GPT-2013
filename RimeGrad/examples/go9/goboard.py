"""A 9x9 Go board: the rules and nothing else.

Chinese-style rules as a teaching project would implement them: area
scoring, positional-superko via a history of (position, to-move), suicide
forbidden, game over after two consecutive passes. No engine code in here -
the board neither searches nor evaluates.
"""

import random

EMPTY, BLACK, WHITE = 0, 1, 2
PASS = -1


def opponent(color):
    return BLACK + WHITE - color


class Board:
    def __init__(self, size=9, komi=7.0):
        self.size = size
        self.komi = komi
        self.grid = [EMPTY] * (size * size)
        self.to_move = BLACK
        self.passes = 0
        self.moves = 0
        self._neigh = [self._neighbors_of(i) for i in range(size * size)]
        self.history = {self._key(self.grid, self.to_move)}

    def _neighbors_of(self, i):
        s = self.size
        x, y = i % s, i // s
        out = []
        if x > 0:
            out.append(i - 1)
        if x < s - 1:
            out.append(i + 1)
        if y > 0:
            out.append(i - s)
        if y < s - 1:
            out.append(i + s)
        return tuple(out)

    @staticmethod
    def _key(grid, to_move):
        return (tuple(grid), to_move)

    # ---- groups ----
    def group(self, i, grid=None):
        """(stones, liberties) of the group at i."""
        g = grid if grid is not None else self.grid
        color = g[i]
        stones, libs = {i}, set()
        stack = [i]
        while stack:
            p = stack.pop()
            for q in self._neigh[p]:
                v = g[q]
                if v == EMPTY:
                    libs.add(q)
                elif v == color and q not in stones:
                    stones.add(q)
                    stack.append(q)
        return stones, libs

    def _apply(self, grid, mv, color):
        """Play mv for color on `grid` in place; returns captured count,
        or None if the move is suicide."""
        grid[mv] = color
        opp = opponent(color)
        captured = 0
        for q in self._neigh[mv]:
            if grid[q] == opp:
                stones, libs = self.group(q, grid)
                if not libs:
                    captured += len(stones)
                    for s in stones:
                        grid[s] = EMPTY
        if captured == 0:
            _, libs = self.group(mv, grid)
            if not libs:
                return None
        return captured

    # ---- legality and play ----
    def legal(self, mv):
        if mv == PASS:
            return True
        if not (0 <= mv < self.size * self.size) or self.grid[mv] != EMPTY:
            return False
        trial = list(self.grid)
        if self._apply(trial, mv, self.to_move) is None:
            return False
        return self._key(trial, opponent(self.to_move)) not in self.history

    def legal_moves(self):
        return [m for m in range(self.size * self.size) if self.legal(m)]

    def play(self, mv):
        if not self.legal(mv):
            raise ValueError("illegal move %r" % mv)
        if mv == PASS:
            self.passes += 1
        else:
            self.passes = 0
            self._apply(self.grid, mv, self.to_move)
        self.to_move = opponent(self.to_move)
        self.moves += 1
        self.history.add(self._key(self.grid, self.to_move))

    def game_over(self):
        return self.passes >= 2

    # ---- scoring (area) ----
    def score(self):
        """black area - white area - komi."""
        black = white = 0
        seen = [False] * (self.size * self.size)
        for i, v in enumerate(self.grid):
            if v == BLACK:
                black += 1
            elif v == WHITE:
                white += 1
            elif not seen[i]:
                region, borders = {i}, set()
                stack = [i]
                seen[i] = True
                while stack:
                    p = stack.pop()
                    for q in self._neigh[p]:
                        if self.grid[q] == EMPTY:
                            if not seen[q]:
                                seen[q] = True
                                region.add(q)
                                stack.append(q)
                        else:
                            borders.add(self.grid[q])
                if borders == {BLACK}:
                    black += len(region)
                elif borders == {WHITE}:
                    white += len(region)
        return black - white - self.komi

    def winner(self):
        return BLACK if self.score() > 0 else WHITE

    def __str__(self):
        chars = {EMPTY: ".", BLACK: "X", WHITE: "O"}
        rows = []
        for y in range(self.size):
            rows.append(" ".join(chars[self.grid[y * self.size + x]]
                                 for x in range(self.size)))
        return "\n".join(rows)


def is_true_eye(board, i, color):
    """A point no sane player fills: all neighbours own, diagonals safe."""
    if board.grid[i] != EMPTY:
        return False
    for q in board._neigh[i]:
        if board.grid[q] != color:
            return False
    s = board.size
    x, y = i % s, i // s
    diag_opp = 0
    diag_total = 0
    for dx, dy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        nx, ny = x + dx, y + dy
        if 0 <= nx < s and 0 <= ny < s:
            diag_total += 1
            if board.grid[ny * s + nx] == opponent(color):
                diag_opp += 1
    if diag_total < 4:                      # edge or corner: no bad diagonal allowed
        return diag_opp == 0
    return diag_opp <= 1


def random_move(board, rnd):
    """A random legal move that does not fill an own true eye; PASS if none."""
    cand = [m for m in board.legal_moves()
            if not is_true_eye(board, m, board.to_move)]
    return rnd.choice(cand) if cand else PASS
