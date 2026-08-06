import os
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.dirname(_HERE), _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from rl import engine as fc
except ImportError:
    import engine as fc

BOARD_SIZE = 6
EXIT_COL = 5
RED_LABEL = 'R'
PHI_SCALE = 50.0
STRUCTURAL = bool(os.environ.get('RUSH_STRUCTURAL'))
STATE_CHANNELS = 9 if STRUCTURAL else 7
ACTION_DIM = 12


class RushHourEnv:
    def __init__(self, max_steps=None):
        self.max_steps = max_steps
        self.vehicles = None
        self.positions = None
        self.steps = 0
        self.puzzle = None

    def reset(self, puzzle):
        self.vehicles = fc.extract_vehicles(fc.fill_puzzle(puzzle))
        if RED_LABEL not in self.vehicles:
            raise ValueError("no red car in puzzle")
        self.positions = {l: self.vehicles[l]['pos'] for l in self.vehicles}
        self.steps = 0
        self.puzzle = puzzle
        if self.max_steps is None:
            self.max_steps = 8 * BOARD_SIZE
        return self.encode_state()

    def legal_moves(self):
        return fc.generate_moves(self.vehicles, self.positions)

    def is_solved(self, positions=None):
        return fc.is_goal(self.vehicles, positions or self.positions,
                          RED_LABEL, EXIT_COL)

    def phi(self, positions=None):
        return fc.compute_phi(self.vehicles, positions or self.positions,
                              RED_LABEL, EXIT_COL)

    def step(self, action):
        self.positions = dict(action[2])
        self.steps += 1
        solved = self.is_solved()
        timeout = (not solved) and self.steps >= self.max_steps
        return (self.encode_state(), -1.0, solved or timeout,
                {'solved': solved, 'timeout': timeout})

    def encode_state(self, positions=None):
        positions = positions or self.positions
        # channels: empty, red, horizontal, vertical, len-2, len-3, exit corridor
        x = np.zeros((STATE_CHANNELS, BOARD_SIZE, BOARD_SIZE), dtype=np.float32)
        x[0] = 1.0
        for lbl, v in self.vehicles.items():
            for r, c in fc.get_cells(v, positions[lbl]):
                x[0, r, c] = 0.0
                if lbl == RED_LABEL:
                    x[1, r, c] = 1.0
                else:
                    x[2 if v['orientation'] == 'H' else 3, r, c] = 1.0
                    x[4 if v['size'] == 2 else 5, r, c] = 1.0
        red = self.vehicles[RED_LABEL]
        for col in range(positions[RED_LABEL] + red['size'], EXIT_COL + 1):
            x[6, red['fixed'], col] = 1.0

        if STRUCTURAL:
            corridor = fc.exit_corridor(red, positions[RED_LABEL], EXIT_COL)
            grid = fc.build_grid(self.vehicles, positions)
            for lbl, v in self.vehicles.items():
                if lbl == RED_LABEL:
                    continue
                blocker = fc.in_corridor(v, positions[lbl], corridor)
                stuck = not fc._has_any_move(v, positions[lbl], grid)
                for r, c in fc.get_cells(v, positions[lbl]):
                    if blocker:
                        x[7, r, c] = 1.0
                    if stuck:
                        x[8, r, c] = 1.0
        return x

    def encode_action(self, action, phi_before=None):
        label, delta, new_positions = action
        v = self.vehicles[label]
        if phi_before is None:
            phi_before = self.phi()
        phi_after = self.phi(new_positions)
        return np.array([
            1.0 if label == RED_LABEL else 0.0,
            1.0 if v['orientation'] == 'H' else 0.0,
            1.0 if v['size'] == 3 else 0.0,
            1.0 if delta > 0 else -1.0,
            abs(delta) / BOARD_SIZE,
            v['fixed'] / (BOARD_SIZE - 1),
            self.positions[label] / (BOARD_SIZE - 1),
            new_positions[label] / (BOARD_SIZE - 1),
            phi_before / PHI_SCALE,
            phi_after / PHI_SCALE,
            (phi_after - phi_before) / PHI_SCALE,
            1.0 if self.is_solved(new_positions) else 0.0,
        ], dtype=np.float32)

    def encode_legal(self):
        moves = self.legal_moves()
        if not moves:
            return moves, np.zeros((0, ACTION_DIM), dtype=np.float32)
        phi_before = self.phi()
        feats = np.stack([self.encode_action(m, phi_before) for m in moves])
        return moves, feats
