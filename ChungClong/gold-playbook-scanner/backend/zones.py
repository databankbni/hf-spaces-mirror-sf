"""
關鍵區域偵測 (Zone Detection) — 取代 playbook 偵測做主角。

核心思維：
  唔係逐個策略評分，而係先搵出價格圖上重要嘅 S/R 區域，
  每個區域提供「被拒(失敗) → 做乜」同「突破(成功) → 做乜」兩個行動方案，
  再自動配對最合適嘅 playbook。

每個 zone 有：
  - zone_type: 'resistance' (阻力) / 'support' (支持)
  - top / bottom: 區域上下界
  - confluence: 重疊數量 (★ 越多越重要)
  - touches: 觸碰次數
  - components: 組成呢個區域嘅因素 (MA / swing high / 整數位 / 通道邊 / Fib)
  - actions:
      - rejected (被拒): {direction, entry, stop, targets, playbook, rr, risk_pct}
      - broken (突破): {direction, entry, stop, targets, playbook, rr, risk_pct}
"""
from __future__ import annotations
from typing import List, Dict, Optional, Tuple
import indicators as I
import sizing


def _round(v, dp=2):
    try:
        return round(float(v), dp)
    except (TypeError, ValueError):
        return None


def detect_zones(candles: List[Dict], interval: str = '1h') -> List[Dict]:
    """
    偵測關鍵 S/R 區域並計算每個區域嘅行動方案。
    返回按重要性排序 (confluence + touches) 嘅 zones list。
    """
    if len(candles) < 60:
        return []

    price = candles[-1]['c']
    atr_series = I.atr(candles, 14)
    atr = atr_series[-1] or (price * 0.005)
    half_atr = atr * 0.5

    # ── 收集各種 S/R 水平 ──────────────────────────────────────
    levels = []  # 每個: (price, type, source)

    # 1. MA 水平 (21 / 50 / 200)
    closes = [c['c'] for c in candles]
    ma21_series = I.smma(closes, 21)
    ma50_series = I.smma(closes, 50)
    ma200_series = I.smma(closes, 200) if len(candles) >= 200 else [None] * len(closes)
    if ma21_series[-1]:
        levels.append((ma21_series[-1], 'ma', '21MA'))
    if ma50_series[-1]:
        levels.append((ma50_series[-1], 'ma', '50MA'))
    if ma200_series[-1]:
        levels.append((ma200_series[-1], 'ma', '200MA'))

    # 2. Swing highs / lows (最近 8 個)
    highs_idx, lows_idx = I.swing_points(candles, left=5, right=5)
    # 最近 8 個 swing high
    for idx in highs_idx[-8:]:
        levels.append((candles[idx]['h'], 'swing_h', f"前高 {candles[idx]['h']:.0f}"))
    for idx in lows_idx[-8:]:
        levels.append((candles[idx]['l'], 'swing_l', f"前低 {candles[idx]['l']:.0f}"))

    # 3. 整數關口 (round numbers): 每 50 / 100 點
    last_h = candles[highs_idx[-1]]['h'] if highs_idx else price
    last_l = candles[lows_idx[-1]]['l'] if lows_idx else price
    rng = max(last_h, price) - min(last_l, price)
    step = 100 if price > 3000 else 50
    lo_int = int(price / step) * step - step * 4
    hi_int = int(price / step) * step + step * 4
    for p in range(lo_int, hi_int + step, step):
        if p > 0:
            levels.append((p, 'round', f"整數位 {p}"))

    # 4. 最近箱體頂/底 (最近 30 根嘅 range)
    recent = candles[-30:]
    box_high = max(c['h'] for c in recent)
    box_low = min(c['l'] for c in recent)
    if box_high - box_low > atr * 2:
        levels.append((box_high, 'box', '箱頂'))
        levels.append((box_low, 'box', '箱底'))

    # 5. 通道邊 (線性回歸上下 ± 1.5 ATR，過去 50 根)
    look = min(50, len(candles))
    recent50 = candles[-look:]
    xs = list(range(look))
    ys = [c['c'] for c in recent50]
    n = look
    mx = sum(xs) / n; my = sum(ys) / n
    cov = sum((xs[i]-mx)*(ys[i]-my) for i in range(n))
    varx = sum((xs[i]-mx)**2 for i in range(n))
    slope = cov / varx if varx else 0
    intercept = my - slope * mx
    # 通道頂 / 底 (最後一根對應值)
    mid = intercept + slope * (n - 1)
    ch_top = mid + atr * 1.5
    ch_bot = mid - atr * 1.5
    levels.append((ch_top, 'channel', '通道頂'))
    levels.append((ch_bot, 'channel', '通道底'))

    # 6. Fib levels of last major swing
    if len(highs_idx) >= 2 and len(lows_idx) >= 1:
        last_h = candles[highs_idx[-1]]['h']
        last_l = candles[lows_idx[-1]]['l']
        if abs(last_h - last_l) > atr:
            fibs = I.fib_levels(last_l, last_h)
            for k in ['0.236', '0.382', '0.5', '0.618', '0.786']:
                levels.append((fibs[k], 'fib', f"Fib {k}"))

    # ── 聚合成 zone ───────────────────────────────────────
    # 將相近嘅水平 (距離 < 1×ATR) 聚合成一個 zone
    zone_width = atr * 0.8  # zone 关度
    levels_sorted = sorted(levels, key=lambda x: x[0])

    zones = []
    if not levels_sorted:
        return []

    # 用聚類: 由下而上 group 相近水平
    current_group = [levels_sorted[0]]
    for lev in levels_sorted[1:]:
        group_center = sum(l[0] for l in current_group) / len(current_group)
        if abs(lev[0] - group_center) <= zone_width:
            current_group.append(lev)
        else:
            zones.append(current_group)
            current_group = [lev]
    zones.append(current_group)

    # 每個 zone 計算屬性
    zone_list = []
    for group in zones:
        prices = [l[0] for l in group]
        top = max(prices) + atr * 0.15  # 加 buffer 做成區域
        bottom = min(prices) - atr * 0.15
        mid = sum(prices) / len(prices)

        # 計算 confluence 分 (按類別計，同類別只計最高 2 分)
        # 避免因為一堆同類 level (例如多個 swing high 聚埋) 就爆分
        type_counts = {}
        for lev in group:
            t = lev[1]
            type_counts[t] = type_counts.get(t, 0) + 1
        # 每個類別最多計 1.5 分，總分加權
        # ma:1.5, swing:1.5, round:1, channel:1, fib:1, box:1
        type_weights = {
            'ma': 1.5, 'swing_h': 1.5, 'swing_l': 1.5,
            'round': 1.0, 'channel': 1.2, 'fib': 1.0, 'box': 1.2,
        }
        conf_score = 0.0
        for t, cnt in type_counts.items():
            w = type_weights.get(t, 0.5)
            # 同類別第1個計全分，第2個計半分，第3+唔計
            if cnt >= 1: conf_score += w
            if cnt >= 2: conf_score += w * 0.5
        # 轉做 1-5 星
        stars = max(1, min(5, round(conf_score)))

        components = [f"{l[2]} ({l[0]:.1f})" for l in group]

        # 計算觸碰次數: 有幾多根 K 線穿過呢個 zone
        touches = 0
        for c in candles[-80:]:
            if c['h'] >= bottom and c['l'] <= top:
                touches += 1

        # 判斷係阻力定支持: 同現價比較
        if mid > price:
            zone_type = 'resistance'
        else:
            zone_type = 'support'

        # 太細嘅 zone 唔要 (只有一個因素且觸碰少)
        if stars < 2 and touches < 3:
            continue
        # 太遠嘅 zone 唔要 (離現價超過 5×ATR)
        if abs(mid - price) > atr * 5:
            continue

        zone_list.append({
            'id': f"z_{int(bottom)}_{int(top)}",
            'type': zone_type,
            'top': _round(top),
            'bottom': _round(bottom),
            'mid': _round(mid),
            'confluence': stars,
            'touches': touches,
            'components': components,
            'atr': _round(atr),
        })

    # 按重要性排序: 先按 confluence, 再按 touches
    zone_list.sort(key=lambda z: (z['confluence'], z['touches']), reverse=True)
    # 最多返回 6 個
    return zone_list[:6]


