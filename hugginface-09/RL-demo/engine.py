BOARD_SIZE = 6

# weights for the ten congestion-potential terms
W_B, W_C, W_E, W_M, W_D, W_T, W_G, W_L = 1.0, 1.0, 0.3, 3.0, 2.0, 5.0, 2.0, 0.1


def fill_puzzle(puzzle_str):
    s = ''.join(c for c in puzzle_str if c not in ';, ')
    return [[s[r * BOARD_SIZE + c] for c in range(BOARD_SIZE)]
            for r in range(BOARD_SIZE)]


def extract_vehicles(grid):
    raw = {}
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            ch = grid[r][c]
            if ch not in {'.', 'o', '*', ' '}:
                raw.setdefault(ch, []).append((r, c))
    vehicles = {}
    for label, cells in raw.items():
        cells.sort()
        rows = [c[0] for c in cells]
        cols = [c[1] for c in cells]
        if len(set(rows)) == 1:
            vehicles[label] = {'label': label, 'orientation': 'H',
                               'fixed': rows[0], 'pos': min(cols), 'size': len(cells)}
        else:
            vehicles[label] = {'label': label, 'orientation': 'V',
                               'fixed': cols[0], 'pos': min(rows), 'size': len(cells)}
    return vehicles


def get_cells(v, pos):
    if v['orientation'] == 'H':
        return [(v['fixed'], pos + i) for i in range(v['size'])]
    return [(pos + i, v['fixed']) for i in range(v['size'])]


def build_grid(vehicles, positions):
    grid = {}
    for lbl, v in vehicles.items():
        for cell in get_cells(v, positions[lbl]):
            grid[cell] = lbl
    return grid


def state_key(positions):
    return tuple(positions[k] for k in sorted(positions))


def is_goal(vehicles, positions, red_label, exit_col):
    red = vehicles[red_label]
    return positions[red_label] + red['size'] - 1 >= exit_col


def generate_moves(vehicles, positions):
    grid = build_grid(vehicles, positions)
    moves = []
    for label, v in vehicles.items():
        pos = positions[label]
        for direction in (+1, -1):
            for step in range(1, BOARD_SIZE):
                new_pos = pos + direction * step
                if new_pos < 0 or new_pos + v['size'] - 1 >= BOARD_SIZE:
                    break
                if v['orientation'] == 'H':
                    lead = (v['fixed'], new_pos + v['size'] - 1) if direction == 1 \
                           else (v['fixed'], new_pos)
                else:
                    lead = (new_pos + v['size'] - 1, v['fixed']) if direction == 1 \
                           else (new_pos, v['fixed'])
                if lead in grid and grid[lead] != label:
                    break
                new_p = dict(positions)
                new_p[label] = new_pos
                moves.append((label, direction * step, new_p))
    return moves


def exit_corridor(red, pos_r, exit_col):
    return frozenset((red['fixed'], col)
                     for col in range(pos_r + red['size'], exit_col + 1))


def in_corridor(v, pos, corridor):
    return any(cell in corridor for cell in get_cells(v, pos))


def _best_clearing_path(v, pos, corridor_set, grid):
    label = v['label']
    current_set = set(get_cells(v, pos))
    best = None
    for direction in (+1, -1):
        for delta in range(1, BOARD_SIZE):
            new_pos = pos + direction * delta
            if new_pos < 0 or new_pos + v['size'] - 1 >= BOARD_SIZE:
                break
            new_set = set(get_cells(v, new_pos))
            if not (new_set & corridor_set):
                entered = new_set - current_set
                occupied = sum(1 for cell in entered
                               if cell in grid and grid[cell] != label)
                cand = (direction, delta, entered, occupied)
                if best is None or (delta, occupied) < (best[1], best[3]):
                    best = cand
                break
    return best


