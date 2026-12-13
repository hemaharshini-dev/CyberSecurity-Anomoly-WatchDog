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
