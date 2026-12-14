import React, { useEffect, useState } from 'react';
import { Alert, Box, Button, ButtonBase, Card, Chip, Divider, IconButton, LinearProgress,
  Stack, ToggleButton, ToggleButtonGroup, Tooltip, Typography } from '@mui/material';
import { alpha } from '@mui/material/styles';
import Radar from '@mui/icons-material/RadarRounded';
import Warning from '@mui/icons-material/WarningAmberRounded';
import People from '@mui/icons-material/PeopleOutlineRounded';
import Storage from '@mui/icons-material/StorageRounded';
import Refresh from '@mui/icons-material/RefreshRounded';
import Spark from '@mui/icons-material/AutoAwesomeOutlined';
import { apiFetch, base } from '../session';
import InvestigationReport from './InvestigationReport';

const split = { display: 'grid', gap: 2, gridTemplateColumns: { xs: '1fr', lg: 'minmax(0, 1.8fr) minmax(310px, 1fr)' } };
const row = { direction: 'row', alignItems: 'center', justifyContent: 'space-between' };
const panel = { p: { xs: 1.75, sm: 2.5 }, minWidth: 0 };
const number = n => n.toLocaleString();
const labels = { rule1: 'Failed login', rule2: 'Blocklisted location', rule3: 'Repeated failures',
  rule4: 'After hours', rule5: 'Failure burst', rule6: 'Rapid travel', fail_success: 'Success after failure' };

function Metric({ icon: Icon, title, value, color }) {
  return <Card sx={panel}>
    <Stack {...row} gap={.5}>
      <Typography variant="body2" color="text.secondary">{title}</Typography>
      <Box sx={{ p: .8, display: 'flex', color: color + '.main', borderRadius: '9px',
        bgcolor: t => alpha(t.palette[color].main, .11) }}><Icon fontSize="small" /></Box>
    </Stack>
    <Typography sx={{ mt: .5, fontWeight: 700, fontSize: 'clamp(23px, 2.3vw, 34px)', letterSpacing: '-.04em' }}>{value}</Typography>
  </Card>;
}

function Activity({ data, hours, change }) {
  const peak = Math.max(1, ...data.buckets.map(b => b.high + b.medium));
  return <Card sx={panel}>
    <Stack {...row}>
      <Typography variant="h6">Incident activity</Typography>
      <ToggleButtonGroup exclusive size="small" value={hours} aria-label="Activity range"
        onChange={(_, value) => value && change(value)} sx={{ '& button': { py: .4, px: 1.5 } }}>
        <ToggleButton value={24}>24h</ToggleButton><ToggleButton value={168}>7d</ToggleButton>
      </ToggleButtonGroup>
    </Stack>
    {!data.total ? <Typography color="text.secondary" sx={{ py: 6 }}>No correlated incidents in this run.</Typography> : <>
      <Typography variant="caption" color="text.secondary">{hours === 24 ? 'Hourly' : 'Daily'} counts · Latest match {data.recent[0].latest}</Typography>
      <Box sx={{ position: 'relative', mt: 3, mx: 1, ml: 4 }}>
        {[0, .5, 1].map(f => <Box key={f} sx={{ position: 'absolute', bottom: f * 100 + '%', width: '100%',
          borderTop: '1px dashed', borderColor: 'divider' }}>
          <Typography variant="caption" color="text.secondary" sx={{ position: 'absolute', right: '101%', top: -10 }}>
            {Number.isInteger(peak * f) && peak * f}
          </Typography>
        </Box>)}
        <Stack direction="row" spacing={.6} sx={{ height: 146, position: 'relative' }}>
          {data.buckets.map((b, i) => {
            const detail = b.start.replace('T', ' ') + ' · ' + b.high + ' high, ' + b.medium + ' medium';
            return <Tooltip key={b.start} title={detail} arrow>
              <Stack tabIndex={0} role="img" aria-label={detail} justifyContent="flex-end"
                sx={{ flex: 1, position: 'relative', '&:hover': { bgcolor: 'action.hover' } }}>
                <Box sx={{ height: b.high / peak * 100 + '%', bgcolor: 'error.main', borderRadius: '4px 4px 0 0' }} />
                <Box sx={{ height: b.medium / peak * 100 + '%', bgcolor: 'primary.main', borderRadius: b.high ? 0 : '4px 4px 0 0' }} />
                {i % (hours === 24 ? 6 : 2) === 0 && <Typography variant="caption" color="text.secondary"
                  sx={{ position: 'absolute', top: '104%', left: '50%', transform: 'translateX(-50%)' }}>
                  {hours === 24 ? b.start.slice(11, 16) : b.start.slice(5, 10)}
                </Typography>}
              </Stack>
            </Tooltip>;
          })}
        </Stack>
      </Box>
      <Box sx={{ height: 3, mb: 3 }} />
    </>}
  </Card>;
}

