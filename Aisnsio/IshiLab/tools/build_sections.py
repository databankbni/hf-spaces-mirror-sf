#!/usr/bin/env python3
"""
Generate the stone-trouble diagnosis + consulting sections and splice them into
public/index.html between the GEN markers. Idempotent — safe to re-run.

    python3 tools/build_sections.py
"""
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "public", "index.html")
TOOLS = os.path.join(ROOT, "tools")

WHO = {
    "daily": {
        "ja": "日常清掃スタッフで対応可",
        "en": "Your daily cleaning staff can do this",
        "cls": "w-daily",
    },
    "guided": {
        "ja": "清掃スタッフ＋当社の指導で対応可",
        "en": "Cleaning staff, with our instruction",
        "cls": "w-guided",
    },
    "specialist": {
        "ja": "専門施工が必要",
        "en": "Specialist work required",
        "cls": "w-spec",
    },
}

LOOKS = [
    ("all", "すべて", "All"),
    ("white", "白い・くもり", "White / cloudy"),
    ("dark", "黒ずみ・濡れ色", "Dark / wet-look"),
    ("brown", "茶色・錆", "Brown / rust"),
    ("green", "緑・カビ藻", "Green / growth"),
    ("flaking", "剥がれ・欠け", "Flaking"),
    ("other", "その他", "Other"),
]


def e(s):
    return html.escape(s, quote=True)


def bi(ja, en, tag="span"):
    """Bilingual pair in the site's existing .en/.ja convention."""
    return f'<{tag} class="en">{e(en)}</{tag}><{tag} class="ja">{e(ja)}</{tag}>'


def load_troubles():
    items = []
    for name in ("troubles.a.json", "troubles.b.json"):
        with open(os.path.join(TOOLS, name), encoding="utf-8") as f:
            items += json.load(f)
    return items


def trouble_card(t):
    ja, en = t["ja"], t["en"]
    who = WHO[t["who"]]
    tid = t["id"]
    steps = "".join(
        f'<li>{bi(sj, se)}</li>' for sj, se in zip(ja["fix"], en["fix"])
    )
    mats = "".join(
        f'<div class="mat"><b>{bi(mj["n"], me["n"])}</b>{bi(mj["r"], me["r"], "p")}</div>'
        for mj, me in zip(ja["materials"], en["materials"])
    )
    return f'''
      <article class="tr-card reveal" data-look="{e(t['look'])}" id="trouble-{e(tid)}">
        <button class="tr-head" type="button" aria-expanded="false" aria-controls="tb-{e(tid)}">
          <span class="tr-title">
            <h3>{bi(ja['name'], en['name'])}</h3>
            <p class="tr-sub">{bi(ja['sub'], en['sub'])}</p>
          </span>
          <span class="tr-meta">
            <span class="who {who['cls']}">{bi(who['ja'], who['en'])}</span>
            <span class="tr-chev" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M6 9l6 6 6-6" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
          </span>
        </button>
        <div class="tr-body" id="tb-{e(tid)}" hidden>
          <div class="tr-grid">
            <div class="tr-block">
              <h4>{bi('見分け方', 'How to identify it')}</h4>
              {bi(ja['tell'], en['tell'], 'p')}
            </div>
            <div class="tr-block">
              <h4>{bi('原因', 'What causes it')}</h4>
              {bi(ja['cause'], en['cause'], 'p')}
            </div>
            <div class="tr-block">
              <h4>{bi('放置するとどうなるか', 'If it is left alone')}</h4>
              {bi(ja['ignore'], en['ignore'], 'p')}
            </div>
          </div>
          <div class="tr-block tr-steps">
            <h4>{bi('改善の手順', 'How it is put right')}</h4>
            <ol>{steps}</ol>
          </div>
          <div class="tr-block">
            <h4>{bi('使用する材料', 'Materials used')}</h4>
            <div class="mat-list">{mats}</div>
          </div>
          <div class="tr-two">
            <div class="tr-warn">
              <h4>{bi('よくある誤対応', 'The common mistake')}</h4>
              {bi(ja['mistake'], en['mistake'], 'p')}
            </div>
            <div class="tr-prev">
              <h4>{bi('再発防止', 'Preventing recurrence')}</h4>
              {bi(ja['prevent'], en['prevent'], 'p')}
            </div>
          </div>
          <div class="tr-cta">
            <a href="#quote" class="btn btn-solid tr-ask" data-trouble="{e(ja['name'])}" data-trouble-en="{e(en['name'])}">
              {bi('この症状で相談する', 'Get advice on this problem')}
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M5 12h14M13 6l6 6-6 6" stroke-linecap="round" stroke-linejoin="round"/></svg>
            </a>
            <span class="tr-note">{bi('写真を送っていただければ、一次診断は無料です。', 'Send us photographs — the first assessment is free.')}</span>
          </div>
        </div>
      </article>'''


