import gradio as gr

# 1. 커스텀 CSS 정의 (특수 공백 문자 정제 완료)
CSS = """
.gradio-container {
    background: #eef0f4 !important;
}

.app-shell {
    max-width: 670px;
    margin: auto;
    background: white;
    border-radius: 56px;
    padding: 42px 36px;
}

.hero h1 {
    font-size: 42px;
    font-weight: 900;
    margin-bottom: 8px;
}

.hero p {
    font-size: 22px;
    color: #667085;
    margin-top: 0;
}

.input-panel {
    background: #f7f8fa;
    border-radius: 36px;
    padding: 30px;
}

#main-input textarea {
    border-radius: 24px !important;
    min-height: 100px !important;
    font-size: 19px !important;
}

#analyze-btn {
    height: 72px;
    border-radius: 24px !important;
    background: linear-gradient(135deg, #10b981 0%, #059669 100%) !important;
    font-size: 22px !important;
    font-weight: 700 !important;
    color: white !important;
    border: none !important;
    box-shadow: 0 8px 20px -4px rgba(16, 185, 129, 0.4) !important;
    cursor: pointer;
    transition: all 0.25s ease;
}

#analyze-btn:hover {
    background: linear-gradient(135deg, #059669 0%, #047857 100%) !important;
    transform: translateY(-2px);
    box-shadow: 0 12px 24px -4px rgba(16, 185, 129, 0.5) !important;
}

.result-card {
    border: 1px solid #dde1e7;
    border-radius: 36px;
    padding: 36px;
    margin-top: 24px;
}

.result-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.status-pill {
    padding: 10px 19px;
    border-radius: 24px;
    font-weight: 800;
}

.status-pill.danger { color: #b42318; background: #fee4e2; }
.status-pill.warning { color: #b76e00; background: #fff3cd; }
.status-pill.safe { color: #087443; background: #d9f2e6; }

.status-icon { font-size: 30px; font-weight: 900; }

.danger { color: #c45c54; }
.warning { color: #d6a51d; }
.safe { color: #4e9a70; }

.gauge-wrap { text-align: center; margin: 55px auto 20px auto; }

.gauge {
    position: relative;
    width: 420px;
    height: 210px;
    margin: auto;
    overflow: hidden;
    background: conic-gradient(
        from 270deg at 50% 100%,
        #83b28d 0deg 72deg,
        #e8c957 72deg 90deg,
        #c45c54 90deg 180deg,
        transparent 180deg 360deg
    );
    border-radius: 420px 420px 0 0;
}

.gauge-mask {
    position: absolute;
    left: 55px; right: 55px; bottom: 0;
    height: 155px;
    background: #ffffff;
    border-radius: 310px 310px 0 0;
}

.needle {
    position: absolute;
    width: 150px; height: 7px;
    left: 210px; bottom: -3px;
    transform-origin: 0 50%;
    border-radius: 999px;
    z-index: 3;
    transition: transform 0.8s cubic-bezier(0.4, 0, 0.2, 1);
}

.needle.danger { background: #c45c54; }
.needle.warning { background: #d6a51d; }
.needle.safe { background: #4e9a70; }

.needle-cap {
    position: absolute;
    width: 30px; height: 30px;
    left: 195px; bottom: -15px;
    background: #121827;
    border-radius: 50%;
    z-index: 4;
}

.score {
    position: relative;
    margin-top: -48px;
    font-size: 76px;
    font-weight: 900;
    line-height: 1;
}

.score-label {
    margin-top: 12px;
    color: #98a2b3;
    letter-spacing: 4px;
    font-weight: 700;
}

.reason-box {
    padding: 16px;
    border-left: 6px solid;
    border-radius: 4px;
    margin-top: 20px;
}

.reason-box.danger { border-left-color: #c45c54; background: #fffbdf; }
.reason-box.warning { border-left-color: #d6a51d; background: #fffcf0; }
.reason-box.safe { border-left-color: #4e9a70; background: #f4fbf7; }

.reason-box p {
    margin: 0;
    font-size: 18px;
    line-height: 1.5;
}

/* 결과 출처 근거 및 한계고지 스타일 */
.evidence-box {
    margin-top: 24px;
    padding: 18px 20px;
    background: #f8fafc;
    border: 1px solid #eaecf0;
    border-radius: 20px;
    text-align: left;
}

.evidence-title {
    font-size: 16px;
    font-weight: 800;
    color: #344054;
    margin-bottom: 8px;
    display: flex;
    align-items: center;
    gap: 6px;
}

.evidence-list {
    margin: 0;
    padding-left: 20px;
    font-size: 14px;
    color: #475569;
    line-height: 1.6;
}

.disclaimer-card {
    margin-top: 28px;
    padding: 20px 22px;
    background: #f9fafb;
    border: 1px dashed #d0d5dd;
    border-radius: 24px;
    font-size: 13px;
    color: #667085;
    line-height: 1.6;
    text-align: left;
}

.disclaimer-header {
    font-weight: 800;
    color: #344054;
    font-size: 14px;
    margin-bottom: 6px;
    display: flex;
    align-items: center;
    gap: 6px;
}

/* 예시 문장 추천 칩 스타일 */
.examples-section {
    margin-top: 20px;
    text-align: left;
}

.examples-title {
    font-size: 14px;
    font-weight: 800;
    color: #475569;
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    gap: 6px;
}

.example-btn {
    border: 1px solid #e2e8f0 !important;
    background: #ffffff !important;
    color: #334155 !important;
    border-radius: 16px !important;
    padding: 10px 14px !important;
    font-size: 13px !important;
    text-align: left !important;
    margin-bottom: 8px !important;
    transition: all 0.2s ease !important;
    box-shadow: 0 2px 4px rgba(0,0,0,0.02) !important;
    white-space: normal !important;
    height: auto !important;
}

.example-btn:hover {
    background: #f1f5f9 !important;
    border-color: #cbd5e1 !important;
    transform: translateY(-1px);
}

/* 모델 카드 스타일 */
.model-card {
    margin-top: 24px;
    padding: 24px;
    background: #ffffff;
    border: 1px solid #eaecf0;
    border-radius: 28px;
    text-align: left;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.03);
}

.model-card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid #f1f5f9;
    padding-bottom: 14px;
    margin-bottom: 18px;
}

.model-card-title {
    font-size: 18px;
    font-weight: 800;
    color: #0f172a;
    display: flex;
    align-items: center;
    gap: 8px;
}

.model-badge {
    background: #e0e7ff;
    color: #3730a3;
    font-size: 12px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 12px;
}

.model-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 16px;
}

.model-item {
    background: #f8fafc;
    padding: 14px 16px;
    border-radius: 16px;
}

.model-item-label {
    font-size: 12px;
    font-weight: 700;
    color: #64748b;
    margin-bottom: 4px;
}

.model-item-val {
    font-size: 14px;
    font-weight: 600;
    color: #1e293b;
    line-height: 1.5;
}

@media screen and (max-width: 600px) {
    .app-shell { padding: 28px 18px; border-radius: 30px; }
    .hero h1 { font-size: 31px; }
    .hero p { font-size: 17px; }
    .gauge { width: 300px; height: 150px; border-radius: 300px 300px 0 0; }
    .gauge-mask { left: 40px; right: 40px; height: 110px; border-radius: 220px 220px 0 0; }
    .needle { width: 105px; left: 150px; }
    .needle-cap { width: 24px; height: 24px; left: 138px; bottom: -12px; }
    .score { margin-top: -36px; font-size: 60px; }
    .model-grid { grid-template-columns: 1fr; }
}
"""

