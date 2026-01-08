import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import CallLogs from './pages/CallLogs'
import Tickets from './pages/Tickets'
import Leads from './pages/Leads'
import Appointments from './pages/Appointments'

function App() {
  return (
    <Router>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/calls" element={<CallLogs />} />
        <Route path="/tickets" element={<Tickets />} />
        <Route path="/leads" element={<Leads />} />
        <Route path="/appointments" element={<Appointments />} />
      </Routes>
    </Router>
  )
}

export default App 