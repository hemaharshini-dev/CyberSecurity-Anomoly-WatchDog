import React, { useEffect, useState } from 'react';
import { Alert, Button, Chip, Divider, FormControlLabel, MenuItem, Paper, Stack,
    Switch, TextField, Typography } from '@mui/material';
import { apiFetch, base } from '../session';

const endpoint = base + '/api/rules';
const types = {
    failures: 'Repeated login failures',
    recovery: 'Successful login after failures',
    locations: 'Multiple successful login locations',
    restricted: 'Login from a restricted location',
    hours: 'Successful login during restricted hours'
};
const defaults = kind => kind === 'hours' ? { start: 22, end: 6 }
    : kind === 'restricted' ? { location: '' } : { threshold: 3, minutes: 5 };
const initial = { name: '', severity: 'medium', enabled: true, kind: 'failures', ...defaults('failures') };

function describe(rule) {
    if (!types[rule.kind]) return 'Legacy rule · Edit to configure detection';
    const condition = rule.kind === 'hours' ? rule.start + ':00 to ' + rule.end + ':00'
        : rule.kind === 'restricted' ? rule.location : rule.threshold + ' in ' + rule.minutes + ' min';
    return types[rule.kind] + ' · ' + condition + ' · ' + rule.severity + ' · v' + rule.version;
}

export default function RuleManagement() {
    const [rules, setRules] = useState([]);
    const [form, setForm] = useState(initial);
    const [editing, setEditing] = useState(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState('');
    const [message, setMessage] = useState('');
    const field = name => ({ value: form[name], onChange: e => setForm({ ...form, [name]: e.target.value }) });

    async function load() {
        const response = await apiFetch(endpoint);
        if (!response.ok) throw new Error('Cannot load policies.');
        setRules(await response.json());
    }
    useEffect(() => { load().catch(e => setError(e.message)); }, []);

    function edit(rule) {
        const { id, version, ...values } = rule || {};
        setEditing(id || null);
        setForm(id && types[values.kind] ? values : { ...initial, name: values.name || '' });
        setMessage('');
        setError('');
    }

    async function save(event, remove = null) {
        event.preventDefault();
        if (remove && !window.confirm('Delete ' + remove.name + '? Its alerts will be removed from live results.')) return;
        setBusy(true);
        setError('');
        setMessage('');
        try {
            const id = remove?.id || editing;
            const data = { ...form };
            for (const key of ['threshold', 'minutes', 'start', 'end']) {
                if (key in data) data[key] = Number(data[key]);
            }
            const response = await apiFetch(id ? endpoint + '/' + encodeURIComponent(id) : endpoint, {
                method: remove ? 'DELETE' : id ? 'PUT' : 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: remove ? undefined : JSON.stringify(data)
            });
            if (!response.ok) throw new Error((await response.json()).error || 'Could not save rule.');
            if (!remove || remove.id === editing) edit(null);
            setMessage(remove ? 'Rule deleted.' : 'Rule saved. Check Custom alerts on the dashboard.');
            await load();
        } catch (err) {
            setError(err.message);
        } finally {
            setBusy(false);
        }
    }

    function number(key, label, min, max) {
        return <TextField required fullWidth type="number" label={label} {...field(key)}
            inputProps={{ min, max, step: 1 }} />;
    }

    return <Stack spacing={3} maxWidth={960}>
        <Typography variant="h4">Rule management</Typography>
        <Paper sx={{ p: 3 }}>
            <Stack component="form" spacing={2} onSubmit={save}>
                <Typography variant="h6">{editing ? 'Edit detection' : 'Create detection'}</Typography>
                <Typography color="text.secondary">Rules evaluate the entire current login feed per account, including earlier events. Changes can affect live incidents and pending approvals.</Typography>
                <TextField required label="Rule name" {...field('name')} inputProps={{ maxLength: 80 }} />
                <TextField select label="Detection" value={form.kind} onChange={e => setForm({
                    name: form.name, severity: form.severity, enabled: form.enabled,
                    kind: e.target.value, ...defaults(e.target.value)
                })}>
                    {Object.entries(types).map(([key, title]) => <MenuItem key={key} value={key}>{title}</MenuItem>)}
                </TextField>
                {form.kind === 'restricted' ? <TextField required label="Location" {...field('location')} />
                    : <Stack direction="row" spacing={2}>
                        {form.kind === 'hours' ? <>
                            {number('start', 'Start hour (inclusive)', 0, 23)}
                            {number('end', 'End hour (exclusive)', 0, 23)}
                        </> : <>
                            {number('threshold', form.kind === 'locations' ? 'Distinct locations' : 'Failed attempts', 2, 1000)}
                            {number('minutes', 'Window in minutes', 1, 1440)}
                        </>}
                    </Stack>}
                <Stack direction="row" spacing={3}>
                    <TextField select label="Severity" {...field('severity')} sx={{ minWidth: 160 }}>
                        <MenuItem value="medium">Medium</MenuItem><MenuItem value="high">High</MenuItem>
                    </TextField>
                    <FormControlLabel label="Enabled" control={<Switch checked={form.enabled}
                        onChange={e => setForm({ ...form, enabled: e.target.checked })} />} />
                </Stack>
                {error && <Alert severity="error">{error}</Alert>}
                {message && <Alert severity="success">{message}</Alert>}
                <Stack direction="row" spacing={1}>
                    <Button variant="contained" disabled={busy} type="submit">{editing ? 'Save changes' : 'Create rule'}</Button>
                    {editing && <Button disabled={busy} onClick={() => edit(null)}>Cancel</Button>}
                </Stack>
            </Stack>
        </Paper>
        <Typography variant="h6">Custom rules ({rules.length})</Typography>
        <Stack divider={<Divider />} spacing={2}>
            {rules.map(rule => <Stack key={rule.id} direction="row" alignItems="center" spacing={1}>
                <Stack sx={{ flex: 1 }}>
                    <Typography fontWeight={600}>{rule.name}</Typography>
                    <Typography variant="body2">{describe(rule)}</Typography>
                </Stack>
                <Chip label={rule.enabled ? 'Enabled' : 'Disabled'} color={rule.enabled ? 'success' : 'default'} />
                <Button disabled={busy} onClick={() => edit(rule)}>Edit</Button>
                <Button disabled={busy} color="error" onClick={event => save(event, rule)}>Delete</Button>
            </Stack>)}
        </Stack>
    </Stack>;
}
