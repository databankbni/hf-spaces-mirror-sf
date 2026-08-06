import os
from collections import deque

import gradio as gr
import numpy as np
import torch

from rushhour_env import RushHourEnv, RED_LABEL, EXIT_COL
from qnet import QNet
try:
    from rl import engine as fc
except ImportError:
    import engine as fc

_HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(_HERE, 'dqn_model.pt')

NET = QNet()
NET.load_state_dict(torch.load(MODEL, map_location='cpu'))
NET.eval()

DEFAULT = '.BBH...CCHDDRRGH....G..IEEEFFI......'
PALETTE = ['#8e9aaf', '#cbc0d3', '#a3c4bc', '#f2cc8f', '#bdb2ff', '#9bb8ed',
           '#c8d6af', '#e0b1cb', '#9ad1d4', '#f6bd60', '#b8c0ff', '#a0c4ff']


def move_text(v, lbl, delta):
    if v['orientation'] == 'H':
        d = 'right' if delta > 0 else 'left'
    else:
        d = 'down' if delta > 0 else 'up'
    return f'{lbl} {d} {abs(delta)}'


def render(vehicles, positions):
    occ = fc.build_grid(vehicles, positions)
    others = sorted(l for l in vehicles if l != RED_LABEL)
    cidx = {l: i for i, l in enumerate(others)}
    red_row = vehicles[RED_LABEL]['fixed']
    html = ['<table style="border-collapse:collapse;margin:8px auto">']
    for r in range(6):
        html.append('<tr>')
        for c in range(6):
            lbl = occ.get((r, c))
            if lbl is None:
                bg, txt = '#f4f4f4', ''
            elif lbl == RED_LABEL:
                bg, txt = '#e63946', '🚗'
            else:
                bg, txt = PALETTE[cidx[lbl] % len(PALETTE)], lbl
            html.append(
                f'<td style="width:46px;height:46px;background:{bg};'
                f'border:1px solid #d9d9d9;text-align:center;font-size:18px;'
                f'font-family:sans-serif;color:#3a3a3a">{txt}</td>')
        arrow = '▶' if r == red_row else ''
        html.append(f'<td style="width:22px;text-align:center;color:#2a9d8f;'
                    f'font-size:20px">{arrow}</td>')
        html.append('</tr>')
    html.append('</table>')
    return ''.join(html)


def bfs_optimal(puzzle, cap=300_000):
    grid = fc.fill_puzzle(puzzle)
    v = fc.extract_vehicles(grid)
    start = {l: v[l]['pos'] for l in v}
    if fc.is_goal(v, start, RED_LABEL, EXIT_COL):
        return 0
    seen = {fc.state_key(start)}
    q = deque([(start, 0)])
    while q:
        pos, d = q.popleft()
        for _, _, npos in fc.generate_moves(v, pos):
            k = fc.state_key(npos)
            if k in seen:
                continue
            if fc.is_goal(v, npos, RED_LABEL, EXIT_COL):
                return d + 1
            seen.add(k)
            q.append((npos, d + 1))
            if len(seen) > cap:
                return None
    return None


def rollout(puzzle, limit=300):
    env = RushHourEnv()
    env.reset(puzzle)
    states = [dict(env.positions)]
    moves = []
    visited = {fc.state_key(env.positions)}
    for _ in range(limit):
        if env.is_solved():
            break
        legal, feats = env.encode_legal()
        if not len(legal):
            break
        q = NET.score_moves(env.encode_state(), feats).numpy()
        order = np.argsort(-q)
        a = int(order[0])
        for cand in order:
            if fc.state_key(legal[cand][2]) not in visited:
                a = int(cand)
                break
        lbl, delta, _ = legal[a]
        moves.append(move_text(env.vehicles[lbl], lbl, delta))
        env.step(legal[a])
        visited.add(fc.state_key(env.positions))
        states.append(dict(env.positions))
    return env, states, moves, env.is_solved()


def solve(puzzle):
    puzzle = (puzzle or '').strip()
    if len(puzzle) != 36:
        return f'⚠️ Puzzle must be 36 characters (got {len(puzzle)}).', '', gr.update(), []
    if RED_LABEL not in puzzle:
        return '⚠️ Puzzle has no red car (R).', '', gr.update(), []

    env, states, moves, solved = rollout(puzzle)
    boards = [render(env.vehicles, p) for p in states]
    opt = bfs_optimal(puzzle)

    n = len(moves)
    if solved:
        line = f'**Solved in {n} moves.**'
        if opt is not None:
            line += f'  Optimal: {opt}.  Excess: {n - opt}.'
        if moves:
            line += '\n\nMoves: ' + ', '.join(moves)
    else:
        line = f'**Not solved** within {n} moves (the model gets stuck on this one).'
        if opt is not None:
            line += f'  Optimal is {opt}.'

    return line, boards[0], gr.update(maximum=len(boards) - 1, value=0), boards


def show_step(i, boards):
    if not boards:
        return ''
    return boards[min(int(i), len(boards) - 1)]


with gr.Blocks(title='Rush Hour RL Solver') as demo:
    gr.Markdown('# Rush Hour: reinforcement-learning solver\n'
                'A neural network picks one move at a time until the red car '
                '(🚗) reaches the exit (▶). Paste a 36-character board '
                '(row-major, `R` = red car, `.` = empty) and solve, then drag '
                'the slider to step through the solution.')
    with gr.Row():
        inp = gr.Textbox(label='Puzzle string', value=DEFAULT, scale=4)
        btn = gr.Button('Solve with RL', variant='primary', scale=1)
    summary = gr.Markdown()
    board = gr.HTML()
    step = gr.Slider(0, 1, value=0, step=1, label='Move', interactive=True)
    boards_state = gr.State([])

    btn.click(solve, inp, [summary, board, step, boards_state])
    step.change(show_step, [step, boards_state], board)

if __name__ == '__main__':
    demo.launch()
