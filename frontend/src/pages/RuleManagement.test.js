import { fireEvent, render, screen } from '@testing-library/react';
import RuleManagement from './RuleManagement';

test('admin creates and disables a structured detection', async () => {
    const original = global.fetch;
    let stored = [];
    global.fetch = jest.fn(async (url, options) => {
        if (options.method) stored = [{ ...JSON.parse(options.body), id: 'policy1', version: stored.length + 1 }];
        return { ok: true, json: async () => stored };
    });
    try {
        render(<RuleManagement />);
        fireEvent.change(screen.getByLabelText(/Rule name/), { target: { value: 'Five failures' } });
        fireEvent.change(screen.getByLabelText(/Failed attempts/), { target: { value: '5' } });
        fireEvent.change(screen.getByLabelText(/Window in minutes/), { target: { value: '2' } });
        fireEvent.click(screen.getByRole('button', { name: 'Create rule' }));
        expect(await screen.findByText(/5 in 2 min/)).toBeInTheDocument();
        expect(stored[0]).toMatchObject({ threshold: 5, minutes: 2, enabled: true, kind: 'failures' });
        fireEvent.click(screen.getByRole('button', { name: 'Edit' }));
        fireEvent.click(screen.getByLabelText('Enabled'));
        fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
        expect(await screen.findByText('Disabled')).toBeInTheDocument();
        expect(stored[0].enabled).toBe(false);
    } finally {
        global.fetch = original;
    }
});
