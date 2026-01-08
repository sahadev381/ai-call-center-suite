import Layout from '../components/Layout'
import { Calendar, CalendarCheck } from 'lucide-react'

export default function Appointments() {
  return (
    <Layout>
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Appointments</h1>
          <p className="text-muted-foreground mt-1">Technician visits scheduled by AI assistant</p>
        </div>
        
        <div className="bg-secondary/30 border border-border rounded-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Calendar className="w-5 h-5 text-primary" />
              <h2 className="text-xl font-semibold text-foreground">Scheduled Appointments</h2>
            </div>
            <select className="px-3 py-2 bg-background border border-border rounded-lg text-sm text-foreground">
              <option>All</option>
              <option>Today</option>
              <option>This Week</option>
              <option>This Month</option>
            </select>
          </div>
          
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-secondary/50 border-b border-border">
                <tr>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Customer</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Phone</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Date</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Time Slot</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Purpose</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Status</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-border">
                  <td colSpan={6} className="px-4 py-8 text-center text-muted-foreground">
                    <CalendarCheck className="w-12 h-12 mx-auto mb-3 opacity-30" />
                    <p>No appointments scheduled</p>
                    <p className="text-sm mt-1">AI will schedule appointments when customers request service visits</p>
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
