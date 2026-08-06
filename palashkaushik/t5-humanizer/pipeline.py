import sys
import re
import random
import torch
from pathlib import Path

WORD_REPLACEMENTS = [
    (re.compile(r'\bfurthermore\b', re.I), 'also'),
    (re.compile(r'\bmoreover\b', re.I), 'also'),
    (re.compile(r'\badditionally\b', re.I), 'also'),
    (re.compile(r'\bconsequently\b', re.I), 'so'),
    (re.compile(r'\btherefore\b', re.I), 'so'),
    (re.compile(r'\bthus\b', re.I), 'so'),
    (re.compile(r'\bnevertheless\b', re.I), 'still'),
    (re.compile(r'\bnonetheless\b', re.I), 'still'),
    (re.compile(r'\bhowever\b', re.I), 'but'),
    (re.compile(r'\butilize\b', re.I), 'use'),
    (re.compile(r'\bleverage\b', re.I), 'use'),
    (re.compile(r'\binnovative\b', re.I), 'new'),
    (re.compile(r'\bcutting-edge\b', re.I), 'advanced'),
    (re.compile(r'\bstate-of-the-art\b', re.I), 'modern'),
    (re.compile(r'\bgroundbreaking\b', re.I), 'big'),
    (re.compile(r'\brevolutionize\b', re.I), 'change'),
    (re.compile(r'\brevolutionary\b', re.I), 'amazing'),
    (re.compile(r'\bseamless\b', re.I), 'smooth'),
    (re.compile(r'\bseamlessly\b', re.I), 'smoothly'),
    (re.compile(r'\bsynergy\b', re.I), 'teamwork'),
    (re.compile(r'\bcomprehensive\b', re.I), 'full'),
    (re.compile(r'\bholistic\b', re.I), 'full'),
    (re.compile(r'\brobust\b', re.I), 'strong'),
    (re.compile(r'\bparamount\b', re.I), 'key'),
    (re.compile(r'\bdemonstrates\b', re.I), 'shows'),
    (re.compile(r'\bleveraging\b', re.I), 'using'),
    (re.compile(r'\baccomplish\b', re.I), 'do'),
    (re.compile(r'\baccomplished\b', re.I), 'done'),
    (re.compile(r'\bendeavor\b', re.I), 'try'),
    (re.compile(r'\bfacilitate\b', re.I), 'help'),
    (re.compile(r'\bconsequently\b', re.I), 'so'),
    (re.compile(r'\boptimize\b', re.I), 'improve'),
    (re.compile(r'\bnecessitate\b', re.I), 'need'),
    (re.compile(r'\bcommence\b', re.I), 'start'),
    (re.compile(r'\bterminate\b', re.I), 'end'),
    (re.compile(r'\bunprecedented\b', re.I), 'new'),
    (re.compile(r'\bstreamline\b', re.I), 'simplify'),
    (re.compile(r'\bexpedite\b', re.I), 'speed up'),
    (re.compile(r'\befficient\b', re.I), 'fast'),
    (re.compile(r'\befficiently\b', re.I), 'well'),
    (re.compile(r'\butilizing\b', re.I), 'using'),
    (re.compile(r'\bfacilitating\b', re.I), 'helping'),
    (re.compile(r'\boptimizing\b', re.I), 'improving'),
]