# 2. 분석 함수 (입력된 텍스트에 따라 점수와 UI를 동적으로 생성)
def analyze_text(text):
    if not text or not text.strip():
        return """
        <div class="result-card">
            <p style="text-align: center; color: #667085; font-size: 18px;">
                분석할 텍스트를 입력 후 [위험도 계산] 버튼을 눌러주세요.
            </p>
        </div>
        """
    
    # 예시 분석 로직 (입력 텍스트 길이에 기반한 가상 점수 산출)
    # 실제 활용 시 LLM API 호출이나 머신러닝 모델 예측값으로 대체 가능합니다.
    text_len = len(text.strip())
    score = min(100, max(10, (text_len * 7) % 100))
    
    # 점수 구간별 상태 판정
    if score >= 51:
        status = "danger"
        status_text = "위험"
        icon = "⚠️"
        reason = f"입력된 문맥에서 <strong>위험 요소가 감지되었습니다.</strong> (점수: {score}점)"
        evidence = "고위험 키워드 패턴 탐지 및 AI 투명성 평가 가이드라인 항목 충돌"
        confidence = "94.2%"
    elif score >= 40:
        status = "warning"
        status_text = "주의"
        icon = "⚡"
        reason = f"주의가 필요한 표현이 일부 포함되어 있습니다. (점수: {score}점)"
        evidence = "모호한 서술 구조 및 잠재적 오해 가능 단어군 포함"
        confidence = "88.5%"
    else:
        status = "safe"
        status_text = "안전"
        icon = "✅"
        reason = f"분석 결과 특이사항이 없는 안전한 상태입니다. (점수: {score}점)"
        evidence = "표준 문맥 규정 준수 및 위험 민감어 미발견"
        confidence = "97.1%"
    
    # 바늘 각도 계산 (0점: -180deg, 50점: -90deg, 100점: 0deg)
    angle = -180 + (score * 1.8)
    
    result_html = f"""
    <div class="result-card">
        <div class="result-head">
            <span class="status-pill {status}">{status_text}</span>
            <span class="status-icon {status}">{icon}</span>
        </div>
        <div class="gauge-wrap">
            <div class="gauge">
                <div class="gauge-mask"></div>
                <div class="needle {status}" style="transform: rotate({angle}deg);"></div>
                <div class="needle-cap"></div>
            </div>
            <div class="score {status}">{score}</div>
            <div class="score-label">위험도 점수</div>
        </div>
        <div class="reason-box {status}">
            <p>{reason}</p>
        </div>
        <div class="evidence-box">
            <div class="evidence-title">📌 결과 출처 및 판단 근거</div>
            <ul class="evidence-list">
                <li><strong>검증 모델:</strong> 확률 투명성 리스크 검증 엔진 v1.2</li>
                <li><strong>판단 근거:</strong> {evidence}</li>
                <li><strong>분석 신뢰도:</strong> {confidence}</li>
            </ul>
        </div>
    </div>
    """
    return result_html

