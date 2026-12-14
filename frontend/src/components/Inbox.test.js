import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import Inbox from './Inbox';

test('live refresh shows an unread incident and marks it read', async () => {
    const oldFetch = global.fetch;
    const oldEvents = window.EventSource;
    const oldNotifications = window.Notification;
    const stream = { close: jest.fn() };
    window.EventSource = jest.fn(() => stream);
    window.Notification = jest.fn();
    window.Notification.requestPermission = jest.fn().mockResolvedValue('granted');
    let entries = [];
    global.fetch = jest.fn(async (url, options) => {
        if (url.endsWith('/read')) {
            expect(JSON.parse(options.body).id).toBe(1);
            entries = entries.map(item => ({ ...item, read: true }));
        }
        return { ok: true, json: async () => ({
            unread: entries.filter(n => !n.read).length, items: [...entries], more: false
        }) };
    });
    const view = render(<Inbox />);
    try {
        await act(async () => {});
        fireEvent.click(screen.getByLabelText('Incident inbox, 0 unread'));
        fireEvent.click(await screen.findByText('Enable high priority desktop alerts'));
        await screen.findByText('Mute desktop alerts');
        entries = [{ id: 1, user_id: 'alice', priority: 'high', signals: ['Rapid travel'], read: false }];
        await act(async () => { await stream.onmessage(); });
        expect(await screen.findByText('Rapid travel')).toBeInTheDocument();
        expect(window.Notification).toHaveBeenCalledTimes(1);
        await act(async () => { await stream.onmessage(); });
        expect(window.Notification).toHaveBeenCalledTimes(1);
        fireEvent.click(screen.getByText('Mark read'));
        await waitFor(() => expect(screen.queryByText('Mark read')).not.toBeInTheDocument());
        expect(await screen.findByText('Incident inbox (0)')).toBeInTheDocument();
    } finally {
        view.unmount();
        global.fetch = oldFetch;
        window.EventSource = oldEvents;
        window.Notification = oldNotifications;
    }
    expect(stream.close).toHaveBeenCalled();
});