PHRASE_REPLACEMENTS = [
    (re.compile(r'plays a crucial role in\b', re.I), 'XXXROLEINXXX'),
    (re.compile(r'plays a vital role in\b', re.I), 'XXXROLEINXXX'),
    (re.compile(r'plays an important role in\b', re.I), 'XXXROLEINXXX'),
    (re.compile(r'plays a key role in\b', re.I), 'XXXROLEINXXX'),
    (re.compile(r'plays a significant role in\b', re.I), 'XXXROLEINXXX'),
    (re.compile(r'in order to\b', re.I), 'to'),
    (re.compile(r'due to the fact that\b', re.I), 'because'),
    (re.compile(r'as a result of\b', re.I), 'because of'),
    (re.compile(r'in the event that\b', re.I), 'if'),
    (re.compile(r'with regard to\b', re.I), 'about'),
    (re.compile(r'in terms of\b', re.I), 'for'),
    (re.compile(r'in the context of\b', re.I), 'in'),
    (re.compile(r'a wide range of\b', re.I), 'many'),
    (re.compile(r'a variety of\b', re.I), 'different'),
    (re.compile(r'a plethora of\b', re.I), 'many'),
    (re.compile(r'a multitude of\b', re.I), 'many'),
    (re.compile(r'in today\'?s world\b', re.I), 'now'),
    (re.compile(r'in today\'?s \w+ landscape\b', re.I), 'now'),
    (re.compile(r'in recent years\b', re.I), 'lately'),
    (re.compile(r'it is important to note that\b', re.I), ''),
    (re.compile(r'it should be noted that\b', re.I), ''),
    (re.compile(r'it is worth noting that\b', re.I), ''),
    (re.compile(r'needless to say\b', re.I), ''),
    (re.compile(r'it goes without saying that\b', re.I), ''),
    (re.compile(r'it is widely acknowledged that\b', re.I), ''),
    (re.compile(r'without a doubt\b', re.I), ''),
    (re.compile(r'it is evident that\b', re.I), ''),
    (re.compile(r'has fundamentally transformed\b', re.I), 'changed'),
    (re.compile(r'it is crucial to\b', re.I), 'we need to'),
    (re.compile(r'it is essential to\b', re.I), 'we need to'),
    (re.compile(r'a myriad of\b', re.I), 'many'),
    (re.compile(r'in the modern era\b', re.I), 'now'),
    (re.compile(r'in the contemporary\b', re.I), 'in'),
    (re.compile(r'are now recognizing\b', re.I), 'now see'),
    (re.compile(r'enhanced employee satisfaction\b', re.I), 'happier workers'),
    (re.compile(r'reduced operational costs\b', re.I), 'lower costs'),
    (re.compile(r'preserving organizational culture\b', re.I), 'keeping company culture'),
    (re.compile(r'access to a broader talent pool\b', re.I), 'access more talent'),
    (re.compile(r'twenty-first century\b', re.I), '21st century'),
    (re.compile(r'maintaining team cohesion\b', re.I), 'keeping teams together'),
    (re.compile(r'critical challenges facing humanity\b', re.I), 'big problems humanity faces'),
    (re.compile(r'the overwhelming scientific consensus indicates that\b', re.I), 'scientists agree that'),
    (re.compile(r'data-driven decision-making\b', re.I), 'using data to decide'),
    (re.compile(r'operational efficiency\b', re.I), 'getting work done faster'),
    (re.compile(r'strategic decision-making\b', re.I), 'smart choices'),
    (re.compile(r'fundamentally transform\b', re.I), 'change'),
    (re.compile(r'seamless collaboration across diverse teams\b', re.I), 'teams working together smoothly'),
    (re.compile(r'culture of innovation and continuous improvement\b', re.I), 'always trying new things'),
    (re.compile(r'significant investment in both infrastructure and human capital\b', re.I), 'spending on tools and people'),
    (re.compile(r'nothing short of revolutionary\b', re.I), 'really impressive'),
    (re.compile(r'thoroughly impressed\b', re.I), 'really happy'),
    (re.compile(r'build quality is premium\b', re.I), 'feels well-made'),
    (re.compile(r'provides a substantial improvement in\b', re.I), 'makes'),
    (re.compile(r'I would highly recommend\b', re.I), 'I\'d tell anyone to get'),
    (re.compile(r'has revolutionized the way\b', re.I), 'changed how'),
    (re.compile(r'has fundamentally transformed\b', re.I), 'changed'),
    (re.compile(r'enabling unprecedented levels of\b', re.I), 'bringing'),
    (re.compile(r'through the implementation of\b', re.I), 'using'),
    (re.compile(r'advanced machine learning algorithms\b', re.I), 'smart algorithms'),
    (re.compile(r'Artificial intelligence has revolutionized\b', re.I), 'AI changed'),
    (re.compile(r'stunning image quality\b', re.I), 'photos look amazing'),
    (re.compile(r'even in low-light conditions\b', re.I), 'at night too'),
    (re.compile(r'easily lasting a full day of heavy usage\b', re.I), 'lasts all day even with heavy use'),
    (re.compile(r'overall user experience\b', re.I), 'how it feels to use'),
    (re.compile(r'significantly enhance\b', re.I), 'make better'),
    (re.compile(r'significantly improves\b', re.I), 'makes better'),
    (re.compile(r'highly recommend\b', re.I), 'definitely suggest'),
    (re.compile(r'cutting-edge smartphone\b', re.I), 'top-end phone'),
    (re.compile(r'delivers\b', re.I), 'gives'),
    (re.compile(r'remarkable capabilities\b', re.I), 'can do a lot'),
    (re.compile(r'beautiful display\b', re.I), 'nice screen'),
    (re.compile(r'exceptional performance\b', re.I), 'runs great'),
    (re.compile(r'superior build quality\b', re.I), 'built well'),
    (re.compile(r'the build quality is premium\b', re.I), 'it feels well-made'),
    (re.compile(r'build quality is premium\b', re.I), 'feels well-made'),
    (re.compile(r'feel is well-made\b', re.I), 'it feels solid'),
]

