import pandas as pd
import random
from itertools import combinations
import gradio as gr
import os
import time

# ---------- 核心函数（不变） ----------
def get_features(a, b, c):
    span = abs(max([a, b, c]) - min([a, b, c]))
    return {
        'a':a,'b':b,'c':c,
        'sum_tail':(a+b+c)%10,
        'span':span,
        'a5':(a+5)%10,'b5':(b+5)%10,'c5':(c+5)%10,
        'a1':(a+1)%10,'b1':(b+1)%10,'c1':(c+1)%10,
        'a_m2':(a-2)%10,'b_m2':(b-2)%10,'c_m2':(c-2)%10,
        'ab_sum':(a+b)%10,'bc_sum':(b+c)%10,'ac_sum':(a+c)%10,
        'ab_diff':abs(a-b),'bc_diff':abs(b-c),'ac_diff':abs(a-c),
        'ab_c':(a+b-c)%10,'ac_b':(a+c-b)%10,'bc_a':(b+c-a)%10,
        'abc_mul':(a*b*c)%10,
    }
all_keys = list(get_features(0,0,0).keys())

def filter_notes(prev_draw, feat_keys, sum_vals, span_vals):
    try:
        a,b,c = int(prev_draw[0]), int(prev_draw[1]), int(prev_draw[2])
    except:
        return []
    feats = get_features(a,b,c)
    dig4 = set(str(feats[k] % 10) for k in feat_keys)
    if len(dig4) < 4:
        fill = set('0123456789') - dig4
        dig4.update(list(fill)[:4-len(dig4)])
    result = []
    for num in range(1000):
        s = f"{num:03d}"
        s_set = set(int(ch) for ch in s)
        hit = len(dig4.intersection(s_set))
        if hit < 1 or hit > 2:
            continue
        sum_tail = (int(s[0]) + int(s[1]) + int(s[2])) % 10
        if sum_tail not in sum_vals:
            continue
        span = max(int(s[0]),int(s[1]),int(s[2])) - min(int(s[0]),int(s[1]),int(s[2]))
        if span not in span_vals:
            continue
        result.append(s)
    return result

def search_best_conditions(df, min_notes, max_notes, max_tests, progress=gr.Progress()):
    test_size = max(100, int(len(df) * 0.2))
    start_test = len(df) - test_size
    if start_test < 100:
        return None, "数据量太少，至少需要200期。"
    total_periods = len(df) - start_test - 1
    
    best_profit = -999999
    best_combo = None
    
    feat_pool = [random.sample(all_keys, 4) for _ in range(300)]
    sum_pool = [list(c) for c in combinations(range(10), 3)]
    span_pool = [list(c) for c in combinations(range(10), 3)]
    
    progress(0, desc="开始搜索...")
    start_time = time.time()
    
    for idx in range(max_tests):
        if idx % 10 == 0:
            elapsed = time.time() - start_time
            print(f"🔄 已搜索 {idx} 组, 当前最佳利润 {best_profit} 元, 耗时 {elapsed:.1f}s")
            progress(idx/max_tests, desc=f"已搜索 {idx} 组, 最佳利润 {best_profit} 元")
        
        feat_keys = random.choice(feat_pool)
        sum_vals = random.choice(sum_pool)
        span_vals = random.choice(span_pool)
        
        wins = 0
        total_notes = 0
        for i in range(start_test, len(df)-1):
            prev = str(df.iloc[i]['draw']).zfill(3)
            next_draw = str(df.iloc[i+1]['draw']).zfill(3)
            notes = filter_notes(prev, feat_keys, sum_vals, span_vals)
            total_notes += len(notes)
            if next_draw in notes:
                wins += 1
        
        avg_notes = total_notes / total_periods
        if avg_notes < min_notes or avg_notes > max_notes:
            continue
        
        cost = total_periods * 40
        prize = wins * 1040
        profit = prize - cost
        
        if profit > best_profit:
            best_profit = profit
            best_combo = (feat_keys, sum_vals, span_vals, wins, avg_notes)
            print(f"🎉 发现新记录: 利润{profit}元, 均注{avg_notes:.1f}")
            progress(idx/max_tests, desc=f"发现新记录: 利润{profit}元, 均注{avg_notes:.1f}")
    
    if best_combo is None:
        return None, f"在注数范围 {min_notes}~{max_notes} 内未找到组合，请放宽范围或增加搜索次数。"
    return best_combo, f"搜索完成，最高利润 {best_profit} 元。"

