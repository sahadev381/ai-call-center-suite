import Layout from '../components/Layout'
import { Ticket, AlertCircle } from 'lucide-react'

export default function Tickets() {
  return (
    <Layout>
      <div className="space-y-6">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Support Tickets</h1>
          <p className="text-muted-foreground mt-1">Manage customer support tickets created by AI</p>
        </div>
        
        <div className="bg-secondary/30 border border-border rounded-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Ticket className="w-5 h-5 text-primary" />
              <h2 className="text-xl font-semibold text-foreground">All Tickets</h2>
            </div>
            <div className="flex gap-2">
              <select className="px-3 py-2 bg-background border border-border rounded-lg text-sm text-foreground">
                <option>All Status</option>
                <option>Open</option>
                <option>In Progress</option>
                <option>Resolved</option>
                <option>Closed</option>
              </select>
              <select className="px-3 py-2 bg-background border border-border rounded-lg text-sm text-foreground">
                <option>All Priority</option>
                <option>Critical</option>
                <option>High</option>
                <option>Medium</option>
                <option>Low</option>
              </select>
            </div>
          </div>
          
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-secondary/50 border-b border-border">
                <tr>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Ticket #</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Customer</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Issue</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Priority</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Status</th>
                  <th className="px-4 py-3 text-left text-sm font-semibold text-foreground">Created</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-border">
                  <td colSpan={6} className="px-4 py-8 text-center text-muted-foreground">
                    <Ticket className="w-12 h-12 mx-auto mb-3 opacity-30" />
                    <p>No tickets found</p>
                    <p className="text-sm mt-1">AI-created tickets will appear here</p>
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
