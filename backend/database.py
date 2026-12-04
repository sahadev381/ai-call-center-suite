"""
Database module for Radius and custom database operations
"""
import aiomysql
import logging
from typing import Optional, Dict, Any, List
from uuid import uuid4
import os

logger = logging.getLogger(__name__)

class Database:
    def __init__(self):
        self.radius_pool = None
        self.app_pool = None
        
        # Radius DB config
        self.radius_config = {
            "host": os.getenv("RADIUS_DB_HOST", "localhost"),
            "port": int(os.getenv("RADIUS_DB_PORT", "3306")),
            "user": os.getenv("RADIUS_DB_USER", "radius"),
            "password": os.getenv("RADIUS_DB_PASSWORD", "radiuspass"),
            "db": os.getenv("RADIUS_DB_NAME", "radius"),
        }
        
        # App DB config (for tickets, leads, etc.)
        self.app_config = {
            "host": os.getenv("APP_DB_HOST", "localhost"),
            "port": int(os.getenv("APP_DB_PORT", "3306")),
            "user": os.getenv("APP_DB_USER", "callcenter"),
            "password": os.getenv("APP_DB_PASSWORD", "callcenterpass"),
            "db": os.getenv("APP_DB_NAME", "callcenter"),
        }
    
    async def connect(self):
        """Establish database connections"""
        try:
            # Connect to Radius DB
            self.radius_pool = await aiomysql.create_pool(
                **self.radius_config,
                minsize=1,
                maxsize=10,
                autocommit=True
            )
            logger.info("Connected to Radius database")
            
            # Connect to App DB
            self.app_pool = await aiomysql.create_pool(
                **self.app_config,
                minsize=1,
                maxsize=10,
                autocommit=True
            )
            logger.info("Connected to Application database")
            
            # Initialize app tables
            await self.init_tables()
            
        except BaseException:
            # Startup may fail or be cancelled after only one pool was created.
            await self.disconnect()
            raise
    
    async def disconnect(self):
        """Close any pools that were created, including after partial startup."""
        pools = [pool for pool in (self.radius_pool, self.app_pool) if pool is not None]
        self.radius_pool = None
        self.app_pool = None
        for pool in pools:
            pool.close()
        for pool in pools:
            await pool.wait_closed()
    
    async def check_connections(self):
        """Verify both database pools can execute a simple query."""
        for pool in (self.radius_pool, self.app_pool):
            if pool is None:
                raise RuntimeError("Database pool is not initialized")
            async with pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute("SELECT 1")

    async def init_tables(self):
        """Initialize application database tables"""
        async with self.app_pool.acquire() as conn:
            async with conn.cursor() as cursor:
                # Tickets table
                await cursor.execute("""
                    CREATE TABLE IF NOT EXISTS tickets (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        ticket_number VARCHAR(50) UNIQUE NOT NULL,
                        caller_id VARCHAR(20) NOT NULL,
                        user_id VARCHAR(64) NULL,
                        issue VARCHAR(255) NOT NULL,
                        description TEXT,
                        priority ENUM('low', 'medium', 'high', 'critical') DEFAULT 'medium',
                        status ENUM('open', 'in_progress', 'resolved', 'closed') DEFAULT 'open',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        INDEX idx_caller_id (caller_id),
                        INDEX idx_status (status)
                    )
                """)
                
                # Leads table
                await cursor.execute("""
                    CREATE TABLE IF NOT EXISTS leads (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        phone VARCHAR(20) NOT NULL,
                        address TEXT,
                        interested_plan VARCHAR(50),
                        status ENUM('new', 'contacted', 'converted', 'rejected') DEFAULT 'new',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        INDEX idx_phone (phone),
                        INDEX idx_status (status)
                    )
                """)
                
                # Appointments table
                await cursor.execute("""
                    CREATE TABLE IF NOT EXISTS appointments (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        caller_id VARCHAR(20) NOT NULL,
                        user_id VARCHAR(64) NULL,
                        appointment_date DATE NOT NULL,
                        time_slot VARCHAR(20) NOT NULL,
                        purpose VARCHAR(255),
                        status ENUM('scheduled', 'confirmed', 'completed', 'cancelled') DEFAULT 'scheduled',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        INDEX idx_caller_id (caller_id),
                        INDEX idx_date (appointment_date)
                    )
                """)
                
                # Call logs table
                await cursor.execute("""
                    CREATE TABLE IF NOT EXISTS call_logs (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        channel_id VARCHAR(100) NOT NULL,
                        caller_id VARCHAR(20) NOT NULL,
                        user_id VARCHAR(64) NULL,
                        start_time TIMESTAMP NOT NULL,
                        end_time TIMESTAMP NULL,
                        duration INT NULL,
                        transcript TEXT,
                        status VARCHAR(50),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        INDEX idx_caller_id (caller_id),
                        INDEX idx_start_time (start_time)
                    )
                """)
                
                logger.info("Database tables initialized")
    
    async def get_user_by_phone(self, phone: str) -> Optional[Dict[str, Any]]:
        """
        Query Radius database to get user information by phone number
        
        Standard Radius schema typically has:
        - radcheck: username, attribute, value (for auth)
        - radreply: username, attribute, value (for reply attributes)
        - radusergroup: username, groupname (for group mapping)
        - radacct: accounting records
        
        For ISP, we assume phone is stored in a custom field or linked table
        """
        try:
            async with self.radius_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cursor:
                    # Query 1: Check if phone exists in custom user info table
                    # (Assuming you have a userinfo table linking phone to username)
                    await cursor.execute("""
                        SELECT 
                            u.username,
                            u.name,
                            u.phone,
                            u.email,
                            u.address,
                            ug.groupname as plan,
                            rc.value as status
                        FROM userinfo u
                        LEFT JOIN radusergroup ug ON u.username = ug.username
                        LEFT JOIN radcheck rc ON u.username = rc.username AND rc.attribute = 'User-Status'
                        WHERE u.phone = %s
                        LIMIT 1
                    """, (phone,))
                    
                    result = await cursor.fetchone()
                    
                    if result:
                        return {
                            "username": result["username"],
                            "name": result["name"] or "Customer",
                            "phone": result["phone"],
                            "email": result["email"],
                            "address": result["address"],
                            "plan": result["plan"] or "Standard Plan",
                            "status": result["status"] or "active"
                        }
                    
                    # Query 2: Alternative - check radcheck table directly if phone is username
                    await cursor.execute("""
                        SELECT 
                            rc.username,
                            rc.username as name,
                            ug.groupname as plan,
                            'active' as status
                        FROM radcheck rc
                        LEFT JOIN radusergroup ug ON rc.username = ug.username
                        WHERE rc.username = %s
                        LIMIT 1
                    """, (phone,))
                    
                    result = await cursor.fetchone()
                    if result:
                        return {
                            "username": result["username"],
                            "name": result["name"],
                            "phone": phone,
                            "plan": result["plan"] or "Standard Plan",
                            "status": "active"
                        }
                    
                    return None
                    
        except Exception as e:
            logger.error("Customer lookup failed (%s)", type(e).__name__)
            raise RuntimeError("Customer lookup unavailable") from e
    
    async def get_billing_info(self, phone: str) -> Optional[Dict[str, Any]]:
        """Get billing information for user"""
        try:
            async with self.radius_pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cursor:
                    # Query billing table (customize based on your schema)
                    await cursor.execute("""
                        SELECT 
                            b.amount,
                            b.bill_date as date,
                            b.due_date as next_due,
                            b.status
                        FROM billing b
                        JOIN userinfo u ON b.username = u.username
                        WHERE u.phone = %s
                        ORDER BY b.bill_date DESC
                        LIMIT 1
                    """, (phone,))
                    
                    result = await cursor.fetchone()
                    return result
                    
        except Exception as e:
            logger.error("Billing lookup failed (%s)", type(e).__name__)
            raise RuntimeError("Billing lookup unavailable") from e
    
    async def create_ticket(self, caller_id: str, issue: str, description: str = "", priority: str = "medium") -> str:
        """Create support ticket"""
        try:
            async with self.app_pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    # Generate ticket number
                    ticket_number = f"TKT-{uuid4().hex}"
                    
                    # Caller ID is not identity verification; never auto-link accounts.
                    user_id = None
                    
                    await cursor.execute("""
                        INSERT INTO tickets 
                        (ticket_number, caller_id, user_id, issue, description, priority)
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (ticket_number, caller_id, user_id, issue, description, priority))
                    
                    logger.info(f"Created ticket: {ticket_number}")
                    return ticket_number
                    
        except Exception as e:
            logger.error(f"Error creating ticket: {e}")
            return "ERROR"
    
    async def create_lead(self, name: str, phone: str, address: str = "", interested_plan: str = "") -> int:
        """Create new lead"""
        try:
            async with self.app_pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute("""
                        INSERT INTO leads 
                        (name, phone, address, interested_plan)
                        VALUES (%s, %s, %s, %s)
                    """, (name, phone, address, interested_plan))
                    
                    lead_id = cursor.lastrowid
                    logger.info(f"Created lead: {lead_id}")
                    return lead_id
                    
        except Exception as e:
            logger.error(f"Error creating lead: {e}")
            return 0
    
    async def create_appointment(self, caller_id: str, date: str, time_slot: str, purpose: str = "") -> int:
        """Schedule appointment"""
        try:
            async with self.app_pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    # Caller ID is not identity verification; never auto-link accounts.
                    user_id = None
                    
                    await cursor.execute("""
                        INSERT INTO appointments 
                        (caller_id, user_id, appointment_date, time_slot, purpose)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (caller_id, user_id, date, time_slot, purpose))
                    
                    appointment_id = cursor.lastrowid
                    logger.info(f"Created appointment: {appointment_id}")
                    return appointment_id
                    
        except Exception as e:
            logger.error(f"Error creating appointment: {e}")
            return 0
    
    async def log_call(self, channel_id: str, caller_id: str, transcript: str = "", status: str = "completed"):
        """Log call details"""
        try:
            async with self.app_pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    # Caller ID is not identity verification; never auto-link accounts.
                    user_id = None
                    
                    await cursor.execute("""
                        INSERT INTO call_logs 
                        (channel_id, caller_id, user_id, start_time, transcript, status)
                        VALUES (%s, %s, %s, NOW(), %s, %s)
                    """, (channel_id, caller_id, user_id, transcript, status))
                    
        except Exception as e:
            logger.error(f"Error logging call: {e}")
