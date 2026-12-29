-- Exam Portal: PostgreSQL table structure, without any data.
-- Generated from the SQLAlchemy models in backend/app/models/.
-- The backend creates these tables itself when it starts, so running this file is optional.
-- Run it only on an empty database.

BEGIN;

-- password_reset_otps
CREATE TABLE password_reset_otps (
    id BIGSERIAL NOT NULL,
    email VARCHAR(255) NOT NULL,
    otp_hash VARCHAR(255) NOT NULL,
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    is_used BOOLEAN NOT NULL,
    attempts INTEGER NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    used_at TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id)
);
CREATE INDEX idx_email_expires ON password_reset_otps (email, expires_at);
CREATE INDEX ix_password_reset_otps_email ON password_reset_otps (email);
CREATE INDEX ix_password_reset_otps_id ON password_reset_otps (id);

-- question_categories
CREATE TABLE question_categories (
    id BIGSERIAL NOT NULL,
    name VARCHAR(50) NOT NULL,
    topic VARCHAR(255),
    difficulty VARCHAR(20),
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_question_categories_id ON question_categories (id);

-- roles
CREATE TABLE roles (
    id BIGSERIAL NOT NULL,
    name VARCHAR(50) NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_roles_id ON roles (id);
CREATE UNIQUE INDEX ix_roles_name ON roles (name);

-- signup_otps
CREATE TABLE signup_otps (
    id BIGSERIAL NOT NULL,
    email VARCHAR(255) NOT NULL,
    otp_hash VARCHAR(255) NOT NULL,
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    is_used BOOLEAN NOT NULL,
    attempts INTEGER NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    used_at TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id)
);
CREATE INDEX ix_signup_otps_email ON signup_otps (email);
CREATE INDEX ix_signup_otps_id ON signup_otps (id);

-- users
CREATE TABLE users (
    id BIGSERIAL NOT NULL,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255),
    phone VARCHAR(20),
    roll_number VARCHAR(50),
    college VARCHAR(255),
    is_active BOOLEAN NOT NULL,
    is_verified BOOLEAN NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_users_id ON users (id);

-- activity_logs
CREATE TABLE activity_logs (
    id BIGSERIAL NOT NULL,
    user_id BIGINT,
    action_type VARCHAR(50) NOT NULL,
    entity_type VARCHAR(50),
    entity_id VARCHAR(100),
    description TEXT,
    metadata JSON,
    ip_address VARCHAR(45),
    user_agent TEXT,
    occurred_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_activity_logs_action_type CHECK (action_type IN ('login', 'logout', 'login_success', 'login_failed', 'exam_start', 'exam_started', 'exam_submit', 'exam_submitted', 'exam_auto_submitted', 'question_view', 'answer_save', 'code_draft_saved', 'password_change', 'profile_update', 'exam_create', 'exam_created', 'exam_updated', 'exam_publish', 'exam_published', 'exam_archived', 'question_created', 'question_updated', 'question_deleted', 'result_calculated', 'ranking_generated', 'unauthorized_access', 'permission_denied', 'user_created', 'user_updated', 'user_role_changed', 'user_disabled', 'system')),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX idx_activity_logs_entity ON activity_logs (entity_type, entity_id);
CREATE INDEX idx_activity_logs_user_action ON activity_logs (user_id, action_type);
CREATE INDEX ix_activity_logs_action_type ON activity_logs (action_type);
CREATE INDEX ix_activity_logs_created_at ON activity_logs (created_at);
CREATE INDEX ix_activity_logs_entity_id ON activity_logs (entity_id);
CREATE INDEX ix_activity_logs_entity_type ON activity_logs (entity_type);
CREATE INDEX ix_activity_logs_id ON activity_logs (id);
CREATE INDEX ix_activity_logs_occurred_at ON activity_logs (occurred_at);
CREATE INDEX ix_activity_logs_user_id ON activity_logs (user_id);

-- exams
CREATE TABLE exams (
    id BIGSERIAL NOT NULL,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    created_by BIGINT NOT NULL,
    status VARCHAR(20) NOT NULL,
    scheduled_start TIMESTAMP WITHOUT TIME ZONE,
    scheduled_end TIMESTAMP WITHOUT TIME ZONE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_exams_status CHECK (status IN ('draft', 'published', 'closed')),
    FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_exams_created_by ON exams (created_by);
CREATE INDEX ix_exams_id ON exams (id);

-- login_sessions
CREATE TABLE login_sessions (
    id BIGSERIAL NOT NULL,
    user_id BIGINT NOT NULL,
    session_token_id VARCHAR(255) NOT NULL,
    ip_address VARCHAR(45),
    user_agent TEXT,
    login_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    logout_at TIMESTAMP WITHOUT TIME ZONE,
    is_active BOOLEAN NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX idx_login_sessions_user_active ON login_sessions (user_id, is_active);
CREATE INDEX ix_login_sessions_id ON login_sessions (id);

-- notifications
CREATE TABLE notifications (
    id BIGSERIAL NOT NULL,
    user_id BIGINT NOT NULL,
    title VARCHAR(150) NOT NULL,
    message TEXT NOT NULL,
    notification_type VARCHAR(50) NOT NULL,
    is_read BOOLEAN NOT NULL,
    read_at TIMESTAMP WITHOUT TIME ZONE,
    entity_type VARCHAR(50),
    entity_id VARCHAR(100),
    event_key VARCHAR(120),
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_notifications_type CHECK (notification_type IN ('EXAM_PUBLISHED', 'EXAM_UPCOMING', 'EXAM_AUTO_SUBMITTED', 'RESULT_AVAILABLE', 'RANKING_AVAILABLE', 'SECURITY_ALERT', 'ACCOUNT_UPDATE', 'SYSTEM', 'OTHER')),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX idx_notifications_user_created ON notifications (user_id, created_at);
CREATE INDEX idx_notifications_user_unread_created ON notifications (user_id, is_read, created_at);
CREATE INDEX ix_notifications_created_at ON notifications (created_at);
CREATE UNIQUE INDEX ix_notifications_event_key ON notifications (event_key);
CREATE INDEX ix_notifications_id ON notifications (id);
CREATE INDEX ix_notifications_is_read ON notifications (is_read);
CREATE INDEX ix_notifications_notification_type ON notifications (notification_type);
CREATE INDEX ix_notifications_user_id ON notifications (user_id);

-- questions
CREATE TABLE questions (
    id BIGSERIAL NOT NULL,
    category_id BIGINT NOT NULL,
    question_type VARCHAR(20) NOT NULL,
    question_text TEXT NOT NULL,
    marks NUMERIC(10, 2) NOT NULL,
    created_by BIGINT NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_questions_question_type CHECK (question_type IN ('mcq', 'coding')),
    FOREIGN KEY(category_id) REFERENCES question_categories (id) ON DELETE RESTRICT,
    FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE RESTRICT
);
CREATE INDEX ix_questions_category_id ON questions (category_id);
CREATE INDEX ix_questions_id ON questions (id);

-- security_events
CREATE TABLE security_events (
    id BIGSERIAL NOT NULL,
    user_id BIGINT,
    event_type VARCHAR(60) NOT NULL,
    severity VARCHAR(20) NOT NULL,
    entity_type VARCHAR(50),
    entity_id VARCHAR(100),
    description TEXT,
    ip_address VARCHAR(45),
    user_agent TEXT,
    metadata JSON,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_security_events_severity CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);
CREATE INDEX idx_security_events_entity ON security_events (entity_type, entity_id);
CREATE INDEX idx_security_events_type_severity ON security_events (event_type, severity);
CREATE INDEX idx_security_events_user_type ON security_events (user_id, event_type);
CREATE INDEX ix_security_events_created_at ON security_events (created_at);
CREATE INDEX ix_security_events_entity_id ON security_events (entity_id);
CREATE INDEX ix_security_events_entity_type ON security_events (entity_type);
CREATE INDEX ix_security_events_event_type ON security_events (event_type);
CREATE INDEX ix_security_events_id ON security_events (id);
CREATE INDEX ix_security_events_severity ON security_events (severity);
CREATE INDEX ix_security_events_user_id ON security_events (user_id);

-- user_roles
CREATE TABLE user_roles (
    user_id BIGINT NOT NULL,
    role_id BIGINT NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (user_id, role_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE CASCADE
);
CREATE INDEX ix_user_roles_user_id ON user_roles (user_id);

-- coding_questions
CREATE TABLE coding_questions (
    id BIGSERIAL NOT NULL,
    question_id BIGINT NOT NULL,
    problem_statement TEXT NOT NULL,
    constraints TEXT,
    allowed_languages JSON,
    time_limit_ms INTEGER,
    memory_limit_kb INTEGER,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (question_id),
    FOREIGN KEY(question_id) REFERENCES questions (id) ON DELETE CASCADE
);
CREATE INDEX ix_coding_questions_id ON coding_questions (id);

-- exam_assignments
CREATE TABLE exam_assignments (
    id BIGSERIAL NOT NULL,
    exam_id BIGINT NOT NULL,
    student_id BIGINT NOT NULL,
    assigned_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    scheduled_start TIMESTAMP WITHOUT TIME ZONE,
    scheduled_end TIMESTAMP WITHOUT TIME ZONE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_exam_assignments_exam_student UNIQUE (exam_id, student_id),
    FOREIGN KEY(exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX idx_exam_assignments_exam_student ON exam_assignments (exam_id, student_id);
CREATE INDEX ix_exam_assignments_id ON exam_assignments (id);
CREATE INDEX ix_exam_assignments_student_id ON exam_assignments (student_id);

-- exam_attempts
CREATE TABLE exam_attempts (
    id BIGSERIAL NOT NULL,
    exam_id BIGINT NOT NULL,
    student_id BIGINT NOT NULL,
    started_at TIMESTAMP WITHOUT TIME ZONE,
    submitted_at TIMESTAMP WITHOUT TIME ZONE,
    status VARCHAR(20) NOT NULL,
    remaining_seconds_snapshot INTEGER,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_exam_attempts_status CHECK (status IN ('in_progress', 'submitted', 'auto_submitted')),
    CONSTRAINT uq_exam_attempts_exam_student UNIQUE (exam_id, student_id),
    FOREIGN KEY(exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX idx_exam_attempts_exam_student ON exam_attempts (exam_id, student_id);
CREATE INDEX ix_exam_attempts_id ON exam_attempts (id);

-- exam_questions
CREATE TABLE exam_questions (
    id BIGSERIAL NOT NULL,
    exam_id BIGINT NOT NULL,
    question_id BIGINT NOT NULL,
    question_order INTEGER NOT NULL,
    marks_override NUMERIC(10, 2),
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_exam_questions_exam_question UNIQUE (exam_id, question_id),
    FOREIGN KEY(exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    FOREIGN KEY(question_id) REFERENCES questions (id) ON DELETE RESTRICT
);
CREATE INDEX idx_exam_questions_exam_question ON exam_questions (exam_id, question_id);
CREATE INDEX ix_exam_questions_id ON exam_questions (id);

-- exam_settings
CREATE TABLE exam_settings (
    id BIGSERIAL NOT NULL,
    exam_id BIGINT NOT NULL,
    duration_minutes INTEGER NOT NULL,
    total_marks NUMERIC(10, 2) NOT NULL,
    passing_percentage NUMERIC(5, 2) NOT NULL,
    negative_marking_ratio NUMERIC(5, 2) NOT NULL,
    randomize_questions BOOLEAN NOT NULL,
    randomize_options BOOLEAN NOT NULL,
    camera_required BOOLEAN DEFAULT false NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_exam_settings_passing_percentage CHECK (passing_percentage BETWEEN 0 AND 100),
    CONSTRAINT chk_exam_settings_duration_positive CHECK (duration_minutes > 0),
    UNIQUE (exam_id),
    FOREIGN KEY(exam_id) REFERENCES exams (id) ON DELETE CASCADE
);
CREATE INDEX ix_exam_settings_id ON exam_settings (id);

-- mcq_options
CREATE TABLE mcq_options (
    id BIGSERIAL NOT NULL,
    question_id BIGINT NOT NULL,
    option_text TEXT NOT NULL,
    is_correct BOOLEAN NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(question_id) REFERENCES questions (id) ON DELETE CASCADE
);
CREATE INDEX ix_mcq_options_id ON mcq_options (id);
CREATE INDEX ix_mcq_options_question_id ON mcq_options (question_id);

-- rankings
CREATE TABLE rankings (
    id BIGSERIAL NOT NULL,
    exam_id BIGINT NOT NULL,
    student_id BIGINT NOT NULL,
    rank INTEGER NOT NULL,
    score NUMERIC(10, 2) NOT NULL,
    tie_break_time INTERVAL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_rankings_exam_student UNIQUE (exam_id, student_id),
    FOREIGN KEY(exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX idx_rankings_exam_rank ON rankings (exam_id, rank);
CREATE INDEX ix_rankings_id ON rankings (id);

-- attempt_answers
CREATE TABLE attempt_answers (
    id BIGSERIAL NOT NULL,
    attempt_id BIGINT NOT NULL,
    question_id BIGINT NOT NULL,
    selected_option_id BIGINT,
    is_correct BOOLEAN,
    marks_awarded NUMERIC(10, 2),
    answered_at TIMESTAMP WITHOUT TIME ZONE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_attempt_answers_attempt_question UNIQUE (attempt_id, question_id),
    FOREIGN KEY(attempt_id) REFERENCES exam_attempts (id) ON DELETE CASCADE,
    FOREIGN KEY(question_id) REFERENCES questions (id) ON DELETE RESTRICT,
    FOREIGN KEY(selected_option_id) REFERENCES mcq_options (id) ON DELETE SET NULL
);
CREATE INDEX ix_attempt_answers_attempt_id ON attempt_answers (attempt_id);
CREATE INDEX ix_attempt_answers_id ON attempt_answers (id);
CREATE INDEX ix_attempt_answers_question_id ON attempt_answers (question_id);

-- camera_alerts
CREATE TABLE camera_alerts (
    id BIGSERIAL NOT NULL,
    attempt_id BIGINT NOT NULL,
    kind VARCHAR(20) NOT NULL,
    warning_number INTEGER,
    photo BYTEA,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(attempt_id) REFERENCES exam_attempts (id) ON DELETE CASCADE
);
CREATE INDEX ix_camera_alerts_attempt_id ON camera_alerts (attempt_id);
CREATE INDEX ix_camera_alerts_created_at ON camera_alerts (created_at);
CREATE INDEX ix_camera_alerts_id ON camera_alerts (id);

-- camera_sessions
CREATE TABLE camera_sessions (
    attempt_id BIGINT NOT NULL,
    warnings INTEGER NOT NULL,
    last_warning_at TIMESTAMP WITHOUT TIME ZONE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (attempt_id),
    FOREIGN KEY(attempt_id) REFERENCES exam_attempts (id) ON DELETE CASCADE
);

-- coding_submissions
CREATE TABLE coding_submissions (
    id BIGSERIAL NOT NULL,
    attempt_id BIGINT NOT NULL,
    coding_question_id BIGINT NOT NULL,
    language VARCHAR(50) NOT NULL,
    source_code TEXT NOT NULL,
    status VARCHAR(30) NOT NULL,
    score NUMERIC(10, 2) NOT NULL,
    execution_time_ms INTEGER,
    memory_used_kb INTEGER,
    submitted_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    is_final BOOLEAN NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(attempt_id) REFERENCES exam_attempts (id) ON DELETE CASCADE,
    FOREIGN KEY(coding_question_id) REFERENCES coding_questions (id) ON DELETE RESTRICT
);
CREATE INDEX idx_coding_submissions_attempt_coding_question ON coding_submissions (attempt_id, coding_question_id);
CREATE INDEX ix_coding_submissions_id ON coding_submissions (id);
CREATE INDEX ix_coding_submissions_submitted_at ON coding_submissions (submitted_at);

-- coding_test_cases
CREATE TABLE coding_test_cases (
    id BIGSERIAL NOT NULL,
    coding_question_id BIGINT NOT NULL,
    input TEXT,
    expected_output TEXT NOT NULL,
    is_sample BOOLEAN NOT NULL,
    is_hidden BOOLEAN NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_coding_test_cases_sample_xor_hidden CHECK (is_sample <> is_hidden),
    FOREIGN KEY(coding_question_id) REFERENCES coding_questions (id) ON DELETE CASCADE
);
CREATE INDEX ix_coding_test_cases_coding_question_id ON coding_test_cases (coding_question_id);
CREATE INDEX ix_coding_test_cases_id ON coding_test_cases (id);

-- results
CREATE TABLE results (
    id BIGSERIAL NOT NULL,
    attempt_id BIGINT NOT NULL,
    total_marks_obtained NUMERIC(10, 2) NOT NULL,
    total_marks_possible NUMERIC(10, 2) NOT NULL,
    percentage NUMERIC(5, 2) NOT NULL,
    pass_fail BOOLEAN NOT NULL,
    calculated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(attempt_id) REFERENCES exam_attempts (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_results_attempt_id ON results (attempt_id);
CREATE INDEX ix_results_id ON results (id);

-- tab_switch_logs
CREATE TABLE tab_switch_logs (
    id BIGSERIAL NOT NULL,
    attempt_id BIGINT NOT NULL,
    event_type VARCHAR(20) NOT NULL,
    occurred_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_tab_switch_logs_event_type CHECK (event_type IN ('tab_switch', 'page_refresh', 'window_blur')),
    FOREIGN KEY(attempt_id) REFERENCES exam_attempts (id) ON DELETE CASCADE
);
CREATE INDEX ix_tab_switch_logs_attempt_id ON tab_switch_logs (attempt_id);
CREATE INDEX ix_tab_switch_logs_id ON tab_switch_logs (id);

-- execution_results
CREATE TABLE execution_results (
    id BIGSERIAL NOT NULL,
    submission_id BIGINT NOT NULL,
    test_case_id BIGINT NOT NULL,
    verdict VARCHAR(20) NOT NULL,
    actual_output TEXT,
    execution_time_ms INTEGER,
    memory_used_kb INTEGER,
    error_message TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT chk_execution_results_verdict CHECK (verdict IN ('passed', 'failed', 'compile_error', 'runtime_error', 'tle')),
    FOREIGN KEY(submission_id) REFERENCES coding_submissions (id) ON DELETE CASCADE,
    FOREIGN KEY(test_case_id) REFERENCES coding_test_cases (id) ON DELETE RESTRICT
);
CREATE INDEX ix_execution_results_id ON execution_results (id);
CREATE INDEX ix_execution_results_submission_id ON execution_results (submission_id);

COMMIT;
