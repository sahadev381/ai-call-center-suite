import { ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Phone, Ticket, Users, Calendar, LayoutDashboard } from 'lucide-react'

interface LayoutProps {
  children: ReactNode
}

export default function Layout({ children }: LayoutProps) {
  const location = useLocation()
  
  const navItems = [
    { path: '/', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/calls', label: 'Call Logs', icon: Phone },
    { path: '/tickets', label: 'Tickets', icon: Ticket },
    { path: '/leads', label: 'Leads', icon: Users },
    { path: '/appointments', label: 'Appointments', icon: Calendar },
  ]
  
  return (
    <div className="flex h-screen bg-background">
      {/* Sidebar */}
      <aside className="w-64 h-screen flex flex-col border-r border-border bg-secondary/30">
        <div className="h-16 border-b border-border flex items-center px-6">
          <Phone className="w-6 h-6 text-primary mr-2" />
          <h1 className="text-lg font-semibold text-foreground">AI Call Center</h1>
        </div>
        
        <nav className="flex-1 overflow-y-auto p-4">
          {navItems.map((item) => {
            const Icon = item.icon
            const isActive = location.pathname === item.path
            
            return (
              <Link
                key={item.path}
                to={item.path}
                className={`flex items-center px-4 py-3 mb-2 rounded-lg transition-all ${
                  isActive
                    ? 'bg-primary text-primary-foreground shadow-sm'
                    : 'text-foreground hover:bg-secondary'
                }`}
              >
                <Icon className="w-5 h-5 mr-3" />
                <span className="font-medium">{item.label}</span>
              </Link>
            )
          })}
        </nav>
        
        <div className="p-4 border-t border-border">
          <div className="text-xs text-muted-foreground">
            <p>Backend Status</p>
            <div className="flex items-center mt-2">
              <div className="w-2 h-2 rounded-full bg-green-500 mr-2"></div>
              <span className="text-foreground">Online</span>
            </div>
          </div>
        </div>
      </aside>
      
      {/* Main Content */}
      <div className="flex-1 h-screen flex flex-col overflow-hidden">
        <header className="h-16 border-b border-border flex items-center justify-between px-6 bg-background">
          <div className="text-sm text-muted-foreground">
            ISP AI Call Center Suite
          </div>
          <div className="flex items-center gap-4">
            <span className="text-sm text-muted-foreground">Admin</span>
          </div>
        </header>
        
        <main className="flex-1 overflow-y-auto p-6">
          {children}
        </main>
      </div>
    </div>
  )
}
