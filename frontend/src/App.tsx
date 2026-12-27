import { Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import DataAnalysis from './pages/DataAnalysis'
import Prediction from './pages/Prediction'
import Congestion from './pages/Congestion'
import AccidentRisk from './pages/AccidentRisk'
import RiskIntelligence from './pages/RiskIntelligence'
import Chatbot from './pages/Chatbot'
import Agent from './pages/Agent'
import Reports from './pages/Reports'
import History from './pages/History'
import Settings from './pages/Settings'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/data" element={<DataAnalysis />} />
        <Route path="/prediction" element={<Prediction />} />
        <Route path="/congestion" element={<Congestion />} />
        <Route path="/accident-risk" element={<AccidentRisk />} />
        <Route path="/risk-intelligence" element={<RiskIntelligence />} />
        <Route path="/chatbot" element={<Chatbot />} />
        <Route path="/agent" element={<Agent />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/history" element={<History />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<div className="card">Page not found.</div>} />
      </Route>
    </Routes>
  )
}
