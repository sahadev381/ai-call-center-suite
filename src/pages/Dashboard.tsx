import { useEffect, useState } from 'react'
import Layout from '../components/Layout'
import { Phone, Ticket, Users, Calendar, TrendingUp, Clock } from 'lucide-react'

interface Stats {
  activeCalls: number
  todayCalls: number
  openTickets: number
  newLeads: number
  scheduledAppointments: number
  avgCallDuration: number
}

const DEMO_STATS = {
  activeCalls: 0,
  todayCalls: 24,
  openTickets: 7,
  newLeads: 12,
  scheduledAppointments: 5,
  avgCallDuration: 3.2,
}

const DEMO_ACTIVE_CALLS: any[] = []

export default function Dashboard() {
  const [stats, setStats] = useState<Stats>(DEMO_STATS)
  const [activeCalls, setActiveCalls] = useState<any[]>(DEMO_ACTIVE_CALLS)
  
  useEffect(() => {
    fetchStats()
    fetchActiveCalls()
    
    const interval = setInterval(() => {
      fetchStats()
      fetchActiveCalls()
    }, 5000) // Refresh every 5 seconds
    
    return () => clearInterval(interval)
  }, [])
  
  const fetchStats = async () => {
    try {
      // Use environment variable for API URL or default to localhost
      const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000'
      const response = await fetch(`${apiUrl}/`)
      
      if (!response.ok) {
        throw new Error('Network response was not ok')
      }
      
      const data = await response.json()
      
      setStats({
        activeCalls: data.active_calls || 0,
        todayCalls: 24, // Mock data for now
        openTickets: 7, // Mock data for now
        newLeads: 12,   // Mock data for now
        scheduledAppointments: 5, // Mock data for now
        avgCallDuration: 3.2,     // Mock data for now
      })
    } catch (error) {
      // Backend not connected - likely running in preview/demo mode
      // Silently fail to demo data to avoid console spam
      setStats(prev => ({
        ...DEMO_STATS,
        // Keep any real data we might have had, or just reset to demo
        // For now, simpler to just ensure we have values
        ...prev
      }))
    }
  }
  
  const fetchActiveCalls = async () => {
    try {
      const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000'
      const response = await fetch(`${apiUrl}/calls/active`)
      
      if (!response.ok) {
        throw new Error('Network response was not ok')
      }
      
      const data = await response.json()
      setActiveCalls(data.active_calls || [])
    } catch (error) {
      // Backend not connected - use empty list or demo calls if you want to show UI
      // For now, keep it empty to not confuse user
      // setActiveCalls([]) 
    }
  }
  
  const statCards = [
    { label: 'Active Calls', value: stats.activeCalls, icon: Phone, color: 'text-green-500', bg: 'bg-green-500/10' },
    { label: "Today's Calls", value: stats.todayCalls, icon: TrendingUp, color: 'text-blue-500', bg: 'bg-blue-500/10' },
    { label: 'Open Tickets', value: stats.openTickets, icon: Ticket, color: 'text-orange-500', bg: 'bg-orange-500/10' },
    { label: 'New Leads', value: stats.newLeads, icon: Users, color: 'text-purple-500', bg: 'bg-purple-500/10' },
    { label: 'Appointments', value: stats.scheduledAppointments, icon: Calendar, color: 'text-pink-500', bg: 'bg-pink-500/10' },
    { label: 'Avg Duration (min)', value: stats.avgCallDuration, icon: Clock, color: 'text-teal-500', bg: 'bg-teal-500/10' },
  ]
  
  return (
    <Layout>
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Dashboard</h1>
          <p className="text-muted-foreground mt-1">Real-time call center metrics and monitoring</p>
        </div>
        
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
            Active Calls ({activeCalls.length})
          </h2>
          
          {activeCalls.length === 0 ? (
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
                Connect backend to see live data
              </div>
            </div>
          </div>
          
          <div className="bg-secondary/30 border border-border rounded-lg p-6">
            <h3 className="text-lg font-semibold text-foreground mb-4">Recent Leads</h3>
            <div className="space-y-3">
              <div className="text-center py-4 text-muted-foreground text-sm">
                Connect backend to see live data
              </div>
            </div>
          </div>
        </div>
      </div>
    </Layout>
  )
}