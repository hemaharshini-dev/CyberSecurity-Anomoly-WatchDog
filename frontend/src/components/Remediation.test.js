import { fireEvent, render, screen } from '@testing-library/react';
import { Account } from '../session';
import Remediation from './Remediation';

const record = {
    status: 'Investigating', evidence: 'snapshot-1', actions: ['Verify account ownership'],
    remediation: { state: 'Pending', action: 'Verify account ownership', request_id: 3,
        requester: 'Robin', reason: 'Confirm recent travel' }
};

function show(username, role, data = record) {
    const submit = jest.fn();
    render(<Account.Provider value={{ username, role }}>
        <Remediation record={data} submit={submit} />
    </Account.Provider>);
    return submit;
}

test('different admin must enter a reason and submit the reviewed snapshot', () => {
    const submit = show('Asha', 'admin');
    const approve = screen.getByText('Approve request');
    expect(approve).toBeDisabled();
    expect(screen.getByText('Reject request')).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Review reason/), { target: { value: 'Checked login history' } });
    fireEvent.click(approve);
    expect(submit).toHaveBeenCalledWith({ note: 'Checked login history',
        review: { evidence: 'snapshot-1', operation: 'approve', request_id: 3 } });
});

test('requester can cancel but cannot self-approve even as admin', () => {
    show('Robin', 'admin');
    expect(screen.getByText('Cancel request')).toBeInTheDocument();
    expect(screen.queryByText('Approve request')).not.toBeInTheDocument();
});

test('viewer reads context without decision controls', () => {
    show('Andy', 'viewer');
    expect(screen.getByText(/Confirm recent travel/)).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
});

test('analyst selects an action before submitting', () => {
    const submit = show('Alex', 'analyst', { ...record, remediation: null });
    fireEvent.mouseDown(screen.getByRole('combobox'));
    fireEvent.click(screen.getByRole('option', { name: 'Verify account ownership' }));
    fireEvent.change(screen.getByLabelText(/Review reason/), { target: { value: 'Verify recent sign-in' } });
    fireEvent.click(screen.getByText('Submit for approval'));
    expect(submit).toHaveBeenCalledWith({ note: 'Verify recent sign-in',
        review: { evidence: 'snapshot-1', operation: 'propose', action: 'Verify account ownership' } });
});
