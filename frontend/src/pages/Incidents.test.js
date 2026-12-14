import { fireEvent, render, screen } from '@testing-library/react';
import Incidents from './Incidents';

test('opens evidence for a correlated incident', async () => {
    const original = global.fetch;
    global.fetch = jest.fn().mockResolvedValue({ ok: true, json: async () => ({
        total: 1, page_size: 20, missing: [],
        items: [{ id: 'incident1', priority: 'high', user_id: 'alice', latest: '09:10',
            window: '09:00', signals: ['Rapid travel', 'Blocklisted location'],
            evidence: [{ rule: 'rule6', count: 2, row: { location1: 'Delhi' } }] }]
    }) });
    try {
        render(<Incidents />);
        fireEvent.click(await screen.findByRole('button', { name: /alice/ }));
        expect(screen.getByText('location1 = Delhi')).toBeInTheDocument();
        expect(screen.getByText('Rapid travel (2)')).toBeInTheDocument();
    } finally {
        global.fetch = original;
    }
});

test('switches between live results and stored withdrawn incidents', async () => {
    const original = global.fetch;
    const data = { total: 0, page_size: 20, missing: [], items: [], history_enabled: true };
    global.fetch = jest.fn().mockResolvedValueOnce({ ok: true, json: async () => data })
        .mockResolvedValueOnce({ ok: true, json: async () => ({
            ...data, total: 1, items: [{ id: 'a', source: 'run1', priority: 'high', user_id: 'bob',
                latest: '09:10', window: '09:00', signals: ['Rapid travel'], evidence: [],
                updated_at: '2026-01-01T00:00:00Z', withdrawn_at: '2026-01-01T00:00:00Z' }]
        }) });
    try {
        render(<Incidents />);
        fireEvent.click(await screen.findByRole('button', { name: /view history/i }));
        expect(await screen.findByText(/run1.*Withdrawn/)).toBeInTheDocument();
        expect(global.fetch.mock.calls[1][0]).toContain('view=history');
    } finally {
        global.fetch = original;
    }
});