def trouble_section(troubles):
    chips = "".join(
        f'<button type="button" class="chip{" on" if k == "all" else ""}" data-look="{k}">{bi(j, en)}</button>'
        for k, j, en in LOOKS
    )
    cards = "".join(trouble_card(t) for t in troubles)
    return f'''<!-- STONE TROUBLE DIAGNOSIS -->
<section class="trouble pad" id="trouble">
  <div class="wrap">
    <div class="sec-head reveal">
      <span class="eyebrow">{bi('トラブル診断', 'Diagnose your problem')}</span>
      <h2>{bi('現場で起きている症状から、原因と直し方を探す', 'Find the cause and the fix, starting from what you can see')}</h2>
      <p>{bi('ビル管理の現場で実際に起きている石材トラブルを、見た目の症状から引けるようにまとめました。原因・改善手順・使用材料・よくある誤対応まで公開しています。該当するものが見つからない場合も、写真を送っていただければ判別します。', 'The stone problems that actually turn up in managed buildings, indexed by what you can see. Cause, method, materials and the mistakes to avoid are all published here. If nothing matches, send photographs and we will identify it.')}</p>
    </div>
    <div class="tr-filter reveal">{chips}</div>
    <div class="tr-list">{cards}</div>
    <p class="tr-empty" hidden>{bi('この条件に該当する事例はありません。', 'No cases match this filter.')}</p>
    <div class="tr-foot reveal">
      <p>{bi('症状が複数重なっている現場がほとんどです。判断を誤ると被害が広がるため、作業前の判別を最も重視しています。', 'Most sites show several of these at once. Because a wrong call spreads the damage, we treat identification before work as the critical step.')}</p>
      <a href="#quote" class="btn btn-solid">{bi('写真で無料診断を依頼する', 'Request a free photo assessment')}
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M5 12h14M13 6l6 6-6 6" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </a>
    </div>
  </div>
</section>'''


STEPS = [
    ("01", "写真を送る（無料）", "Send photographs (free)",
     "メールまたはフォームから、症状の写真と場所・石種・面積をお送りください。症状の特定と、想定される原因・改善方針・概算をご返信します。ここまでは費用をいただきません。",
     "Send photographs plus the location, stone type and area by form or email. We identify the problem and reply with the likely cause, the approach and a budget range. There is no charge for this stage."),
    ("02", "現地調査", "Site survey",
     "写真だけで判断できない場合、または改善作業に進む場合は現地に伺います。石種・吸水率・既存処理の有無を確認し、必要に応じて目立たない場所でテスト施工を行います。年間契約には規定回数が含まれます。",
     "Where photographs are not enough, or once you decide to proceed, we visit. We confirm the stone, its absorption, and any existing treatment, and run a test patch in an inconspicuous area where needed. Annual contracts include a set number of visits."),
    ("03", "改善計画と材料の選定", "Method statement and material selection",
     "工程・希釈倍率・必要数量・養生・安全上の注意を書面にまとめてお渡しします。誰が読んでも同じ作業ができる粒度で書くことを原則としています。",
     "You receive a written method statement — sequence, dilution ratios, quantities, masking and safety notes. The principle is that anyone can follow it and get the same result."),
    ("04", "清掃スタッフへの現場指導", "On-site instruction for your cleaning team",
     "貴社が既に契約されている清掃会社・日常清掃のスタッフに、当社が現場で直接指導・立会いを行います。新たに専門業者を手配する必要はありません。ここが費用差の中心です。",
     "We instruct and supervise your existing cleaning contractor or in-house cleaning staff, on site, directly. No new specialist contractor has to be appointed — this is where the cost difference comes from."),
    ("05", "材料の供給", "Material supply",
     "選定した材料を必要量だけお納めします。希釈して使う製品が中心のため、少量から現場に合わせて供給できます。",
     "We supply the selected materials in the quantity required. Most are used diluted, so supply can be matched to the site from small volumes upward."),
    ("06", "経過確認と日常清掃への落とし込み", "Follow-up and daily-cleaning handover",
     "改善後の経過を確認し、再発させないための日常清掃手順（使ってよい薬剤・濯ぎ水の扱い・頻度）を清掃仕様に落とし込みます。ここまで行って初めて再発が止まります。",
     "We check how the work holds, then write the preventive routine into your cleaning specification — permitted chemicals, rinse-water handling, frequency. Recurrence only stops once this is done."),
]

