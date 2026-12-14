import { apiFetch, base, useAccount } from '../session';
import React, { useEffect, useState } from 'react';
import Remediation from './Remediation';
import { Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle,
    Divider, LinearProgress, MenuItem, Stack, TextField, Typography } from '@mui/material';

const date = value => new Date(value).toLocaleString();

export default function CaseDialog({ item, onClose, onSaved }) {
    const url = base + '/api/incidents/' + encodeURIComponent(item.id)
        + '/case?source=' + encodeURIComponent(item.source);
    const [record, setRecord] = useState(null);
    const { role, username } = useAccount();
    const readOnly = role === 'viewer';
    const [owner, setOwner] = useState('');
    const [status, setStatus] = useState('');
    const [note, setNote] = useState('');
    const [error, setError] = useState('');
    const [saved, setSaved] = useState(false);
    const [saving, setSaving] = useState(false);
    const [retry, setRetry] = useState(0);

    function display(data) {
        setRecord(data);
        setOwner(data.assignee);
        setStatus(data.status);
    }

    useEffect(() => {
        const controller = new AbortController();
        setError('');
        setRecord(null);
        setSaved(false);
        apiFetch(url, { signal: controller.signal }).then(async response => {
            const data = await response.json();
            if (!response.ok) throw new Error(data.error);
            if (!controller.signal.aborted) display(data);
        }).catch(() => {
            if (!controller.signal.aborted) setError('Cannot load this case.');
        });
        return () => controller.abort();
    }, [url, retry]);

    async function save(change) {
        setSaving(true);
        setError('');
        setSaved(false);
        try {
            const response = await apiFetch(url, {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ revision: record.revision, ...change })
            });
            const data = await response.json();
            if (!response.ok) {
                setError(data.error || 'Update failed.');
                return;
            }
            display(data);
            setNote('');
            setSaved(true);
            onSaved(data);
        } catch {
            setError('Save could not be confirmed. Reload and review the audit history before retrying.');
        } finally {
            setSaving(false);
        }
    }

    return <Dialog open fullWidth maxWidth="sm" onClose={saving ? undefined : onClose}>
        <DialogTitle>Investigate · {item.user_id}</DialogTitle>
        <DialogContent dividers>
            <Stack spacing={2}>
                <Typography variant="caption">{item.source} · {item.id} · {item.window}</Typography>
                {error && <Alert severity="error" action={
                    <Button onClick={() => setRetry(n => n + 1)}>Reload</Button>
                }>{error}</Alert>}
                {!record && !error && <LinearProgress />}
                {record && <>
                    {!readOnly && <>
                    <Typography>Signed in as {username}</Typography>
                    <Stack direction="row" spacing={2}>
                        <TextField label="Assigned to" placeholder="Unassigned" fullWidth value={owner}
                            inputProps={{ maxLength: 80 }} disabled={saving} onChange={e => setOwner(e.target.value)} />
                        <TextField select label="Case status" fullWidth value={status}
                            disabled={saving} onChange={e => setStatus(e.target.value)}>
                            {[record.status, ...record.transitions].map(s => <MenuItem key={s} value={s}>{s}</MenuItem>)}
                        </TextField>
                    </Stack>
                    <TextField label="Investigation note" multiline minRows={3} value={note}
                        inputProps={{ maxLength: 4000 }} disabled={saving} onChange={e => setNote(e.target.value)}
                        helperText="Required to resolve, close or reopen. Saved notes cannot be edited." />
                    {saved && <Alert severity="success">Changes recorded.</Alert>}
                    </>}
                    <Divider />
                    <Remediation key={record.revision} record={record} saving={saving} submit={save}
                        dirty={status !== record.status || owner !== record.assignee || !!note.trim()} />
                    <Divider />
                    <Typography variant="h6">Audit history</Typography>
                    {record.events.map(event => <Stack key={event.revision} sx={{ overflowWrap: 'anywhere' }}>
                        <Typography variant="subtitle2">{event.actor} · {date(event.at)} · #{event.revision}</Typography>
                        {event.remediation && <Typography>
                            Request #{event.remediation.request_id} · {event.remediation.action} · {event.remediation.state}
                            {event.remediation.evidence !== record.evidence && ' (previous evidence)'}
                        </Typography>}
                        {event.previous_status !== event.status &&
                            <Typography>{event.previous_status} → {event.status}</Typography>}
                        {event.previous_assignee !== event.assignee &&
                            <Typography>Assignment · {event.previous_assignee || 'Unassigned'} → {event.assignee || 'Unassigned'}</Typography>}
                        {event.note && <Typography sx={{ whiteSpace: 'pre-wrap' }}>{event.note}</Typography>}
                    </Stack>)}
                    <Typography variant="caption">Opened · {date(record.created_at)}</Typography>
                </>}
            </Stack>
        </DialogContent>
        <DialogActions>
            <Button disabled={saving} onClick={onClose}>Done</Button>
            {!readOnly && <Button variant="contained" onClick={() => save({ assignee: owner, status, note })} disabled={!record || saving
                || (!note.trim() && status === record.status && owner.trim() === record.assignee)}>
                {saving ? 'Saving…' : 'Save changes'}
            </Button>}
        </DialogActions>
    </Dialog>;
}
