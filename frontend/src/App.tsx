import { Link, Route, Routes } from 'react-router-dom'
import { NotFoundPage } from './pages/NotFoundPage'
import { RfqListPage } from './pages/RfqListPage'

export default function App() {
  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="wordmark">
            Quotewise
          </Link>
          <span className="tagline">Compare supplier quotes for every RFQ</span>
        </div>
      </header>
      <main className="main">
        <Routes>
          <Route path="/" element={<RfqListPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </main>
    </div>
  )
}
