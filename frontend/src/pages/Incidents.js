import React, { useEffect, useState } from 'react';
import { Accordion, AccordionDetails, AccordionSummary, Alert, Box, Chip, LinearProgress,
    MenuItem, Pagination, Stack, TextField, Typography } from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';

const rules = {
    rule1: 'Failed login', rule2: 'Blocklisted location', rule3: 'Repeated failures',
    rule4: 'After hours', rule5: 'Failure burst', rule6: 'Rapid travel',
    fail_success: 'Success after failure'
};

export default function Incidents() {
    const [priority, setPriority] = useState('all');
    const [page, setPage] = useState(1);
    const [data, setData] = useState(null);
    const [error, setError] = useState(false);

    useEffect(() => {
        const controller = new AbortController();
        let timer;
        setData(null);
        setError(false);
        async function refresh() {
            try {
                const url = 'http://localhost:5000/api/incidents?page=' + page + '&priority=' + priority;
                const response = await fetch(url, { signal: controller.signal });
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
    }, [page, priority]);

    return <Stack spacing={2}>
        <Stack direction="row" alignItems="center" justifyContent="space-between">
            <Typography variant="h4">Incidents{data && ' (' + data.total + ')'}</Typography>
            <TextField select label="Priority" size="small" value={priority} sx={{ minWidth: 150 }}
                onChange={event => { setPriority(event.target.value); setPage(1); }}>
                <MenuItem value="all">All priorities</MenuItem>
                <MenuItem value="high">High</MenuItem>
                <MenuItem value="medium">Medium</MenuItem>
            </TextField>
        </Stack>
        <Typography color="text.secondary">Related signals for one account in a 15-minute clock window.
            Priority guides review and does not confirm compromise.</Typography>
        {error && <Alert severity="error">Refresh failed. Results may be stale. Retrying in 10 seconds.</Alert>}
        {!data && !error && <LinearProgress />}
        {data?.missing.length > 0 && <Alert severity="warning">Waiting for outputs from {data.missing.map(k => rules[k]).join(', ')}.</Alert>}
        {data?.total === 0 && !data.missing.length && <Alert severity="info">No matching incidents.</Alert>}
        <Box>
            {data?.items.map(item => <Accordion key={item.id}>
                <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                    <Stack spacing={0.5}>
                        <Stack direction="row" spacing={1} alignItems="center">
                            <Chip size="small" label={item.priority} color={item.priority === 'high' ? 'error' : 'warning'} />
                            <Typography fontWeight={600}>{item.user_id}</Typography>
                            <Typography variant="body2">{item.latest}</Typography>
                        </Stack>
                        <Typography>{item.signals.join(' / ')}</Typography>
                    </Stack>
                </AccordionSummary>
                <AccordionDetails>
                    <Typography variant="caption">ID {item.id} · Window starts {item.window} · Latest example per rule</Typography>
                    {item.evidence.map(e => <Box key={e.rule} sx={{ mt: 2 }}>
                        <Typography fontWeight={600}>{rules[e.rule]} ({e.count})</Typography>
                        <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>
                            {Object.entries(e.row).map(([k, v]) => k.replaceAll('_', ' ') + ' = ' + v).join(' · ')}
                        </Typography>
                    </Box>)}
                </AccordionDetails>
            </Accordion>)}
        </Box>
        {data?.total > data?.page_size && <Pagination page={page} count={Math.ceil(data.total / data.page_size)}
            onChange={(_, value) => setPage(value)} />}
    </Stack>;
}