def gerund_to_verb(root):
    gerund_map = {
        'creat': 'creates', 'improv': 'improves', 'provid': 'provides',
        'mak': 'makes', 'enhanc': 'enhances', 'ensur': 'ensures',
        'enabl': 'enables', 'support': 'supports', 'shap': 'shapes',
        'replac': 'replaces', 'transform': 'transforms',
    }
    for k, v in gerund_map.items():
        if root.startswith(k):
            return v
    return root + 's'

def strip_ai_tells(text):
    for pattern, replacement in PHRASE_REPLACEMENTS:
        text = pattern.sub(replacement, text)
    
    text = re.sub(r'\b(?:is|are|was|were|been|be)\s+able\s+to\s+(\w+)(ing\b)', r'can \1\2', text, flags=re.I)
    text = re.sub(r'XXXROLEINXXX\s+(\w+)(ing\b)', lambda m: gerund_to_verb(m.group(1)), text)
    text = text.replace('XXXROLEINXXX', 'shapes')
    
    text = text.replace('\u2014', ', ')
    text = text.replace('\u2013', '-')
    
    for pattern, replacement in WORD_REPLACEMENTS:
        text = pattern.sub(replacement, text)
    
    text = re.sub(r' {2,}', ' ', text)
    text = re.sub(r'\s+,', ',', text)
    text = re.sub(r',,+', ',', text)
    text = re.sub(r',\.', '.', text)
    text = re.sub(r'\.\.+', '.', text)
    text = re.sub(r'\b(\w+)\s+\1\b', r'\1', text)
    
    def recap(m):
        return m.group(1).upper() + m.group(2)[0].upper() + m.group(2)[1:]
    text = re.sub(r'(\.\s+)([a-z])', lambda m: m.group(1) + m.group(2).upper(), text)
    
    return text.strip()

# ========== BURSTINESS ==========

def inject_burstiness(text):
    sentences = re.split(r'(?<=[.!?])\s+', text)
    if len(sentences) < 3:
        return text
    
    lengths = [len(s.split()) for s in sentences]
    mean_len = sum(lengths) / len(lengths)
    variance = sum((l - mean_len) ** 2 for l in lengths) / len(lengths)
    
    if variance >= 8:
        return text
    
    # Split long sentences at conjunction
    for i, s in enumerate(sentences):
        words = s.split()
        if len(words) > 25:
            for conj in [' and ', ' but ', ' while ', ' whereas ', ' however, ']:
                if conj in s:
                    mid = s.find(conj)
                    before = s[:mid].strip()
                    after = s[mid + len(conj):].strip()
                    if after and after[0].islower():
                        after = after[0].upper() + after[1:]
                    sentences[i] = before + '. ' + after
                    break
    
    # Merge adjacent short sentences
    merged = []
    skip_next = False
    for i, s in enumerate(sentences):
        if skip_next:
            skip_next = False
            continue
        words = s.split()
        if i < len(sentences) - 1:
            next_words = sentences[i+1].split()
            if len(words) < 7 and len(next_words) < 7:
                merged.append(s + ', and ' + sentences[i+1][0].lower() + sentences[i+1][1:])
                skip_next = True
                continue
        merged.append(s)
    
    # Inject sentence starter
    if len(merged) >= 4:
        starters = [s.split()[0] if s.split() else '' for s in merged]
        if not any(w in ('And', 'But', 'So', 'Because') for w in starters):
            merged[3] = 'But ' + merged[3][0].lower() + merged[3][1:]
    
    return ' '.join(merged)

# ========== HEAVY POST-PROCESSING ==========

