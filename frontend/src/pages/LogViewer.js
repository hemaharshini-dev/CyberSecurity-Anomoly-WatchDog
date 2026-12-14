import { apiFetch, base } from '../session';

import React, { useState, useEffect } from 'react';
import { Box, Typography, Paper, Button, Stack, TextField, Alert, LinearProgress,
  Table, TableBody, TableCell, TableHead, TableRow, TableContainer } from '@mui/material';

const API_BASE_URL = base;

const LiveLogs = () => {
  const [logs, setLogs] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    const fetchLogs = async () => {
      try {
        const response = await apiFetch(`${API_BASE_URL}/api/logs`);
        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`);
        }
        const data = await response.json();
        setLogs(data);
      } catch (e) {
        setError(e.message);
      }
    };

    fetchLogs();
    const interval = setInterval(fetchLogs, 2000); // Poll every 2 seconds

    return () => clearInterval(interval);
  }, []);

  return (
    <Box>
      {error && <Typography color="error">Error fetching logs: {error}</Typography>}
      <Paper elevation={3} sx={{ p: 2, mt: 2, backgroundColor: '#333', color: '#0f0', overflow: 'auto', maxHeight: '70vh' }}>
        <pre style={{ margin: 0, whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
          {logs.join('')}
        </pre>
      </Paper>
    </Box>
  );
};

const columns = { source: 'Source', timestamp: 'Login time', user_id: 'Account',
  login_success: 'Result', location: 'Location', ip_address: 'IP address',
  device_id: 'Device', event_id: 'Event ID' };

function History() {
  const [query, setQuery] = useState({ source: '', account: '' });
  const [page, setPage] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    setPage(null);
    setError('');
    async function load() {
      try {
        const response = await apiFetch(base + '/api/logs/history?' + new URLSearchParams(query),
          { signal: controller.signal });
        const data = await response.json();
        if (!controller.signal.aborted) {
          if (response.ok) setPage(data);
          else setError(data.error || 'Could not load archived events.');
        }
      } catch {
        if (!controller.signal.aborted) setError('Could not load archived events.');
      }
    }
    load();
    return () => controller.abort();
  }, [query]);

  return <Stack spacing={2}>
    <Typography>Newest archived events first. Leave either field blank to include all values.</Typography>
    <Stack component="form" direction={{ xs: 'column', sm: 'row' }} spacing={1} onSubmit={event => {
      event.preventDefault();
      setQuery(Object.fromEntries(new FormData(event.currentTarget)));
    }}>
      <TextField label="Exact source" name="source" size="small" />
      <TextField label="Exact account" name="account" size="small" />
      <Button type="submit" variant="contained">Search archive</Button>
    </Stack>
    {error && <Alert severity="warning">{error}</Alert>}
    {!error && !page && <LinearProgress />}
    {page && (page.events.length === 0 ? <Typography>No matching archived events.</Typography> :
      <TableContainer component={Paper} sx={{ maxHeight: '60vh' }}>
        <Table stickyHeader size="small">
          <TableHead><TableRow>{Object.values(columns).map(title =>
            <TableCell key={title}>{title}</TableCell>)}</TableRow></TableHead>
          <TableBody>{page.events.map((row, index) => <TableRow key={index}>
            {Object.keys(columns).map(key => <TableCell key={key}>
              {key === 'login_success' ? (row[key] === 1 ? 'Success' : 'Failed') : row[key] ?? '—'}
            </TableCell>)}
          </TableRow>)}</TableBody>
        </Table>
      </TableContainer>)}
    <Stack direction="row">
      {query.before && <Button onClick={() => setQuery({ source: query.source, account: query.account })}>Newest events</Button>}
      {page?.next && <Button onClick={() => setQuery({ ...query, before: page.next })}>Older events</Button>}
    </Stack>
  </Stack>;
}

export default function LogViewer() {
  const [archive, setArchive] = useState(false);
  return <Stack spacing={2}>
    <Typography variant="h4" component="h1">Login events</Typography>
    <Stack direction="row" spacing={1}>
      <Button variant={archive ? 'outlined' : 'contained'} onClick={() => setArchive(false)}>Live logs</Button>
      <Button variant={archive ? 'contained' : 'outlined'} onClick={() => setArchive(true)}>Archive</Button>
    </Stack>
    {archive ? <History /> : <LiveLogs />}
  </Stack>;
}
