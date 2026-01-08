-- ============================================================
-- Radius Database Schema for ISP
-- Standard FreeRADIUS schema with custom extensions
-- ============================================================

-- Create database
CREATE DATABASE IF NOT EXISTS radius;
USE radius;

-- ============================================================
-- Standard FreeRADIUS Tables
-- ============================================================

-- User authentication table
CREATE TABLE IF NOT EXISTS radcheck (
    id INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
    username VARCHAR(64) NOT NULL DEFAULT '',
    attribute VARCHAR(64) NOT NULL DEFAULT '',
    op CHAR(2) NOT NULL DEFAULT '==',
    value VARCHAR(253) NOT NULL DEFAULT '',
    PRIMARY KEY (id),
    KEY username (username(32))
);

-- User reply attributes table
CREATE TABLE IF NOT EXISTS radreply (
    id INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
    username VARCHAR(64) NOT NULL DEFAULT '',
    attribute VARCHAR(64) NOT NULL DEFAULT '',
    op CHAR(2) NOT NULL DEFAULT '=',
    value VARCHAR(253) NOT NULL DEFAULT '',
    PRIMARY KEY (id),
    KEY username (username(32))
);

-- Group check attributes table
CREATE TABLE IF NOT EXISTS radgroupcheck (
    id INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
    groupname VARCHAR(64) NOT NULL DEFAULT '',
    attribute VARCHAR(64) NOT NULL DEFAULT '',
    op CHAR(2) NOT NULL DEFAULT '==',
    value VARCHAR(253) NOT NULL DEFAULT '',
    PRIMARY KEY (id),
    KEY groupname (groupname(32))
);

-- Group reply attributes table
CREATE TABLE IF NOT EXISTS radgroupreply (
    id INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
    groupname VARCHAR(64) NOT NULL DEFAULT '',
    attribute VARCHAR(64) NOT NULL DEFAULT '',
    op CHAR(2) NOT NULL DEFAULT '=',
    value VARCHAR(253) NOT NULL DEFAULT '',
    PRIMARY KEY (id),
    KEY groupname (groupname(32))
);

-- User to group mapping table
CREATE TABLE IF NOT EXISTS radusergroup (
    username VARCHAR(64) NOT NULL DEFAULT '',
    groupname VARCHAR(64) NOT NULL DEFAULT '',
    priority INT(11) NOT NULL DEFAULT '1',
    KEY username (username(32))
);

-- Accounting table
CREATE TABLE IF NOT EXISTS radacct (
    radacctid BIGINT(21) NOT NULL AUTO_INCREMENT,
    acctsessionid VARCHAR(64) NOT NULL DEFAULT '',
    acctuniqueid VARCHAR(32) NOT NULL DEFAULT '',
    username VARCHAR(64) NOT NULL DEFAULT '',
    groupname VARCHAR(64) NOT NULL DEFAULT '',
    realm VARCHAR(64) DEFAULT '',
    nasipaddress VARCHAR(15) NOT NULL DEFAULT '',
    nasportid VARCHAR(15) DEFAULT NULL,
    nasporttype VARCHAR(32) DEFAULT NULL,
    acctstarttime DATETIME NULL DEFAULT NULL,
    acctupdatetime DATETIME NULL DEFAULT NULL,
    acctstoptime DATETIME NULL DEFAULT NULL,
    acctinterval INT(12) DEFAULT NULL,
    acctsessiontime INT(12) UNSIGNED DEFAULT NULL,
    acctauthentic VARCHAR(32) DEFAULT NULL,
    connectinfo_start VARCHAR(50) DEFAULT NULL,
    connectinfo_stop VARCHAR(50) DEFAULT NULL,
    acctinputoctets BIGINT(20) DEFAULT NULL,
    acctoutputoctets BIGINT(20) DEFAULT NULL,
    calledstationid VARCHAR(50) NOT NULL DEFAULT '',
    callingstationid VARCHAR(50) NOT NULL DEFAULT '',
    acctterminatecause VARCHAR(32) NOT NULL DEFAULT '',
    servicetype VARCHAR(32) DEFAULT NULL,
    framedprotocol VARCHAR(32) DEFAULT NULL,
    framedipaddress VARCHAR(15) NOT NULL DEFAULT '',
    PRIMARY KEY (radacctid),
    UNIQUE KEY acctuniqueid (acctuniqueid),
    KEY username (username),
    KEY framedipaddress (framedipaddress),
    KEY acctsessionid (acctsessionid),
    KEY acctstarttime (acctstarttime),
    KEY acctinterval (acctinterval),
    KEY acctstoptime (acctstoptime),
    KEY nasipaddress (nasipaddress)
);

-- ============================================================
-- Custom ISP Extensions
-- ============================================================

