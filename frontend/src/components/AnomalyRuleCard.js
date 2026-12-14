import { apiFetch, base, useAccount } from '../session';

import React, { useState, useEffect } from 'react';
import { Alert, Button, Card, CardContent, Typography } from '@mui/material';
import AnomalyTable from './AnomalyTable';

const API_BASE_URL = base;

const AnomalyRuleCard = ({ title, endpoint }) => {
    const { role } = useAccount();
    const [anomalies, setAnomalies] = useState([]);
    const [error, setError] = useState(null);
    const [summary, setSummary] = useState(null);
    const [busy, setBusy] = useState(false);

    const explain = async () => {
        setBusy(true);
        try {
            const response = await apiFetch(API_BASE_URL + endpoint + '/explain', { method: 'POST' });
            if (!response.ok) throw new Error();
            setSummary(await response.json());
        } catch {
            setSummary({ source: 'local', summary: 'Could not load the summary. Try again.' });
        } finally {
            setBusy(false);
        }
    };

    useEffect(() => {
        const fetchData = async () => {
            try {
                const response = await apiFetch(`${API_BASE_URL}${endpoint}`);
                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }
                const data = await response.json();
                setAnomalies(data);
                setError(null);
            } catch (e) {
                setError(e.message);
            }
        };

        fetchData();
        const interval = setInterval(fetchData, 10000); // Poll every 10 seconds

        return () => clearInterval(interval);
    }, [endpoint]);

    return (
        <Card sx={{ mb: 2 }}>
            <CardContent>
                <Typography variant="h6" component="div" sx={{ mb: 2 }}>
                    {title}
                </Typography>
                {error && <Typography color="error">Error fetching data: {error}</Typography>}
                {role !== 'viewer' && endpoint !== '/api/custom-alerts' && <>
                <Button variant="outlined" disabled={busy || !!error || !anomalies.length}
                    onClick={explain} sx={{ mb: 1 }}>
                    {busy ? 'Summarizing…' : 'Explain with Groq'}
                </Button>
                <Typography variant="caption" display="block" sx={{ mb: 2 }}>
                    Shares only the rule description and matching row count.
                </Typography>
                </>}
                {summary && (summary.count === undefined || summary.count === anomalies.length) &&
                    <Alert severity={summary.source === 'Groq' ? 'info' : 'warning'}
                        onClose={() => setSummary(null)} sx={{ mb: 2 }}>
                        <strong>{summary.source === 'Groq' ? 'Groq · ' + summary.count + ' matching rows' : 'Local summary'}</strong>
                        <Typography variant="body2">{summary.summary}</Typography>
                    </Alert>}
                <AnomalyTable anomalies={anomalies} />
            </CardContent>
        </Card>
    );
};

export default AnomalyRuleCard;
