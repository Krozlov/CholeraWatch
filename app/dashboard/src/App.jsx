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
      case '/': return 'National Early Warning Surveillance Overview';
      case '/map': return 'District Cholera / AWD Risk Choropleth';
      case '/trends': return 'Historical Seasonality & Cross-Correlation';
      case '/drivers': return 'Explainable AI: Global Feature Attributions (TreeSHAP)';
      case '/scenario': return 'Counterfactual Flood & WASH Scenario Simulator';
      case '/investment': return 'Multilateral Disaster & WASH Investment Overlay';
      case '/signals': return 'Zero-Shot Text Classification & Outbreak Signals';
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
