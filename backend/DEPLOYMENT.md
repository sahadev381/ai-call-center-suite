# AI Call Center - Deployment Guide

## System Requirements

- **Server**: Ubuntu 20.04+ or CentOS 8+ (2GB RAM minimum, 4GB recommended)
- **FreePBX**: Version 16+ with Asterisk 21+
- **Python**: 3.9+
- **MySQL**: 8.0+ or MariaDB 10.5+
- **Node.js**: 22+ (for frontend)

## Part 1: Database Setup

### 1.1 Install MySQL/MariaDB

```bash
# Ubuntu
sudo apt update
sudo apt install mysql-server -y

# CentOS
sudo dnf install mysql-server -y
sudo systemctl start mysqld
sudo systemctl enable mysqld
```

### 1.2 Secure MySQL

```bash
sudo mysql_secure_installation
```

### 1.3 Create Databases

```bash
# Login to MySQL
sudo mysql -u root -p

# Create databases
CREATE DATABASE radius;
CREATE DATABASE callcenter;

# Create users
CREATE USER 'radius'@'localhost' IDENTIFIED BY 'radiuspass';
CREATE USER 'callcenter'@'localhost' IDENTIFIED BY 'callcenterpass';

# Grant permissions
GRANT ALL PRIVILEGES ON radius.* TO 'radius'@'localhost';
GRANT ALL PRIVILEGES ON callcenter.* TO 'callcenter'@'localhost';
FLUSH PRIVILEGES;

EXIT;
```

### 1.4 Import Schema

```bash
# Navigate to SQL directory
cd backend/sql

# Import Radius schema
mysql -u radius -p radius < radius_schema.sql

# Import Application schema
mysql -u callcenter -p callcenter < app_schema.sql
```

## Part 2: Python Backend Setup

### 2.1 Install Python Dependencies

```bash
# Ubuntu
sudo apt install python3 python3-pip python3-venv -y

# CentOS
sudo dnf install python3 python3-pip -y
```

### 2.2 Create Virtual Environment

```bash
cd backend
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate  # Windows
```

### 2.3 Install Requirements

```bash
pip install -r requirements.txt
```

### 2.4 Configure Environment Variables

```bash
cp .env.example .env
nano .env
```

