'use client';

import { useEffect, useState } from 'react';
import { api } from './api';
import BillSplitter from './BillSplitter';

function inviteToken(input) {
  const value = input.trim();
  if (/^[A-Za-z0-9_-]{20,100}$/.test(value)) return value;
  try { return new URLSearchParams(new URL(value).hash.slice(1)).get('join') || ''; }
  catch { return ''; }
}

export default function Groups({ account, pendingInvite, onSignIn, onJoined }) {
  const [list, setList] = useState([]);
  const [group, setGroup] = useState(null);
  const [section, setSection] = useState('overview');
  const [invite, setInvite] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [joinValue, setJoinValue] = useState(pendingInvite || '');

  useEffect(() => {
    if (!account) return;
    let current = true;
    api('/groups').then(({ results }) => { if (current) setList(results); })
      .catch(error => { if (current) setNotice(error.message); });
    return () => { current = false; };
  }, [account]);

  async function run(action) {
    setBusy(true);
    setNotice('');
    try { await action(); }
    catch (error) { setNotice(error.message); }
    finally { setBusy(false); }
  }

  async function open(item, token = '') {
    const detail = await api('/groups/' + item.id);
    setGroup(detail);
    setInvite(token);
    setList(previous => previous.some(entry => entry.id === item.id) ? previous : [item, ...previous]);
  }

  function submitJoin(event) {
    event.preventDefault();
    const token = inviteToken(joinValue);
    if (!token) { setNotice('Enter a valid TripWise invite link or code.'); return; }
    void run(async () => {
      const joined = await api('/groups/join', 'POST', { invite: token });
      await open(joined);
      setJoinValue('');
      onJoined();
    });
  }

  let shareLink = '';
  if (invite) {
    const url = new URL('/', window.location.origin);
    url.hash = new URLSearchParams({ join: invite }).toString();
    shareLink = url.href;
  }

  return <>
    <h2 id="dialog-title">{group?.name || 'Group trips'}</h2>
    {!account ? <>
      <p className="planner-note">Sign in to create or join a group, share photos, and keep notes with your travel companions.</p>
      <button type="button" className="primary more" onClick={onSignIn}>Sign in or create an account</button>
    </> : !group ? <>
      <div className="group-grid">
        <form className="planner-form" onSubmit={event => {
          event.preventDefault();
          const name = new FormData(event.currentTarget).get('name');
          void run(async () => {
            const created = await api('/groups', 'POST', { name });
            await open(created, created.invite);
          });
        }}>
          <label>Group name<input name="name" required maxLength={120} placeholder="e.g. Bangkok with friends" /></label>
          <button className="primary" disabled={busy}>Create group</button>
        </form>
        <form className="planner-form" onSubmit={submitJoin}>
          <label>Invite link or code<input value={joinValue} onChange={event => setJoinValue(event.target.value)} required maxLength={2048} /></label>
          <button className="secondary" disabled={busy}>Join group</button>
        </form>
      </div>
      {list.length > 0 && <section className="group-section">
        <h3>Your groups</h3>
        {list.map(item => <div className="saved-row" key={item.id}>
          <button type="button" className="text-button" disabled={busy} onClick={() => run(() => open(item))}>{item.name}</button>
          <span>{item.is_owner ? 'Owner' : 'Member'}</span>
        </div>)}
      </section>}
    </> : <>
      <div className="actions"><button type="button" className="text-button" onClick={() => { setGroup(null); setSection('overview'); setInvite(''); setNotice(''); }}>Back to groups</button><span>{group.member_count} {group.member_count === 1 ? 'member' : 'members'}</span></div>

      <div className="filters" role="group" aria-label="Group sections">
        {['overview', 'expenses'].map(item => <button key={item} type="button"
          className={section === item ? 'chip selected' : 'chip'} aria-pressed={section === item}
          onClick={() => { setSection(item); setNotice(''); }}>
          {item === 'overview' ? 'Overview' : 'Expenses'}
        </button>)}
      </div>

      {section === 'expenses' ? <section className="group-section" aria-labelledby="group-expenses-heading">
        <h3 id="group-expenses-heading">Expenses</h3>
        <BillSplitter key={group.id} groupId={group.id} />
      </section> : <>
        {group.is_owner && <section className="group-section">
          <h3>Invite friends</h3>
          {shareLink && <div className="planner-form">
            <label>Shareable invite<input readOnly value={shareLink} onFocus={event => event.target.select()} /></label>
            <button type="button" className="secondary" onClick={() => run(async () => {
              await navigator.clipboard.writeText(shareLink);
              setNotice('Invite copied.');
            })}>Copy invite link</button>
          </div>}
          <button type="button" className="text-button more" disabled={busy} onClick={() => run(async () => {
            const result = await api('/groups/' + group.id + '/invite', 'POST');
            setInvite(result.invite);
            setNotice('A new invite link replaced the previous link.');
          })}>Generate a new invite link</button>
        </section>}

        <section className="group-section">
          <h3>Google Photos</h3>
          {group.album_url ? <>
            <a className="secondary" href={group.album_url} target="_blank" rel="noreferrer">Open album and add photos</a>
            <p className="planner-note">Sign in to Google Photos to contribute. The album owner controls collaboration.</p>
          </> : <p className="planner-note">Ask the group owner to add a shared Google Photos album.</p>}
        </section>

        <section className="group-section">
          <h3>Splitwise link</h3>
          {group.expense_url
            ? <a className="secondary" href={group.expense_url} target="_blank" rel="noreferrer">Open the expense-splitting project</a>
            : <p className="planner-note">The group owner can link your separate expense project here when it’s ready.</p>}
        </section>

        {group.is_owner && <details className="group-section">
          <summary>Edit group links</summary>
          <form className="planner-form" key={group.id + (group.album_url || '') + (group.expense_url || '')} onSubmit={event => {
            event.preventDefault();
            const data = Object.fromEntries(new FormData(event.currentTarget));
            void run(async () => {
              await api('/groups/' + group.id + '/links', 'PUT', {
                album_url: data.album_url.trim() || null, expense_url: data.expense_url.trim() || null,
              });
              await open(group, invite);
              setNotice('Group links saved.');
            });
          }}>
            <label>Google Photos shared album URL<input type="url" name="album_url" defaultValue={group.album_url || ''} placeholder="https://photos.app.goo.gl/…" maxLength={2048} /></label>
            <label>Expense project URL<input type="url" name="expense_url" defaultValue={group.expense_url || ''} placeholder="https://your-expense-app.example" maxLength={2048} /></label>
            <button className="secondary" disabled={busy}>Save links</button>
          </form>
        </details>}

        <section className="group-section">
          <h3>Where we went</h3>
          <form className="planner-form" onSubmit={event => {
            event.preventDefault();
            const form = event.currentTarget;
            const data = Object.fromEntries(new FormData(form));
            void run(async () => {
              const entry = await api('/groups/' + group.id + '/notes', 'POST', data);
              setGroup(previous => ({ ...previous, notes: [entry, ...previous.notes].slice(0, 100) }));
              form.reset();
            });
          }}>
            <label>Place visited<input name="place" maxLength={120} required /></label>
            <label>Trip note<textarea name="note" maxLength={700} rows={2} /></label>
            <button className="primary" disabled={busy}>Add to trip notes</button>
          </form>
          <ul className="group-notes">
            {group.notes.map(entry => <li key={entry.id}><strong>{entry.place}</strong>{entry.note && <p>{entry.note}</p>}</li>)}
          </ul>
        </section>
      </>}
    </>}
    {notice && <p className="notice" role="status">{notice}</p>}
  </>;
}
