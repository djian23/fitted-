import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Sidebar from './components/Sidebar'
import Dashboard from './pages/Dashboard'
import Brands from './pages/Brands'
import Creators from './pages/Creators'
import Inbox from './pages/Inbox'
import Sequences from './pages/Sequences'
import Jobs from './pages/Jobs'

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-bg">
        <Sidebar />
        <main className="flex-1 overflow-y-auto">
          <Routes>
            <Route path="/"          element={<Dashboard />} />
            <Route path="/brands"    element={<Brands />} />
            <Route path="/creators"  element={<Creators />} />
            <Route path="/inbox"     element={<Inbox />} />
            <Route path="/sequences" element={<Sequences />} />
            <Route path="/jobs"      element={<Jobs />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
