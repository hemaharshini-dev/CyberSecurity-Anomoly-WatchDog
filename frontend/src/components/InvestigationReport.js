import React, { useEffect, useState } from 'react';
import { Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle,
    Divider, LinearProgress, MenuItem, Stack, TextField, Typography } from '@mui/material';
import { apiFetch, base, useAccount } from '../session';

const headings = { risk: 'Possible risk', benign: 'Alternative explanation', check: 'Verification step' };
const date = value => new Date(value).toLocaleString();
const measurements = tool => Object.entries(tool.data).map(([rule, values]) =>
    '[' + rule + '] ' + Object.entries(values).map(([key, value]) =>
        key.replace(/_/g, ' ') + ' ' + value).join(', ')).join(' · ');
const describe = fact => [
    '[' + fact.rule + '] ' + fact.description,
    fact.count + ' matching rows', 'Latest ' + fact.latest,
    fact.elapsed_seconds !== undefined && 'Latest pair: ' + fact.distance_km + ' km in ' + fact.elapsed_seconds + ' seconds'
].filter(Boolean).join(' · ');

function download(item, report) {
    const { facts, analysis } = report;
    const lines = [
        'SentinelOps investigation report', item.source + ' / ' + item.id, 'Account: ' + item.user_id,
        'Evidence version: ' + report.version, 'Report created: ' + report.created_at,
        'Window starts: ' + facts.window, 'Review priority: ' + facts.priority,
        report.withdrawn ? 'Withdrawn at time of review' : '',
        report.current !== report.version ? 'Historical evidence' : '',
        '', 'Evidence', ...facts.evidence.map(describe), facts.limitation,
        '', 'Analyst checklist', ...facts.checks
    ];
    if (analysis) {
        lines.push('', 'Unverified Groq analysis', report.model + ' / ' + report.analyzed_at,
            'Requested by: ' + report.requested_by);
        (analysis.tools || []).forEach(tool => lines.push(tool.label, measurements(tool)));
        Object.entries(headings).forEach(([k, label]) =>
            lines.push(label + ': ' + analysis[k].text + ' [' + analysis[k].refs.join(', ') + ']'));
    }
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' }));
    link.download = 'investigation-' + item.id + '-' + report.version.slice(0, 8) + '.txt';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export default function InvestigationReport({ item, onClose }) {
    const { role } = useAccount();
    const [report, setReport] = useState(null);
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(true);
    const [version, setVersion] = useState(item.version || '');
    const [reload, setReload] = useState(0);
    const url = base + '/api/incidents/' + encodeURIComponent(item.id) + '/report?source=' + encodeURIComponent(item.source);

    useEffect(() => {
        const controller = new AbortController();
        setError('');
        setBusy(true);
        setReport(null);
        apiFetch(url + (version ? '&version=' + version : ''), { signal: controller.signal })
            .then(async response => {
                const data = await response.json();
                if (!response.ok) throw new Error(data.error);
                if (!controller.signal.aborted) setReport(data);
            })
            .catch(() => { if (!controller.signal.aborted) setError('Could not load the report.'); })
            .finally(() => { if (!controller.signal.aborted) setBusy(false); });
        return () => controller.abort();
    }, [url, version, reload]);

    async function investigate() {
        setBusy(true);
        setError('');
        try {
            const response = await apiFetch(url + '&version=' + report.version, { method: 'POST' });
            const data = await response.json();
            if (!response.ok) setError(data.error || 'Analysis unavailable.');
            else setReport(data);
        } catch {
            setError('Could not confirm the analysis. Refresh before trying again.');
        } finally {
            setBusy(false);
        }
    }

    return <Dialog open fullWidth maxWidth="md" onClose={onClose}>
        <DialogTitle>Investigation report · {item.user_id}</DialogTitle>
        <DialogContent dividers>
            <Stack spacing={2}>
                {busy && <LinearProgress />}
                {error && <Alert severity="warning">{error}</Alert>}
                {report && <>
                    <Typography variant="caption">{item.source} · {item.id} · {report.facts.priority} priority · Window starts {report.facts.window}</Typography>
                    <TextField select label="Evidence version" value={report.version} disabled={busy}
                        onChange={e => setVersion(e.target.value)}>
                        {report.versions.map(v => <MenuItem key={v.key} value={v.key}>
                            {date(v.at)} · {v.key.slice(0, 8)} {v.key === report.current ? '(current)' : ''}
                        </MenuItem>)}
                    </TextField>
                    {report.withdrawn && <Alert severity="warning">This detection was withdrawn.</Alert>}
                    {report.version !== report.current && <Alert severity="info">Viewing historical evidence.</Alert>}
                    <Typography variant="h6">Observed evidence</Typography>
                    {report.facts.evidence.map(e => <Typography key={e.rule}>{describe(e)}</Typography>)}
                    <Typography color="text.secondary">{report.facts.limitation}</Typography>
                    <Typography variant="h6">Analyst checklist</Typography>
                    <Box component="ul">{report.facts.checks.map(check => <li key={check}>{check}</li>)}</Box>
                    <Divider />
                    {report.analysis ? <>
                        <Typography variant="h6">Groq analysis · Requires review</Typography>
                        <Typography variant="caption">{report.model} · {date(report.analyzed_at)} · Requested by {report.requested_by}</Typography>
                        {report.analysis.tools?.length > 0 && <Box>
                            <Typography fontWeight={600}>Local evidence checks</Typography>
                            {report.analysis.tools.map(tool => <Box key={tool.name} mt={1}>
                                <Typography variant="body2">{tool.label}</Typography>
                                <Typography color="text.secondary">{measurements(tool)}</Typography>
                            </Box>)}
                        </Box>}
                        {Object.entries(headings).map(([k, label]) => <Box key={k}>
                            <Typography fontWeight={600}>{label}</Typography>
                            <Typography>{report.analysis[k].text} [{report.analysis[k].refs.join(', ')}]</Typography>
                        </Box>)}
                    </> : role !== 'viewer' && report.current === report.version && !report.withdrawn && <>
                        <Typography variant="body2">Groq selects local checks and reviews their results in up to two requests. It receives rule descriptions and may receive counts, custom measurements, relative timing and travel distance and duration. Account names, locations and notes stay local.</Typography>
                        <Button variant="contained" disabled={busy} onClick={investigate}>Analyze with Groq</Button>
                    </>}
                </>}
            </Stack>
        </DialogContent>
        <DialogActions>
            <Button disabled={busy} onClick={() => { setVersion(''); setReload(n => n + 1); }}>Refresh latest</Button>
            <Button disabled={!report} onClick={() => download(item, report)}>Download report</Button>
            <Button onClick={onClose}>Done</Button>
        </DialogActions>
    </Dialog>;
}
