-- =========================================================
-- Upgrade v9: Resume Builder (create a resume from scratch)
--
-- Only ADDS one table. Existing tables and data are not changed.
-- A draft keeps the form fields while the user works on it.
-- A finished resume is still saved as a normal row in resume_versions,
-- so Job Match, comparison and every other tool keep working unchanged.
--
--   venv\Scripts\python.exe database\run_sql.py database\upgrade_v9.sql
-- =========================================================

USE ats_resume_analyzer_v2;

CREATE TABLE IF NOT EXISTS resume_drafts (
    draft_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    title VARCHAR(100) NOT NULL,
    data JSON NOT NULL,
    template VARCHAR(20) NOT NULL DEFAULT 'modern',
    version_id INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX drafts_by_user (user_id, updated_at),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (version_id) REFERENCES resume_versions(version_id) ON DELETE SET NULL
);
