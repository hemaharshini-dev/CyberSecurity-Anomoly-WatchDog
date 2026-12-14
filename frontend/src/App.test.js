import { Account } from './session';
import { render, screen } from '@testing-library/react';
import Dashboard from './pages/Dashboard';

test('dashboard exposes all seven detection cards', () => {
  const original = global.fetch;
  global.fetch = jest.fn(() => new Promise(() => {}));
  try {
    render(<Account.Provider value={{ role: "analyst", username: "Asha" }}><Dashboard /></Account.Provider>);
    expect(screen.getAllByRole('button', { name: /explain with groq/i })).toHaveLength(7);
    expect(screen.getByText('Rule 1: Failed Logins')).toBeInTheDocument();
  } finally {
    global.fetch = original;
  }
});