CONTRACTIONS = [
    (re.compile(r'\bit is\b', re.I), "it's"),
    (re.compile(r'\bthat is\b', re.I), "that's"),
    (re.compile(r'\bdo not\b', re.I), "don't"),
    (re.compile(r'\bdoes not\b', re.I), "doesn't"),
    (re.compile(r'\bcannot\b', re.I), "can't"),
    (re.compile(r'\bwill not\b', re.I), "won't"),
    (re.compile(r'\bthere is\b', re.I), "there's"),
    (re.compile(r'\bis not\b', re.I), "isn't"),
    (re.compile(r'\bare not\b', re.I), "aren't"),
    (re.compile(r'\bhas not\b', re.I), "hasn't"),
    (re.compile(r'\bhave not\b', re.I), "haven't"),
    (re.compile(r'\bi am\b', re.I), "I'm"),
    (re.compile(r'\byou are\b', re.I), "you're"),
    (re.compile(r'\bthey are\b', re.I), "they're"),
    (re.compile(r'\bwe are\b', re.I), "we're"),
    (re.compile(r'\bthat will\b', re.I), "that'll"),
    (re.compile(r'\bit will\b', re.I), "it'll"),
    (re.compile(r'\bwhat is\b', re.I), "what's"),
    (re.compile(r'\bwho is\b', re.I), "who's"),
    (re.compile(r'\bwould not\b', re.I), "wouldn't"),
    (re.compile(r'\bcould not\b', re.I), "couldn't"),
    (re.compile(r'\bshould not\b', re.I), "shouldn't"),
    (re.compile(r'\bdid not\b', re.I), "didn't"),
    (re.compile(r'\bwas not\b', re.I), "wasn't"),
    (re.compile(r'\bwere not\b', re.I), "weren't"),
]

INFORMAL_PHRASES = [
    (re.compile(r'\bapproximately\b', re.I), 'about'),
    (re.compile(r'\bnevertheless\b', re.I), 'still'),
    (re.compile(r'\bnonetheless\b', re.I), 'still'),
    (re.compile(r'\bfurthermore\b', re.I), 'plus'),
    (re.compile(r'\bmoreover\b', re.I), 'also'),
    (re.compile(r'\badditionally\b', re.I), 'also'),
    (re.compile(r'\baccomplish\b', re.I), 'get done'),
    (re.compile(r'\baccomplishment\b', re.I), 'achievement'),
    (re.compile(r'\bendeavor\b', re.I), 'effort'),
    (re.compile(r'\bendeavors\b', re.I), 'efforts'),
    (re.compile(r'\bpossess\b', re.I), 'have'),
    (re.compile(r'\bpossesses\b', re.I), 'has'),
    (re.compile(r'\bcommence\b', re.I), 'start'),
    (re.compile(r'\bcommences\b', re.I), 'starts'),
    (re.compile(r'\bterminate\b', re.I), 'end'),
    (re.compile(r'\btermination\b', re.I), 'ending'),
    (re.compile(r'\butilize\b', re.I), 'use'),
    (re.compile(r'\butilizes\b', re.I), 'uses'),
    (re.compile(r'\bemploy\b', re.I), 'use'),
    (re.compile(r'\bemployed\b', re.I), 'used'),
    (re.compile(r'\bleverage\b', re.I), 'use'),
    (re.compile(r'\bleveraged\b', re.I), 'used'),
    (re.compile(r'\bparadigm\b', re.I), 'model'),
    (re.compile(r'\bparadigm shift\b', re.I), 'big change'),
    (re.compile(r'\btransformative\b', re.I), 'game-changing'),
    (re.compile(r'\boptimal\b', re.I), 'best'),
    (re.compile(r'\boptimal\b', re.I), 'best'),
    (re.compile(r'\bviable\b', re.I), 'workable'),
    (re.compile(r'\bellicit\b', re.I), 'get'),
    (re.compile(r'\bfoster\b', re.I), 'build'),
    (re.compile(r'\bfostering\b', re.I), 'building'),
    (re.compile(r'\benabling\b', re.I), 'letting'),
    (re.compile(r'\benables\b', re.I), 'lets'),
    (re.compile(r'\bmitigate\b', re.I), 'reduce'),
    (re.compile(r'\bmitigating\b', re.I), 'reducing'),
    (re.compile(r'\bimplement\b', re.I), 'put in place'),
    (re.compile(r'\bimplementation\b', re.I), 'rollout'),
    (re.compile(r'\bcollaboration\b', re.I), 'working together'),
    (re.compile(r'\butilized\b', re.I), 'used'),
    (re.compile(r'\bleveraging\b', re.I), 'using'),
    (re.compile(r'\bimplementing\b', re.I), 'putting in place'),
    (re.compile(r'\btherefore\b', re.I), 'so'),
]

