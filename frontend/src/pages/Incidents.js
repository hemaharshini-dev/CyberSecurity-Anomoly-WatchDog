import { apiFetch, base, useAccount } from '../session';
import React, { useEffect, useState } from 'react';
import { Accordion, AccordionDetails, AccordionSummary, Alert, Box, Chip, LinearProgress,
    Button, MenuItem, Pagination, Stack, TextField, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import CaseDialog from '../components/CaseDialog';
import InvestigationReport from '../components/InvestigationReport';

const rules = {
    rule1: 'Failed login', rule2: 'Blocklisted location', rule3: 'Repeated failures',
    rule4: 'After hours', rule5: 'Failure burst', rule6: 'Rapid travel',
    fail_success: 'Success after failure'
};

export default function Incidents() {
    const { role } = useAccount();
    const [priority, setPriority] = useState('all');
    const [page, setPage] = useState(1);
    const [data, setData] = useState(null);
    const [error, setError] = useState(false);
    const [history, setHistory] = useState(false);
    const [pending, setPending] = useState(false);
    const [selected, setSelected] = useState(null);
    const [reportItem, setReportItem] = useState(null);

    useEffect(() => {
        const controller = new AbortController();
        let timer;
        setData(null);
        setError(false);
        async function refresh() {
            try {
                const url = base + '/api/incidents?page=' + page + '&priority=' + priority
                    + '&view=' + (history ? 'history' : 'live') + (pending ? '&pending=1' : '');
                const response = await apiFetch(url, { signal: controller.signal });
                if (!response.ok) throw new Error();
                const next = await response.json();
                if (controller.signal.aborted) return;
                const last = Math.max(1, Math.ceil(next.total / next.page_size));
                if (page > last) setPage(last);
                else setData(next);
                setError(false);
            } catch {
                if (!controller.signal.aborted) setError(true);
            } finally {
                if (!controller.signal.aborted) timer = setTimeout(refresh, 10000);
            }
        }
        refresh();
        return () => { controller.abort(); clearTimeout(timer); };
    }, [page, priority, history, pending]);

    return <Stack spacing={2}>
        <Stack direction="row" alignItems="center" justifyContent="space-between">
            <Typography variant="h4">{history ? 'Incident history' : 'Incidents'}{data && ' (' + data.total + ')'}</Typography>
            {(history || data?.history_enabled) &&
                <Button onClick={() => { setHistory(!history); setPending(false); setPage(1); }}>
                    {history ? 'Live incidents' : 'View history'}
                </Button>}
            <TextField select label="Priority" size="small" value={priority} sx={{ minWidth: 150 }}
                onChange={event => { setPriority(event.target.value); setPage(1); }}>
                <MenuItem value="all">All priorities</MenuItem>
                <MenuItem value="high">High</MenuItem>
                <MenuItem value="medium">Medium</MenuItem>
            </TextField>
        </Stack>
        {history && <Button aria-pressed={pending} variant={pending ? 'contained' : 'outlined'}
            onClick={() => { setPending(!pending); setPage(1); }}>
            {pending ? 'Show all incidents' : 'Pending approvals'}
        </Button>}
        <Typography color="text.secondary">Related signals for one account in a 15-minute clock window.
            Priority guides review and does not confirm compromise.</Typography>
        {error && <Alert severity="error">Refresh failed. Results may be stale. Retrying in 10 seconds.</Alert>}
        {data?.history_enabled && data.archive_status === 'error' &&
            <Alert severity="warning">History sync failed. Live results are available while the server retries.</Alert>}
        {data?.history_enabled && data.archive_status === 'waiting' &&
            <Alert severity="info">Waiting for a complete set of detection files to save history.</Alert>}
        {!data && !error && <LinearProgress />}
        {data?.missing.length > 0 && <Alert severity="warning">Waiting for outputs from {data.missing.map(k => rules[k]).join(', ')}.</Alert>}
        {data?.total === 0 && !data.missing.length && <Alert severity="info">No matching incidents.</Alert>}
        <Box>
            {data?.items.map(item => <Accordion key={(item.source || '') + ':' + item.id}>
                <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                    <Stack spacing={0.5}>
                        <Stack direction="row" spacing={1} alignItems="center">
                            <Chip size="small" label={item.priority} color={item.priority === 'high' ? 'error' : 'warning'} />
                            <Typography fontWeight={600}>{item.user_id}</Typography>
                            <Typography variant="body2">{item.latest}</Typography>
                        </Stack>
                        <Typography>{item.signals.join(' / ')}</Typography>
                        {item.remediation && <Typography variant="body2">
                            {item.remediation.state} · {item.remediation.action} · Requested by {item.remediation.requester}
                        </Typography>}
                        {item.source && <Typography variant="body2">
                            {item.status || 'Open'} · {item.assignee || 'Unassigned'}
                        </Typography>}
                        {item.source && <Typography variant="caption">
                            {item.source} · {item.withdrawn_at ? 'Withdrawn' : 'Last recorded'} · {new Date(item.updated_at).toLocaleString()}
                        </Typography>}
                    </Stack>
                </AccordionSummary>
                <AccordionDetails>
                    {item.source && <Box mb={2}>
                        <Button variant="outlined" onClick={() => setSelected(item)}>{role === 'viewer' ? 'View case' : 'Manage case'}</Button>
                        <Button sx={{ ml: 1 }} onClick={() => setReportItem(item)}>Investigation report</Button>
                    </Box>}
                    <Typography variant="caption">ID {item.id} · Window starts {item.window} · Latest example per rule</Typography>
                    {item.evidence.map(e => <Box key={e.rule} sx={{ mt: 2 }}>
                        <Typography fontWeight={600}>{rules[e.rule] || e.row.rule_name} ({e.count})</Typography>
                        <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>
                            {Object.entries(e.row).map(([k, v]) => k.replaceAll('_', ' ') + ' = ' + v).join(' · ')}
                        </Typography>
                    </Box>)}
                </AccordionDetails>
            </Accordion>)}
        </Box>
        {reportItem && <InvestigationReport item={reportItem} onClose={() => setReportItem(null)} />}
        {selected && <CaseDialog item={selected} onClose={() => setSelected(null)}
            onSaved={record => setData(current => current && ({
                ...current,
                items: current.items.map(item => item.id === selected.id && item.source === selected.source
                    ? { ...item, status: record.status, assignee: record.assignee, remediation: record.remediation } : item)
            }))} />}
        {data?.total > data?.page_size && <Pagination page={page} count={Math.ceil(data.total / data.page_size)}
            onChange={(_, value) => setPage(value)} />}
    </Stack>;
}
