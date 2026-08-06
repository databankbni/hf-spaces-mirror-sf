import pandas as pd
import yfinance as yf
from sklearn.linear_model import LinearRegression
import numpy as np
import gradio as gr

def get_market_analysis(pair, interval):
    try:
        # ڕێکخستنی ماوەی داتا (Period) بەپێی بچوکی و گەورەی تایمفرەیمەکە
        # ئەمە ڕێگری دەکات لەوەی سێرڤەرەکە Error بدات بۆ تایمفرەیمە زۆر بچووکەکان
        if interval in ["1m", "2m", "5m"]:
            period_choice = "5d"  # بۆ 1 خولەک و 5 خولەک تەنها داتای 5 ڕۆژی ڕابردوو دەهێنێت
        elif interval in ["15m", "30m", "1h"]:
            period_choice = "1mo" # بۆ تایمفرەیمی مامناوەند داتای یەک مانگ
        else:
            period_choice = "1y"  # بۆ تایمفرەیمی ڕۆژانە و هەفتانە داتای ساڵێک
            
        ticker = yf.Ticker(f"{pair}=X")
        df = ticker.history(period=period_choice, interval=interval)
        
        if df.empty:
            return f"داتای پێویست بۆ ئەم تایمفرەیمە ({interval}) لە ئێستادا بەردەست نییە."
            
        df['Price'] = df['Close']
        df['Day'] = np.arange(len(df))
        
        # مۆدێلی پێشبینی
        model = LinearRegression()
        model.fit(df[['Day']], df['Price'])
        
        # پێشبینی بۆ خولی داهاتوو (مۆمی داهاتوو)
        next_point = np.array([[len(df)]])
        prediction = model.predict(next_point)
        
        current_price = df['Price'].iloc[-1]
        
        return (f"📊 شیکاری بۆ {pair} لەسەر تایمفرەیمی {interval}\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"نرخی ئێستا: {current_price:.4f}\n"
                f"پێشبینی مۆمی داهاتوو: {prediction[0]:.4f}\n"
                f"ئاراستەی چاوەڕوانکراو: {'بەرزبوونەوە 📈' if prediction[0] > current_price else 'نزمبوونەوە 📉'}")
    except Exception as e:
        return f"هەڵەیەک ڕوویدا: {str(e)}"

# لیستی دراوەکان
pairs_list = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD", "XAUUSD"]

# زیادکردنی تایمفرەیمە بچووکەکان (1m, 2m, 5m) لەگەڵ گەورەکان
intervals_list = ["1m", "2m", "5m", "15m", "30m", "1h", "4h", "1d", "1wk"]

# دروستکردنی ڕووکاری پڕۆژەکە
demo = gr.Interface(
    fn=get_market_analysis, 
    inputs=[
        gr.Dropdown(choices=pairs_list, label="هەڵبژاردنی جوت دراوە"),
        gr.Dropdown(choices=intervals_list, label="هەڵبژاردنی تایمفرەیم (بچووک / گەورە)")
    ], 
    outputs=gr.Textbox(label="ئەنجامی شیکاری زیرەکی دەستکرد"),
    title="Forex AI Multi-Timeframe Dashboard",
    description="تایمفرەیمە بچووکەکان (1m, 2m, 5m) بۆ تریدی خێرا و سکالپین گونجاون."
)

demo.launch()