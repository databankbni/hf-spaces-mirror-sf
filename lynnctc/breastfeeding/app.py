# -*- coding: utf-8 -*-
"""母乳哺育知識庫 QA 系統
使用 sentence-transformers 將問題轉成向量，
以餘弦相似度找出知識庫中最相近的問題並回覆對應答案。
"""
from pathlib import Path

import pandas as pd
from sentence_transformers import SentenceTransformer, util
import gradio as gr

MODEL_NAME = "BAAI/bge-m3"   # 2026-07 評測：130 題口語測試 top-1 68.5%、top-3 91.7%，大幅優於 MiniLM(43%)
TOP_K = 3            # 顯示前幾筆最相似的結果
THRESHOLD = 0.68     # 依 bge-m3 分數分佈校準：正確命中最低 0.694、無關問題最高 0.666

# ---------- 載入知識庫並建立向量索引 ----------
df = pd.read_csv(Path(__file__).parent / "knowledge_base.csv", encoding="utf-8-sig")
model = SentenceTransformer(MODEL_NAME)
# normalize_embeddings=True 之後，內積即等於餘弦相似度
corpus_embeddings = model.encode(
    df["question"].tolist(),
    normalize_embeddings=True,
    convert_to_tensor=True,
)

DISCLAIMER = (
    "\n\n---\n⚠️ 本系統僅提供一般衛教資訊，不能取代醫師、泌乳顧問等專業人員的診斷與建議。"
    "若有發燒、劇烈疼痛、寶寶活力或尿量異常等狀況，請儘速就醫。"
)


def answer(user_question: str) -> str:
    user_question = (user_question or "").strip()
    if not user_question:
        return "請輸入你的問題，例如：「脹奶好痛怎麼辦？」"

    # 將使用者問題轉成向量，計算與知識庫所有問題的餘弦相似度
    query_embedding = model.encode(
        user_question, normalize_embeddings=True, convert_to_tensor=True
    )
    scores = util.cos_sim(query_embedding, corpus_embeddings)[0]
    top_results = scores.topk(k=min(TOP_K, len(df)))

    best_score = top_results.values[0].item()
    if best_score < THRESHOLD:
        return (
            f"抱歉，知識庫中找不到夠相近的答案（最高相似度 {best_score:.2f}）。\n\n"
            "建議換個方式描述問題，或撥打國民健康署孕產婦關懷專線 0800-870-870 諮詢。"
            + DISCLAIMER
        )

    # 組合回覆：最佳答案 + 其他相關問題
    best_idx = top_results.indices[0].item()
    reply = (
        f"### 💡 {df.iloc[best_idx]['question']}\n"
        f"（相似度 {best_score:.2f}｜分類：{df.iloc[best_idx]['category']}）\n\n"
        f"{df.iloc[best_idx]['answer']}\n"
    )

    related = []
    for score, idx in zip(top_results.values[1:], top_results.indices[1:]):
        if score.item() >= THRESHOLD:
            related.append(f"- {df.iloc[idx.item()]['question']}（相似度 {score.item():.2f}）")
    if related:
        reply += "\n**你可能也想問：**\n" + "\n".join(related)

    return reply + DISCLAIMER


# ---------- 網頁介面 ----------
demo = gr.Interface(
    fn=answer,
    inputs=gr.Textbox(
        label="請輸入你的母乳哺育問題",
        placeholder="例如：塞奶了好痛，該怎麼辦？",
        lines=2,
    ),
    outputs=gr.Markdown(label="回覆"),
    title="🤱 母乳哺育知識庫 QA 系統",
    description=(
        "輸入你的問題，系統會用**餘弦相似度**從知識庫中找出最相近的問答來回覆。\n"
        "知識庫依據 WHO、CDC 與國健署哺乳指引整理。"
    ),
    examples=[
        ["母奶冰在冷凍庫可以放多久？"],
        ["寶寶一直討奶是不是我奶不夠？"],
        ["餵母奶期間可以喝咖啡嗎？"],
        ["乳房有硬塊還發燒了怎麼辦？"],
    ],
    flagging_mode="never",
)

if __name__ == "__main__":
    demo.launch()
