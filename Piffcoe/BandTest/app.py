# -*- coding: utf-8 -*-
from flask import Flask, render_template, request, jsonify
from collections import Counter

app = Flask(__name__)

QUESTIONS = [
    {"id": 1,  "dim": "RY", "A": "R", "text": "你会更喜欢（）", "optA": "晴空万里的晴天", "optB": "层云低垂的阴天"},
    {"id": 2,  "dim": "RY", "A": "R", "text": "周末早晨醒来，你通常的感觉是？", "optA": "充满期待，想立刻开始新的一天", "optB": "不想起床，觉得没什么值得兴奋的"},
    {"id": 3,  "dim": "RY", "A": "R", "text": "在社交场合中，你更常被描述为？", "optA": "活跃开朗，容易带动气氛", "optB": "安静沉默，喜欢待在角落"},
    {"id": 4,  "dim": "RY", "A": "R", "text": "你对未来的态度更接近？", "optA": "乐观积极，相信好事会发生", "optB": "悲观谨慎，常想到最坏情况"},
    {"id": 5,  "dim": "RY", "A": "R", "text": "你更偏向于（）", "optA": "热烈的夏天", "optB": "宁静的冬天"},

    {"id": 6,  "dim": "QK", "A": "Q", "text": "面对困难的任务，你的第一反应是？", "optA": "顺其自然，尽力就好", "optB": "迎难而上，绝不认输"},
    {"id": 7,  "dim": "QK", "A": "Q", "text": "你更喜欢哪种生活状态？", "optA": "悠闲自在，没有太大压力", "optB": "不断挑战，突破自己极限"},
    {"id": 8,  "dim": "QK", "A": "Q", "text": "当计划被打乱时，你通常会？", "optA": "接受变化，调整心态", "optB": "感到烦躁，努力恢复原计划"},
    {"id": 9,  "dim": "QK", "A": "Q", "text": "你会更喜欢哪种气味氛围？", "optA": "空调房里，床单刚刚换洗过的淡淡的洗涤剂的香气和太阳晒过的阳光味道", "optB": "森林里，刚刚生好的篝火释放出的木头焦香味和放在上面炙烤的烤肉烟熏味"},
    {
    "id": 10, "dim": "QK", "A": "Q",
    "text": "以下音频，你更喜欢哪一个？（点击播放）",
    "optA": '<audio controls src="/static/audio/舒缓音乐.mp3"></audio>',
    "optB": '<audio controls src="/static/audio/激昂音乐.mp3"></audio>',
},

    {"id": 11, "dim": "SW", "A": "S", "text": "看到春天万物复苏的景象，你的感受是？", "optA": "充满感动和力量", "optB": "觉得短暂，终将凋零"},
    {"id": 12, "dim": "SW", "A": "S", "text": "对于「生命的意义」，你更倾向于？", "optA": "尽情体验，活在当下", "optB": "思考终极，探寻虚无"},
    {"id": 13, "dim": "SW", "A": "S", "text": "如果你养了一盆植物，它枯萎了，你会？", "optA": "重新种一盆，继续照料", "optB": "感到失落，不再尝试"},
    {"id": 14, "dim": "SW", "A": "S", "text": "你更常被哪种艺术风格吸引？", "optA": "色彩明亮丰富、生机勃勃，集中描绘生活本身，看到心情就变得很好的画作", "optB": "色调较为暗沉，集中描绘矛盾与冲突，给人带来深刻思考或者心灵震撼的画作"},
    {"id": 15, "dim": "SW", "A": "S", "text": "闲暇时你更愿意阅读哪类书籍？", "optA": "生活志趣、旅行探险", "optB": "哲学思辨、末日科幻"},

    {"id": 16, "dim": "JG", "A": "J", "text": "当你心情不好时，你更倾向于？", "optA": "找朋友倾诉，寻求安慰", "optB": "一个人待着，自己消化"},
    {"id": 17, "dim": "JG", "A": "J", "text": "在团队合作中，你更喜欢？", "optA": "紧密协作，频繁交流", "optB": "独立负责，减少互动"},
    {"id": 18, "dim": "JG", "A": "J", "text": "对于亲密关系，你的看法是？", "optA": "人生必需，愿意投入时间精力", "optB": "可有可无，更看重个人空间"},
    {"id": 19, "dim": "JG", "A": "J", "text": "周末你更愿意怎么度过？", "optA": "和朋友聚会，热闹活动", "optB": "独自看书看电影，享受独处"},
    {"id": 20, "dim": "JG", "A": "J", "text": "你认为幸福更多来自于？", "optA": "与他人的深度连接", "optB": "内心的自足与宁静"},
]

