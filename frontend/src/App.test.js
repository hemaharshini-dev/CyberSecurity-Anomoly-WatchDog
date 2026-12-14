import { Account } from './session';
import { fireEvent, render, screen } from '@testing-library/react';
import Dashboard from './pages/Dashboard';

test('dashboard exposes all seven detection cards', () => {
  const original = global.fetch;
  global.fetch = jest.fn(() => new Promise(() => {}));
  try {
    render(<Account.Provider value={{ role: "analyst", username: "Asha" }}><Dashboard /></Account.Provider>);
    fireEvent.click(screen.getByRole('tab', { name: 'Rule details' }));
    expect(screen.getAllByRole('button', { name: /explain with groq/i })).toHaveLength(7);
    expect(screen.getByText('Rule 1: Failed Logins')).toBeInTheDocument();
  } finally {
    global.fetch = original;
  }
});

test('overview switches range, selects evidence and retains data on error', async () => {
  const original = global.fetch;
  const latest = '2026-12-01 09:00:00';
  const recent = ['alice', 'bob'].map((user_id, i) => ({
    id: user_id, user_id, latest, priority: i ? 'medium' : 'high', signals: ['Failures'],
    timeline: [{ rule: i ? 'rule4' : 'rule6', latest, count: 2 }]
  }));
  const data = { source: 'demo', archive: 'disabled', input: 'CSV', total: 2, high: 1,
    accounts: 2, outputs: 6, expected: 7, recent, buckets: [{ start: latest, high: 1, medium: 1 }] };
  global.fetch = jest.fn().mockResolvedValueOnce({ ok: true, json: async () => data })
    .mockResolvedValueOnce({ ok: false });
  try {
    render(<Dashboard />);
    await screen.findByText('Rapid travel');
    expect(screen.getByText(/missing/)).toBeInTheDocument();
    fireEvent.click(screen.getByText('bob'));
    expect(screen.getByText('After hours')).toBeInTheDocument();
    fireEvent.click(screen.getByText('7d'));
    await screen.findByText(/may be stale/);
    expect(global.fetch.mock.calls[1][0]).toContain('hours=168');
    expect(screen.getByText('After hours')).toBeInTheDocument();
    expect(screen.queryByText('Open investigation report')).not.toBeInTheDocument();
  } finally {
    global.fetch = original;
  }
});
