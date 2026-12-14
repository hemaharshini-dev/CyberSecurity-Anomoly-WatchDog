import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import SignIn from './SignIn';
import { useAccount } from './session';
import Dashboard from './pages/Dashboard';

function Workspace() {
    const { username, logout } = useAccount();
    return <><button onClick={logout}>Sign out {username}</button><Dashboard /></>;
}

test('signs in a viewer, hides AI controls and signs out', async () => {
    const original = global.fetch;
    global.fetch = jest.fn(async url => {
        if (url.endsWith('/session')) return { ok: false, status: 401 };
        if (url.endsWith('/login')) return { ok: true, json: async () => ({ username: 'Robin', role: 'viewer' }) };
        return { ok: true, json: async () => [] };
    });
    try {
        render(<SignIn><Workspace /></SignIn>);
        const button = screen.getByRole('button', { name: 'Sign in' });
        await waitFor(() => expect(button).toBeEnabled());
        fireEvent.change(screen.getByLabelText(/Username/), { target: { value: 'Robin' } });
        fireEvent.change(screen.getByLabelText(/Password/), { target: { value: 'fixture' } });
        fireEvent.click(button);
        const logout = await screen.findByRole('button', { name: 'Sign out Robin' });
        expect(screen.queryByText(/Explain with Groq/i)).not.toBeInTheDocument();
        expect(global.fetch.mock.calls[1][1].headers['X-Sentinel']).toBe('1');
        fireEvent.click(logout);
        expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
    } finally {
        global.fetch = original;
    }
});