function Priorities({ total, high }) {
  const pct = total ? high / total * 100 : 0;
  return <Card sx={panel}>
    <Typography variant="h6">Priority distribution</Typography>
    <Typography variant="caption" color="text.secondary">All incidents in this run</Typography>
    <Stack alignItems="center" sx={{ my: 2 }}>
      <Box sx={{ width: 134, height: 134, borderRadius: '50%', p: '13px',
        background: t => total ? 'conic-gradient(' + t.palette.error.main + ' ' + pct + '%, ' + t.palette.primary.main + ' 0)' : t.palette.divider }}>
        <Stack alignItems="center" justifyContent="center" sx={{ height: '100%', borderRadius: '50%', bgcolor: 'background.paper' }}>
          <Typography variant="h4">{total ? Math.round(pct) + '%' : '—'}</Typography>
          <Typography variant="caption" color="text.secondary">High priority</Typography>
        </Stack>
      </Box>
    </Stack>
    <Stack direction="row" justifyContent="space-evenly" divider={<Divider orientation="vertical" flexItem />}>
      {[['High', high, 'error'], ['Medium', total - high, 'primary']].map(([title, count, color]) =>
        <Stack key={title} direction="row" spacing={1} alignItems="center">
          <Box sx={{ width: 9, height: 9, borderRadius: '50%', bgcolor: color + '.main' }} />
          <Typography variant="body2">{title} <b>{number(count)}</b></Typography>
        </Stack>)}
    </Stack>
  </Card>;
}

function Recent({ data }) {
  const [id, setId] = useState('');
  const [report, setReport] = useState(null);
  const active = data.recent.find(i => i.id === id) || data.recent[0];
  return <Box sx={split}>
    <Card>
      <Stack {...row} sx={{ px: 2.5, py: 1.5 }}>
        <Typography variant="h6">Recent incidents</Typography>
        <Button href="/incidents" size="small">View all →</Button>
      </Stack>
      {!active && <Typography sx={panel}>No incidents to review.</Typography>}
      {data.recent.map(item => <ButtonBase key={item.id} aria-pressed={active.id === item.id}
        onClick={() => setId(item.id)} sx={{ width: '100%', textAlign: 'left', gap: 1.5,
          px: 2, py: 1.25, borderTop: 1, borderColor: 'divider', '&:hover': { bgcolor: 'action.hover' },
          '&.Mui-focusVisible': { outline: '2px solid', outlineOffset: -3 },
          '&[aria-pressed=true]': { bgcolor: t => alpha(t.palette.primary.main, .07),
            boxShadow: t => 'inset 3px 0 ' + t.palette.primary.main } }}>
        <Chip size="small" variant="outlined" color={item.priority === 'high' ? 'error' : 'primary'}
          label={item.priority} sx={{ width: 70, textTransform: 'capitalize' }} />
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography variant="body2" fontWeight={650} noWrap>{item.user_id}</Typography>
          <Typography display="block" variant="caption" color="text.secondary" noWrap>{item.signals.join(' · ')}</Typography>
        </Box>
        <Typography variant="caption" color="text.secondary">{item.latest.slice(11, 19)}</Typography>
      </ButtonBase>)}
    </Card>
    <Card sx={panel}>
      <Stack direction="row" spacing={1} alignItems="center"><Spark fontSize="small" color="primary" />
        <Typography variant="h6">Investigation</Typography></Stack>
      {active ? <>
        <Typography sx={{ mt: 2, overflowWrap: 'anywhere' }} fontWeight={700}>{active.user_id}</Typography>
        <Typography variant="caption" color="text.secondary">{active.latest.slice(0, 10)} · Latest match per rule</Typography>
        <Box sx={{ my: 2, maxHeight: 220, overflowY: 'auto' }}>
          {active.timeline.map(e => <Stack key={e.rule} direction="row" gap={1} alignItems="center"
            sx={{ ml: .75, pl: 1.5, py: 1, borderLeft: 1, borderColor: 'divider', position: 'relative',
              '&:before': { content: '""', position: 'absolute', left: -4, width: 7, height: 7, borderRadius: '50%', bgcolor: 'primary.main' } }}>
            <Typography variant="caption" color="text.secondary">{e.latest.slice(11, 19)}</Typography>
            <Typography variant="body2" sx={{ flex: 1, overflowWrap: 'anywhere' }}>{labels[e.rule] || e.rule}</Typography>
            <Typography variant="caption">×{e.count}</Typography>
          </Stack>)}
        </Box>
        {data.archive === 'synced' ? <Button fullWidth variant="outlined" onClick={() => setReport(active)}>Open investigation report</Button>
          : <Alert severity="info">{data.archive === 'disabled' ? 'Enable PostgreSQL to save reports and use Groq.' : 'Reports available after archive sync.'}</Alert>}
      </> : <Typography color="text.secondary" sx={{ mt: 2 }}>Select an incident to review its evidence.</Typography>}
      {report && <InvestigationReport item={report} onClose={() => setReport(null)} />}
    </Card>
  </Box>;
}

