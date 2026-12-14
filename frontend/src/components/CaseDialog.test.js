import { Account } from '../session';
import { fireEvent, render, screen } from '@testing-library/react';
import CaseDialog from './CaseDialog';

test('saves an assignment and note and displays the audit event', async () => {
    const original = global.fetch;
    const initial = { revision: 0, created_at: '2026-12-01T09:00:00Z',
        status: 'Open', assignee: '', transitions: ['Investigating'], events: [] };
    const saved = { ...initial, revision: 1, assignee: 'Sam', events: [
        { revision: 1, at: initial.created_at, actor: 'Asha', note: 'Reviewed login records',
            status: 'Open', previous_status: 'Open', previous_assignee: '', assignee: 'Sam' }
    ] };
    global.fetch = jest.fn().mockResolvedValueOnce({ ok: true, json: async () => initial })
        .mockResolvedValueOnce({ ok: true, json: async () => saved });
    const onSaved = jest.fn();
    try {
        render(<Account.Provider value={{ role: "analyst", username: "Asha" }}><CaseDialog item={{ id: 'abc', source: 'run 1', user_id: 'alice' }}
            onClose={jest.fn()} onSaved={onSaved} /></Account.Provider>);
        fireEvent.change(await screen.findByLabelText('Assigned to'), { target: { value: 'Sam' } });
        fireEvent.change(screen.getByLabelText('Investigation note'), { target: { value: 'Reviewed login records' } });
        fireEvent.click(screen.getByRole('button', { name: /Save changes/i }));
        expect(await screen.findByText('Reviewed login records')).toBeInTheDocument();
        expect(onSaved).toHaveBeenCalledWith(saved);
        const [url, options] = global.fetch.mock.calls[1];
        expect(url).toContain('/abc/case?source=run%201');
        expect(JSON.parse(options.body)).toEqual({ revision: 0, status: 'Open',
            assignee: 'Sam', note: 'Reviewed login records' });
    } finally {
        global.fetch = original;
    }
});
