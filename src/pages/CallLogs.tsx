import Layout from '../components/Layout'
import { Phone, Clock } from 'lucide-react'

export default function CallLogs() {
  return (
    <Layout>
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Call Logs</h1>
          <p className="text-muted-foreground mt-1">View all incoming call records and transcripts</p>
        </div>
        
        <div className="bg-secondary/30 border border-border rounded-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Phone className="w-5 h-5 text-primary" />
              <h2 className="text-xl font-semibold text-foreground">Call History</h2>
            </div>
            <select className="px-3 py-2 bg-background border border-border rounded-lg text-sm text-foreground">
              <option>All Time</option>
              <option>Today</option>
              <option>This Week</option>
              <option>This Month</option>
            </select>
          </div>
          
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-secondary/50 border-b border-border">
                <tr>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Caller ID</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Type</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Start Time</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Duration</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Status</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Actions</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-border">
                  <td colSpan={6} className="px-4 py-8 text-center text-muted-foreground">
                    <Phone className="w-12 h-12 mx-auto mb-3 opacity-30" />
                    <p>No call logs available</p>
                    <p className="text-sm mt-1">Logs will appear here once calls are processed</p>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </Layout>
  )
}