def _has_any_move(v, pos, grid):
    label = v['label']
    for direction in (+1, -1):
        new_pos = pos + direction
        if new_pos < 0 or new_pos + v['size'] - 1 >= BOARD_SIZE:
            continue
        if direction == +1:
            first = (v['fixed'], new_pos + v['size'] - 1) if v['orientation'] == 'H' \
                    else (new_pos + v['size'] - 1, v['fixed'])
        else:
            first = (v['fixed'], new_pos) if v['orientation'] == 'H' \
                    else (new_pos, v['fixed'])
        if first not in grid or grid[first] == label:
            return True
    return False


def _deps_closure(j_label, vehicles, positions, corridor_set, grid,
                  seen=None, depth=0, max_depth=4):
    if seen is None:
        seen = set()
    if j_label in seen or depth > max_depth:
        return set()
    seen = seen | {j_label}
    result = {j_label}
    path = _best_clearing_path(vehicles[j_label], positions[j_label], corridor_set, grid)
    if path is None:
        return result
    _, _, entered, _ = path
    for cell in entered:
        if cell in grid and grid[cell] != j_label:
            k = grid[cell]
            if k not in seen:
                result |= _deps_closure(k, vehicles, positions, corridor_set, grid,
                                        seen, depth + 1, max_depth)
    return result


def compute_phi(vehicles, positions, red_label, exit_col):
    red = vehicles[red_label]
    pos_r = positions[red_label]
    d_R = max(0, exit_col - (pos_r + red['size'] - 1))
    if d_R == 0:
        return 0.0

    grid = build_grid(vehicles, positions)
    fixed_row = red['fixed']
    corridor_cells = [(fixed_row, c) for c in range(pos_r + red['size'], exit_col + 1)]
    corridor_set = set(corridor_cells)

    kappa = sum(1 for cell in corridor_cells
                if cell in grid and grid[cell] != red_label)

    blockers, seen_b = [], set()
    for cell in corridor_cells:
        if cell in grid:
            lbl = grid[cell]
            if lbl != red_label and lbl not in seen_b:
                seen_b.add(lbl)
                blockers.append(lbl)

    best_paths = {lbl: _best_clearing_path(vehicles[lbl], positions[lbl], corridor_set, grid)
                  for lbl in blockers}

    B = len(blockers)
    C = sum(p[1] if p is not None else BOARD_SIZE for p in best_paths.values())
    E = sum(p[3] for p in best_paths.values() if p is not None)
    M = sum(1 for lbl in blockers
            if not _has_any_move(vehicles[lbl], positions[lbl], grid))

    closure = set()
    for lbl in blockers:
        closure |= _deps_closure(lbl, vehicles, positions, corridor_set, grid)
    D = len(closure)

    T = 0
    for i, a in enumerate(blockers):
        pa = best_paths.get(a)
        if pa is None:
            continue
        a_cells = set(get_cells(vehicles[a], positions[a]))
        for b in blockers[i + 1:]:
            pb = best_paths.get(b)
            if pb is None:
                continue
            b_cells = set(get_cells(vehicles[b], positions[b]))
            if any(c in a_cells for c in pb[2]) and any(c in b_cells for c in pa[2]):
                T += 1

    G = 0
    for lbl in blockers:
        v, pos = vehicles[lbl], positions[lbl]
        has_gap = False
        for direction in (+1, -1):
            new_pos = pos + direction
            if new_pos < 0 or new_pos + v['size'] - 1 >= BOARD_SIZE:
                continue
            if direction == +1:
                first = (v['fixed'], new_pos + v['size'] - 1) if v['orientation'] == 'H' \
                        else (new_pos + v['size'] - 1, v['fixed'])
            else:
                first = (v['fixed'], new_pos) if v['orientation'] == 'H' \
                        else (new_pos, v['fixed'])
            if first not in grid or grid[first] == lbl:
                has_gap = True
                break
        if not has_gap:
            G += 1

    region = set(corridor_set)
    for p in best_paths.values():
        if p is not None:
            region |= p[2]
    ell = sum(1 for cell in region if cell in grid and grid[cell] != red_label)

    return float(d_R + kappa + W_B * B + W_C * C + W_E * E + W_M * M
                 + W_D * D + W_T * T + W_G * G + W_L * ell)
