import SignIn from './SignIn';
import { useAccount } from './session';
import React from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import Incidents from './pages/Incidents';
import Visualizations from './pages/Visualizations';
import LogViewer from './pages/LogViewer';
import RuleManagement from './pages/RuleManagement';
import NotificationManagement from './pages/NotificationManagement';

function Workspace() {
  const { role } = useAccount();
  return (
    <Router>
      <Layout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/incidents" element={<Incidents />} />
          <Route path="/visualizations" element={<Visualizations />} />
          {role !== 'viewer' && <Route path="/logs" element={<LogViewer />} />}
          {role === 'admin' && <Route path="/rules" element={<RuleManagement />} />}
          {role === 'admin' && <Route path="/notifications" element={<NotificationManagement />} />}
          <Route path="*" element={<Dashboard />} />
        </Routes>
      </Layout>
    </Router>
  );
}

export default function App() {
  return <SignIn><Workspace /></SignIn>;
}