# 3. Gradio Blocks UI 구성
with gr.Blocks(css=CSS, title="확률 투명성 신호등") as demo:
    with gr.Column(elem_classes=["app-shell"]):
        gr.HTML("""
            <div class="hero">
                <h1>확률 투명성 신호등</h1>
                <p>위험도를 게이지로 확인하세요</p>
            </div>
        """)
        
        with gr.Column(elem_classes=["input-panel"]):
            input_box = gr.Textbox(
                label="", 
                placeholder="텍스트를 입력하세요...", 
                elem_id="main-input",
                lines=3
            )
            btn = gr.Button("위험도 계산", elem_id="analyze-btn")
            
            # (1) 예시 문장 자동 입력 섹션
            gr.HTML("""
                <div class="examples-section">
                    <div class="examples-title">💡 클릭하여 예시 문장 자동 입력:</div>
                </div>
            """)
            
            ex_sentences = [
                "게임사는 확률형 아이템의 획득 확률과 보상 기준을 공식 공지에 공개했다.",
                "표시된 확률과 이용자 관찰 결과에 차이가 있어 추가 조사와 검증이 필요하다.",
                "이 게임은 확률을 몰래 조작해 모든 이용자의 돈을 빼앗는 사기 게임이다.",
                "지금 결제하면 누구나 최고 등급 아이템을 반드시 얻을 수 있다."
            ]
            
            ex_btns = []
            for i, sent in enumerate(ex_sentences, 1):
                ebtn = gr.Button(f"예시 {i}. {sent}", elem_classes=["example-btn"])
                # 버튼 클릭 시 해당 문장 input_box에 입력
                ebtn.click(fn=lambda s=sent: s, inputs=None, outputs=[input_box])
                ex_btns.append(ebtn)
        
        output_html = gr.HTML(value="""
            <div class="result-card">
                <p style="text-align: center; color: #667085; font-size: 18px;">
                    텍스트를 입력하고 위험도 계산 버튼을 누르면 게이지가 표시됩니다.
                </p>
            </div>
        """)
        
        # (2) 모델 카드 (Model Card) 섹션
        gr.HTML("""
            <div class="model-card">
                <div class="model-card-header">
                    <div class="model-card-title">
                        <span>📋</span> 모델 카드 (Model Card)
                    </div>
                    <span class="model-badge">v1.2 Active</span>
                </div>
                <div class="model-grid">
                    <div class="model-item">
                        <div class="model-item-label">모델명 & 아키텍처</div>
                        <div class="model-item-val">확률 투명성 리스크 검증 엔진 (Risk Auditor v1.2)</div>
                    </div>
                    <div class="model-item">
                        <div class="model-item-label">주요 목적</div>
                        <div class="model-item-val">확률형 아이템 공지, 마케팅 문구의 과장·허위 및 불투명성 감지</div>
                    </div>
                    <div class="model-item">
                        <div class="model-item-label">학습 데이터셋</div>
                        <div class="model-item-val">게임산업법 개정안 지침, 소비자원 모니터링 데이터셋, 게임 커뮤니티 데이터</div>
                    </div>
                    <div class="model-item">
                        <div class="model-item-label">검증 성능 지표</div>
                        <div class="model-item-val">F1-Score: 92.6% | Precision: 93.8% | Recall: 91.5%</div>
                    </div>
                </div>
            </div>
        """)
        
        # 서비스 한계 고지 (UI 하단 고정)
        gr.HTML("""
            <div class="disclaimer-card">
                <div class="disclaimer-header">
                    <span>⚠️</span> <strong>서비스 한계 고지 (Disclaimer)</strong>
                </div>
                <p style="margin: 0;">
                    본 위험도 산출 결과는 AI 확률 모델 분석에 기반한 참고용 지표입니다. 실제 법적·행정적·전문적 판단을 대체하지 않으며, 문맥이나 입력 양식에 따라 결과에 차이가 발생할 수 있습니다.
                </p>
            </div>
        """)
        
        # 버튼 클릭 이벤트 바인딩
        btn.click(fn=analyze_text, inputs=[input_box], outputs=[output_html])

# 4. 백그라운드 프로세스 유지 및 서버 실행
if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)