Update the following:
- `OPENAI_API_KEY`: Your OpenAI API key
- `ARI_URL`: Asterisk ARI URL (default: http://localhost:8088/ari)
- `ARI_USERNAME`: Asterisk ARI username
- `ARI_PASSWORD`: Asterisk ARI password
- Database credentials
- `EXTERNAL_HOST`: Your server's public IP or domain

### 2.5 Test Backend

```bash
python main.py
```

Visit `http://localhost:8000/health/live` to check process liveness. It returns
`{"status":"alive"}` and does not verify database or ARI. `/health/ready` checks
both databases and ARI. Both health endpoints are unauthenticated, so restrict
network access. The root and call-management APIs require `OPERATOR_API_TOKEN`.

### 2.6 Setup as Systemd Service

```bash
sudo nano /etc/systemd/system/ai-callcenter.service
```

Add:
```ini
[Unit]
Description=AI Call Center Backend
After=network.target mysql.service

[Service]
Type=simple
User=root
WorkingDirectory=/path/to/backend
Environment="PATH=/path/to/backend/venv/bin"
ExecStart=/path/to/backend/venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable ai-callcenter
sudo systemctl start ai-callcenter
sudo systemctl status ai-callcenter
```

## Part 3: FreePBX/Asterisk Configuration

### 3.1 Enable ARI

```bash
# Edit ARI configuration
sudo nano /etc/asterisk/ari.conf
```

Add/modify:
```ini
[general]
enabled = yes
pretty = yes
allowed_origins = *

[asterisk]
type = user
read_only = no
password = your-secure-password
password_format = plain
```

### 3.2 Enable HTTP

```bash
sudo nano /etc/asterisk/http.conf
```

Add/modify:
```ini
[general]
enabled = yes
bindaddr = 0.0.0.0
bindport = 8088
enablestatic = yes
```

### 3.3 Add Custom Dialplan

```bash
sudo nano /etc/asterisk/extensions_custom.conf
```

Copy contents from `freepbx/extensions_custom.conf` and replace DID with your actual number.

### 3.4 Reload Asterisk

```bash
asterisk -rx "ari reload"
asterisk -rx "http reload"
asterisk -rx "dialplan reload"
```

### 3.5 Verify ARI

```bash
curl -u asterisk:your-password http://localhost:8088/ari/asterisk/info
```

Should return JSON with Asterisk info.

## Part 4: Frontend Dashboard Setup

> Do not expose this configuration publicly as-is: operator access uses only a
> shared token and does not provide per-user roles. Add access controls, TLS and production
> secrets before deployment. The Nginx example is illustrative. CORS defaults
> to no cross-origin access; set `CORS_ORIGINS` in the backend process environment
> to comma-separated exact dashboard origins if needed. CORS does not secure
> WebSockets or replace authentication.

### 4.1 Install Node.js

```bash
# Ubuntu
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt install nodejs -y

# CentOS
curl -fsSL https://rpm.nodesource.com/setup_22.x | sudo bash -
sudo dnf install nodejs -y
```

### 4.2 Build Frontend

```bash
cd ../  # Back to project root
npm ci
npm run build
```

### 4.3 Serve with Nginx

```bash
# Install Nginx
sudo apt install nginx -y  # Ubuntu
sudo dnf install nginx -y  # CentOS

# Configure
sudo nano /etc/nginx/sites-available/ai-callcenter
```

Add:
```nginx
server {
    listen 80;
    server_name your-domain.com;
    
    root /path/to/project/dist;
    index index.html;
    
    location / {
        try_files $uri $uri/ /index.html;
    }
    
    location /api/ {
        proxy_pass http://localhost:8000/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
    }
}
```

Enable and restart:
```bash
sudo ln -s /etc/nginx/sites-available/ai-callcenter /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

## Part 5: Firewall Configuration

```bash
# Allow HTTP/HTTPS
sudo firewall-cmd --permanent --add-service=http
sudo firewall-cmd --permanent --add-service=https

# Allow ARI
sudo firewall-cmd --permanent --add-port=8088/tcp

# Allow Backend
sudo firewall-cmd --permanent --add-port=8000/tcp

# Reload
sudo firewall-cmd --reload
```

## Part 6: Testing

### 6.1 Test Internal Call

From a phone registered to FreePBX, dial `*888` to test the AI system.

### 6.2 Monitor Logs

```bash
# Backend logs
sudo journalctl -u ai-callcenter -f

# Asterisk logs
sudo tail -f /var/log/asterisk/full

# Nginx logs
sudo tail -f /var/log/nginx/error.log
```

### 6.3 Check Active Calls

Visit your frontend dashboard at `http://your-domain.com`

The active-calls API requires the operator bearer token. Use a secure client;
never place the token in a URL, shell history or a committed script.

## Part 7: Production Optimizations

### 7.1 SSL Certificate (Let's Encrypt)

```bash
sudo apt install certbot python3-certbot-nginx -y
sudo certbot --nginx -d your-domain.com
```

### 7.2 Security Hardening

1. **Change default ARI password**
2. **Restrict ARI access by IP** in ari.conf:
   ```ini
   [general]
   enabled = yes
   allowed_origins = 192.168.1.100
   ```
3. **Use environment variables** for all secrets
4. **Enable firewall rules** to restrict access
5. **Regular updates**:
   ```bash
   sudo apt update && sudo apt upgrade -y
   ```

### 7.3 Monitoring

Install monitoring tools:
```bash
# Install htop for system monitoring
sudo apt install htop -y

# Install MySQL monitoring
sudo apt install mytop -y
```

### 7.4 Backup Strategy

Create backup script:
```bash
sudo nano /usr/local/bin/backup-callcenter.sh
```

Add:
```bash
#!/bin/bash
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/backups/callcenter"

# Backup databases
mysqldump -u root -p radius > $BACKUP_DIR/radius_$DATE.sql
mysqldump -u root -p callcenter > $BACKUP_DIR/callcenter_$DATE.sql

# Backup Asterisk config
tar -czf $BACKUP_DIR/asterisk_$DATE.tar.gz /etc/asterisk/

# Cleanup old backups (keep 7 days)
find $BACKUP_DIR -name "*.sql" -mtime +7 -delete
find $BACKUP_DIR -name "*.tar.gz" -mtime +7 -delete
```

Make executable:
```bash
sudo chmod +x /usr/local/bin/backup-callcenter.sh
```

Add to crontab:
```bash
sudo crontab -e
```

Add:
```
0 2 * * * /usr/local/bin/backup-callcenter.sh
```

## Troubleshooting

### Issue: ARI Connection Failed

**Solution:**
1. Check Asterisk is running: `systemctl status asterisk`
2. Verify ARI config: `asterisk -rx "ari show status"`
3. Check credentials in .env match ari.conf
4. Test ARI manually: `curl -u user:pass http://localhost:8088/ari/asterisk/info`

### Issue: No Audio on Calls

**Solution:**
1. Check codec compatibility (use ulaw/alaw)
2. Verify NAT settings in FreePBX
3. Check firewall rules for RTP ports (10000-20000)
4. Test with simple Playback() in dialplan first

### Issue: OpenAI Timeout

**Solution:**
1. Increase timeout in code
2. Check API key validity
3. Monitor OpenAI status page
4. Implement retry logic with exponential backoff

### Issue: Database Connection Error

**Solution:**
1. Check MySQL is running: `systemctl status mysql`
2. Verify credentials in .env
3. Test connection: `mysql -u callcenter -p callcenter`
4. Check firewall rules

## Support

For issues, check:
1. Backend logs: `journalctl -u ai-callcenter -f`
2. Asterisk logs: `/var/log/asterisk/full`
3. MySQL logs: `/var/log/mysql/error.log`
4. Nginx logs: `/var/log/nginx/error.log`

## Scaling for Production

### High Availability

1. **Load Balancer**: Use HAProxy or Nginx for multiple backend instances
2. **Database Replication**: Master-slave MySQL replication
3. **Redis Cache**: Cache frequently accessed data
4. **CDN**: Serve static frontend assets via CDN

### Performance Tuning

1. **Increase MySQL connections**:
   ```sql
   SET GLOBAL max_connections = 500;
   ```

2. **Optimize Python workers**:
   ```bash
   uvicorn main:app --workers 4 --host 0.0.0.0 --port 8000
   ```

3. **Enable MySQL query cache**
4. **Use connection pooling** (already implemented in code)

### Monitoring & Alerts

1. **Prometheus + Grafana** for metrics
2. **ELK Stack** for log aggregation
3. **Uptime monitoring** with UptimeRobot
4. **Alert on**:
   - High call volume
   - System resource usage >80%
   - Database connection errors
   - OpenAI API failures
