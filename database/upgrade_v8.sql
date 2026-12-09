-- =========================================================
-- Upgrade v8: AI Career Intelligence Platform
--
-- Only ADDS tables. Existing tables and data are not changed.
-- Reused instead of duplicated: saved_jobs (saved recommendations),
-- applications (tracker), roadmap_items (progress), agent_memory (mentor memory).
--
--   venv\Scripts\python.exe database\run_sql.py database\upgrade_v8.sql
-- =========================================================

USE ats_resume_analyzer_v2;


-- Job postings fetched from legitimate job APIs (Remotive, Adzuna).
-- Public data, shared by all users; refreshed at most every few hours per search.

CREATE TABLE IF NOT EXISTS job_postings (
    posting_id INT AUTO_INCREMENT PRIMARY KEY,
    source VARCHAR(30) NOT NULL,
    external_id VARCHAR(100) NOT NULL,
    search_query VARCHAR(100) NOT NULL,
    title VARCHAR(300) NOT NULL,
    company VARCHAR(200),
    location VARCHAR(200),
    employment_type VARCHAR(60),
    description MEDIUMTEXT,
    url VARCHAR(800),
    published_at VARCHAR(40),
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY source_external (source, external_id),
    KEY search_fetched (search_query, fetched_at)
);


-- Skill demand counted from fetched postings, one row per role search, skill and day.

CREATE TABLE IF NOT EXISTS skill_demand_snapshots (
    snapshot_id INT AUTO_INCREMENT PRIMARY KEY,
    search_query VARCHAR(100) NOT NULL,
    skill VARCHAR(100) NOT NULL,
    postings_with_skill INT NOT NULL,
    postings_total INT NOT NULL,
    sources VARCHAR(100),
    taken_on DATE NOT NULL,
    UNIQUE KEY one_per_day (search_query, skill, taken_on),
    KEY query_day (search_query, taken_on)
);


-- Public GitHub portfolio analysis (by username; no tokens are stored).

CREATE TABLE IF NOT EXISTS github_profiles (
    profile_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    username VARCHAR(100) NOT NULL,
    analysis MEDIUMTEXT,
    fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY one_per_user (user_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);


-- AI interview simulator: one session, many question/answer turns.

CREATE TABLE IF NOT EXISTS interview_sessions (
    session_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    kind VARCHAR(20) NOT NULL,
    company VARCHAR(200),
    role VARCHAR(200),
    jd_result_id INT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    report MEDIUMTEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP NULL,
    KEY user_sessions (user_id, created_at),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS interview_turns (
    turn_id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT NOT NULL,
    turn_no INT NOT NULL,
    category VARCHAR(30),
    question TEXT NOT NULL,
    is_follow_up BOOLEAN DEFAULT 0,
    answer TEXT,
    feedback MEDIUMTEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY one_turn (session_id, turn_no),
    FOREIGN KEY (session_id) REFERENCES interview_sessions(session_id) ON DELETE CASCADE
);
