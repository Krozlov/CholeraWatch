import React from 'react';
import { BrowserRouter, Routes, Route, useLocation } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Topbar from './components/Topbar';
import Overview from './pages/Overview';
import RiskMap from './pages/RiskMap';
import Trends from './pages/Trends';
import Drivers from './pages/Drivers';
import ScenarioTool from './pages/ScenarioTool';
import InvestmentOverlay from './pages/InvestmentOverlay';
import OutbreakSignals from './pages/OutbreakSignals';
import Chat from './pages/Chat';
import Methods from './pages/Methods';

function Layout() {
  const location = useLocation();

  const getPageTitle = (path) => {
    switch (path) {
      case '/': return 'Cholera Forecast Overview (real icddr,b data)';
      case '/map': return 'District Risk Map (demo, synthetic data)';
      case '/trends': return 'Seasonality and Long-Term Trend';
      case '/drivers': return 'Evidence: Model Comparison and Climate Lags';
      case '/scenario': return 'What-If Scenario (illustrative demo)';
      case '/investment': return 'World Bank Overlay (demo)';
      case '/signals': return 'Outbreak Text Signals (demo)';
      case '/chat': return 'Decision Support Chatbot (RAG + Qwen 2.5)';
      case '/methods': return 'Methods, Data Sources & Limitations';
      default: return 'CholeraWatch Dashboard';
    }
  };

  return (
    <div className="dashboard-layout">
      <Sidebar />
      <div className="main-content">
        <Topbar title={getPageTitle(location.pathname)} />
        <main className="content-body">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/map" element={<RiskMap />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/drivers" element={<Drivers />} />
            <Route path="/scenario" element={<ScenarioTool />} />
            <Route path="/investment" element={<InvestmentOverlay />} />
            <Route path="/signals" element={<OutbreakSignals />} />
            <Route path="/chat" element={<Chat />} />
            <Route path="/methods" element={<Methods />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Layout />
    </BrowserRouter>
  );
}