PLANS = [
    ("light", "ライト", "Light",
     "1棟・写真診断中心", "Single building, photo-led",
     ["写真による診断 回数無制限", "電話・メールでの技術相談", "年1回の現地調査", "日常清掃マニュアルの作成（初年度）", "材料は会員価格で都度購入"],
     ["Unlimited photo assessments", "Technical support by phone and email", "One site survey per year", "Daily-cleaning manual, first year", "Materials at member pricing, as needed"],
     False),
    ("standard", "スタンダード", "Standard",
     "1棟・改善作業まで伴走", "Single building, through to the work",
     ["ライトのすべて", "現地調査 年4回", "清掃スタッフへの実技指導 年2回", "改善作業ごとの工程書作成", "作業当日の立会い（規定回数）", "材料の優先供給・会員価格"],
     ["Everything in Light", "Four site surveys a year", "Two hands-on training sessions for cleaning staff", "A method statement for each corrective job", "Attendance on working days, to a set number", "Priority material supply at member pricing"],
     True),
    ("portfolio", "ポートフォリオ", "Portfolio",
     "複数棟・管理物件をまとめて", "Multiple buildings across a portfolio",
     ["スタンダードのすべてを複数棟に適用", "全物件の石材状態を年次レポート化", "中長期の修繕計画への反映", "緊急時の優先対応", "清掃会社向けの合同研修", "材料の一括供給"],
     ["Everything in Standard, across multiple buildings", "Annual condition report covering every property", "Input into medium and long-term maintenance planning", "Priority response in emergencies", "Joint training for your cleaning contractors", "Consolidated material supply"],
     False),
]


