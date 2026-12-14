-- =========================================================
-- Upgrade v10: "Forgot password" (one-time reset links)
--
-- Only ADDS one table. Existing tables and data are not changed.
-- Only a SHA-256 hash of each link's secret is stored, so a copy of the
-- database cannot be used to reset anyone's password.
--
--   venv\Scripts\python.exe database\run_sql.py database\upgrade_v10.sql
-- =========================================================

USE ats_resume_analyzer_v2;

CREATE TABLE IF NOT EXISTS password_resets (
    reset_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    token_hash CHAR(64) NOT NULL,
    expires_at DATETIME NOT NULL,
    used_at DATETIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY reset_token (token_hash),
    INDEX resets_by_user (user_id, created_at),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);
