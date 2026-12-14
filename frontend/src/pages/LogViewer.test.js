import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { apiFetch } from '../session';
import LogViewer from './LogViewer';

jest.mock('../session', () => ({ apiFetch: jest.fn(), base: '' }));

test('searches archived events and preserves filters while paging', async () => {
  const reply = data => ({ ok: true, json: async () => data });
  apiFetch.mockResolvedValueOnce(reply(['live row']))
    .mockResolvedValueOnce(reply({ events: [] }))
    .mockResolvedValueOnce(reply({ events: [{ user_id: 'A B', login_success: 1 }], next: '42' }))
    .mockResolvedValueOnce(reply({ events: [{ user_id: 'A B', login_success: 0 }] }));
  render(<LogViewer />);
  await screen.findByText('live row');
  fireEvent.click(screen.getByText('Archive'));
  await screen.findByText('No matching archived events.');
  fireEvent.change(screen.getByLabelText('Exact account'), { target: { value: 'A B' } });
  fireEvent.click(screen.getByText('Search archive'));
  await screen.findByText('Success');
  fireEvent.click(screen.getByText('Older events'));
  await screen.findByText('Failed');
  expect(apiFetch.mock.calls[3][0]).toContain('account=A+B&before=42');
});
