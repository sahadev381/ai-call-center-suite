# AI Call Center Suite for ISP

A complete Full Stack AI-powered call center system that automates customer support for ISPs using Asterisk/FreePBX, Python FastAPI, and OpenAI GPT-4o.

## 🎯 Features

### Core Capabilities
- **Automated Call Handling**: Routes calls from FreePBX to AI via ARI (Asterisk REST Interface)
- **Real-time Voice AI**: Converts speech to text (Whisper), processes with GPT-4o, and responds with natural TTS
- **Caller Privacy**: Does not link callers to Radius accounts based only on caller ID
- **Automatic Ticket Creation**: AI creates support tickets for issues like "slow internet" or "no connection"
- **Lead Generation**: Automatically registers new potential customers with their information
- **Appointment Scheduling**: Books technician visits based on customer requests
- **Billing Requests**: Directs callers to the accounts team; billing disclosure is disabled until identity verification is implemented
- **Ultra-Low Latency**: <1.5 seconds response time with WebSocket audio streaming

### Tech Stack
- **Telephony**: FreePBX (Asterisk 21+) with ARI
- **Backend**: Python FastAPI with asyncio
- **AI Engine**: OpenAI GPT-4o (Logic), Whisper (STT), OpenAI TTS (Text-to-Speech)
- **Databases**: MySQL (Radius for ISP auth, Custom DB for tickets/leads)
- **Frontend**: React + TypeScript + Vite dashboard
- **Real-time**: WebSocket for audio streaming

## 📁 Project Structure

```
.
├── backend/
│   ├── main.py                 # FastAPI app with ARI bridge
│   ├── database.py             # Radius & app database integration
│   ├── ai_engine.py            # OpenAI GPT-4o with function calling
│   ├── audio_processor.py      # Whisper STT processing
│   ├── requirements.txt        # Python dependencies
│   ├── .env.example            # Environment variables template
│   ├── sql/
│   │   ├── radius_schema.sql   # Radius database schema
│   │   └── app_schema.sql      # Application database schema
│   └── DEPLOYMENT.md           # Detailed deployment guide
├── freepbx/
│   ├── extensions_custom.conf  # Asterisk dialplan
│   └── README.md               # FreePBX setup instructions
├── src/
│   ├── components/
│   │   └── Layout.tsx          # Dashboard layout
│   ├── pages/
│   │   ├── Dashboard.tsx       # Real-time metrics
│   │   ├── CallLogs.tsx        # Call history
│   │   ├── Tickets.tsx         # Support tickets
│   │   ├── Leads.tsx           # Lead management
│   │   └── Appointments.tsx    # Scheduled visits
│   └── App.tsx                 # Main React app
└── README.md                   # This file
```

## 🚀 Quick Start

### Prerequisites
- FreePBX 16+ with Asterisk 21+
- Python 3.9+
- MySQL 8.0+ or MariaDB 10.5+
- Node.js 22+
- OpenAI API Key

### 1. Database Setup

```bash
# Create databases
mysql -u root -p
CREATE DATABASE radius;
CREATE DATABASE callcenter;

# Import schemas
mysql -u radius -p radius < backend/sql/radius_schema.sql
mysql -u callcenter -p callcenter < backend/sql/app_schema.sql
```

### 2. Backend Setup

```bash
cd backend

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
nano .env  # Add your OpenAI API key and database credentials

# Run backend
python main.py
```

Backend will start on `http://localhost:8000`

### 3. FreePBX Configuration

```bash
# Enable ARI
sudo nano /etc/asterisk/ari.conf
# Add configuration from freepbx/README.md

# Add custom dialplan
sudo nano /etc/asterisk/extensions_custom.conf
# Copy contents from freepbx/extensions_custom.conf

# Reload Asterisk
asterisk -rx "ari reload"
asterisk -rx "dialplan reload"
```

### 4. Frontend Dashboard

```bash
# Install dependencies
npm ci

# Run development server
npm run dev
```

Visit `http://localhost:3000` to see the dashboard. During development, Vite
proxies `/api` to `http://127.0.0.1:8000`; set `API_PROXY_TARGET` when the
backend is elsewhere. For production, configure a same-origin reverse proxy to
strip `/api` and forward requests to the backend, or set `VITE_API_URL` at
build time to a trusted, browser-reachable backend URL. Configure a distinct
`OPERATOR_API_TOKEN` of at least 32 random bytes in the backend process environment
and enter it on the dashboard over HTTPS; the token is kept only in page memory.
Protect the backend and proxy as described in the project assessment. Unavailable metrics show a
dash rather than demo numbers. For a separately hosted dashboard, set the backend
process environment variable `CORS_ORIGINS` to a comma-separated list of exact
browser origins (for example `https://dashboard.example.com`). It defaults to
an empty list; `*` is rejected. The backend reads process environment variables;
a `.env` file must be loaded by your process manager or shell. CORS does not
provide authentication or protect WebSockets.

