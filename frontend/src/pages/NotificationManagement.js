import React, { useEffect, useState } from 'react';
import { Alert, Button, FormControlLabel, MenuItem, Paper, Stack, Switch, TextField, Typography } from '@mui/material';
import { apiFetch, base } from '../session';

const url = base + '/api/notifications';
const initial = { type: 'Email', recipient: '', enabled: false, priority: 'high',
    message_template: 'SentinelOps: {priority} priority incident {incident_id} at {timestamp}.' };

export default function NotificationManagement() {
    const [routes, setRoutes] = useState([]);
    const [form, setForm] = useState(initial);
    const [status, setStatus] = useState(null);
    const [error, setError] = useState('');
    const [busy, setBusy] = useState(false);

    async function load() {
        const response = await apiFetch(url);
        if (!response.ok) throw new Error('Cannot load recipients.');
        setRoutes(await response.json());
    }
    useEffect(() => {
        load().catch(e => setError(e.message));
        async function refresh() {
            try {
                const response = await apiFetch(url + '/status');
                if (!response.ok) throw new Error();
                setStatus(await response.json());
            } catch { setStatus(null); }
        }
        refresh();
        const timer = setInterval(refresh, 10000);
        return () => clearInterval(timer);
    }, []);

    async function save(event, remove) {
        event.preventDefault();
        if (remove && !window.confirm('Remove ' + remove.recipient + '?')) return;
        setBusy(true);
        setError('');
        try {
            const id = remove?.id || form.id;
            const response = await apiFetch(id ? url + '/' + encodeURIComponent(id) : url, {
                method: remove ? 'DELETE' : id ? 'PUT' : 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: remove ? undefined : JSON.stringify(form)
            });
            if (!response.ok) throw new Error((await response.json()).error || 'Could not save recipient.');
            setForm(initial);
            await load();
        } catch (e) { setError(e.message); }
        finally { setBusy(false); }
    }

    return <Stack spacing={2} maxWidth={900}>
        <Typography variant="h4">Notification management</Typography>
        <Typography>All users receive in-app notifications. Email is optional and applies to new incidents and priority escalations.</Typography>
        <Alert severity={status?.configured ? 'success' : 'info'}>
            {status?.configured ? 'SMTP settings present. Enabled recipients will receive matching notifications.'
                : status ? 'Email is off. Configure SMTP in the backend .env to enable delivery.' : 'Checking mail settings…'}
        </Alert>
        <Paper sx={{ p: 2 }}>
            <Stack component="form" spacing={2} onSubmit={save}>
                <TextField required type="email" label="Email recipient" value={form.recipient}
                    onChange={e => setForm({ ...form, recipient: e.target.value })} />
                <TextField select label="Priority" value={form.priority} onChange={e => setForm({ ...form, priority: e.target.value })}>
                    <MenuItem value="high">High only</MenuItem>
                    <MenuItem value="all">High and medium</MenuItem>
                </TextField>
                <TextField required label="Message template" multiline minRows={2} value={form.message_template}
                    helperText="Available fields: {priority}, {incident_id}, {timestamp}"
                    onChange={e => setForm({ ...form, message_template: e.target.value })} />
                <FormControlLabel label="Send email to this recipient" control={<Switch checked={form.enabled}
                    onChange={e => setForm({ ...form, enabled: e.target.checked })} />} />
                {error && <Alert severity="error">{error}</Alert>}
                <Stack direction="row" spacing={1}>
                    <Button disabled={busy} type="submit" variant="contained">{form.id ? 'Save changes' : 'Add recipient'}</Button>
                    {form.id && <Button onClick={() => setForm(initial)}>Cancel</Button>}
                </Stack>
            </Stack>
        </Paper>
        {routes.map(r => <Stack key={r.id} direction="row" alignItems="center">
            <Typography sx={{ flex: 1 }}>{r.recipient} · {r.priority} · {r.enabled ? 'Enabled' : 'Disabled'}</Typography>
            <Button disabled={busy} onClick={() => setForm(r)}>Edit</Button>
            <Button disabled={busy} color="error" onClick={e => save(e, r)}>Delete</Button>
        </Stack>)}
        <Typography variant="h6">Recent email deliveries</Typography>
        {status?.deliveries.length === 0 && <Typography>No deliveries recorded.</Typography>}
        {status?.deliveries.map(d => <Typography key={d.notice + d.recipient}>
            #{d.notice} · {d.recipient} · {d.state} · Attempts {d.attempts}
        </Typography>)}
    </Stack>;
}