def consult_section():
    steps = "".join(f'''
      <div class="fl-step reveal">
        <span class="fl-n">{n}</span>
        <div>
          <h3>{bi(ja, en)}</h3>
          {bi(dja, den, 'p')}
        </div>
      </div>''' for n, ja, en, dja, den in STEPS)

    plans = "".join(f'''
      <div class="plan reveal{' plan-hi' if hi else ''}">
        {'<span class="plan-badge">' + bi('おすすめ', 'Most chosen') + '</span>' if hi else ''}
        <h3>{bi(ja, en)}</h3>
        <p class="plan-for">{bi(fja, fen)}</p>
        <div class="plan-price"><span class="pp-ask">{bi('料金はお問い合わせください', 'Pricing on request')}</span></div>
        <ul>{"".join(f'<li>{bi(a, b)}</li>' for a, b in zip(lja, len_))}</ul>
        <a href="#quote" class="btn {'btn-solid' if hi else 'btn-ghost'}" data-plan="{key}">{bi('このプランで相談する', 'Enquire about this plan')}</a>
      </div>''' for key, ja, en, fja, fen, lja, len_, hi in PLANS)

    return f'''<!-- CONSULTING / SUBSCRIPTION -->
<section class="consult pad" id="consulting">
  <div class="wrap">
    <div class="sec-head reveal">
      <span class="eyebrow">{bi('ビル管理会社の皆様へ', 'For building managers')}</span>
      <h2>{bi('石材の判断を、外注ではなく契約で持つ', 'Keep the stone judgement in-house — on retainer, not on invoice')}</h2>
      <p>{bi('石材トラブルを正しく判別し、改善まで組み立てられる管理会社はほとんど存在しません。そのため現状は、発生のたびにゼネコン・石材店・メンテナンス専門業者へ高額で発注することになります。当社は判断と指導を担当し、実際の作業は貴社が既に契約されている清掃会社・日常清掃のスタッフに行っていただきます。', 'Almost no management company can identify a stone problem correctly and build the remedy. So each occurrence goes out to a general contractor, a stone company or a specialist maintenance firm at specialist prices. We take the judgement and the instruction; the work itself is carried out by the cleaning contractor and cleaning staff you already employ.')}</p>
    </div>

    <div class="cmp reveal">
      <div class="cmp-col cmp-old">
        <span class="cmp-tag">{bi('これまで', 'The usual route')}</span>
        <ul>
          <li>{bi('トラブルのたびに専門業者へ個別発注', 'A separate order to a specialist for every occurrence')}</li>
          <li>{bi('診断・作業・材料が一体の見積で内訳が見えない', 'Diagnosis, labour and materials bundled into one opaque quotation')}</li>
          <li>{bi('原因が特定されないまま表面だけ処理され、再発する', 'The surface is treated without the cause being found, so it comes back')}</li>
          <li>{bi('日常清掃の手順は変わらないため、同じ場所で繰り返す', 'Daily cleaning is unchanged, so it repeats in the same place')}</li>
          <li>{bi('既存の清掃スタッフの人手は使われない', 'The cleaning staff already on site are not used at all')}</li>
        </ul>
      </div>
      <div class="cmp-col cmp-new">
        <span class="cmp-tag">{bi('本サービス', 'With us on retainer')}</span>
        <ul>
          <li>{bi('年間契約で、必要なときにすぐ判断を受けられる', 'An annual contract, so the judgement is available the moment you need it')}</li>
          <li>{bi('診断・指導と材料が分かれ、費用の内訳が見える', 'Judgement and materials are separated, so you can see what you are paying for')}</li>
          <li>{bi('原因（多くは水の経路）から特定し、再発を止める', 'We identify the cause — usually a water path — and stop the recurrence')}</li>
          <li>{bi('日常清掃の仕様に落とし込み、発生自体を減らす', 'The fix is written into the cleaning specification, reducing occurrences')}</li>
          <li>{bi('作業は既存の清掃スタッフが行うため、人件費が跳ね上がらない', 'The work is done by the cleaning staff already there, so labour cost does not spike')}</li>
        </ul>
      </div>
    </div>

    <div class="sec-head sec-head-sm reveal">
      <h2>{bi('ご相談から改善までの流れ', 'From first enquiry to a stopped problem')}</h2>
    </div>
    <div class="fl-steps">{steps}</div>

    <div class="sec-head sec-head-sm reveal" id="plans">
      <h2>{bi('年間コンサルティング契約', 'Annual consulting contract')}</h2>
      <p>{bi('スポットのご依頼も承りますが、石材トラブルは季節と経年で繰り返し発生するため、年間契約のほうが結果的に費用を抑えられます。物件数・面積・石種によって内容を調整しますので、まずは現状をお聞かせください。', 'We take one-off work, but stone problems recur with the seasons and with age, so an annual contract almost always costs less in the end. Scope is adjusted to the number of properties, the area and the stone — tell us the situation first.')}</p>
    </div>
    <div class="plans">{plans}</div>
    <p class="plan-note reveal">{bi('※ 料金は物件数・面積・石種・訪問回数により変動するため、個別にお見積りいたします。材料費は実費にて別途申し受けます。', 'Pricing varies with the number of properties, area, stone type and visit frequency, so it is quoted individually. Materials are charged separately at cost.')}</p>
  </div>
</section>'''


def splice(src, start, end, block):
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pat.search(src):
        raise SystemExit(f"marker pair not found: {start}")
    return pat.sub(lambda _: start + "\n" + block + "\n" + end, src, count=1)


def main():
    troubles = load_troubles()
    with open(INDEX, encoding="utf-8") as f:
        src = f.read()

    src = splice(src, "<!-- GEN:TROUBLE:START -->", "<!-- GEN:TROUBLE:END -->",
                 trouble_section(troubles))
    src = splice(src, "<!-- GEN:CONSULT:START -->", "<!-- GEN:CONSULT:END -->",
                 consult_section())

    # Keep the quote form's trouble picker in sync with the catalogue.
    opts = ['<option value="" data-en="Select the closest match…" data-ja="近いものを選択…">Select the closest match…</option>']
    for t in troubles:
        opts.append(
            f'<option data-en="{e(t["en"]["name"])}" data-ja="{e(t["ja"]["name"])}">{e(t["en"]["name"])}</option>'
        )
    opts.append('<option data-en="Not sure — please identify it" data-ja="わからない・判別してほしい">Not sure — please identify it</option>')
    src = splice(src, "<!-- GEN:TROUBLEOPTS:START -->", "<!-- GEN:TROUBLEOPTS:END -->",
                 "\n".join("                " + o for o in opts))

    with open(INDEX, "w", encoding="utf-8") as f:
        f.write(src)
    print(f"built {len(troubles)} trouble cases into public/index.html")


if __name__ == "__main__":
    main()