def compute_zone_actions(zone: Dict, candles: List[Dict], capital: float,
                         trend: Dict) -> Dict:
    """
    為一個 zone 計算「被拒」同「突破」兩個行動方案，
    包括入場/止損/目標/R:R/注碼/對應 playbook。
    """
    atr = zone.get('atr') or 20
    top = zone['top']
    bottom = zone['bottom']
    mid = zone['mid']
    price = candles[-1]['c']
    zone_type = zone['type']
    trend_dir = trend.get('trend', 'side')

    actions = {}

    # ── 方案 A: 被拒 (rejected) ─────────────────────────────
    # 阻力區被拒 → 做淡; 支持區被拒 → 做多
    if zone_type == 'resistance':
        rej_dir = 'short'
        rej_entry = _round(mid - atr * 0.2)  # 確認跌穿區域中間
        rej_stop = _round(top + atr * 0.3)    # 被拒失敗 = 企穩阻力上
        rej_t1 = _round(mid - atr * 1.5)       # 第一目標
        rej_t2 = _round(mid - atr * 3.0)       # 第二目標
        rej_t3 = _round(mid - atr * 5.0)       # 第三目標
        rej_playbook = '#5 S/R Confluence'
        # 順勢與否決定建議風險%
        with_trend = (trend_dir == 'down')
        rej_risk = '5%' if with_trend else '2%'

    else:  # support
        rej_dir = 'long'
        rej_entry = _round(mid + atr * 0.2)
        rej_stop = _round(bottom - atr * 0.3)
        rej_t1 = _round(mid + atr * 1.5)
        rej_t2 = _round(mid + atr * 3.0)
        rej_t3 = _round(mid + atr * 5.0)
        rej_playbook = '#5 S/R Confluence'
        with_trend = (trend_dir == 'up')
        rej_risk = '5%' if with_trend else '2%'

    rej_rr1 = round(abs(rej_t1 - rej_entry) / abs(rej_stop - rej_entry), 2)
    rej_rr2 = round(abs(rej_t2 - rej_entry) / abs(rej_stop - rej_entry), 2)
    rej_sizing = sizing.sizing_table(rej_entry, rej_stop, rej_t1, capital)

    actions['rejected'] = {
        'direction': rej_dir,
        'playbook': rej_playbook,
        'entry': rej_entry,
        'stop': rej_stop,
        'target1': rej_t1,
        'target2': rej_t2,
        'target3': rej_t3,
        'rr1': rej_rr1,
        'rr2': rej_rr2,
        'rr_best': rej_rr2,
        'with_trend': with_trend,
        'recommended_risk': rej_risk,
        'sizing': rej_sizing,
        'description': f"價錢到{top:.0f}-{bottom:.0f}被拒，"
                       f"{'升返落嚟 → 做淡' if zone_type=='resistance' else '跌返上去 → 做多'}",
    }

    # ── 方案 B: 突破 (broken) ───────────────────────────────
    # 阻力區被突破 → 做多; 支持區被跌穿 → 做淡
    if zone_type == 'resistance':
        brk_dir = 'long'
        brk_entry = _round(top + atr * 0.3)    # 確認突破後回測入
        brk_stop = _round(bottom - atr * 0.2)   # 跌返入 zone 就假突破
        brk_t1 = _round(top + atr * 2.0)
        brk_t2 = _round(top + atr * 4.0)
        brk_t3 = _round(top + atr * 6.0)
        brk_playbook = '#3 突破交易'
        with_trend_brk = (trend_dir == 'up')
        brk_risk = '5%' if with_trend_brk else '2%'

    else:  # support
        brk_dir = 'short'
        brk_entry = _round(bottom - atr * 0.3)
        brk_stop = _round(top + atr * 0.2)
        brk_t1 = _round(bottom - atr * 2.0)
        brk_t2 = _round(bottom - atr * 4.0)
        brk_t3 = _round(bottom - atr * 6.0)
        brk_playbook = '#3 突破交易'
        with_trend_brk = (trend_dir == 'down')
        brk_risk = '5%' if with_trend_brk else '2%'

    brk_rr1 = round(abs(brk_t1 - brk_entry) / abs(brk_stop - brk_entry), 2)
    brk_rr2 = round(abs(brk_t2 - brk_entry) / abs(brk_stop - brk_entry), 2)
    brk_sizing = sizing.sizing_table(brk_entry, brk_stop, brk_t1, capital)

    actions['broken'] = {
        'direction': brk_dir,
        'playbook': brk_playbook,
        'entry': brk_entry,
        'stop': brk_stop,
        'target1': brk_t1,
        'target2': brk_t2,
        'target3': brk_t3,
        'rr1': brk_rr1,
        'rr2': brk_rr2,
        'rr_best': brk_rr2,
        'with_trend': with_trend_brk,
        'recommended_risk': brk_risk,
        'sizing': brk_sizing,
        'description': f"價錢突破{top:.0f}-{bottom:.0f}，"
                       f"{'企穩其上 → 順勢做多' if zone_type=='resistance' else '跌穿其下 → 順勢做淡'}",
    }

    zone['actions'] = actions
    return zone