BANDS = {
    "RKSJ": "夏日入侵企画", "YKWG": "草东没有派对", "RKWG": "梅卡德尔",
    "RKSG": "犬儒", "RQSG": "回春丹", "YKSG": "万能青年旅店",
    "YQSJ": "椅子乐团", "YQWG": "傻子与白痴", "RQSJ": "落日飞车",
    "YKWJ": "福禄寿", "RKWJ": "康士坦的变化球", "RQWG": "告五人",
    "YQWJ": "棱镜乐队", "YKSG2": "惘闻", "YQSG": "Schoolgirl Byebye",
    "RQWJ": "蛙池",
}

BAND_DESC = {
    "RKSJ": "海风裹着吉他音墙，替所有未完成的夏天继续生长。",
    "YKWG": "低语骤然化作嘶吼，为沉默的灵魂造一场盛大狂欢。",
    "RKWG": "冷冽音墙如刀出鞘，在荒诞日常里刻下锐利锋芒。",
    "RKSG": "从犀利解剖世界，到温柔构筑心房，真诚从未变调。",
    "RQSG": "复古disco的旋转灯光下，把平凡日子唱成浪漫诗篇。",
    "YKSG": "小号吹开北方迷雾，宏大叙事里藏着一代人的阵痛与回响。",
    "YQSJ": "双吉他拨开海岛晨雾，慵懒和声里装满阳光与柑橘气味。",
    "YQWG": "电子迷雾中摸索出口，都市迷惘被谱成一首首清醒的诗。",
    "RQSJ": "霓虹灯光洒满黄昏，慵懒旋律载你驶入亚热带的梦。",
    "YKWJ": "古典弦乐遇见电子脉冲，赛博荒原上开出不灭的花。",
    "RKWJ": "鼓点如潮层层叠叠，又丧又燃地推着你走向光亮。",
    "RQWG": "迷幻旋律在双人声部间流转，深情对唱直抵柔软内心。",
    "YQWJ": "清爽琴声如溪水潺潺，把成年人细腻心事轻轻唱给你听。",
    "YKSG2": "纯乐器编织辽阔声景，在无言中抵达最深远的远方。",
    "YQSG": "简约和弦藏着锐利锋芒，南方夜色里唱尽温柔与倔强。",
    "RQWJ": "车间轰鸣化作画布，用写实笔触写下南方小镇的生命诗。",
}

DIMS = [("RY", "R", "Y"), ("QK", "Q", "K"), ("SW", "S", "W"), ("JG", "J", "G")]

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/quiz")
def quiz():
    return render_template("quiz.html", questions=QUESTIONS)

@app.route("/api/submit", methods=["POST"])
def submit():
    answers = request.json
    code = ""
    for dim, a_letter, b_letter in DIMS:
        votes = Counter()
        for q in QUESTIONS:
            if q["dim"] == dim:
                choice = answers.get(str(q["id"]))
                if choice == "A":
                    votes[a_letter] += 1
                elif choice == "B":
                    votes[b_letter] += 1
        code += a_letter if votes[a_letter] >= votes[b_letter] else b_letter

    band = BANDS.get(code, "未知乐队")
    desc = BAND_DESC.get(code, "")
    return jsonify({"code": code, "band": band, "desc": desc})

@app.route("/result")
def result():
    return render_template("result.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)