import React, { useState, useEffect } from 'react';
import { Alert, Box, Button, LinearProgress, Paper, Stack, TextField, Typography } from '@mui/material';
import { Account, base, apiFetch } from './session';

export default function SignIn({ children }) {
    const [user, setUser] = useState(null);
    const [busy, setBusy] = useState(true);
    const [error, setError] = useState('');

    useEffect(() => {
        const controller = new AbortController();
        const end = () => setUser(null);
        window.addEventListener('session-ended', end);
        apiFetch(base + '/api/session', { signal: controller.signal })
            .then(async response => {
                if (response.ok) setUser(await response.json());
                else if (response.status !== 401) setError('Cannot check your session.');
            })
            .catch(() => { if (!controller.signal.aborted) setError('Cannot reach the API.'); })
            .finally(() => { if (!controller.signal.aborted) setBusy(false); });
        return () => { controller.abort(); window.removeEventListener('session-ended', end); };
    }, []);

    async function submit(event) {
        event.preventDefault();
        const body = Object.fromEntries(new FormData(event.currentTarget));
        setError('');
        setBusy(true);
        try {
            const response = await apiFetch(base + '/api/login', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
            });
            const data = await response.json();
            if (response.ok) setUser(data);
            else setError(data.error);
        } catch {
            setError('Cannot reach the API.');
        } finally {
            setBusy(false);
        }
    }

    async function logout() {
        try {
            const response = await apiFetch(base + '/api/logout', { method: 'POST' });
            if (!response.ok && response.status !== 401) throw new Error();
            setError('');
            setUser(null);
        } catch {
            setError('Sign-out failed. Check the connection and try again.');
        }
    }

    if (user) return <Account.Provider value={{ ...user, logout, error }}>{children}</Account.Provider>;
    return <Box sx={{ minHeight: '100vh', bgcolor: '#101e33', display: 'grid', placeItems: 'center', px: 2 }}>
        <Paper elevation={5} sx={{ width: '100%', maxWidth: 400, p: 4, boxSizing: 'border-box' }}>
            <Stack component="form" onSubmit={submit} spacing={3}>
                <Typography variant="overline" color="primary">SentinelOps</Typography>
                <Typography variant="h4">Sign in</Typography>
                {error && <Alert severity="error">{error}</Alert>}
                <TextField name="username" label="Username" autoComplete="username" required />
                <TextField name="password" label="Password" type="password" autoComplete="current-password" required />
                {busy && <LinearProgress />}
                <Button variant="contained" type="submit" disabled={busy}>Sign in</Button>
            </Stack>
        </Paper>
    </Box>;
}
