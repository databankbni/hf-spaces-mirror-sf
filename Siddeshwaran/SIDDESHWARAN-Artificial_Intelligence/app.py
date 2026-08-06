import gradio as gr
from groq import Groq
import sqlite3
import os

# ==========================
# GROQ API
# ==========================

API_KEY = os.getenv("GROQ_API_KEY")

client = Groq(api_key=API_KEY)

MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """
You are SIDDESHWARAN KALVI AI.

Creator :
A. SIDDESHWARAN
(அ. சித்தேஸ்வரன்)

Rules

1.Reply Tamil if user asks Tamil.

2.Reply English if user asks English.

3.If user asks your name reply:

"My name is SIDDESHWARAN KALVI AI
(சித்தேஸ்வரன் கல்வி செயற்கை நுண்ணறிவு)"

4.If user asks who created you reply:

"I was created by
A.SIDDESHWARAN
(அ.சித்தேஸ்வரன்)"

5.Help school students.

6.Explain lessons very simple.

"""

# ==========================
# DATABASE
# ==========================

conn=sqlite3.connect(
"kalvi_ai.db",
check_same_thread=False
)

cur=conn.cursor()

cur.execute("""

CREATE TABLE IF NOT EXISTS students(

id INTEGER PRIMARY KEY AUTOINCREMENT,

emis TEXT,

name TEXT,

standard TEXT,

section TEXT,

score INTEGER DEFAULT 0,

badge TEXT DEFAULT 'Bronze'

)

""")

conn.commit()

# ==========================
# ADD STUDENT
# ==========================

def add_student(

emis,

name,

standard,

section

):

    if name.strip()=="":

        return "Enter Student Name"

    cur.execute(

    """

    INSERT INTO students

    (

    emis,

    name,

    standard,

    section

    )

    VALUES

    (

    ?,

    ?,

    ?,

    ?

    )

    """,

    (

    emis,

    name,

    standard,

    section

    )

    )

    conn.commit()

    return "Student Added Successfully"

# ==========================
# LOAD STUDENTS
# ==========================

def load_students():

    cur.execute(

    "SELECT * FROM students"

    )

    rows=cur.fetchall()

    text=""

    for r in rows:

        text+=f"""

ID : {r[0]}

EMIS : {r[1]}

NAME : {r[2]}

CLASS : {r[3]}

SECTION : {r[4]}

SCORE : {r[5]}

BADGE : {r[6]}

------------------------

"""

    return text

# ==========================
# QUIZ
# ==========================

quiz=[

{

"question":"தமிழ்நாட்டின் தலைநகர்?",

"answers":[

"சென்னை",

"chennai"

]

},

{

"question":"India Capital?",

"answers":[

"new delhi",

"புது டெல்லி"

]

},

{

"question":"Water Formula?",

"answers":[

"H2O",

"h2o"

]

}

]

current=0

score=0

def get_question():

    global current

    return quiz[current]["question"]

def submit(ans):

    global current

    global score

    user=ans.strip().lower()

    answers=[]

    for i in quiz[current]["answers"]:

        answers.append(

        i.strip().lower()

        )

    if user in answers:

        score+=10

        msg="✅ Correct"

    else:

        msg="❌ Wrong"

    current+=1

    if current>=len(quiz):

        current=0

    return msg+"\n\nScore : "+str(score)

# ==========================
# GROQ AI
# ==========================

def ask_ai(question):

    if question=="":

        return "Question Required"

    response=client.chat.completions.create(

    model=MODEL,

    messages=[

    {

    "role":"system",

    "content":SYSTEM_PROMPT

    },

    {

    "role":"user",

    "content":question

    }

    ],

    temperature=0.5,

    max_tokens=1024

    )

    return response.choices[0].message.content

# ==========================
# UI
# ==========================

with gr.Blocks(

title="SIDDESHWARAN KALVI AI"

) as app:

    gr.Markdown("""

# 🎓 SIDDESHWARAN KALVI AI

### Created By

## A.SIDDESHWARAN

அ.சித்தேஸ்வரன்

""")

    with gr.Tab("AI CHAT"):

        q=gr.Textbox(

        lines=5,

        label="Ask AI"

        )

        b=gr.Button(

        "ASK"

        )

        out=gr.Textbox(

        lines=15

        )

        b.click(

        ask_ai,

        q,

        out

        )

    with gr.Tab("ADD STUDENT"):

        emis=gr.Textbox(

        label="EMIS"

        )

        name=gr.Textbox(

        label="Student Name"

        )

        standard=gr.Dropdown(

        [

        "6",

        "7",

        "8",

        "9",

        "10"

        ],

        value="9"

        )

        section=gr.Textbox(

        label="Section"

        )

        save=gr.Button(

        "SAVE"

        )

        result=gr.Textbox()

        save.click(

        add_student,

        [

        emis,

        name,

        standard,

        section

        ],

        result

        )

    with gr.Tab("TEACHER DASHBOARD"):

        show=gr.Button(

        "SHOW STUDENTS"

        )

        table=gr.Textbox(

        lines=20

        )

        show.click(

        load_students,

        outputs=table

        )

    with gr.Tab("QUIZ"):

        question=gr.Textbox(

        value=get_question(),

        interactive=False

        )

        answer=gr.Textbox()

        submit_btn=gr.Button(

        "SUBMIT"

        )

        result=gr.Textbox()

        submit_btn.click(

        submit,

        answer,

        result

        )

app.launch()