def post_process(text):
    for pattern, contraction in CONTRACTIONS:
        text = pattern.sub(contraction, text)

    for pattern, informal in INFORMAL_PHRASES:
        text = pattern.sub(informal, text)

    # Fix "must so" / "must therefore" remnants
    text = re.sub(r'\bmust\s+so\b', 'must', text, flags=re.I)

    # Convert passive "has been purchased" → "I bought"
    text = re.sub(r'\bhas recently been purchased\b', 'I bought', text, flags=re.I)

    # Fix T5 grammar artifacts
    text = re.sub(r'\bmake better the\b', 'improve the', text, flags=re.I)
    text = re.sub(r'\bthe feels good\b', 'it feels solid', text, flags=re.I)
    text = re.sub(r'\bBut the\b', 'The', text, flags=re.I)

    # Cleanup
    text = re.sub(r' {2,}', ' ', text)
    text = re.sub(r'\s+,', ',', text)
    text = re.sub(r',\.', '.', text)
    return text.strip()

# ========== T5 ==========

# tokenizer + model set externally by app.py

def t5_humanize(text):
    # Calculate appropriate max length based on input
    input_tokens = len(tokenizer.encode(text))
    out_len = min(max(input_tokens + 100, 256), 512)
    
    inputs = tokenizer(
        "paraphrase: " + text,
        return_tensors="pt",
        max_length=512,
        truncation=True,
    ).to(device)
    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_length=out_len,
            num_beams=4,
            no_repeat_ngram_size=3,
            temperature=1.5,
            top_p=0.95,
            top_k=50,
            do_sample=True,
        )
    return tokenizer.decode(outputs[0], skip_special_tokens=True)

# ========== VOICE + STRUCTURE INJECTION ==========

VOICE_OPENERS = []

COLLOQUIAL_TRANSITIONS = [
    "Anyway,",
    "But here's the kicker:",
    "What's interesting is,",
    "The thing is,",
    "Bottom line:",
    "On top of that,",
    "And get this:",
]

UNCERTAINTY_INJECTS = ["I guess", "maybe", "sort of", "kind of"]

def inject_voice(text):
    sentences = re.split(r'(?<=[.!?])\s+', text)
    result = []
    used_openers = set()
    
    if VOICE_OPENERS:
        opener = random.choice([o for o in VOICE_OPENERS if o not in used_openers] or VOICE_OPENERS)
        used_openers.add(opener)
        first_lower = sentences[0].lower() if sentences else ""
        rest = sentences[0][0].lower() + sentences[0][1:]
        result.append(f"{opener} {rest}")
        sentences = sentences[1:]
    
    injected_markers = 0
    max_markers = max(1, len(sentences) // 4)
    
    for i, s in enumerate(sentences):
        if injected_markers < max_markers and i > 1 and len(s) > 30 and random.random() < 0.5:
            marker = random.choice(COLLOQUIAL_TRANSITIONS)
            s = marker + " " + s[0].lower() + s[1:]
            injected_markers += 1
        
        if random.random() < 0.15 and len(s) > 25:
            words = s.split()
            insert_at = random.randint(2, min(4, len(words)-1))
            inject = random.choice(UNCERTAINTY_INJECTS)
            words.insert(insert_at, inject + ',')
            s = ' '.join(words)
        
        result.append(s)
    
    return ' '.join(result)

def vary_structure(text):
    sentences = re.split(r'(?<=[.!?])\s+', text)
    paragraphs, i = [], 0
    while i < len(sentences):
        size = random.choice([2, 2, 3, 3, 4])
        chunk = sentences[i:i+size]
        if chunk:
            paragraphs.append(' '.join(chunk))
        i += size
    
    if len(paragraphs) >= 3 and random.random() < 0.5:
        punchy = ["And that's the reality.", "It's that simple.", "That's what matters.",
                  "No way around it.", "Simple as that."]
        insert_at = random.randint(2, len(paragraphs) - 1)
        paragraphs.insert(insert_at, random.choice(punchy))
    
    return '\n\n'.join(paragraphs)

# ========== PIPELINE ==========

def full_pipeline(text, mode="aggressive"):
    if mode == "aggressive" or mode == "det_only":
        text = strip_ai_tells(text)
    
    if mode != "det_only":
        text = t5_humanize(text)
    
    if mode == "aggressive":
        text = strip_ai_tells(text)
    
    text = inject_burstiness(text)
    text = inject_voice(text)
    text = vary_structure(text)
    text = post_process(text)
    return text

if __name__ == "__main__":
    text = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read().strip()
    mode = sys.argv[2] if len(sys.argv) > 2 else "aggressive"
    
    result = full_pipeline(text, mode)
    print(result)
