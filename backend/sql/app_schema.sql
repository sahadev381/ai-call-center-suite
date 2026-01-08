-- ============================================================
-- Application Database Schema for AI Call Center
-- Stores tickets, leads, appointments, and call logs
-- ============================================================

CREATE DATABASE IF NOT EXISTS callcenter;
USE callcenter;

-- ============================================================
-- Support Tickets Table
-- ============================================================
CREATE TABLE IF NOT EXISTS tickets (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_number VARCHAR(50) UNIQUE NOT NULL,
    caller_id VARCHAR(20) NOT NULL,
    user_id VARCHAR(64) NULL COMMENT 'Username from Radius if existing customer',
    issue VARCHAR(255) NOT NULL,
    description TEXT,
    priority ENUM('low', 'medium', 'high', 'critical') DEFAULT 'medium',
    status ENUM('open', 'in_progress', 'resolved', 'closed') DEFAULT 'open',
    assigned_to VARCHAR(100) NULL,
    resolution TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP NULL,
    INDEX idx_caller_id (caller_id),
    INDEX idx_user_id (user_id),
    INDEX idx_status (status),
    INDEX idx_priority (priority),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ============================================================
-- Leads Table
-- ============================================================
CREATE TABLE IF NOT EXISTS leads (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    email VARCHAR(100) NULL,
    address TEXT,
    city VARCHAR(50),
    interested_plan VARCHAR(50),
    status ENUM('new', 'contacted', 'qualified', 'converted', 'rejected') DEFAULT 'new',
    source VARCHAR(50) DEFAULT 'ai_call' COMMENT 'Source of lead',
    notes TEXT,
    assigned_to VARCHAR(100) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    converted_at TIMESTAMP NULL,
    INDEX idx_phone (phone),
    INDEX idx_status (status),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ============================================================
-- Appointments Table
-- ============================================================
CREATE TABLE IF NOT EXISTS appointments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    caller_id VARCHAR(20) NOT NULL,
    user_id VARCHAR(64) NULL,
    appointment_date DATE NOT NULL,
    time_slot VARCHAR(20) NOT NULL COMMENT 'morning, afternoon, evening',
    purpose VARCHAR(255),
    technician_id INT NULL,
    status ENUM('scheduled', 'confirmed', 'in_progress', 'completed', 'cancelled') DEFAULT 'scheduled',
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    INDEX idx_caller_id (caller_id),
    INDEX idx_user_id (user_id),
    INDEX idx_date (appointment_date),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ============================================================
-- Call Logs Table
-- ============================================================
CREATE TABLE IF NOT EXISTS call_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    channel_id VARCHAR(100) NOT NULL,
    caller_id VARCHAR(20) NOT NULL,
    user_id VARCHAR(64) NULL,
    user_type ENUM('existing', 'new_lead') NOT NULL,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP NULL,
    duration INT NULL COMMENT 'Duration in seconds',
    transcript TEXT,
    ai_actions JSON COMMENT 'JSON array of AI actions taken',
    status VARCHAR(50),
    call_outcome VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_channel_id (channel_id),
    INDEX idx_caller_id (caller_id),
    INDEX idx_user_id (user_id),
    INDEX idx_start_time (start_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ============================================================
-- AI Agent Performance Metrics
-- ============================================================
CREATE TABLE IF NOT EXISTS ai_metrics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    date DATE NOT NULL,
    total_calls INT DEFAULT 0,
    successful_calls INT DEFAULT 0,
    failed_calls INT DEFAULT 0,
    avg_call_duration DECIMAL(10,2),
    tickets_created INT DEFAULT 0,
    leads_generated INT DEFAULT 0,
    appointments_scheduled INT DEFAULT 0,
    customer_satisfaction_score DECIMAL(3,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_date (date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ============================================================
-- System Configuration Table
-- ============================================================
CREATE TABLE IF NOT EXISTS config (
    id INT AUTO_INCREMENT PRIMARY KEY,
    config_key VARCHAR(100) UNIQUE NOT NULL,
    config_value TEXT NOT NULL,
    description TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Insert default configuration
INSERT INTO config (config_key, config_value, description) VALUES
('max_call_duration', '300', 'Maximum call duration in seconds'),
('ai_greeting_enabled', 'true', 'Enable AI greeting'),
('business_hours_start', '09:00', 'Business hours start time'),
('business_hours_end', '18:00', 'Business hours end time'),
('emergency_contact', '+91-1234567890', 'Emergency contact number');

-- ============================================================
-- Sample Data for Testing
-- ============================================================

-- Insert sample ticket
INSERT INTO tickets (ticket_number, caller_id, user_id, issue, description, priority, status) VALUES
('TKT-20260108001', '9876543210', '9876543210', 'Slow Internet', 'Customer complaining about slow speeds during evening hours', 'high', 'open');

-- Insert sample lead
INSERT INTO leads (name, phone, address, interested_plan, status) VALUES
('Priya Sharma', '9123456789', '456 Park Street, Mumbai', 'Premium', 'new');

-- Insert sample appointment
INSERT INTO appointments (caller_id, user_id, appointment_date, time_slot, purpose, status) VALUES
('9876543210', '9876543210', DATE_ADD(CURDATE(), INTERVAL 1 DAY), 'morning', 'Router installation', 'scheduled');

-- ============================================================
-- Useful Stored Procedures
-- ============================================================

DELIMITER //

-- Get today's statistics
CREATE PROCEDURE IF NOT EXISTS get_daily_stats()
BEGIN
    SELECT 
        COUNT(*) as total_calls,
        SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as successful_calls,
        AVG(duration) as avg_duration,
        (SELECT COUNT(*) FROM tickets WHERE DATE(created_at) = CURDATE()) as tickets_today,
        (SELECT COUNT(*) FROM leads WHERE DATE(created_at) = CURDATE()) as leads_today,
        (SELECT COUNT(*) FROM appointments WHERE DATE(created_at) = CURDATE()) as appointments_today
    FROM call_logs
    WHERE DATE(start_time) = CURDATE();
END //

-- Get pending tickets for a user
CREATE PROCEDURE IF NOT EXISTS get_pending_tickets(IN p_user_id VARCHAR(64))
BEGIN
    SELECT * FROM tickets 
    WHERE user_id = p_user_id 
    AND status IN ('open', 'in_progress')
    ORDER BY priority DESC, created_at DESC;
END //

-- Get upcoming appointments
CREATE PROCEDURE IF NOT EXISTS get_upcoming_appointments()
BEGIN
    SELECT 
        a.*,
        COALESCE(u.name, l.name) as customer_name,
        COALESCE(u.address, l.address) as customer_address
    FROM appointments a
    LEFT JOIN (SELECT username, name, address FROM radius.userinfo) u ON a.user_id = u.username
    LEFT JOIN leads l ON a.caller_id = l.phone
    WHERE a.appointment_date >= CURDATE()
    AND a.status IN ('scheduled', 'confirmed')
    ORDER BY a.appointment_date ASC, a.time_slot ASC;
END //

DELIMITER ;

-- ============================================================
-- Views for Quick Access
-- ============================================================

-- Open tickets summary
CREATE OR REPLACE VIEW open_tickets_summary AS
SELECT 
    priority,
    COUNT(*) as count,
    AVG(TIMESTAMPDIFF(HOUR, created_at, NOW())) as avg_age_hours
FROM tickets
WHERE status IN ('open', 'in_progress')
GROUP BY priority;

-- Lead conversion funnel
CREATE OR REPLACE VIEW lead_funnel AS
SELECT 
    status,
    COUNT(*) as count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM leads), 2) as percentage
FROM leads
GROUP BY status
ORDER BY FIELD(status, 'new', 'contacted', 'qualified', 'converted', 'rejected');

-- Daily call volume
CREATE OR REPLACE VIEW daily_call_volume AS
SELECT 
    DATE(start_time) as call_date,
    COUNT(*) as total_calls,
    AVG(duration) as avg_duration,
    SUM(CASE WHEN user_type = 'existing' THEN 1 ELSE 0 END) as existing_customers,
    SUM(CASE WHEN user_type = 'new_lead' THEN 1 ELSE 0 END) as new_leads
FROM call_logs
GROUP BY DATE(start_time)
ORDER BY call_date DESC;
