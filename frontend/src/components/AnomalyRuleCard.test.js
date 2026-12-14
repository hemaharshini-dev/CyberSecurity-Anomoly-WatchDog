import { Account } from '../session';
import { fireEvent, render, screen } from '@testing-library/react';
import AnomalyRuleCard from './AnomalyRuleCard';

test('requests a summary only after an analyst clicks', async () => {
    const original = global.fetch;
    global.fetch = jest.fn()
        .mockResolvedValueOnce({ ok: true, json: async () => [{ user_id: 'example' }] })
        .mockResolvedValueOnce({ ok: true, json: async () => ({
            count: 1, source: 'Groq', summary: 'Review sign-in history.'
        }) });
    try {
        render(<Account.Provider value={{ role: "analyst", username: "Asha" }}><AnomalyRuleCard title="Failed logins" endpoint="/api/rule1" /></Account.Provider>);
        await screen.findByText('example');
        expect(global.fetch).toHaveBeenCalledTimes(1);
        fireEvent.click(screen.getByRole('button', { name: /explain with groq/i }));
        expect(await screen.findByText('Review sign-in history.')).toBeInTheDocument();
        expect(global.fetch).toHaveBeenLastCalledWith(
            'http://localhost:5000/api/rule1/explain', expect.objectContaining({ method: 'POST', credentials: 'include' })
        );
    } finally {
        global.fetch = original;
    }
});
