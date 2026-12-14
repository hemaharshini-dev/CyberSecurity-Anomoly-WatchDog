import React from 'react';
import AnomalyRuleCard from '../components/AnomalyRuleCard';
import { Stack, Tab, Tabs, Typography } from '@mui/material';
import Overview from '../components/Overview';

const rules = [
    { title: 'Custom alerts', endpoint: '/api/custom-alerts' },
    { title: 'Rule 1: Failed Logins', endpoint: '/api/rule1' },
    { title: 'Rule 2: Logins from Blacklisted Locations', endpoint: '/api/rule2' },
    { title: 'Rule 3: Multiple Failed Logins', endpoint: '/api/rule3' },
    { title: 'Rule 4: Logins Outside Business Hours', endpoint: '/api/rule4' },
    { title: 'Rule 5: Multiple Failed Logins in 5-min Window', endpoint: '/api/rule5' },
    { title: 'Rule: Failed then Successful Login', endpoint: '/api/fail_success' },
    { title: 'Rule 6: Geographically Impossible Logins', endpoint: '/api/rule6' },
];

const Dashboard = () => {
  const [tab, setTab] = React.useState(0);
  return (
    <>
      <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="space-between"
        alignItems={{ sm: 'center' }} sx={{ mb: 1, borderBottom: 1, borderColor: 'divider' }}>
        <Typography component="h1" variant="h4" sx={{ pb: 1 }}>Security dashboard</Typography>
        <Tabs value={tab} onChange={(_, value) => setTab(value)} aria-label="Dashboard views">
          <Tab label="Overview" /><Tab label="Rule details" />
        </Tabs>
      </Stack>
      {tab === 0 ? <Overview /> : rules.map(rule => (
          <AnomalyRuleCard key={rule.title} title={rule.title} endpoint={rule.endpoint} />
      ))}
    </>
  );
};

export default Dashboard;
