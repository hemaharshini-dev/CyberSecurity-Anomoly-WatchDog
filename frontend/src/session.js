import { createContext, useContext } from 'react';

export const Account = createContext({ role: 'viewer' });
export const useAccount = () => useContext(Account);
export const base = 'http://' + window.location.hostname + ':5000';

export async function apiFetch(url, options = {}) {
    const response = await fetch(url, {
        ...options, credentials: 'include',
        headers: { ...options.headers, 'X-Sentinel': '1' }
    });
    if (response.status === 401 && !url.endsWith('/login')) {
        window.dispatchEvent(new Event('session-ended'));
    }
    return response;
}
