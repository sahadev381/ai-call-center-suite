import { useEffect, useState } from 'react'
import Layout from '../components/Layout'
import { Phone, Ticket, Users, Calendar, TrendingUp, Clock } from 'lucide-react'

interface ActiveCall {
  channel_id: string
  caller_id: string
  start_time: string
  status: string
}

// In production, route /api to the backend with a reverse proxy. An explicit
// VITE_API_URL may be used when the backend is hosted separately.
const apiUrl = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '')

export default function Dashboard() {
  const [activeCalls, setActiveCalls] = useState<ActiveCall[]>([])
  const [connection, setConnection] = useState<'locked' | 'loading' | 'connected' | 'unavailable' | 'unauthorized'>('locked')

  const [tokenInput, setTokenInput] = useState('')
  const [operatorToken, setOperatorToken] = useState('')

  useEffect(() => {
    if (!operatorToken) return
    let cancelled = false
    let controller: AbortController | undefined
    let timer: ReturnType<typeof setTimeout> | undefined

    setConnection('loading')
    let retry = true
    const refresh = async () => {
      controller = new AbortController()
      try {
        const response = await fetch(`${apiUrl}/calls/active`, {
          signal: controller.signal,
          headers: { Authorization: `Bearer ${operatorToken}` },
        })
        if (response.status === 401) {
          retry = false
          if (!cancelled) {
            setActiveCalls([])
            setOperatorToken('')
            setConnection('unauthorized')
          }
          return
        }
        if (!response.ok) throw new Error('API request failed')
        const data = await response.json()
        if (!Array.isArray(data.active_calls)) throw new Error('Invalid API response')
        if (!cancelled) {
          setActiveCalls(data.active_calls)
          setConnection('connected')
        }
      } catch {
        if (!cancelled) {
          setActiveCalls([])
          setConnection('unavailable')
        }
      } finally {
        if (!cancelled && retry) timer = setTimeout(refresh, 5000)
      }
    }
    refresh()
    return () => {
      cancelled = true
      controller?.abort()
      if (timer) clearTimeout(timer)
    }
  }, [operatorToken])

  const statCards = [
    { label: 'Active Calls', value: connection === 'connected' ? activeCalls.length : '—', icon: Phone, color: 'text-green-500', bg: 'bg-green-500/10' },
    { label: "Today's Calls", value: '—', icon: TrendingUp, color: 'text-blue-500', bg: 'bg-blue-500/10' },
    { label: 'Open Tickets', value: '—', icon: Ticket, color: 'text-orange-500', bg: 'bg-orange-500/10' },
    { label: 'New Leads', value: '—', icon: Users, color: 'text-purple-500', bg: 'bg-purple-500/10' },
    { label: 'Appointments', value: '—', icon: Calendar, color: 'text-pink-500', bg: 'bg-pink-500/10' },
    { label: 'Avg Duration (min)', value: '—', icon: Clock, color: 'text-teal-500', bg: 'bg-teal-500/10' },
  ]

  return (
    <Layout>
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Dashboard</h1>
          <p className="text-muted-foreground mt-1">Real-time call center metrics and monitoring</p>
          <p role="status" className="text-sm text-muted-foreground mt-2">
            {connection === 'connected' ? 'Backend connected. Other metrics are not yet available.' : connection === 'loading' ? 'Connecting to backend…' : connection === 'unauthorized' ? 'Access denied. Enter a valid operator token.' : connection === 'locked' ? 'Enter an operator token to view live data.' : 'Backend unavailable. Retrying automatically.'}
          </p>
        </div>
        
        {!operatorToken ? (
          <form className="bg-secondary/30 border border-border rounded-lg p-4 flex flex-wrap items-end gap-3" onSubmit={(event) => {
            event.preventDefault()
            if (!tokenInput.trim()) return
            setOperatorToken(tokenInput.trim())
            setTokenInput('')
          }}>
            <div className="flex flex-col gap-1">
              <label htmlFor="operator-token" className="text-sm font-medium">Operator token</label>
              <input id="operator-token" type="password" autoComplete="off" value={tokenInput}
                onChange={(event) => setTokenInput(event.target.value)}
                className="px-3 py-2 bg-background border border-border rounded-lg text-sm" />
            </div>
            <button type="submit" className="px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm">Connect</button>
            <p className="text-xs text-muted-foreground">Kept in memory for this tab only. Use a trusted, secure connection.</p>
          </form>
        ) : (
          <button type="button" onClick={() => { setOperatorToken(''); setActiveCalls([]); setConnection('locked') }}
            className="px-4 py-2 border border-border rounded-lg text-sm">Disconnect</button>
        )}

        {/* Stats Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {statCards.map((stat) => {
            const Icon = stat.icon
            return (
              <div
                key={stat.label}
                className="bg-secondary/30 border border-border rounded-lg p-6 hover:shadow-md transition-all"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-muted-foreground">{stat.label}</p>
                    <p className="text-3xl font-bold text-foreground mt-2">{stat.value}</p>
                  </div>
                  <div className={`${stat.bg} p-3 rounded-lg`}>
                    <Icon className={`w-6 h-6 ${stat.color}`} />
                  </div>
                </div>
              </div>
            )
          })}
        </div>
        
        {/* Active Calls Section */}
        <div className="bg-secondary/30 border border-border rounded-lg p-6">
          <h2 className="text-xl font-semibold text-foreground mb-4 flex items-center">
            <Phone className="w-5 h-5 mr-2 text-green-500" />
            Active Calls ({connection === 'connected' ? activeCalls.length : '—'})
          </h2>
          
          {connection !== 'connected' ? (
            <p className="text-center py-8 text-muted-foreground">{connection === 'loading' ? 'Loading calls…' : 'Call data unavailable'}</p>
          ) : activeCalls.length === 0 ? (
            <div className="text-center py-8 text-muted-foreground">
              <Phone className="w-12 h-12 mx-auto mb-3 opacity-50" />
              <p>No active calls at the moment</p>
            </div>
          ) : (
            <div className="space-y-3">
              {activeCalls.map((call) => (
                <div
                  key={call.channel_id}
                  className="bg-background border border-border rounded-lg p-4 hover:shadow-sm transition-all"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-semibold text-foreground">{call.caller_id}</p>
                      <p className="text-sm text-muted-foreground mt-1">
                        Started: {new Date(call.start_time).toLocaleTimeString()}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="px-3 py-1 bg-green-500/20 text-green-700 dark:text-green-300 rounded-full text-sm font-medium">
                        {call.status}
                      </span>
                      <div className="w-2 h-2 rounded-full bg-green-500 animate-pulse"></div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
        
        {/* Recent Activity */}
        <div className="grid md:grid-cols-2 gap-6">
          <div className="bg-secondary/30 border border-border rounded-lg p-6">
            <h3 className="text-lg font-semibold text-foreground mb-4">Recent Tickets</h3>
            <div className="space-y-3">
              <div className="text-center py-4 text-muted-foreground text-sm">
                Not available yet
              </div>
            </div>
          </div>
          
          <div className="bg-secondary/30 border border-border rounded-lg p-6">
            <h3 className="text-lg font-semibold text-foreground mb-4">Recent Leads</h3>
            <div className="space-y-3">
              <div className="text-center py-4 text-muted-foreground text-sm">
                Not available yet
              </div>
            </div>
          </div>
        </div>
      </div>
    </Layout>
  )
}