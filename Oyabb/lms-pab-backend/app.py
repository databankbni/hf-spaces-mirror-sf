import os
import io
import time
import traceback
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity, get_jwt
from werkzeug.utils import secure_filename
from sqlalchemy import func
from datetime import datetime
from sqlalchemy.orm import joinedload
from supabase import create_client, Client
from docx import Document
from openpyxl import load_workbook

# --- IMPORT MODELS ---
from models import db, User, Course, Attendance, Lesson, Question, Assignment, Submission, AssignmentQuestion, TeacherCode, StudentWhitelist, StudentLedger

load_dotenv()

# --- CONFIGURATION (Global) ---
UPLOAD_FOLDER = 'static/files'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'mp4', 'docx'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def create_app():
    app = Flask(__name__)
    
    # Configure App
    app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # Database & Security
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///lms.db')
    app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET', 'super-secret-school-key')

    CORS(app)
    db.init_app(app)
    JWTManager(app)

    return app

app = create_app()

with app.app_context():
    db.create_all()

# ==========================================
#  AUTH ROUTES
# ==========================================

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    role = data.get('role')
    secret_code = data.get('secret_code')

    if not username or not password or not role:
        return jsonify({"error": "Data tidak lengkap"}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Username sudah terdaftar"}), 400

    # --- TEACHER CHECK ---
    if role == 'teacher':
        if secret_code != "PAB-GURU-2026":
            return jsonify({"error": "Kode Guru Salah!"}), 400
        parent_token_generated = None
    else:
        import random
        random_suffix = "".join(str(random.randint(0, 9)) for _ in range(4))
        parent_token_generated = f"PAB-{random_suffix}"
        
    new_user = User(username=username, role=role, parent_token=parent_token_generated)
    new_user.set_password(password)
    
    db.session.add(new_user)
    db.session.commit()

    return jsonify({"message": "Registrasi Berhasil"}), 201

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    user = User.query.filter_by(username=username).first()

    if user and user.check_password(password):
        access_token = create_access_token(
            identity=user.username, 
            additional_claims={'role': user.role} 
        )
        return jsonify(access_token=access_token, role=user.role, user_id=user.id)
    
    return jsonify({"error": "Invalid credentials"}), 401


# ==========================================
#  PROFILE ROUTES
# ==========================================

@app.route('/api/profile', methods=['GET', 'PUT'])
@jwt_required()
def profile():
    current_username = get_jwt_identity()
    user = User.query.filter_by(username=current_username).first()

    if not user:
        return jsonify({"error": "User not found"}), 404

    if request.method == 'GET':
        return jsonify({
            "username": user.username,
            "role": user.role,
            "full_name": user.full_name or "",
            "phone": user.phone or "",
            "bio": user.bio or "",
            "student_class": user.student_class or "",
            "teaching_subject": user.teaching_subject or "",
            "parent_token": user.parent_token or "Belum Diatur"
        })

    if request.method == 'PUT':
        data = request.json
        
        user.full_name = data.get('full_name', user.full_name)
        user.phone = data.get('phone', user.phone)
        user.bio = data.get('bio', user.bio)
        
        if user.role == 'student':
            user.student_class = data.get('student_class', user.student_class)
        elif user.role == 'teacher':
            user.teaching_subject = data.get('teaching_subject', user.teaching_subject)
            
        db.session.commit()
        return jsonify({"message": "Profile updated successfully!"}), 200


# ==========================================
#  PUBLIC ROUTES
# ==========================================

@app.route('/api/courses', methods=['GET'])
def get_courses():
    courses = Course.query.all()
    results = []
    for course in courses:
        results.append({
            "id": course.id,
            "title": course.title,
            "description": course.description,
            "instructor_id": course.instructor_id,
            "enrollment_code": course.enrollment_code
        })
    return jsonify(results)

@app.route('/api/courses/<int:course_id>', methods=['GET'])
@jwt_required(optional=True)
def get_course_detail(course_id):
    start_time = time.time()

    course = db.session.query(Course).options(
        joinedload(Course.lessons).joinedload(Lesson.questions)
    ).filter(Course.id == course_id).first()

    if not course:
        return jsonify({"error": "Course not found"}), 404
    
    lessons_data = []
    for l in course.lessons:
        quiz_data = []
        for q in l.questions:
            quiz_data.append({
                "id": q.id,
                "type": q.question_type,
                "question": q.question_text,
                "options": {"a": q.option_a, "b": q.option_b, "c": q.option_c, "d": q.option_d} if q.question_type == 'multiple_choice' else {},
                "correct": q.correct_answer 
            })
            
        lessons_data.append({
            "id": l.id, 
            "title": l.title, 
            "content": l.content,
            "type": l.lesson_type,
            "quiz": quiz_data 
        })

    return jsonify({
        "id": course.id, 
        "title": course.title, 
        "description": course.description, 
        "enrollment_code": course.enrollment_code,
        "instructor_id": course.instructor_id,
        "lessons": lessons_data
    })

# ==========================================
#  TEACHER ROUTES & DOCUMENT GENERATOR
# ==========================================

@app.route('/api/courses', methods=['POST'])
@jwt_required()
def create_course():
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    data = request.get_json()
    current_username = get_jwt_identity()
    user = User.query.filter_by(username=current_username).first()
    
    new_course = Course(
        title=data['title'],
        description=data['description'],
        enrollment_code=data['enrollment_code'],
        instructor_id=user.id 
    )
    db.session.add(new_course)
    db.session.commit()
    return jsonify({"message": "Course created!"}), 201

# --- SUPABASE CLIENT ---
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SECRET_KEY") 

supabase_storage: Client = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL else None

@app.route('/api/lessons', methods=['POST'])
@jwt_required()
def create_lesson():
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400
    
    file = request.files['file']
    title = request.form.get('title')
    course_id = request.form.get('course_id')

    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({"error": "Invalid file type"}), 400

    filename = secure_filename(file.filename)
    unique_filename = f"{int(datetime.utcnow().timestamp())}_{filename}"

    try:
        file_bytes = file.read()
        
        if not supabase_storage:
            return jsonify({"error": "Supabase credentials missing on server configuration."}), 500

        bucket_name = "lms-files"
        
        supabase_storage.storage.from_(bucket_name).upload(
            path=unique_filename,
            file=file_bytes,
            file_options={"content-type": file.content_type}
        )

        file_url = supabase_storage.storage.from_(bucket_name).get_public_url(unique_filename)

        ext = filename.rsplit('.', 1)[1].lower()
        l_type = 'video' if ext in ['mp4'] else ('image' if ext in ['png', 'jpg', 'jpeg', 'gif'] else 'pdf')

        new_lesson = Lesson(
            title=title,
            content=file_url,
            course_id=course_id,
            lesson_type=l_type
        )
        db.session.add(new_lesson)
        db.session.commit()
        
        return jsonify({"message": "Materi berhasil disimpan permanen ke cloud storage!", "url": file_url}), 201

    except Exception as e:
        db.session.rollback()
        print("SUPABASE ENGINE CRASH LOG:", str(e))
        return jsonify({"error": f"Cloud Storage Crash: {str(e)}"}), 500

@app.route('/api/admin/generate-rapbs-excel', methods=['POST'])
@jwt_required()
def generate_rapbs_excel():
    try:
        current_username = get_jwt_identity()
        user = User.query.filter_by(username=current_username).first()

        # Check role defensively
        claims = get_jwt()
        user_role = claims.get('role') or (user.role if user else None)

        if user_role != 'teacher':
            return jsonify({"error": "Akses khusus pengajar/admin"}), 403

        data = request.get_json() or {}

        if not supabase_storage:
            return jsonify({"error": "Konfigurasi Supabase Storage tidak ditemukan di server."}), 500

        # 🟢 DOWNLOAD TEMPLATE DIRECTLY FROM SUPABASE STORAGE INTO MEMORY
        try:
            template_bytes = supabase_storage.storage.from_("lms-files").download("master_rapbs_template.xlsx")
            template_stream = io.BytesIO(template_bytes)
        except Exception as storage_err:
            print("❌ GAGAL MENGUNDUH TEMPLATE DARI SUPABASE:", str(storage_err))
            return jsonify({"error": "File master_rapbs_template.xlsx tidak ditemukan di bucket Supabase 'lms-files'."}), 500

        # 🟢 LOAD WORKBOOK FROM MEMORY STREAM
        wb = load_workbook(template_stream)

        if 'Format RAPBS' in wb.sheetnames:
            ws_rapbs = wb['Format RAPBS']

            ws_rapbs['E1'] = str(data.get('school_name', 'SMP PAB No 5'))
            ws_rapbs['E2'] = str(data.get('address', 'Jl. Pertahanan Ujung Patumbak'))
            ws_rapbs['E3'] = f"BULAN {data.get('period_start', 'JULI 2026')} S/D {data.get('period_end', 'JUNI 2027')}"

            try:
                ws_rapbs['E6'] = int(data.get('class_1_students', 115))
                ws_rapbs['F6'] = int(data.get('spp_rate', 105000))

                ws_rapbs['E7'] = int(data.get('class_2_students', 156))
                ws_rapbs['F7'] = int(data.get('spp_rate', 105000))

                ws_rapbs['E8'] = int(data.get('class_3_students', 184))
                ws_rapbs['F8'] = int(data.get('spp_rate', 105000))
            except (ValueError, TypeError) as num_err:
                print("⚠️ Warning casting numbers:", num_err)

        # 🟢 SAVE MODIFIED EXCEL BACK TO MEMORY FOR FRONTEND DOWNLOAD
        output_stream = io.BytesIO()
        wb.save(output_stream)
        output_stream.seek(0)

        clean_name = str(data.get('school_name', 'SMP_PAB_5')).replace(' ', '_')
        filename = f"RAPBS_Terisi_{clean_name}.xlsx"

        return send_file(
            output_stream,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=filename
        )

    except Exception as e:
        print("💥 SERVER ERROR IN GENERATE RAPBS:", str(e))
        traceback.print_exc()
        return jsonify({"error": f"Gagal memproses file Excel: {str(e)}"}), 500

@app.route('/api/questions', methods=['POST'])
@jwt_required()
def create_question():
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    data = request.get_json()
    q_type = data.get('type', 'multiple_choice')

    if q_type == 'short_answer':
        new_q = Question(
            question_text=data['question'],
            question_type='short_answer',
            correct_answer=data['correct'],
            lesson_id=data['lesson_id']
        )
    else:
        new_q = Question(
            question_text=data['question'],
            question_type='multiple_choice',
            option_a=data['a'],
            option_b=data['b'],
            option_c=data['c'],
            correct_answer=data['correct'],
            lesson_id=data['lesson_id']
        )
    
    db.session.add(new_q)
    db.session.commit()
    return jsonify({"message": "Question added!"}), 201

@app.route('/api/teacher/global-stats', methods=['GET'])
@jwt_required()
def get_teacher_global_stats():
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    current_username = get_jwt_identity()
    teacher = User.query.filter_by(username=current_username).first()
    
    if not teacher:
        return jsonify({"error": "Teacher account not found"}), 404

    teacher_courses = Course.query.filter_by(instructor_id=teacher.id).all()
    unique_student_ids = set()
    course_ids = []
    
    for course in teacher_courses:
        course_ids.append(course.id)
        for student in course.students:
            unique_student_ids.add(student.id)
            
    total_students = len(unique_student_ids)

    pending_submissions = 0
    if course_ids:
        assignments = Assignment.query.filter(Assignment.course_id.in_(course_ids)).all()
        assign_ids = [a.id for a in assignments]
        
        if assign_ids:
            pending_submissions = Submission.query.filter(
                Submission.assignment_id.in_(assign_ids),
                Submission.status == 'submitted'
            ).count()

    return jsonify({
        "total_students": total_students,
        "pending_submissions": pending_submissions
    }), 200

@app.route('/api/teacher/my-courses', methods=['GET'])
@jwt_required()
def get_teacher_courses():
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403
        
    current_username = get_jwt_identity()
    user = User.query.filter_by(username=current_username).first()
    
    my_courses = Course.query.filter_by(instructor_id=user.id).all()
    
    results = []
    for c in my_courses:
        results.append({
            "id": c.id, 
            "title": c.title,
            "description": c.description
        })
    return jsonify(results)

@app.route('/api/courses/<int:id>/attendance-analytics', methods=['GET'])
@jwt_required()
def get_attendance_analytics(id):
    username = get_jwt_identity()
    current_user = User.query.filter_by(username=username).first()
    course = Course.query.get_or_404(id)

    if current_user.role == 'teacher':
        if course.instructor_id != current_user.id:
            return jsonify({"error": "Unauthorized Access"}), 403
        students_to_process = course.students
    elif current_user.role == 'student':
        if course not in current_user.enrolled_courses:
            return jsonify({"error": "You are not enrolled in this course!"}), 403
        students_to_process = [current_user]
    else:
        return jsonify({"error": "Invalid Role"}), 403

    analytics_data = []

    for student in students_to_process:
        records = Attendance.query.filter_by(
            student_id=student.id, 
            course_id=course.id
        ).order_by(Attendance.date.asc()).all()
        
        hadir = sum(1 for r in records if r.status == 'hadir')
        sakit = sum(1 for r in records if r.status == 'sakit')
        izin = sum(1 for r in records if r.status == 'izin')
        alpa = sum(1 for r in records if r.status == 'alpa')
        
        total_days = len(records)
        overall_rate = round((hadir / total_days) * 100) if total_days > 0 else 100

        daily_history = []
        running_present_count = 0
        
        for idx, r in enumerate(records):
            if r.status == 'hadir':
                running_present_count += 1
            
            day_number = idx + 1
            running_rate = round((running_present_count / day_number) * 100)
            formatted_label = r.date.strftime('%d %b')
            
            daily_history.append({
                "name": formatted_label,
                "rate": running_rate,
                "status": r.status.upper()
            })

        if not daily_history:
            daily_history = [{"name": "Joined", "rate": 100, "status": "HADIR"}]

        analytics_data.append({
            "id": student.id,
            "name": student.username.upper(),
            "attendanceRate": overall_rate,
            "hadir": hadir,
            "sakit": sakit,
            "izin": izin,
            "alpa": alpa,
            "dailyHistory": daily_history
        })

    return jsonify(analytics_data), 200

@app.route('/api/courses/<int:id>/attendance-submit', methods=['POST'])
@jwt_required()
def submit_daily_attendance(id):
    username = get_jwt_identity()
    teacher = User.query.filter_by(username=username).first()
    course = Course.query.get_or_404(id)

    if course.instructor_id != teacher.id:
        return jsonify({"error": "Unauthorized Access"}), 403

    data = request.json
    if not data or not isinstance(data, list):
        return jsonify({"error": "Invalid payload format"}), 400

    try:
        for record in data:
            s_id = record.get('student_id')
            status_val = record.get('status', 'hadir')
            date_str = record.get('date')
            
            if date_str:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            else:
                target_date = datetime.today().date()

            existing = Attendance.query.filter_by(
                student_id=s_id, 
                course_id=course.id, 
                date=target_date
            ).first()

            if existing:
                existing.status = status_val
            else:
                new_log = Attendance(
                    student_id=s_id,
                    course_id=course.id,
                    date=target_date,
                    status=status_val
                )
                db.session.add(new_log)

        db.session.commit()
        return jsonify({"message": "Absensi berhasil disimpan!"}), 200
        
    except Exception as e:
        db.session.rollback()
        print("CRITICAL ATTENDANCE ERROR:", str(e))
        return jsonify({"error": str(e)}), 500

@app.route('/api/courses/<int:course_id>', methods=['DELETE'])
@jwt_required()
def delete_course(course_id):
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    current_username = get_jwt_identity()
    user = User.query.filter_by(username=current_username).first()
    course = Course.query.get_or_404(course_id)

    if course.instructor_id != user.id:
        return jsonify({"error": "You do not own this course!"}), 403
    
    db.session.delete(course)
    db.session.commit()
    return jsonify({"message": "Course deleted successfully"})

@app.route('/api/courses/<int:course_id>/students', methods=['GET'])
@jwt_required()
def get_course_students(course_id):
    username = get_jwt_identity()
    teacher = User.query.filter_by(username=username).first()
    course = Course.query.get_or_404(course_id)

    if course.instructor_id != teacher.id:
        return jsonify({"error": "Unauthorized"}), 403

    course_assignments = Assignment.query.filter_by(course_id=course.id).all()
    total_assignments = len(course_assignments)
    assignment_ids = [a.id for a in course_assignments]

    student_list = []
    for student in course.students:
        submissions = Submission.query.filter(
            Submission.assignment_id.in_(assignment_ids),
            Submission.student_id == student.id
        ).all()
        
        submitted_count = len(submissions)
        total_score = 0
        graded_count = 0
        for sub in submissions:
            if sub.grade and sub.grade.isdigit():
                total_score += int(sub.grade)
                graded_count += 1
        
        average = 0
        if graded_count > 0:
            average = round(total_score / graded_count, 1)

        student_list.append({
            "id": student.id,
            "username": student.username,
            "submitted_count": submitted_count,
            "total_assignments": total_assignments,
            "average_grade": average
        })
    
    return jsonify(student_list)

@app.route('/api/lessons/<int:lesson_id>', methods=['DELETE'])
@jwt_required()
def delete_lesson(lesson_id):
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    lesson = Lesson.query.get_or_404(lesson_id)
    
    try:
        if "lms-files/" in lesson.content:
            filename_cloud = lesson.content.split("/lms-files/")[-1]
            supabase_storage.storage.from_("lms-files").remove([filename_cloud])
    except Exception as e:
        print(f"Skipping Supabase object deletion trace link: {e}")

    db.session.delete(lesson)
    db.session.commit()
    
    return jsonify({"message": "Materi berhasil dihapus selamanya!"}), 200

@app.route('/api/courses/<int:course_id>/ledger', methods=['GET'])
@jwt_required()
def get_course_ledger(course_id):
    username = get_jwt_identity()
    teacher = User.query.filter_by(username=username).first()
    course = Course.query.get_or_404(course_id)

    if course.instructor_id != teacher.id:
        return jsonify({"error": "Unauthorized Access"}), 403

    students = db.session.query(User).join(Course.students).options(
        joinedload(User.submissions)
    ).filter(
        Course.id == course_id,
        User.role == 'student'
    ).all()

    ledger_data = []
    course_assignments = Assignment.query.filter_by(course_id=course.id).all()
    assign_ids = [a.id for a in course_assignments] if course_assignments else []

    for student in students:  
        auto_sumatif_avg = 0
        if assign_ids:
            submissions = [s for s in student.submissions if s.assignment_id in assign_ids and s.status == 'graded']
            total_score = sum(int(sub.grade) for sub in submissions if sub.grade and str(sub.grade).isdigit())
            graded_count = len(submissions)
            if graded_count > 0:
                auto_sumatif_avg = round(total_score / graded_count)

        ledger_row = StudentLedger.query.filter_by(student_id=student.id, course_id=course.id).first()
        if not ledger_row:
            ledger_row = StudentLedger(student_id=student.id, course_id=course.id)
            db.session.add(ledger_row)
            try:
                db.session.flush()
            except Exception:
                db.session.rollback()
                continue

        ledger_data.append({
            "id": ledger_row.id,
            "student_id": student.id,
            "student_name": student.username,
            "course_id": course.id,
            "daily_grade": ledger_row.daily_grade or 0,
            "psychomotoric_grade": ledger_row.psychomotoric_grade or 0,
            "automated_sumatif": auto_sumatif_avg,
            "manual_sumatif_override": ledger_row.manual_sumatif_override,
            "final_sumatif_grade": ledger_row.manual_sumatif_override if ledger_row.manual_sumatif_override is not None else auto_sumatif_avg,
            "reflection": ledger_row.reflection or "",
            "teacher_notes": ledger_row.teacher_notes or ""
        })

    return jsonify(ledger_data), 200

@app.route('/api/courses/<int:course_id>/ledger', methods=['POST'])
@jwt_required()
def save_course_ledger(course_id):
    username = get_jwt_identity()
    teacher = User.query.filter_by(username=username).first()
    course = Course.query.get_or_404(course_id)

    if course.instructor_id != teacher.id:
        return jsonify({"error": "Unauthorized Access"}), 403

    data = request.get_json()
    if not isinstance(data, list):
        return jsonify({"error": "Invalid data format"}), 400

    for row in data:
        student_id = row.get('student_id')
        ledger_row = StudentLedger.query.filter_by(student_id=student_id, course_id=course.id).first()
        
        if ledger_row:
            ledger_row.daily_grade = int(row.get('daily_grade', 0))
            ledger_row.psychomotoric_grade = int(row.get('psychomotoric_grade', 0))
            
            override_val = row.get('manual_sumatif_override')
            if override_val == "" or override_val is None:
                ledger_row.manual_sumatif_override = None
            else:
                ledger_row.manual_sumatif_override = int(override_val)
                
            ledger_row.reflection = row.get('reflection', '')
            ledger_row.teacher_notes = row.get('teacher_notes', '')

    db.session.commit()
    return jsonify({"message": "Ledger synced successfully"}), 200

# ==========================================
#  STUDENT FEATURES
# ==========================================

@app.route('/api/enroll', methods=['POST'])
@jwt_required()
def enroll_course():
    username = get_jwt_identity()
    user = User.query.filter_by(username=username).first()
    
    data = request.get_json()
    course_id = data.get('course_id')
    code_attempt = data.get('enrollment_code')

    course = Course.query.get(course_id)

    if not course:
        return jsonify({"error": "Course not found"}), 404
        
    if course.enrollment_code != code_attempt:
        return jsonify({"error": "Invalid Class Code!"}), 403

    if course not in user.enrolled_courses:
        user.enrolled_courses.append(course)
        db.session.commit()
    
    return jsonify({"message": "Enrolled successfully!"})

@app.route('/api/my-courses', methods=['GET'])
@jwt_required()
def get_my_courses():
    username = get_jwt_identity()
    user = User.query.filter_by(username=username).first()
    
    if not user:
        return jsonify({"error": "User not found"}), 404
    
    results = []
    for course in user.enrolled_courses:
        ledger_row = StudentLedger.query.filter_by(student_id=user.id, course_id=course.id).first()

        auto_sumatif_avg = 0
        course_assignments = Assignment.query.filter_by(course_id=course.id).all()
        
        if course_assignments:
            assign_ids = [a.id for a in course_assignments]
            
            if assign_ids:
                submissions = Submission.query.filter(
                    Submission.assignment_id.in_(assign_ids),
                    Submission.student_id == user.id,
                    Submission.status == 'graded'
                ).all()
                
                total_score = 0
                graded_count = 0
                for sub in submissions:
                    if sub.grade and str(sub.grade).isdigit():
                        total_score += int(sub.grade)
                        graded_count += 1
                
                if graded_count > 0:
                    auto_sumatif_avg = round(total_score / graded_count)

        ledger_data = {
            "id": ledger_row.id if ledger_row else None,
            "student_id": user.id,
            "course_id": course.id,
            "daily_grade": ledger_row.daily_grade if ledger_row else 0,
            "psychomotoric_grade": ledger_row.psychomotoric_grade if ledger_row else 0,
            "automated_sumatif": auto_sumatif_avg,
            "manual_sumatif_override": ledger_row.manual_sumatif_override if ledger_row else None,
            "final_sumatif_grade": ledger_row.manual_sumatif_override if (ledger_row and ledger_row.manual_sumatif_override is not None) else auto_sumatif_avg,
            "reflection": ledger_row.reflection if ledger_row else "",
            "teacher_notes": ledger_row.teacher_notes if ledger_row else ""
        }

        results.append({
            "id": course.id,
            "title": course.title,
            "description": course.description,
            "ledger": ledger_data 
        })
        
    return jsonify(results), 200

@app.route('/api/lessons/complete', methods=['POST'])
@jwt_required()
def toggle_lesson_completion():
    username = get_jwt_identity()
    user = User.query.filter_by(username=username).first()
    
    data = request.get_json()
    lesson_id = data.get('lesson_id')
    lesson = Lesson.query.get(lesson_id)

    if not lesson:
        return jsonify({"error": "Lesson not found"}), 404

    if lesson in user.completed_lessons:
        user.completed_lessons.remove(lesson)
        message = "Marked as Incomplete"
    else:
        user.completed_lessons.append(lesson)
        message = "Marked as Complete"
        
    db.session.commit()
    return jsonify({"message": message, "status": "updated"})

# ==========================================
#  ASSIGNMENT SYSTEM
# ==========================================

@app.route('/api/assignments', methods=['POST'])
@jwt_required()
def create_assignment():
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403
    
    data = request.get_json()
    
    new_assign = Assignment(
        title=data['title'],
        instructions=data.get('instructions', ''),
        course_id=data['course_id'],
        type=data.get('type', 'essay')
    )
    db.session.add(new_assign)
    db.session.flush()

    if new_assign.type == 'quiz' and 'questions' in data:
        for q in data['questions']:
            new_q = AssignmentQuestion(
                assignment_id=new_assign.id,
                question_text=q['question_text'],
                question_type=q['question_type'],
                option_a=q.get('option_a'),
                option_b=q.get('option_b'),
                option_c=q.get('option_c'),
                option_d=q.get('option_d'),
                correct_answer=q['correct_answer'],
                points=q.get('points', 10)
            )
            db.session.add(new_q)

    db.session.commit()
    return jsonify({"message": "Assignment created!", "id": new_assign.id}), 201

@app.route('/api/assignments/<int:assignment_id>', methods=['PUT', 'DELETE'])
@jwt_required()
def update_or_delete_assignment(assignment_id):
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    assign = Assignment.query.get_or_404(assignment_id)
    
    if request.method == 'DELETE':
        db.session.delete(assign)
        db.session.commit()
        return jsonify({"message": "Assignment deleted successfully!"})

    if request.method == 'PUT':
        data = request.get_json()
        
        assign.title = data.get('title', assign.title)
        assign.instructions = data.get('instructions', assign.instructions)
        
        if assign.type == 'quiz' and 'questions' in data:
            incoming_questions = data['questions']
            incoming_ids = [q.get('id') for q in incoming_questions if q.get('id')]
            
            for old_q in list(assign.questions):
                if old_q.id not in incoming_ids:
                    db.session.delete(old_q)
            
            for q_data in incoming_questions:
                q_id = q_data.get('id')
                
                if q_id:
                    existing_q = next((q for q in assign.questions if q.id == q_id), None)
                    if existing_q:
                        existing_q.question_text = q_data['question_text']
                        existing_q.question_type = q_data['question_type']
                        existing_q.option_a = q_data.get('option_a')
                        existing_q.option_b = q_data.get('option_b')
                        existing_q.option_c = q_data.get('option_c')
                        existing_q.option_d = q_data.get('option_d')
                        existing_q.correct_answer = q_data['correct_answer']
                        existing_q.points = q_data.get('points', 10)
                else:
                    new_q = AssignmentQuestion(
                        assignment_id=assign.id,
                        question_text=q_data['question_text'],
                        question_type=q_data['question_type'],
                        option_a=q_data.get('option_a'),
                        option_b=q_data.get('option_b'),
                        option_c=q_data.get('option_c'),
                        option_d=q_data.get('option_d'),
                        correct_answer=q_data['correct_answer'],
                        points=q_data.get('points', 10)
                    )
                    db.session.add(new_q)

        db.session.commit()
        return jsonify({"message": "Assignment updated successfully!"}), 200

@app.route('/api/courses/<int:id>/assignments/import-docx', methods=['POST'])
@jwt_required()
def import_assignments_from_docx(id):
    username = get_jwt_identity()
    teacher = User.query.filter_by(username=username).first()
    course = Course.query.get_or_404(id)

    if course.instructor_id != teacher.id:
        return jsonify({"error": "Unauthorized Access"}), 403

    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files['file']
    title = request.form.get('title', 'Imported Quiz from Word')

    if not file.filename.endswith('.docx'):
        return jsonify({"error": "Only standard .docx Word files are supported"}), 400

    try:
        doc_stream = io.BytesIO(file.read())
        doc = Document(doc_stream)
        
        parsed_questions = []
        current_q = None

        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue

            if text[0].isdigit() and ('.' in text[:4] or ')' in text[:4]):
                if current_q:
                    parsed_questions.append(current_q)
                
                clean_text = text.split('.', 1)[-1].split(')', 1)[-1].strip()
                current_q = {
                    "question_text": clean_text,
                    "question_type": "multiple_choice",
                    "option_a": "", "option_b": "", "option_c": "", "option_d": "",
                    "correct_answer": "a",
                    "points": 10
                }
            
            elif current_q and text.lower().startswith('a)'):
                current_q["option_a"] = text[2:].strip()
            elif current_q and text.lower().startswith('b)'):
                current_q["option_b"] = text[2:].strip()
            elif current_q and text.lower().startswith('c)'):
                current_q["option_c"] = text[2:].strip()
            elif current_q and text.lower().startswith('d)'):
                current_q["option_d"] = text[2:].strip()
                
            elif current_q and (text.lower().startswith('kunci:') or text.lower().startswith('answer:')):
                key_letter = text.split(':', 1)[-1].strip().lower()
                current_q["correct_answer"] = key_letter if key_letter in ['a', 'b', 'c', 'd'] else 'a'

        if current_q:
            parsed_questions.append(current_q)

        if not parsed_questions:
            return jsonify({"error": "Failed to parse questions. Check document formatting layout patterns."}), 400

        new_assignment = Assignment(
            title=title,
            course_id=course.id,
            type='quiz',
            instructions='Quiz imported from text document framework.'
        )
        db.session.add(new_assignment)
        db.session.flush()

        for q in parsed_questions:
            new_question = AssignmentQuestion(
                assignment_id=new_assignment.id,
                question_text=q["question_text"],
                question_type="multiple_choice",
                option_a=q["option_a"],
                option_b=q["option_b"],
                option_c=q["option_c"],
                option_d=q["option_d"],
                correct_answer=q["correct_answer"],
                points=q["points"]
            )
            db.session.add(new_question)

        db.session.commit()
        return jsonify({"message": f"Berhasil mengimpor {len(parsed_questions)} soal ke dalam kuis!"}), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500

@app.route('/api/courses/<int:course_id>/assignments', methods=['GET'])
@jwt_required()
def get_assignments(course_id):
    course = Course.query.get_or_404(course_id)
    current_user_name = get_jwt_identity()
    user = User.query.filter_by(username=current_user_name).first()
    
    assignments_data = []
    for a in course.assignments:
        submission = Submission.query.filter_by(assignment_id=a.id, student_id=user.id).first()
        
        questions_data = []
        if a.type == 'quiz':
            for q in a.questions:
                questions_data.append({
                    "id": q.id,
                    "text": q.question_text,
                    "type": q.question_type,
                    "options": [q.option_a, q.option_b, q.option_c, q.option_d] if q.question_type == 'multiple_choice' else [],
                    "points": q.points
                })

        assignments_data.append({
            "id": a.id,
            "title": a.title,
            "type": a.type,
            "instructions": a.instructions,
            "questions": questions_data,
            "status": submission.status if submission else "pending",
            "grade": submission.grade if submission else None,
            "feedback": submission.feedback if submission else None
        })
        
    return jsonify(assignments_data)

@app.route('/api/assignments/<int:assignment_id>/submit', methods=['POST'])
@jwt_required()
def submit_assignment(assignment_id):
    username = get_jwt_identity()
    user = User.query.filter_by(username=username).first()
    assign = Assignment.query.get_or_404(assignment_id)
    
    if Submission.query.filter_by(assignment_id=assignment_id, student_id=user.id).first():
        return jsonify({"error": "Already submitted!"}), 400

    final_grade = None
    status = 'submitted'
    
    if request.is_json:
        data = request.get_json()
        content_to_save = data.get('content', '')
    else:
        data = request.form
        content_to_save = data.get('content', '')

    if assign.type == 'quiz':
        import json
        answers_raw = data.get('answers', '{}')
        student_answers = json.loads(answers_raw) if isinstance(answers_raw, str) else answers_raw
        
        total_points = 0
        earned_points = 0
        
        for q in assign.questions:
            total_points += q.points
            student_ans = student_answers.get(str(q.id), "").strip().lower()
            correct_ans = q.correct_answer.strip().lower()
            
            if student_ans == correct_ans:
                earned_points += q.points
        
        if total_points > 0:
            final_grade = str(int((earned_points / total_points) * 100))
        else:
            final_grade = "0"
            
        status = 'graded'
        content_to_save = "Quiz Submission"

    elif 'file' in request.files:
        file = request.files['file']
        if file and file.filename != '' and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            unique_filename = f"student_{int(datetime.utcnow().timestamp())}_{filename}"
            
            try:
                if not supabase_storage:
                    return jsonify({"error": "Supabase credentials missing on server."}), 500
                
                file_bytes = file.read()
                bucket_name = "lms-files"
                
                supabase_storage.storage.from_(bucket_name).upload(
                    path=unique_filename,
                    file=file_bytes,
                    file_options={"content-type": file.content_type}
                )
                
                file_url = supabase_storage.storage.from_(bucket_name).get_public_url(unique_filename)
                content_to_save = file_url
                
            except Exception as e:
                print("SUPABASE STUDENT UPLOAD CRASH:", str(e))
                return jsonify({"error": f"Gagal mengunggah file ke cloud: {str(e)}"}), 500

    new_sub = Submission(
        content=content_to_save,
        student_id=user.id,
        assignment_id=assignment_id,
        grade=final_grade,
        status=status
    )
    db.session.add(new_sub)
    db.session.commit()
    
    return jsonify({"message": "Submitted!", "grade": final_grade})

@app.route('/api/assignments/<int:assignment_id>/submissions', methods=['GET'])
@jwt_required()
def get_submissions(assignment_id):
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    submissions = Submission.query.filter_by(assignment_id=assignment_id).all()
    results = []
    for sub in submissions:
        results.append({
            "id": sub.id,
            "student": sub.student.username,
            "content": sub.content,
            "grade": sub.grade,
            "status": sub.status
        })
    return jsonify(results)

@app.route('/api/submissions/<int:sub_id>/grade', methods=['POST'])
@jwt_required()
def grade_submission(sub_id):
    claims = get_jwt()
    if claims['role'] != 'teacher':
        return jsonify({"error": "Unauthorized"}), 403

    sub = Submission.query.get_or_404(sub_id)
    data = request.get_json()
    
    sub.grade = data['grade']
    sub.feedback = data.get('feedback', '')
    sub.status = 'graded'
    
    db.session.commit()
    return jsonify({"message": "Graded successfully!"})

# ==========================================
#  PARENT PORTAL PUBLIC SNAPSHOT API
# ==========================================

@app.route('/api/parent/snapshot/<string:token>', methods=['GET'])
def get_parent_student_snapshot(token):
    if not token or len(token.strip()) < 4:
        return jsonify({"error": "Format kode akses tidak valid"}), 400

    student = User.query.filter_by(parent_token=token.strip(), role='student').first()
    if not student:
        return jsonify({"error": "Kode akses salah atau tidak terdaftar"}), 404

    results = []
    for course in student.enrolled_courses:
        ledger_row = StudentLedger.query.filter_by(student_id=student.id, course_id=course.id).first()
        
        auto_sumatif_avg = 0
        course_assignments = Assignment.query.filter_by(course_id=course.id).all()
        
        if course_assignments:
            assign_ids = [a.id for a in course_assignments]
            if assign_ids:
                submissions = Submission.query.filter(
                    Submission.assignment_id.in_(assign_ids),
                    Submission.student_id == student.id,
                    Submission.status == 'graded'
                ).all()
                
                total_score = sum(int(sub.grade) for sub in submissions if sub.grade and str(sub.grade).isdigit())
                graded_count = len(submissions)
                if graded_count > 0:
                    auto_sumatif_avg = round(total_score / graded_count)

        results.append({
            "course_title": course.title,
            "daily_grade": ledger_row.daily_grade if ledger_row else 0,
            "psychomotoric_grade": ledger_row.psychomotoric_grade if ledger_row else 0,
            "final_sumatif_grade": ledger_row.manual_sumatif_override if (ledger_row and ledger_row.manual_sumatif_override is not None) else auto_sumatif_avg,
            "teacher_notes": ledger_row.teacher_notes if ledger_row else ""
        })

    attendance_records = Attendance.query.filter_by(student_id=student.id).order_by(Attendance.date.asc()).all()
    
    hadir = sum(1 for r in attendance_records if r.status == 'hadir')
    sakit = sum(1 for r in attendance_records if r.status == 'sakit')
    izin = sum(1 for r in attendance_records if r.status == 'izin')
    alpa = sum(1 for r in attendance_records if r.status == 'alpa')
    
    total_days = len(attendance_records)
    overall_attendance_rate = round((hadir / total_days) * 100) if total_days > 0 else 100

    daily_history = []
    running_present_count = 0
    for idx, r in enumerate(attendance_records):
        if r.status == 'hadir':
            running_present_count += 1
        day_number = idx + 1
        running_rate = round((running_present_count / day_number) * 100)
        
        daily_history.append({
            "name": r.date.strftime('%d %b'),
            "rate": running_rate,
            "status": r.status.upper()
        })

    if not daily_history:
        daily_history = [{"name": "Mulai", "rate": 100, "status": "HADIR"}]

    return jsonify({
        "student_name": student.username.upper(),
        "student_class": student.student_class or "Belum Diatur",
        "attendance_rate": overall_attendance_rate,
        "hadir": hadir,
        "sakit": sakit,
        "izin": izin,
        "alpa": alpa,
        "academic_ledger": results,
        "daily_history": daily_history
    }), 200

if __name__ == '__main__':
    app.run(debug=True, port=5000)