export default function Overview() {
  const [hours, setHours] = useState(24);
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function refresh() {
      try {
        const res = await apiFetch(base + '/api/incidents?view=overview&hours=' + hours, { signal: controller.signal });
        if (!res.ok) throw new Error();
        const data = await res.json();
        if (!controller.signal.aborted) {
          setSnapshot({ data, hours, time: new Date().toLocaleTimeString() });
          setError(false);
        }
      } catch {
        if (!controller.signal.aborted) setError(true);
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, 10000);
      }
    }
    refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [hours, reload]);
  const data = snapshot?.data;
  return <Stack spacing={2} sx={{ fontVariantNumeric: 'tabular-nums' }}>
    <Stack direction="row" flexWrap="wrap" alignItems="center" gap={1}>
      {data && <>
        <Chip size="small" label={data.input + ' · ' + data.source} />
        <Chip variant="outlined" size="small" label={'Archive · ' + data.archive}
          color={data.archive === 'error' ? 'error' : data.archive === 'synced' ? 'primary' : 'default'} />
      </>}
      <Typography variant="caption" color="text.secondary" sx={{ ml: 'auto' }}>
        {snapshot && 'Updated ' + snapshot.time + ' · '}10s refresh
      </Typography>
      <IconButton size="small" aria-label="Refresh dashboard" onClick={() => setReload(n => n + 1)}><Refresh fontSize="small" /></IconButton>
    </Stack>
    {error && <Alert severity="warning">Dashboard refresh failed. Results may be stale. Retrying in 10 seconds.</Alert>}
    {!error && (!data || snapshot.hours !== hours) && <LinearProgress />}
    {data && <>
      {data.outputs < data.expected && <Alert severity="warning">Some detection outputs are missing. Counts may be incomplete.</Alert>}
      <Box sx={{ display: 'grid', gap: { xs: 1, sm: 2 }, gridTemplateColumns: { xs: 'repeat(2, 1fr)', md: 'repeat(4, 1fr)' } }}>
        <Metric icon={Radar} title="Total incidents" value={number(data.total)} color="primary" />
        <Metric icon={Warning} title="High priority" value={number(data.high)} color="error" />
        <Metric icon={People} title="Accounts flagged" value={number(data.accounts)} color="secondary" />
        <Metric icon={Storage} title="Rule outputs" value={data.outputs + ' / ' + data.expected} color="warning" />
      </Box>
      <Box sx={split}>
        <Activity data={data} hours={snapshot.hours} change={setHours} />
        <Priorities total={data.total} high={data.high} />
      </Box>
      <Recent data={data} />
    </>}
  </Stack>;
}