def today_plan(frames: List[Dict], meta: Dict) -> Dict:
    """
    由多時框數據生成「今日交易計劃」總結。
    frames = [{interval, trend, last_close, zones, atr}, ...]
    按日線 → 4H → 1H 優先級判斷大方向同首選入場。
    """
    # 搵各時框
    d1 = next((f for f in frames if f['interval'] == '1d'), None)
    h4 = next((f for f in frames if f['interval'] == '4h'), None)
    h1 = next((f for f in frames if f['interval'] == '1h'), None)

    d_trend = (d1.get('trend') or {}).get('trend', 'unknown') if d1 else 'unknown'
    h4_trend = (h4.get('trend') or {}).get('trend', 'unknown') if h4 else 'unknown'
    h1_trend = (h1.get('trend') or {}).get('trend', 'unknown') if h1 else 'unknown'

    # 大方向優先級: 日線 > 4H > 1H
    # 如果日線係 side 但 4H 有明確方向，以 4H 為準 (更貼近交易時機)
    if d_trend == 'side' and h4_trend in ('up', 'down'):
        big_dir = h4_trend
    else:
        big_dir = d_trend

    # 方向 emoji + 文字
    dir_label = {
        'up': ('📈', '做多為主'),
        'down': ('📉', '做淡為主'),
        'side': ('↔️', '區間操作'),
        'unknown': ('❓', '方向未明'),
    }.get(big_dir, ('❓', '方向未明'))

    # 首選入場: 1H 最接近現價嘅順勢 zone
    primary = None
    secondary = None
    avoid_zone = None

    if h1 and h1.get('zones'):
        price = h1['last_close']
        # 分阻力 / 支持
        resistances = [z for z in h1['zones'] if z['type'] == 'resistance']
        supports = [z for z in h1['zones'] if z['type'] == 'support']

        # 最近阻力
        nearest_r = min(resistances, key=lambda z: abs(z['mid'] - price)) if resistances else None
        # 最近支持
        nearest_s = min(supports, key=lambda z: abs(z['mid'] - price)) if supports else None

        # 順大勢 = 首選
        if big_dir == 'down' and nearest_r:
            primary = {
                'zone': nearest_r,
                'action': 'rejected',
                'reason': f"順日線跌勢，{nearest_r['top']:.0f}-{nearest_r['bottom']:.0f} 阻力區被拒做淡",
                'risk': nearest_r['actions']['rejected']['recommended_risk'],
            }
            if nearest_s:
                secondary = {
                    'zone': nearest_s,
                    'action': 'broken',
                    'reason': f"跌穿 {nearest_s['bottom']:.0f} 支持 → 追沽",
                    'risk': nearest_s['actions']['broken']['recommended_risk'],
                }
        elif big_dir == 'up' and nearest_s:
            primary = {
                'zone': nearest_s,
                'action': 'rejected',
                'reason': f"順日線升勢，{nearest_s['bottom']:.0f}-{nearest_s['top']:.0f} 支持區被彈起做多",
                'risk': nearest_s['actions']['rejected']['recommended_risk'],
            }
            if nearest_r:
                secondary = {
                    'zone': nearest_r,
                    'action': 'broken',
                    'reason': f"突破 {nearest_r['top']:.0f} 阻力 → 追入",
                    'risk': nearest_r['actions']['broken']['recommended_risk'],
                }
        else:  # side / unknown
            # 區間操作: 接近阻力就等被拒淡，接近支持就等被彈多
            if nearest_r and nearest_s:
                dist_r = abs(nearest_r['mid'] - price)
                dist_s = abs(nearest_s['mid'] - price)
                if dist_r < dist_s:
                    primary = {
                        'zone': nearest_r,
                        'action': 'rejected',
                        'reason': f"接近區間頂 {nearest_r['top']:.0f}，被拒做淡",
                        'risk': '2%',
                    }
                else:
                    primary = {
                        'zone': nearest_s,
                        'action': 'rejected',
                        'reason': f"接近區間底 {nearest_s['bottom']:.0f}，見支持做多",
                        'risk': '2%',
                    }

        # 避開位: 現價附近中間位
        if nearest_r and nearest_s:
            mid_r = nearest_r['mid']; mid_s = nearest_s['mid']
            zone_mid = (mid_r + mid_s) / 2
            if abs(price - zone_mid) < (mid_r - mid_s) * 0.15:
                avoid_zone = {
                    'zone': f"{nearest_s['bottom']:.0f}-{nearest_r['top']:.0f}",
                    'reason': '現價喺兩個區域中間，唔好中間入，等到位先動',
                }

    return {
        'big_direction': big_dir,
        'dir_emoji': dir_label[0],
        'dir_text': dir_label[1],
        'd1_trend': d_trend,
        'h4_trend': h4_trend,
        'h1_trend': h1_trend,
        'primary': primary,
        'secondary': secondary,
        'avoid': avoid_zone,
        'price': meta.get('price'),
    }