-- User information table (links phone to username)
CREATE TABLE IF NOT EXISTS userinfo (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    email VARCHAR(100),
    address TEXT,
    city VARCHAR(50),
    state VARCHAR(50),
    pincode VARCHAR(10),
    id_proof_type VARCHAR(50),
    id_proof_number VARCHAR(50),
    status ENUM('active', 'suspended', 'cancelled') DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_phone (phone),
    INDEX idx_username (username),
    INDEX idx_status (status)
);

-- Plans/Packages table
CREATE TABLE IF NOT EXISTS plans (
    id INT AUTO_INCREMENT PRIMARY KEY,
    plan_name VARCHAR(100) NOT NULL,
    speed VARCHAR(50) NOT NULL,
    data_limit VARCHAR(50),
    price DECIMAL(10,2) NOT NULL,
    validity_days INT NOT NULL DEFAULT 30,
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Billing table
CREATE TABLE IF NOT EXISTS billing (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(64) NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    bill_date DATE NOT NULL,
    due_date DATE NOT NULL,
    paid_date DATE NULL,
    status ENUM('pending', 'paid', 'overdue', 'cancelled') DEFAULT 'pending',
    payment_method VARCHAR(50),
    transaction_id VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_username (username),
    INDEX idx_status (status),
    INDEX idx_due_date (due_date),
    FOREIGN KEY (username) REFERENCES userinfo(username) ON DELETE CASCADE
);

-- ============================================================
-- Sample Data for Testing
-- ============================================================

-- Insert sample plans
INSERT INTO plans (plan_name, speed, data_limit, price, validity_days, description) VALUES
('Basic', '10 Mbps', 'Unlimited', 399.00, 30, 'Perfect for browsing and streaming'),
('Standard', '25 Mbps', 'Unlimited', 599.00, 30, 'Great for HD streaming and gaming'),
('Premium', '50 Mbps', 'Unlimited', 899.00, 30, 'Best for 4K streaming and multiple devices'),
('Ultra', '100 Mbps', 'Unlimited', 1299.00, 30, 'Ultimate speed for power users');

-- Insert sample user
INSERT INTO userinfo (username, name, phone, email, address, city, state, pincode, status) VALUES
('9876543210', 'Rajesh Kumar', '9876543210', 'rajesh@example.com', '123 MG Road', 'Bangalore', 'Karnataka', '560001', 'active');

-- Add user to radcheck (password: password123)
INSERT INTO radcheck (username, attribute, op, value) VALUES
('9876543210', 'Cleartext-Password', ':=', 'password123');

-- Add user to group
INSERT INTO radusergroup (username, groupname, priority) VALUES
('9876543210', 'Standard', 1);

-- Add group attributes
INSERT INTO radgroupreply (groupname, attribute, op, value) VALUES
('Basic', 'WISPr-Bandwidth-Max-Down', ':=', '10240'),
('Basic', 'WISPr-Bandwidth-Max-Up', ':=', '10240'),
('Standard', 'WISPr-Bandwidth-Max-Down', ':=', '25600'),
('Standard', 'WISPr-Bandwidth-Max-Up', ':=', '25600'),
('Premium', 'WISPr-Bandwidth-Max-Down', ':=', '51200'),
('Premium', 'WISPr-Bandwidth-Max-Up', ':=', '51200'),
('Ultra', 'WISPr-Bandwidth-Max-Down', ':=', '102400'),
('Ultra', 'WISPr-Bandwidth-Max-Up', ':=', '102400');

-- Add sample billing record
INSERT INTO billing (username, amount, bill_date, due_date, status) VALUES
('9876543210', 599.00, CURDATE(), DATE_ADD(CURDATE(), INTERVAL 7 DAY), 'pending');

-- ============================================================
-- Useful Queries for AI Call Center
-- ============================================================

-- Query 1: Get user info by phone
-- SELECT u.*, ug.groupname as plan, b.amount, b.due_date, b.status as bill_status
-- FROM userinfo u
-- LEFT JOIN radusergroup ug ON u.username = ug.username
-- LEFT JOIN billing b ON u.username = b.username AND b.status = 'pending'
-- WHERE u.phone = '9876543210';

-- Query 2: Get active users count
-- SELECT COUNT(*) FROM userinfo WHERE status = 'active';

-- Query 3: Get overdue bills
-- SELECT u.name, u.phone, b.amount, b.due_date
-- FROM billing b
-- JOIN userinfo u ON b.username = u.username
-- WHERE b.status = 'overdue' AND b.due_date < CURDATE();

-- Query 4: Get user usage statistics
-- SELECT username, 
--        SUM(acctinputoctets + acctoutputoctets) as total_bytes,
--        SUM(acctsessiontime) as total_seconds
-- FROM radacct
-- WHERE acctstarttime >= DATE_SUB(NOW(), INTERVAL 30 DAY)
-- GROUP BY username;