## 📞 How It Works

### Call Flow

1. **Call Arrives**: Customer dials your ISP support number
2. **FreePBX Routes**: Dialplan sends call to Stasis app `ai-call-center`
3. **ARI Bridge**: Python backend receives call via WebSocket
4. **Caller ID**: The number is recorded as unverified; it is not used to link an account
5. **AI Greeting**: Uses the same generic greeting for all callers; account
   details are not injected into the AI prompt.
6. **Real-time Conversation**:
   - Customer speaks → Whisper STT → GPT-4o processes → TTS responds
   - Latency < 1.5 seconds
7. **AI Actions**:
   - Creates support ticket for reported issues
   - Registers leads with contact information
   - Schedules technician appointments
   - Directs billing requests to the accounts team for identity verification
8. **Call Logging**: Full transcript and actions stored in database

### AI Function Calling

The AI uses OpenAI's function calling to execute actions:

#### 1. Create Ticket
```json
{
  "name": "create_ticket",
  "arguments": {
    "issue": "Slow Internet",
    "description": "Customer reports slow speeds during evening",
    "priority": "high"
  }
}
```

#### 2. Create Lead
```json
{
  "name": "create_lead",
  "arguments": {
    "name": "Priya Sharma",
    "address": "123 Park Street, Mumbai",
    "plan": "Premium 50 Mbps"
  }
}
```

#### 3. Schedule Appointment
```json
{
  "name": "schedule_appointment",
  "arguments": {
    "date": "2026-01-15",
    "time_slot": "morning",
    "purpose": "Router installation"
  }
}
```

#### 4. Check Billing

This action does not fetch or disclose billing details; it directs callers to the accounts team.
```json
{
  "name": "check_billing",
  "arguments": {
    "query_type": "due_date"
  }
}
```

## 📊 Dashboard Features

### Real-time Metrics
- Active calls count with live indicators
- Today's call volume
- Open tickets and priorities
- New leads generated
- Scheduled appointments
- Average call duration

### Call Logs
- Complete call history with transcripts
- Caller identification (existing vs new)
- Call duration and timestamps
- AI actions taken during call

### Ticket Management
- View all support tickets
- Filter by status (open, in progress, resolved)
- Priority levels (critical, high, medium, low)
- Automatic ticket creation by AI

### Lead Management
- Track potential customers
- Lead status (new, contacted, converted)
- Contact information and interested plans
- Follow-up tracking

### Appointments
- View scheduled technician visits
- Date and time slot management
- Purpose and status tracking
- Customer contact information

## 🔧 Configuration

### Environment Variables

Required in `backend/.env`:

```bash
# Asterisk ARI
ARI_URL=http://localhost:8088/ari
ARI_USERNAME=asterisk
ARI_PASSWORD=your-secure-password
ARI_APP_NAME=ai-call-center
EXTERNAL_HOST=your-server-ip:8000

# OpenAI
OPENAI_API_KEY=sk-your-api-key

# Radius Database
RADIUS_DB_HOST=localhost
RADIUS_DB_PORT=3306
RADIUS_DB_USER=radius
RADIUS_DB_PASSWORD=your-radius-password
RADIUS_DB_NAME=radius

# Application Database
APP_DB_HOST=localhost
APP_DB_PORT=3306
APP_DB_USER=callcenter
APP_DB_PASSWORD=your-app-password
APP_DB_NAME=callcenter
```

### Radius Database Schema

The system expects a standard FreeRADIUS schema with custom extensions:

**Standard Tables:**
- `radcheck`: User authentication
- `radreply`: User reply attributes
- `radusergroup`: User-to-group mapping
- `radacct`: Accounting records

**Custom Tables:**
- `userinfo`: Links phone numbers to usernames with full customer details
- `plans`: Available internet plans
- `billing`: Billing records and payment tracking

### Application Database

**Tables:**
- `tickets`: Support tickets with priority and status
- `leads`: Potential customers and conversion tracking
- `appointments`: Scheduled technician visits
- `call_logs`: Complete call history with transcripts
- `ai_metrics`: AI performance metrics

## 🎙️ Audio Processing

### Speech-to-Text (Whisper)
- Real-time transcription with 500ms buffer
- 16kHz, 16-bit mono PCM audio format
- Language detection (English/Hindi)
- Noise filtering for better accuracy

### Text-to-Speech (OpenAI TTS)
- Natural voice synthesis (Nova voice by default)
- Low latency streaming
- Multiple voice options available
- Regional accent support

### WebSocket Streaming
- Bidirectional audio streaming via WebSocket
- External media channel for Asterisk integration
- Automatic reconnection on disconnects
- <1.5 second total latency

## 🔒 Security

