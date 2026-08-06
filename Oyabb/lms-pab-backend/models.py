from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

# 1. Initialize DB properly
db = SQLAlchemy()

# --- ASSOCIATION TABLES (Many-to-Many) ---

# Table connecting Students <-> Courses
enrollments = db.Table('enrollments',
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
    db.Column('course_id', db.Integer, db.ForeignKey('course.id'), primary_key=True)
)

# Table connecting Users <-> Lessons (for tracking completion)
completed_lessons_table = db.Table('completed_lessons',
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
    db.Column('lesson_id', db.Integer, db.ForeignKey('lesson.id'), primary_key=True)
)

# --- MODELS ---

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255))
    role = db.Column(db.String(20), nullable=False) # 'student' or 'teacher'

    # Profile Fields
    full_name = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    bio = db.Column(db.Text) 
    
    parent_token = db.Column(db.String(20), unique=True, nullable=True)

    # Role-Specific Fields
    student_class = db.Column(db.String(20))     # e.g., "XII IPA 1"
    teaching_subject = db.Column(db.String(50))  # e.g., "Matematika"

    # RELATIONSHIPS
    # 1. Courses a student is taking
    enrolled_courses = db.relationship('Course', secondary=enrollments, backref='students')
    
    # 2. Lessons a student has finished
    completed_lessons = db.relationship('Lesson', secondary=completed_lessons_table, backref='completed_by')
    
    # 3. Courses a teacher owns (One-to-Many)
    courses_taught = db.relationship('Course', backref='instructor', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class TeacherCode(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    is_used = db.Column(db.Boolean, default=False)

class StudentWhitelist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nisn = db.Column(db.String(20), unique=True, nullable=False) # The Key
    full_name = db.Column(db.String(100), nullable=False)        # The Verifier
    is_registered = db.Column(db.Boolean, default=False)         # Prevents double-claiming

class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(200))
    enrollment_code = db.Column(db.String(20), nullable=False, unique=True)
    
    # Foreign Key to Teacher
    instructor_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    # Relationships
    lessons = db.relationship('Lesson', backref='course', cascade="all, delete-orphan")
    assignments = db.relationship('Assignment', backref='course', cascade="all, delete-orphan")

class Lesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    content = db.Column(db.String(200)) 
    lesson_type = db.Column(db.String(20), default='video') 
    
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    
    # Relationships
    questions = db.relationship('Question', backref='lesson', cascade="all, delete-orphan")

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question_text = db.Column(db.String(200), nullable=False)
    question_type = db.Column(db.String(20), default='multiple_choice')
    
    option_a = db.Column(db.String(100))
    option_b = db.Column(db.String(100))
    option_c = db.Column(db.String(100))
    option_d = db.Column(db.String(100))
    
    correct_answer = db.Column(db.String(100), nullable=False)
    lesson_id = db.Column(db.Integer, db.ForeignKey('lesson.id'), nullable=False)

class Assignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    instructions = db.Column(db.Text)
    type = db.Column(db.String(50), default='essay') 
    
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    
    # Relationships
    submissions = db.relationship('Submission', backref='assignment', cascade="all, delete-orphan")
    questions = db.relationship('AssignmentQuestion', backref='assignment', cascade="all, delete-orphan")

class AssignmentQuestion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(db.Integer, db.ForeignKey('assignment.id'), nullable=False)
    
    question_text = db.Column(db.String(500), nullable=False)
    question_type = db.Column(db.String(50), default='multiple_choice')
    
    option_a = db.Column(db.String(200))
    option_b = db.Column(db.String(200))
    option_c = db.Column(db.String(200))
    option_d = db.Column(db.String(200))
    
    correct_answer = db.Column(db.String(200), nullable=False)
    points = db.Column(db.Integer, default=10)

class Submission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text) 
    grade = db.Column(db.String(10), default=None)
    feedback = db.Column(db.Text, default="")
    status = db.Column(db.String(20), default="pending") 
    
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    assignment_id = db.Column(db.Integer, db.ForeignKey('assignment.id'), nullable=False)
    
    # Link to student
    student = db.relationship('User', backref='submissions')

class StudentLedger(db.Model):
    __tablename__ = 'student_ledgers'

    id = db.Column(db.Integer, primary_key=True)
    
    # 🛡️ FIXED: Corrected lowercase singular table relations to match your exact DB schema
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete='CASCADE'), nullable=False)
    
    # Quantitative Metrics (Numbers: 0-100)
    daily_grade = db.Column(db.Integer, default=0)         # Asesmen Formatif (Daily tasks)
    psychomotoric_grade = db.Column(db.Integer, default=0) # Performance / Skills / Practical tasks
    manual_sumatif_override = db.Column(db.Integer, nullable=True) # Manual fallback for exam average
    
    # Qualitative Metrics (Narrative Text strings)
    reflection = db.Column(db.Text, default="")            # Student self-assessment notes
    teacher_notes = db.Column(db.Text, default="")         # Catatan Guru / Capaian Kompetensi

    # Relationships to pull data objects smoothly
    student = db.relationship('User', backref=db.backref('ledger_entries', lazy=True, cascade="all, delete-orphan"))
    course = db.relationship('Course', backref=db.backref('ledger_entries', lazy=True, cascade="all, delete-orphan"))

    def to_json(self, auto_sumatif_grade=0):
        return {
            "id": self.id,
            "student_id": self.student_id,
            "course_id": self.course_id,
            "daily_grade": self.daily_grade,
            "psychomotoric_grade": self.psychomotoric_grade,
            "automated_sumatif": auto_sumatif_grade,
            "manual_sumatif_override": self.manual_sumatif_override,
            # Use override value if present, otherwise fallback to the automatic calculation!
            "final_sumatif_grade": self.manual_sumatif_override if self.manual_sumatif_override is not None else auto_sumatif_grade,
            "reflection": self.reflection,
            "teacher_notes": self.teacher_notes
        }
class Attendance(db.Model):
    __tablename__ = 'attendance_logs'

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete='CASCADE'), nullable=False)
    date = db.Column(db.Date, nullable=False, default=db.func.current_date())
    
    # Status rules: 'hadir', 'sakit', 'izin', 'alpa'
    status = db.Column(db.String(10), nullable=False, default='hadir')

    # Relationships
    student = db.relationship('User', backref=db.backref('attendance_records', lazy=True, cascade="all, delete-orphan"))
    course = db.relationship('Course', backref=db.backref('attendance_records', lazy=True, cascade="all, delete-orphan"))