'use client';

import { useEffect, useState } from 'react';
import { api } from './api';
import { parsePaise, settlements } from './billMath';

const STORAGE_KEY = 'tripwise:bill-calculator';
const DEFAULT_LEDGER = { people: [{ id: 'self', name: 'You', is_you: true }], expenses: [] };
const inr = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 2, minimumFractionDigits: 0,
});
const money = amount => inr.format(amount / 100);

export default function BillSplitter({ groupId = null }) {
  const [ledger, setLedger] = useState(DEFAULT_LEDGER);
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(Boolean(groupId));
  const [notice, setNotice] = useState('');
  const endpoint = groupId ? '/groups/' + groupId + '/expenses' : null;

  useEffect(() => {
    let active = true;
    if (!endpoint) {
      try {
        const saved = localStorage.getItem(STORAGE_KEY);
        if (saved) setLedger(JSON.parse(saved));
      } catch {
        setNotice('Saved bills couldn’t be loaded from this browser.');
      }
      return;
    }
    api(endpoint).then(result => { if (active) setLedger(result); })
      .catch(error => { if (active) setNotice(error.message); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [endpoint]);

  function saveLocal(next) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    setLedger(next);
  }

  async function run(action) {
    setBusy(true);
    setNotice('');
    try { await action(); }
    catch (error) { setNotice(error.message || 'Couldn’t update the bill calculator.'); }
    finally { setBusy(false); }
  }

  const { people, expenses } = ledger;
  const participants = selected === null ? people.map(person => person.id)
    : people.filter(person => selected.includes(person.id)).map(person => person.id);
  const payer = people.find(person => person.is_you)?.id || people[0]?.id;
  const names = new Map(people.map(person => [person.id, person.name]));
  const nameOf = id => names.get(id) || 'Former member ' + id.slice(0, 6);
  const suggestedPayments = settlements(expenses);
  const total = expenses.reduce((sum, expense) => sum + expense.amount_paise, 0);

  function addPerson(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const name = String(new FormData(form).get('person')).trim();
    if (!name) return;
    if (people.some(person => person.name.toLocaleLowerCase() === name.toLocaleLowerCase())) {
      setNotice('Someone with that name is already in the calculator.');
      return;
    }
    void run(() => {
      saveLocal({ ...ledger, people: [...people, { id: crypto.randomUUID(), name }] });
      setSelected(null);
      form.reset();
    });
  }

  function addExpense(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    const description = String(formData.get('description')).trim();
    const amount = parsePaise(String(formData.get('amount')).trim());
    const payer_id = formData.get('payer');
    if (!description || !amount || !payer_id || !participants.length) {
      setNotice('Enter an expense, a positive amount with up to two decimal places, and at least one participant.');
      return;
    }
    void run(async () => {
      const input = { description, amount_paise: amount, payer_id, participant_ids: participants };
      if (endpoint) {
        const entry = await api(endpoint, 'POST', input);
        setLedger(previous => ({ ...previous, expenses: [entry, ...previous.expenses] }));
      } else {
        saveLocal({ ...ledger, expenses: [{ id: crypto.randomUUID(), ...input, can_remove: true }, ...expenses] });
      }
      form.reset();
      setSelected(null);
    });
  }

  function removeExpense(id) {
    void run(async () => {
      if (endpoint) {
        await api(endpoint + '/' + id, 'DELETE');
        setLedger(previous => ({ ...previous, expenses: previous.expenses.filter(expense => expense.id !== id) }));
      } else {
        saveLocal({ ...ledger, expenses: expenses.filter(expense => expense.id !== id) });
      }
    });
  }

  return <div className="bill-calculator">
    <p className="planner-note">{groupId ? 'Expenses are shared with members of this group.' : 'This calculator is saved in this browser.'}</p>
    {!groupId && <form className="planner-form bill-person-form" onSubmit={addPerson}>
      <label>Person’s name<input name="person" required maxLength={60} placeholder="e.g. Asha" /></label>
      <button className="secondary" type="submit" disabled={busy}>Add person</button>
    </form>}
    {groupId && <button className="text-button more" type="button" disabled={busy} onClick={() => run(async () => {
      setLedger(await api(endpoint));
      setSelected(null);
    })}>Refresh shared bills</button>}
    {!busy && people.length < 2 && <p className="planner-note">
      {groupId ? 'Invite a friend to share expenses with them.' : 'Add someone to split your expenses with.'}
    </p>}
    <form className="planner-form" onSubmit={addExpense}>
      <label>Expense<input name="description" maxLength={120} required placeholder="e.g. Dinner or taxi" /></label>
      <div className="bill-fields">
        <label>Amount (₹)<input name="amount" type="number" min="0.01" max="10000000" step="0.01" inputMode="decimal" required /></label>
        <label>Paid by<select key={payer} name="payer" defaultValue={payer} required>
          {people.map(person => <option key={person.id} value={person.id}>{person.name}{groupId && person.is_you ? ' (you)' : ''}</option>)}
        </select></label>
      </div>
      <fieldset className="bill-people"><legend>Split equally between</legend>
        <div className="checkboxes">
          {people.map(person => <label key={person.id}><input type="checkbox"
            checked={participants.includes(person.id)} onChange={event => setSelected(
              event.target.checked ? [...participants, person.id] : participants.filter(id => id !== person.id)
            )} />{person.name}</label>)}
        </div>
      </fieldset>
      <button className="primary" type="submit" disabled={busy || !participants.length}>Add expense</button>
    </form>
    {notice && <p className="notice" role="status">{notice}</p>}
    <div className="bill-summary">
      <h4>Who owes whom</h4>
      {!expenses.length ? <p className="planner-note">Add an expense to see balances.</p> : <>
        <p className="planner-note">Total expenses <strong>{money(total)}</strong></p>
        {suggestedPayments.length ? <ul className="bill-list">
          {suggestedPayments.map(payment => <li key={payment.from + ':' + payment.to}>
            <span>{nameOf(payment.from)} owes {nameOf(payment.to)}</span><strong>{money(payment.amount)}</strong>
          </li>)}
        </ul> : <p className="planner-note">Everyone is even.</p>}
        <h4>Expenses</h4>
        <ul className="bill-list">
          {expenses.map(expense => <li key={expense.id}>
            <span><strong>{expense.description}</strong><small>Paid by {nameOf(expense.payer_id)} · Split among {expense.participant_ids.length}</small></span>
            <span className="bill-amount"><strong>{money(expense.amount_paise)}</strong>
              {expense.can_remove && <button type="button" className="text-button" disabled={busy}
                aria-label={'Remove ' + expense.description} onClick={() => removeExpense(expense.id)}>Remove</button>}
            </span>
          </li>)}
        </ul>
      </>}
    </div>
  </div>;
}
