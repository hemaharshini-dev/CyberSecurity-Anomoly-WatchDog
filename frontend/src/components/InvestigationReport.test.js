import { fireEvent, render, screen } from '@testing-library/react';
import { Account } from '../session';
import InvestigationReport from './InvestigationReport';

const original = global.fetch;
const report = {
    version: 'v1', current: 'v1', versions: [{ key: 'v1', at: '2026-12-01T01:00:00Z' }],
    facts: { priority: 'high', window: '09:00', checks: ['Review retries'],
        evidence: [{ rule: 'rule5', description: 'Failure burst', count: 3, latest: '09:02' }] }
};
function openReport(role) {
    global.fetch = jest.fn().mockResolvedValueOnce({ ok: true, json: async () => report });
    render(<Account.Provider value={{ role }}>
        <InvestigationReport item={{ id: 'abc', source: 'run 1', user_id: 'alice' }} onClose={jest.fn()} />
    </Account.Provider>);
}
afterEach(() => { global.fetch = original; });

test('viewer can read and download evidence without calling Groq', async () => {
    openReport('viewer');
    expect(await screen.findByText(/Failure burst/)).toBeInTheDocument();
    expect(screen.queryByText('Analyze with Groq')).not.toBeInTheDocument();
    expect(screen.getByText('Download report')).toBeEnabled();
    const click = jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    const originalCreate = URL.createObjectURL;
    const originalRevoke = URL.revokeObjectURL;
    jest.useFakeTimers();
    try {
        URL.createObjectURL = jest.fn(() => 'blob:report');
        URL.revokeObjectURL = jest.fn();
        fireEvent.click(screen.getByText('Download report'));
        expect(URL.createObjectURL).toHaveBeenCalledWith(expect.any(Blob));
        expect(click).toHaveBeenCalledTimes(1);
        jest.runOnlyPendingTimers();
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:report');
    } finally {
        jest.useRealTimers();
        URL.createObjectURL = originalCreate;
        URL.revokeObjectURL = originalRevoke;
        click.mockRestore();
    }
    expect(global.fetch).toHaveBeenCalledTimes(1);
});

test('provider failure preserves local facts and retry uses the same evidence', async () => {
    openReport('analyst');
    const finding = { text: 'Check the account', refs: ['rule5'] };
    global.fetch.mockResolvedValueOnce({ ok: false, json: async () => ({ error: 'Provider offline' }) })
        .mockResolvedValueOnce({ ok: true, json: async () => ({
            ...report, analysis: { risk: finding, benign: finding, check: finding,
                tools: [{ name: 'inspect_counts', label: 'Review counts', data: { rule5: { count: 7 } } }] },
            model: 'test', requested_by: 'Asha', analyzed_at: '2026-12-01T01:00:01Z'
        }) });
    fireEvent.click(await screen.findByText('Analyze with Groq'));
    expect(await screen.findByText('Provider offline')).toBeInTheDocument();
    expect(screen.getByText('Review retries')).toBeInTheDocument();
    expect(screen.getByText('Download report')).toBeEnabled();
    fireEvent.click(screen.getByText('Analyze with Groq'));
    expect(await screen.findByText(/Requires review/)).toBeInTheDocument();
    expect(screen.getByText('[rule5] count 7')).toBeInTheDocument();
    expect(global.fetch.mock.calls[2][0]).toContain('/abc/report?source=run%201&version=v1');
    expect(global.fetch.mock.calls[2][1].method).toBe('POST');
});
