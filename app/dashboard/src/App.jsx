import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Header from './components/Header';
import Footer from './components/Footer';
import Outlook from './pages/Outlook';
import Overview from './pages/Overview';
import RiskMap from './pages/RiskMap';
import Trends from './pages/Trends';
import Drivers from './pages/Drivers';
import ScenarioTool from './pages/ScenarioTool';
import InvestmentOverlay from './pages/InvestmentOverlay';
import OutbreakSignals from './pages/OutbreakSignals';
import Chat from './pages/Chat';
import Methods from './pages/Methods';

function Page({ title, sub, children }) {
  return (
    <div className="page">
      {title && <h1 className="page-title">{title}</h1>}
      {sub && <p className="page-sub">{sub}</p>}
      {children}
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <div className="app-shell">
        <Header />
        <main>
          <Routes>
            <Route path="/" element={<Outlook />} />
            <Route path="/history" element={<Page><Trends /></Page>} />
            <Route path="/research" element={<Page title="The forecasting model" sub="SARIMA forecast from the last observed month, and how it did on years it never saw (2016–2021)."><Overview /></Page>} />
            <Route path="/evidence" element={<Page><Drivers /></Page>} />
            <Route path="/chat" element={<Page><Chat /></Page>} />
            <Route path="/methods" element={<Page><Methods /></Page>} />
            <Route path="/map" element={<Page title="District risk map" sub="Demo of the original 64-district design (synthetic data)."><RiskMap /></Page>} />
            <Route path="/scenario" element={<Page title="What-if scenario" sub="Illustrative demo (synthetic data)."><ScenarioTool /></Page>} />
            <Route path="/investment" element={<Page title="World Bank overlay" sub="Demo (synthetic data)."><InvestmentOverlay /></Page>} />
            <Route path="/signals" element={<Page title="Outbreak text signals" sub="Demo (synthetic data)."><OutbreakSignals /></Page>} />
            <Route path="/trends" element={<Navigate to="/history" replace />} />
            <Route path="/drivers" element={<Navigate to="/evidence" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
        <Footer />
      </div>
    </BrowserRouter>
  );
}