def run_search(min_notes, max_notes, max_tests, progress=gr.Progress()):
    print("📂 run_search 开始执行")
    if not os.path.exists('pl3_history.txt'):
        return "❌ 未找到数据文件 'pl3_history.txt'"
    
    # ----- 读取数据（针对两列格式） -----
    try:
        # 尝试用空格/制表符分隔，忽略空行
        df = pd.read_csv('pl3_history.txt', header=None, sep='\s+', engine='python', skip_blank_lines=True)
        print(f"原始读取: {len(df)} 行, 列数: {df.shape[1]}")
        if df.shape[1] < 2:
            return f"❌ 数据列数不足，只有 {df.shape[1]} 列，请确保每行至少有 '期号 开奖号'"
        
        # 取前两列作为期号和开奖号
        df = df.iloc[:, :2]
        df.columns = ['period', 'draw']
        # 转换为字符串并去除空格
        df['draw'] = df['draw'].astype(str).str.strip()
        # 保留三位数字的开奖号
        df = df[df['draw'].str.match(r'^\d{3}$')]
        df['draw'] = df['draw'].str.zfill(3)
        print(f"✅ 清洗后有效数据: {len(df)} 期")
        if len(df) > 0:
            print("前5期:", df.head().to_string(index=False))
    except Exception as e:
        print(f"❌ 读取失败: {e}")
        return f"❌ 数据文件读取失败: {e}"
    
    if len(df) < 200:
        return f"❌ 有效数据不足200期（当前 {len(df)} 期），无法有效搜索。请检查文件格式是否为：期号 开奖号（如 9001 325）"
    
    result, msg = search_best_conditions(df, min_notes, max_notes, max_tests, progress)
    if result is None:
        return f"❌ {msg}"
    
    feat_keys, sum_vals, span_vals, wins, avg_notes = result
    total_periods = len(df) - max(100, int(len(df)*0.2)) - 1
    cost = total_periods * 40
    prize = wins * 1040
    profit = prize - cost
    
    report = f"""
✅ 搜索成功！以下是最优缩水条件：
------------------------------------------------------------
【胆码生成特征】: {', '.join(feat_keys)}
【和值尾锁定】: {sum_vals}
【跨度锁定】: {span_vals}
------------------------------------------------------------
📈 回测成绩（最近 {total_periods} 期，1倍，40元/期）:
  → 命中次数: {wins} 期
  → 平均注数: {avg_notes:.1f} 注/期
  → 总投入: {cost} 元
  → 总奖金: {prize} 元
  → ✅ 净利润: {profit} 元
  → 单期命中率: {wins/total_periods*100:.2f}%
    """
    return report

with gr.Blocks(title="排列三缩水条件搜索器（最终版）") as iface:
    gr.Markdown("""
    # 🎯 排列三缩水条件暴力搜索引擎
    数据文件 `pl3_history.txt` 已固定于仓库根目录。  
    格式要求：每行两列，期号 + 空格/Tab + 三位开奖号（如 `9001  325`）。
    """)
    with gr.Row():
        min_notes = gr.Slider(minimum=5, maximum=50, value=5, step=1, label="最小平均注数")
        max_notes = gr.Slider(minimum=10, maximum=60, value=55, step=1, label="最大平均注数")
        max_tests = gr.Slider(minimum=10000, maximum=300000, value=10000, step=10000, label="搜索次数（先设小值测试）")
    btn = gr.Button("🚀 开始搜索", variant="primary")
    output = gr.Textbox(label="搜索结果", lines=30)
    
    btn.click(
        fn=run_search,
        inputs=[min_notes, max_notes, max_tests],
        outputs=output,
        api_name=False
    )

if __name__ == "__main__":
    iface.launch()