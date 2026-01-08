# FreePBX Configuration for AI Call Center

## Prerequisites
- FreePBX 16+ with Asterisk 21+
- ARI (Asterisk REST Interface) enabled
- Network connectivity between FreePBX and Python backend

## Installation Steps

### 1. Enable ARI in Asterisk

Edit `/etc/asterisk/ari.conf`:

```ini
[general]
enabled = yes
pretty = yes
allowed_origins = *

[asterisk]
type = user
read_only = no
password = asterisk
password_format = plain
```

### 2. Configure HTTP Server

Edit `/etc/asterisk/http.conf`:

```ini
[general]
enabled = yes
bindaddr = 0.0.0.0
bindport = 8088
enablestatic = yes
```

### 3. Add Custom Dialplan

Copy the contents of `extensions_custom.conf` to `/etc/asterisk/extensions_custom.conf`

Or append to existing file:

```bash
sudo cat extensions_custom.conf >> /etc/asterisk/extensions_custom.conf
```

### 4. Update Your DID Routing

In the `extensions_custom.conf`, replace `1234567890` with your actual DID number:

```ini
[from-trunk]
exten => YOUR_DID_HERE,1,NoOp(Routing to AI Call Center)
    same => n,Goto(ai-call-center-incoming,${EXTEN},1)
```

### 5. Reload Dialplan

```bash
asterisk -rx "dialplan reload"
asterisk -rx "http reload"
asterisk -rx "ari reload"
```

### 6. Verify ARI is Running

```bash
curl -u asterisk:asterisk http://localhost:8088/ari/asterisk/info
```

You should see JSON response with Asterisk system info.

### 7. Test the Configuration

From an internal phone, dial `*888` to test the AI system.

## Firewall Configuration

If Python backend is on a different server, ensure these ports are open:

```bash
# Allow ARI HTTP
sudo firewall-cmd --permanent --add-port=8088/tcp

# Allow WebSocket (if using external media)
sudo firewall-cmd --permanent --add-port=8000/tcp

# Reload firewall
sudo firewall-cmd --reload
```

## Troubleshooting

### Check ARI Status
```bash
asterisk -rx "ari show apps"
```

You should see `ai-call-center` listed when the Python backend is connected.

### View ARI Events
```bash
asterisk -rvvvv
```

Watch for "Stasis application" messages when calls arrive.

### Check Dialplan
```bash
asterisk -rx "dialplan show ai-call-center-incoming"
```

### Common Issues

**"No such Stasis application"**
- Python backend is not running or not connected to ARI
- Check backend logs for connection errors

**"Unable to create channel"**
- Check trunk configuration in FreePBX
- Verify DID is correctly routed

**Audio issues**
- Verify codec compatibility (use ulaw/alaw)
- Check NAT settings if servers are on different networks

## Production Recommendations

1. **Use HTTPS for ARI**: Enable SSL in http.conf
2. **Strong passwords**: Change default ARI credentials
3. **Network security**: Restrict ARI access by IP
4. **Load balancing**: Use multiple Python backends with failover
5. **Call recording**: Enable for quality and compliance
6. **Monitoring**: Set up Asterisk AMI monitoring for call stats

## Advanced Configuration

### Enable Call Recording

Add to dialplan before Stasis():
```ini
same => n,MixMonitor(/var/spool/asterisk/monitor/ai-${UNIQUEID}.wav)
```

### Set Maximum Call Duration

Add timeout:
```ini
same => n,Set(TIMEOUT(absolute)=300)  ; 5 minutes max
```

### Emergency Fallback

Add error handling:
```ini
same => n,Stasis(ai-call-center,${CALLERID(num)})
same => n,GotoIf($["${DIALSTATUS}" = ""]?fallback)
same => n,Hangup()
same => n(fallback),Goto(ai-call-center-fallback,s,1)
```