def daily_scenarios(frames: List[Dict], meta: Dict, capital: float = 10000.0) -> Dict:
    """
    每日動態劇本：根據當前價錢同最接近嘅上下關鍵區域，生成三個交易劇本。
    劇本 A (突破向上): 升穿最近阻力 → 做多
    劇本 B (跌破向下): 跌穿最近支持 → 做淡
    劇本 C (區間震盪): 價錢喺兩區之間 → 觀察/區間操作
    全部基於 1H 收市確認原則 (符合「投機先要溫功課」規則)。
    """
    h1 = next((f for f in frames if f['interval'] == '1h'), None)
    h4 = next((f for f in frames if f['interval'] == '4h'), None)
    d1 = next((f for f in frames if f['interval'] == '1d'), None)
    if not h1 or not h1.get('zones'):
        return {'error': '冇 1H 數據'}

    price = h1['last_close']
    zones = h1['zones']
    atr = h1.get('atr', 20)

    # 大方向 (同 today_plan 邏輯一致)
    d_trend = (d1.get('trend') or {}).get('trend', 'side') if d1 else 'side'
    h4_trend = (h4.get('trend') or {}).get('trend', 'side') if h4 else 'side'
    if d_trend == 'side' and h4_trend in ('up', 'down'):
        big_dir = h4_trend
    else:
        big_dir = d_trend

    # 分阻力 / 支持
    resistances = sorted([z for z in zones if z['type'] == 'resistance'], key=lambda z: z['bottom'])
    supports = sorted([z for z in zones if z['type'] == 'support'], key=lambda z: -z['top'])

    # 最接近現價嘅上方阻力 (價錢 < 阻力底)
    above = [z for z in resistances if z['bottom'] > price]
    below = [z for z in supports if z['top'] < price]

    nearest_r = above[0] if above else (resistances[-1] if resistances else None)
    nearest_s = below[0] if below else (supports[0] if supports else None)

    if not nearest_r or not nearest_s:
        return {'error': '冇足夠區域數據'}

    # ─── 劇本 A：升穿最近阻力 → 做多 ───
    a_entry = nearest_r['actions']['broken']['entry']
    a_stop = nearest_r['actions']['broken']['stop']
    a_target1 = nearest_r['actions']['broken']['target1']
    a_target2 = nearest_r['actions']['broken']['target2']
    a_rr = nearest_r['actions']['broken'].get('rr_best', 0)
    a_sizing = nearest_r['actions']['broken'].get('sizing', {})
    # 順大勢與否 (用大方向 big_dir 判斷，唔用 1h trend)
    a_with_trend = (big_dir == 'up')
    a_risk = '5%' if a_with_trend else '2%'

    scenario_a = {
        'id': 'a',
        'title': f"升穿 {nearest_r['bottom']:.0f}-{nearest_r['top']:.0f} 阻力",
        'tag': '突破做多',
        'tag_type': 'up' if a_with_trend else 'side',
        'trigger': f"1H 收市確認升穿 {nearest_r['top']:.0f}",
        'entry': a_entry,
        'stop': a_stop,
        'target1': a_target1,
        'target2': a_target2,
        'rr': a_rr,
        'recommended_risk': a_risk,
        'sizing': a_sizing,
        'with_trend': a_with_trend,
        'playbook': '#3 突破 / #1 順勢交易',
        'zone': nearest_r,
        'reason': f"價錢企穩 {nearest_r['top']:.0f} 之上，代表壓力位被消化，買盤接貨力度夠，傾向進一步上行。",
    }

    # ─── 劇本 B：跌穿最近支持 → 做淡 ───
    b_entry = nearest_s['actions']['broken']['entry']
    b_stop = nearest_s['actions']['broken']['stop']
    b_target1 = nearest_s['actions']['broken']['target1']
    b_target2 = nearest_s['actions']['broken']['target2']
    b_rr = nearest_s['actions']['broken'].get('rr_best', 0)
    b_sizing = nearest_s['actions']['broken'].get('sizing', {})
    # 順大勢與否
    b_with_trend = (big_dir == 'down')
    b_risk = '5%' if b_with_trend else '2%'

    scenario_b = {
        'id': 'b',
        'title': f"跌穿 {nearest_s['bottom']:.0f}-{nearest_s['top']:.0f} 支持",
        'tag': '跌破做淡',
        'tag_type': 'down' if b_with_trend else 'side',
        'trigger': f"1H 收市確認跌穿 {nearest_s['bottom']:.0f}",
        'entry': b_entry,
        'stop': b_stop,
        'target1': b_target1,
        'target2': b_target2,
        'rr': b_rr,
        'recommended_risk': b_risk,
        'sizing': b_sizing,
        'with_trend': b_with_trend,
        'playbook': '#3 向下突破 / #5 S/R 被拒',
        'zone': nearest_s,
        'reason': f"價錢跌穿 {nearest_s['bottom']:.0f} 支持，代表買盤撐唔住，賣盤主導，傾向繼續下行。",
    }

    # ─── 劇本 C：區間震盪 ───
    zone_top = nearest_r['bottom']
    zone_bot = nearest_s['top']
    zone_range = zone_top - zone_bot
    # 區間操作: 接近頂做淡, 接近底做多, 中間唔入
    c_status = 'side'
    if price < zone_bot + zone_range * 0.3:
        c_hint = '接近區間底，等反彈可以試輕倉做多'
        c_action = '接近支持 → 被彈起輕倉做多'
    elif price > zone_top - zone_range * 0.3:
        c_hint = '接近區間頂，等被拒可以試輕倉做淡'
        c_action = '接近阻力 → 被拒輕倉做淡'
    else:
        c_hint = '喺區間中間，唔好估，等突破確認先跟'
        c_action = '中間位 → 觀察唔入場'

    scenario_c = {
        'id': 'c',
        'title': f"區間震盪 {zone_bot:.0f} - {zone_top:.0f}",
        'tag': '區間觀察',
        'tag_type': 'side',
        'trigger': '價錢喺兩個關鍵區之間來回，未確認方向',
        'entry': None,
        'stop': None,
        'target1': None,
        'target2': None,
        'rr': 0,
        'recommended_risk': '0% (觀察)',
        'sizing': {},
        'with_trend': False,
        'playbook': '#6 整理區選擇 / 等待',
        'zone': None,
        'reason': c_hint,
        'action_hint': c_action,
        'range_top': zone_top,
        'range_bottom': zone_bot,
    }

    # 推薦優先級
    # 順大勢嗰個 = 首選
    priority = []
    if a_with_trend:
        priority.append(('A', f"順大勢 ({big_dir})，首選跟突破做多"))
    elif b_with_trend:
        priority.append(('B', f"順大勢 ({big_dir})，首選跟跌破做淡"))
    else:
        priority.append(('C', "大方向不明，先觀察等確認"))

    return {
        'big_direction': big_dir,
        'price': price,
        'nearest_resistance': {'top': nearest_r['top'], 'bottom': nearest_r['bottom'], 'confluence': nearest_r['confluence']},
        'nearest_support': {'top': nearest_s['top'], 'bottom': nearest_s['bottom'], 'confluence': nearest_s['confluence']},
        'scenarios': {
            'A': scenario_a,
            'B': scenario_b,
            'C': scenario_c,
        },
        'priority_note': priority[0][1] if priority else '',
        'rule': '所有劇本均以 1H 收市確認為準，唔好中間燭亂入',
    }
