import React, { useState } from 'react';
import { Alert, Button, MenuItem, Stack, TextField, Typography } from '@mui/material';
import { useAccount } from '../session';

export default function Remediation({ record, saving, dirty, submit }) {
    const { username, role } = useAccount();
    const [action, setAction] = useState('');
    const [reason, setReason] = useState('');
    const current = record.remediation;
    const pending = current?.state === 'Pending';
    const own = current?.requester === username;
    const active = record.status === 'Investigating' && !!record.evidence;
    const editable = active && role !== 'viewer' && (!pending || own || role === 'admin');
    const disabled = saving || dirty || !reason.trim();
    function send(operation) {
        const review = { operation, evidence: record.evidence };
        if (pending) review.request_id = current.request_id;
        else review.action = action;
        submit({ review, note: reason.trim() });
    }

    return <Stack spacing={1.5}>
        <Typography variant="h6">Remediation review</Typography>
        <Typography variant="body2">Approval records a decision only. No account changes are performed.</Typography>
        {current && <Alert severity={pending ? 'warning' : 'info'} sx={{ overflowWrap: 'anywhere' }}>
            <strong>{current.state} · {current.action}</strong>
            <Typography variant="body2">Requested by {current.requester} · {current.reason}</Typography>
            {current.decided_by && <Typography variant="body2">Decision by {current.decided_by} · {current.decision_note}</Typography>}
        </Alert>}
        {!active && <Typography variant="body2">{record.evidence
            ? 'Set the case to Investigating and save before proposing a change.'
            : 'Review unavailable for withdrawn or missing evidence.'}</Typography>}
        {pending && <Typography variant="body2">A different administrator must approve or reject this request.</Typography>}
        {editable && <>
            <Typography variant="body2">Current evidence · {record.evidence_summary}</Typography>
            {!pending && <TextField select label="Proposed action" value={action}
                disabled={saving} onChange={event => setAction(event.target.value)}>
                {record.actions.map(value => <MenuItem key={value} value={value}>{value}</MenuItem>)}
            </TextField>}
            <TextField label="Review reason" required multiline minRows={2} value={reason}
                disabled={saving} onChange={event => setReason(event.target.value)}
                inputProps={{ maxLength: 4000 }} />
            {dirty && <Alert severity="info">Save the case changes before submitting this review.</Alert>}
            {!pending ? <Button disabled={disabled || !action} variant="outlined"
                onClick={() => send('propose')}>Submit for approval</Button>
                : own ? <Button disabled={disabled} onClick={() => send('cancel')}>Cancel request</Button>
                : <Stack direction="row" spacing={2}>
                    <Button variant="contained" disabled={disabled} onClick={() => send('approve')}>Approve request</Button>
                    <Button color="error" disabled={disabled} onClick={() => send('reject')}>Reject request</Button>
                </Stack>}
        </>}
    </Stack>;
}
