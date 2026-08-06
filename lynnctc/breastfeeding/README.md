---
title: 母乳哺育知識庫 QA 系統
emoji: 🤱
colorFrom: pink
colorTo: yellow
sdk: gradio
app_file: app.py
pinned: false
---

# 🤱 母乳哺育知識庫 QA 系統

輸入問題後，系統將問題轉成語意向量，用**餘弦相似度**從知識庫中
找出最相近的問答並回覆，藉此提高回覆正確率（只回覆知識庫裡有的內容，不憑空生成）。

## 架構

```
使用者問題 → 向量化(sentence-transformers 多語言模型)
                     ↓
        與知識庫 45+ 題問句向量算餘弦相似度
                     ↓
   相似度 ≥ 0.50 → 回覆對應答案（附相似度分數與相關問題）
   相似度 < 0.50 → 回覆「找不到」並引導諮詢專線
```

## 檔案說明

| 檔案 | 用途 |
|---|---|
| `knowledge_base.csv` | 知識庫（id, category, question, answer 四欄），直接編輯即可擴充 |
| `app.py` | 主程式：載入知識庫、建向量索引、餘弦相似度比對、Gradio 網頁介面 |
| `requirements.txt` | 需要的 Python 套件 |

## 本機執行

```powershell
cd breastfeeding-qa
.venv\Scripts\activate
python app.py
# 瀏覽器開 http://127.0.0.1:7860
```

## 擴充知識庫

直接用 Excel 或文字編輯器打開 `knowledge_base.csv`，照同樣格式新增列即可。
重新啟動 app 後自動生效（向量索引在啟動時重建）。

撰寫建議：
- `question` 欄用「使用者實際會問的口語問法」，比對效果最好
- 同一個知識點可以拆成多列、用不同問法，提高命中率
- `answer` 涉及就醫判斷時，務必保留「請就醫／諮詢專業人員」字句

## 部署到 Hugging Face Spaces（免費）

1. 到 https://huggingface.co 註冊帳號
2. 右上角 New → Space，SDK 選 **Gradio**，硬體選免費 CPU
3. 把 `app.py`、`knowledge_base.csv`、`requirements.txt`、`README.md` 四個檔案上傳（網頁介面 Files → Upload files 即可，不一定要用 git）
4. 等 2–3 分鐘自動建置完成，就會有公開網址可以分享

## 免責聲明

本系統僅提供一般衛教資訊，不能取代醫師、泌乳顧問等專業人員的診斷與建議。