### Best Practices Implemented
- ARI password authentication
- Database connection pooling
- Environment variable secrets
- CORS middleware with origin restrictions
- Input validation on all API endpoints
- SQL injection prevention with parameterized queries

### Production Recommendations
1. Enable HTTPS for ARI
2. Use strong passwords for all services
3. Restrict ARI access by IP address
4. Implement rate limiting
5. Enable call recording for compliance
6. Regular security updates
7. Firewall configuration

## 📈 Monitoring & Metrics

### System Metrics
- Active calls in real-time
- Call success/failure rates
- Average response times
- Ticket creation rate
- Lead conversion funnel
- AI performance scores

### Logs
- Call transcripts with timestamps
- AI function calls and results
- Error logs and stack traces
- Database query performance
- API response times

## 🧪 Testing

### Test Call
Dial `*888` from an internal FreePBX extension to test the AI system.

### API Endpoints

```bash
# Process liveness (unauthenticated; restrict network exposure)
curl http://localhost:8000/health/live
```

The `/`, `/calls/active`, and `/calls/{channel_id}/hangup` HTTP endpoints require
`Authorization: Bearer` with the configured operator token. Never put credentials
in URLs, committed scripts or shell history. Health endpoints remain unauthenticated.

### Database Queries

```sql
-- Get today's statistics
CALL get_daily_stats();

-- View open tickets
SELECT * FROM open_tickets_summary;

-- Lead conversion funnel
SELECT * FROM lead_funnel;

-- Daily call volume
SELECT * FROM daily_call_volume;
```

## 📚 Documentation

- **[Deployment Guide](backend/DEPLOYMENT.md)**: Complete production deployment
- **[FreePBX Setup](freepbx/README.md)**: Asterisk configuration details
- **[SQL Schemas](backend/sql/)**: Database structure and sample data

## 🐛 Troubleshooting

### Common Issues

**ARI Connection Failed**
```bash
# Check Asterisk status
systemctl status asterisk

# Verify ARI is enabled
asterisk -rx "ari show status"

# Test connection
curl -u asterisk:password http://localhost:8088/ari/asterisk/info
```

**No Audio on Calls**
- Verify codec compatibility (ulaw/alaw)
- Check NAT settings in FreePBX
- Ensure RTP ports (10000-20000) are open

**OpenAI Timeout**
- Check API key validity
- Monitor OpenAI status page
- Verify network connectivity

**Database Connection Error**
```bash
# Check MySQL status
systemctl status mysql

# Test connection
mysql -u callcenter -p callcenter
```

## 🚀 Production Deployment

See [DEPLOYMENT.md](backend/DEPLOYMENT.md) for complete production setup including:
- Systemd service configuration
- Nginx reverse proxy
- SSL certificates
- Firewall rules
- Backup strategies
- Monitoring setup
- High availability configuration

## 📋 Requirements

### Minimum System Requirements
- 2GB RAM (4GB recommended)
- 2 CPU cores
- 20GB disk space
- Ubuntu 20.04+ or CentOS 8+

### Software Requirements
- FreePBX 16+ with Asterisk 21+
- Python 3.9+
- MySQL 8.0+ / MariaDB 10.5+
- Node.js 22+

## 🤝 Contributing

This is a complete production-ready system. For customization:

1. **Custom Greetings**: Edit `ai_engine.py` system prompts
2. **Additional Functions**: Add to `functions` array in `ai_engine.py`
3. **Database Schema**: Modify SQL files for custom fields
4. **UI Customization**: Update React components in `src/`

## 📄 License

This project is provided as-is for ISP automation purposes.

## 🙏 Acknowledgments

- OpenAI for GPT-4o, Whisper, and TTS APIs
- Asterisk/FreePBX community
- FreeRADIUS project
- FastAPI framework

---

**Built for ISPs who want to automate customer support while maintaining high quality service** 🚀

## Version control and CI

GitHub Actions checks frontend types and tests, builds the frontend, and runs
backend syntax and unit checks on pushes and pull requests. See [versioning and deployment](docs/versioning-and-deployment.md)
for feature-wise changes, release tracking, rollback guidance and CI limitations.
Deployment is not automated until a hosting target is configured.

### Health checks

`GET /health/live` checks process liveness; `GET /health/ready` checks both
databases and the current worker's ARI connection, returning 503 if unavailable.
It does not verify OpenAI or end-to-end calls. See
[project assessment](docs/project-assessment.md#health-endpoints) for limits.

### Audio WebSocket security

Audio WebSocket requests are disabled unless `AUDIO_WS_TOKEN` is configured and
a trusted client sends the matching bearer token. The existing Asterisk external
media path is not a compatible authenticated adapter; audio integration remains
incomplete. See [audio WebSocket access](docs/project-assessment.md#audio-websocket-access)
for security requirements and limitations. Operator HTTP endpoints have a separate
shared token; see [operator access](docs/project-assessment.md#operator-http-access).
