import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Badge, Box, Button, Chip, Divider, Drawer, IconButton, Snackbar, Stack, Typography } from '@mui/material';
import NotificationsIcon from '@mui/icons-material/Notifications';
import { apiFetch, base } from '../session';

const url = base + '/api/inbox';

export default function Inbox() {
    const [open, setOpen] = useState(false);
    const [data, setData] = useState({ items: [], unread: 0 });
    const [desktop, setDesktop] = useState(false);
    const [error, setError] = useState(false);
    const [toast, setToast] = useState('');
    const newest = useRef(null);
    const alerts = useRef(false);
    const sequence = useRef(0);

    const refresh = useCallback(async (before = 0) => {
        const request = ++sequence.current;
        try {
            const result = await apiFetch(url + (before ? '?before=' + before : ''));
            if (!result.ok) throw new Error();
            const page = await result.json();
            if (request !== sequence.current) return;
            setError(false);
            if (before) {
                setData(prev => ({ ...page, items: [...prev.items, ...page.items] }));
                return;
            }
            const fresh = page.items.filter(n => !n.read && n.id > newest.current);
            if (newest.current !== null && fresh.length) {
                setToast(fresh.length === 1 ? 'New ' + fresh[0].priority + ' priority incident' : 'New incidents in your inbox');
                if (alerts.current && fresh.some(n => n.priority === 'high')) {
                    try {
                        new window.Notification('SentinelOps', {
                            body: 'High priority incident. Open the inbox to review.', tag: 'sentinel-high'
                        });
                    } catch {
                        alerts.current = false;
                        setDesktop(false);
                    }
                }
            }
            newest.current = page.items[0]?.id || 0;
            setData(prev => {
                const last = page.items[page.items.length - 1]?.id;
                const older = prev.items.filter(n => n.id < last);
                return older.length ? { ...page, items: [...page.items, ...older], more: prev.more } : page;
            });
        } catch {
            if (request === sequence.current) setError(true);
        }
    }, []);

    useEffect(() => {
        const requests = sequence;
        refresh();
        const stream = window.EventSource && new window.EventSource(url + '/stream', { withCredentials: true });
        if (stream) stream.onmessage = () => refresh();
        const timer = setInterval(() => refresh(), 15000);
        return () => { requests.current++; clearInterval(timer); stream?.close(); };
    }, [refresh]);

    async function mark(id, through = false) {
        try {
            const response = await apiFetch(url + '/read', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, through })
            });
            if (!response.ok) throw new Error();
            setData(prev => ({ ...prev, items: prev.items.map(n =>
                (through ? n.id <= id : n.id === id) ? { ...n, read: true } : n) }));
            refresh();
        } catch { setError(true); }
    }

    async function toggleDesktop() {
        try {
            alerts.current = !desktop && await window.Notification.requestPermission() === 'granted';
        } catch { alerts.current = false; }
        if (!desktop && !alerts.current) setToast('Desktop permission unavailable. In-app alerts remain active.');
        setDesktop(alerts.current);
    }

    return <>
        <IconButton aria-label={'Incident inbox, ' + data.unread + ' unread'} color="inherit" onClick={() => setOpen(true)}>
            <Badge badgeContent={data.unread} color="error"><NotificationsIcon /></Badge>
        </IconButton>
        <Drawer anchor="right" open={open} onClose={() => setOpen(false)}>
            <Stack sx={{ width: 'min(420px, 95vw)', boxSizing: 'border-box', p: 2 }} spacing={1.5}>
                <Stack direction="row" alignItems="center" justifyContent="space-between">
                    <Typography variant="h6">Incident inbox ({data.unread})</Typography>
                    <Button onClick={() => setOpen(false)}>Close</Button>
                </Stack>
                {error && <Alert severity="warning">Inbox unavailable. Retrying automatically.</Alert>}
                {window.Notification && <Button variant="outlined" onClick={toggleDesktop}>
                    {desktop ? 'Mute desktop alerts' : 'Enable high priority desktop alerts'}
                </Button>}
                <Button disabled={!data.unread || !data.items.length} onClick={() => mark(data.items[0].id, true)}>Mark all read</Button>
                {!data.items.length && !error && <Typography>No incident notifications yet.</Typography>}
                {data.items.map(n => <Box key={n.id}>
                    <Divider sx={{ mb: 1 }} />
                    <Stack direction="row" spacing={1} alignItems="center">
                        <Chip size="small" label={n.priority} color={n.priority === 'high' ? 'error' : 'warning'} />
                        <Typography fontWeight={n.read ? 400 : 700}>{n.user_id}</Typography>
                    </Stack>
                    <Typography variant="body2">{n.signals.join(' / ')}</Typography>
                    <Typography variant="caption" display="block">{n.source} · {n.latest} · {n.incident}</Typography>
                    {!n.read && <Button size="small" onClick={() => mark(n.id)}>Mark read</Button>}
                </Box>)}
                {data.more && <Button onClick={() => refresh(data.items[data.items.length - 1].id)}>Load older</Button>}
            </Stack>
        </Drawer>
        <Snackbar open={!!toast} autoHideDuration={6000} message={toast} onClose={() => setToast('')}
            action={<Button color="inherit" onClick={() => { setOpen(true); setToast(''); }}>Inbox</Button>} />
    </>;
}
