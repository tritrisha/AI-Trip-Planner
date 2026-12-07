"use client";

import { useEffect, useRef, useState } from 'react';
import {
  ArrowRight, Bookmark, CalendarDays, ChevronDown, Compass,
  MapPin, SlidersHorizontal, Sparkles, Users, Wallet, X,
} from './icons';
import { destinations as featured, interests, money } from './destinations';
import { api } from './api';
import Groups from './Groups';
import CityPicker from './CityPicker';
import TransportOptions from './TransportOptions';
import TripHistory from './TripHistory';
import WorldMap from './WorldMap';
import BillSplitter from './BillSplitter';

function displayDestination(item) {
  const known = featured.find(destination => destination.id === item.id);
  const tags = item.interests.map(tag => tag[0].toUpperCase() + tag.slice(1));
  return {
    ...known, ...item, category: known?.category || tags[0], tags,
    daily: item.daily_budget, days: item.recommended_days,
    description: known?.description || item.activities.slice(0, 3).join(' · '),
    map: known?.map || item.name + ', ' + item.state + ', ' + item.country,
  };
}

const slots = ['morning', 'afternoon', 'evening'];
function asCity(item) {
  if (!item) return null;
  return { name: item.name, admin: item.state, country: item.country || 'India',
    latitude: item.latitude ?? null, longitude: item.longitude ?? null, catalog_id: item.id };
}

const originSuggestions = ['Delhi', 'Mumbai', 'Bengaluru', 'Chennai', 'Kolkata']
  .map(name => ({ name, country: 'India', country_code: 'IN' }));

async function loadDestinations() {
  const results = [];
  let offset = 0;
  while (offset !== null) {
    const page = await api('/destinations?limit=60&offset=' + offset);
    results.push(...page.results);
    offset = page.next_offset;
  }
  return results;
}

function mapPreview(item) {
  const { latitude, longitude } = item;
  const query = new URLSearchParams({
    bbox: [longitude - 0.055, latitude - 0.045, longitude + 0.055, latitude + 0.045].join(','),
    layer: 'mapnik',
    marker: [latitude, longitude].join(','),
  });
  return 'https://www.openstreetmap.org/export/embed.html?' + query;
}

const defaultProfile = { origin: '', budget: 12000, interests: [] };

function readSaved(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
  catch { return fallback; }
}

export default function Home() {
  const [panel, setPanel] = useState(null);
  const [transport, setTransport] = useState(null);
  const [description, setDescription] = useState('');
  const [searchHistory, setSearchHistory] = useState([]);
  const [olderSearches, setOlderSearches] = useState(null);
  const [editingSearch, setEditingSearch] = useState(null);
  const [pendingInvite, setPendingInvite] = useState('');
  const [afterAuth, setAfterAuth] = useState(null);
  const [account, setAccount] = useState(null);
  const [authMode, setAuthMode] = useState('login');
  const [destinations, setDestinations] = useState(featured);
  const [mapSelection, setMapSelection] = useState(null);
  const [weather, setWeather] = useState(null);
  const [mapOpen, setMapOpen] = useState(false);
  const [chatText, setChatText] = useState('');
  const [busy, setBusy] = useState(false);
  const [favoriteIds, setFavoriteIds] = useState([]);
  const [savedTrips, setSavedTrips] = useState([]);
  const [visitedIds, setVisitedIds] = useState([]);
  const [profile, setProfile] = useState(defaultProfile);
  const [health, setHealth] = useState('checking');
  const [form, setForm] = useState({ originCity: null, destinationCity: null, budget: 12000, days: 3, startDate: '', endDate: '' });
  const [trip, setTrip] = useState(null);
  const [message, setMessage] = useState('');
  const dialog = useRef(null);
  const detail = destinations.find(item => panel === item.id);
  const selected = destinations.find(item => item.id === (trip?.destination_id || trip?.destinationId));
  const total = trip ? (trip.total ?? (trip.daily ? trip.daily * trip.schedule.length : null)) : null;
  const destinationName = trip?.destination || selected?.name || 'Trip';

  useEffect(() => {
    setFavoriteIds(readSaved('tripwise:favorites', []));
    setSavedTrips(readSaved('tripwise:trips', []));
    setSearchHistory(readSaved('tripwise:searches', []));
    setOlderSearches(null);
    setVisitedIds(readSaved('tripwise:visited', []));
    setProfile(readSaved('tripwise:profile', defaultProfile));
    api('/health').then(result => setHealth(result.status)).catch(() => setHealth('unavailable'));
    const incoming = new URLSearchParams(window.location.hash.slice(1)).get('join');
    if (incoming) {
      setPendingInvite(incoming);
      setPanel('groups');
    }
    loadDestinations().then(results => {
      const items = results.map(displayDestination);
      setDestinations([
        ...featured.map(item => items.find(result => result.id === item.id) || item),
        ...items.filter(item => !featured.some(destination => destination.id === item.id)),
      ]);
    }).catch(() => {});
    api('/users/me').then(syncAccount).catch(() => {});
  }, []);

  useEffect(() => {
    if (panel && !dialog.current.open) dialog.current.showModal();
    if (!panel && dialog.current.open) dialog.current.close();
  }, [panel]);

  useEffect(() => { setWeather(null); setMapOpen(false); }, [panel]);

  async function importGuestHistory() {
    const key = 'tripwise:searches';
    const pending = readSaved(key, []);
    for (let offset = 0; offset < pending.length; offset += 50) {
      const batch = pending.slice(offset, offset + 50);
      await api('/trip-searches/import', 'POST', batch);
      const imported = new Map(batch.map(entry => [entry.id, entry.updated_at]));
      const remaining = readSaved(key, []).filter(entry => imported.get(entry.id) !== entry.updated_at);
      if (remaining.length) localStorage.setItem(key, JSON.stringify(remaining));
      else localStorage.removeItem(key);
    }
  }

  async function refreshSearchHistory() {
    let importError;
    try { await importGuestHistory(); }
    catch (error) { importError = error; }
    const page = await api('/trip-searches');
    setSearchHistory(page.results);
    setOlderSearches(page.next_offset);
    if (importError) setMessage('Guest trips are still on this browser. Reopen trip history to retry the import.');
  }

  async function syncAccount(user) {
    const [stored, favorites, trips] = await Promise.all([
      api('/users/preferences'), api('/users/history'), api('/itineraries?limit=60'),
    ]);
    setProfile({ ...stored, interests: stored.interests.map(tag => tag[0].toUpperCase() + tag.slice(1)) });
    setFavoriteIds(favorites.saved);
    setVisitedIds(favorites.visited);
    setSavedTrips(trips.results);
    setAccount(user);
    setSearchHistory([]);
    setOlderSearches(null);
    await refreshSearchHistory();
  }

  async function run(operation) {
    setBusy(true);
    setMessage('');
    try { await operation(); }
    catch (error) { setMessage(error.message); }
    finally { setBusy(false); }
  }

  function switchToGuest() {
    setAccount(null);
    setProfile(readSaved('tripwise:profile', defaultProfile));
    setFavoriteIds(readSaved('tripwise:favorites', []));
    setVisitedIds(readSaved('tripwise:visited', []));
    setSavedTrips(readSaved('tripwise:trips', []));
    setSearchHistory(readSaved('tripwise:searches', []));
    setOlderSearches(null);
    setPanel(null);
  }

  function persist(key, setter, value) {
    setter(value);
    try {
      localStorage.setItem(key, JSON.stringify(value));
      setMessage('');
    } catch {
      setMessage('Browser storage is unavailable. Changes will last until you reload.');
    }
  }

  function toggleHistory(kind, id) {
    const ids = kind === 'saved' ? favoriteIds : visitedIds;
    const setter = kind === 'saved' ? setFavoriteIds : setVisitedIds;
    const present = ids.includes(id);
    const next = present ? ids.filter(value => value !== id) : [...ids, id];
    if (account) {
      void run(async () => {
        await api('/destinations/' + id + '/history/' + kind, present ? 'DELETE' : 'PUT');
        setter(next);
      });
    } else {
      persist('tripwise:' + (kind === 'saved' ? 'favorites' : 'visited'), setter, next);
    }
  }

  function toggleFavorite(id) { toggleHistory('saved', id); }
  function toggleVisited(id) { toggleHistory('visited', id); }

  function openPlanner(destination = null) {
    const selectedCity = typeof destination === 'string'
      ? asCity(destinations.find(item => item.id === destination)) : destination;
    setForm({ originCity: profile.origin ? { name: profile.origin } : null,
      destinationCity: selectedCity, budget: profile.budget, days: 3, startDate: '', endDate: '' });
    setTransport(null);
    setDescription('');
    setEditingSearch(null);
    setTrip(null);
    setChatText('');
    setMessage('');
    setPanel('planner');
  }

  function openSearchHistory() {
    setMessage('');
    setPanel('trip-search-history');
    if (account) void run(refreshSearchHistory);
  }

  function loadOlderSearches() {
    void run(async () => {
      const page = await api('/trip-searches?offset=' + olderSearches);
      setSearchHistory(previous => [...previous, ...page.results.filter(item =>
        !previous.some(existing => existing.id === item.id))]);
      setOlderSearches(page.next_offset);
    });
  }

  function editSearch(item) {
    const request = item.request;
    setForm({
      originCity: request.origin_city || (request.origin ? { name: request.origin } : null),
      destinationCity: request.destination_city || asCity(destinations.find(value => value.id === request.destination_id)),
      budget: request.budget, days: request.days, startDate: request.start_date || '', endDate: request.end_date || '',
    });
    setTrip(null);
    setTransport(null);
    setDescription(item.description);
    setEditingSearch(item);
    setMessage('');
    setPanel('planner');
  }

  async function rememberSearch(kind, request, text = '') {
    const input = { kind, request, description: text };
    const previousId = editingSearch?.id;
    const item = account
      ? await api(previousId ? '/trip-searches/' + previousId : '/trip-searches', previousId ? 'PUT' : 'POST', input)
      : { ...input, id: previousId || crypto.randomUUID(), updated_at: Date.now() };
    if (account) {
      setSearchHistory(previous => [item, ...previous.filter(entry => entry.id !== item.id)]);
    } else {
      const next = [item, ...searchHistory.filter(entry => entry.id !== item.id)];
      setSearchHistory(next);
      try { localStorage.setItem('tripwise:searches', JSON.stringify(next)); }
      catch { setMessage('This search is available until you reload. Browser storage is unavailable.'); }
    }
    setEditingSearch(null);
  }

  function saveSearchChanges() {
    void run(async () => {
      const text = description.trim();
      const kind = editingSearch.kind === 'transport' ? 'transport' : text ? 'description' : 'itinerary';
      await rememberSearch(kind, requestFromForm(), kind === 'description' ? text : '');
      setPanel('trip-search-history');
    });
  }

  function removeSearch(item) {
    void run(async () => {
      const next = searchHistory.filter(entry => entry.id !== item.id);
      if (account) {
        await api('/trip-searches/' + item.id, 'DELETE');
        const page = await api('/trip-searches');
        setSearchHistory(page.results);
        setOlderSearches(page.next_offset);
      } else {
        localStorage.setItem('tripwise:searches', JSON.stringify(next));
        setSearchHistory(next);
      }
    });
  }

  function requestFromForm() {
    return {
      destination_id: form.destinationCity?.catalog_id || null,
      destination_city: form.destinationCity,
      origin_city: form.originCity,
      origin: form.originCity?.name || '',
      days: Number(form.days),
      budget: Number(form.budget),
      start_date: form.startDate || null,
      end_date: form.endDate || null,
    };
  }

  function changeTravel(field, value) {
    setForm(previous => ({ ...previous, [field]: value }));
    setTransport(null);
  }

  function checkTransport(existing = null) {
    const origin = existing ? existing.origin_city || (existing.origin && { name: existing.origin }) : form.originCity;
    const destination = existing ? existing.destination_city || asCity(selected) : form.destinationCity;
    const start = existing ? existing.start_date : form.startDate;
    const end = existing ? existing.end_date : form.endDate;
    void run(async () => {
      setTransport(null);
      await rememberSearch('transport', {
        ...requestFromForm(), origin: origin?.name || '', origin_city: origin,
        destination_city: destination, destination_id: destination?.catalog_id || null,
        start_date: start, end_date: end || null,
      });
      setTransport(await api('/transport/options', 'POST', {
        origin, destination, start_date: start, end_date: end || null,
      }));
    });
  }

  function plan(event) {
    event.preventDefault();
    void run(async () => {
      const request = requestFromForm();
      const text = description.trim();
      if (!text && !account && !request.destination_city && profile.interests.length) {
        request.query = profile.interests.join(' ');
      }
      await rememberSearch(text ? 'description' : 'itinerary', request, text);
      if (text) {
        const result = await api('/agent/chat', 'POST', { message: text, request });
        setTrip(result.itinerary);
      } else {
        setTrip(await api('/itineraries/preview', 'POST', request));
      }
    });
  }

  function retrySchedule() {
    if (!trip?.query || trip.id) return;
    void run(async () => {
      const { origin, origin_city, destination_id, destination_city, days, budget, start_date, end_date } = trip;
      const result = await api('/agent/chat', 'POST', {
        message: description.trim() || trip.query,
        request: { origin, origin_city, destination_id, destination_city, days, budget, start_date, end_date },
      });
      if (result.itinerary?.schedule_origin === 'ai') setTrip(result.itinerary);
      else setMessage('The AI still could not produce a valid schedule. Your current draft is unchanged.');
    });
  }

  function chat(event) {
    event.preventDefault();
    void run(async () => {
      const result = await api('/agent/chat', 'POST', {
        message: chatText,
        itinerary_id: account ? trip?.id || null : null,
        request: requestFromForm(),
      });
      if (result.itinerary) setTrip(result.itinerary);
      setMessage(result.message + (result.mode === 'local' ? ' Used the local planner.' : ' Used the configured AI provider.'));
      setChatText('');
    });
  }

  function updateActivity(index, slot, value) {
    setTrip({ ...trip, schedule: trip.schedule.map((day, dayIndex) =>
      dayIndex === index ? { ...day, [slot]: value } : day) });
  }

  function saveTrip() {
    if (trip.schedule.some(day => Object.values(day).some(activity => !activity.trim()))) {
      setMessage('Fill in each activity before saving.');
      return;
    }
    void run(async () => {
      if (!account) {
        const checked = trip.destination_id || trip.destination_city ? await api('/itineraries/validate', 'POST', {
          destination_id: trip.destination_id, origin: trip.origin, days: trip.schedule.length,
          budget: trip.budget, schedule: trip.schedule, start_date: trip.start_date, end_date: trip.end_date,
          schedule_origin: trip.schedule_origin, origin_city: trip.origin_city, destination_city: trip.destination_city, stay_per_night: trip.stay_per_night, query: trip.query || '',
        }) : trip;
        const local = { ...checked, id: trip.id || crypto.randomUUID() };
        persist('tripwise:trips', setSavedTrips, [...savedTrips.filter(item => item.id !== local.id), local]);
      } else {
        const patch = {
          budget: trip.budget, schedule: trip.schedule, start_date: trip.start_date ?? null,
          end_date: trip.end_date ?? null, stay_per_night: trip.stay_per_night ?? null,
        };
        const saved = trip.revision
          ? await api('/itineraries/' + trip.id, 'PATCH', { ...patch, revision: trip.revision })
          : await api('/itineraries', 'POST', {
            ...patch, destination_id: trip.destination_id, origin: trip.origin, days: trip.schedule.length,
            destination_city: trip.destination_city, origin_city: trip.origin_city, schedule_origin: trip.schedule_origin, query: trip.query || '',
          });
        setSavedTrips([saved, ...savedTrips.filter(item => item.id !== saved.id)]);
      }
      setPanel('saved');
    });
  }

  function removeTrip(item) {
    const next = savedTrips.filter(stored => stored.id !== item.id);
    if (!account) {
      persist('tripwise:trips', setSavedTrips, next);
      return;
    }
    void run(async () => { await api('/itineraries/' + item.id, 'DELETE'); setSavedTrips(next); });
  }

  function saveProfile(values) {
    if (!account) {
      persist('tripwise:profile', setProfile, values);
      setPanel(null);
      return;
    }
    void run(async () => {
      await api('/users/preferences', 'PUT', {
        ...values, interests: values.interests.map(value => value.toLowerCase()),
      });
      setProfile(values);
      setPanel(null);
    });
  }

  return (
    <>
      <header className="topbar">
        <div className="shell header-inner">
          <a href="#" className="brand" aria-label="TripWise AI home">
            <span className="brand-icon"><Compass size={22} /></span>TripWise<span className="brand-ai">AI</span>
          </a>
          <nav aria-label="Main navigation">
            <a className="active" href="#destinations"><Compass size={17} /> World map</a>
            <button type="button" onClick={() => openPlanner()}><MapPin size={16} /> Trip planner</button>
            <button type="button" onClick={() => { setMessage(''); setPanel('groups'); }}><Users size={17} /> Groups</button>
            <button type="button" onClick={() => { setMessage(''); setPanel('bills'); }}><Wallet size={16} /> Split bills</button>
            <button type="button" onClick={() => { setMessage(''); setPanel('saved'); }}>
              <Bookmark size={16} /> Saved{savedTrips.length > 0 && <span className="counter">{savedTrips.length}</span>}
            </button>
          </nav>
          <div className="account-actions">
            <button type="button" className="profile-button" onClick={() => { setMessage(''); setPanel('profile'); }}>
              <SlidersHorizontal size={17} /><span> Preferences</span>
            </button>
            <button type="button" className="profile-button" onClick={() => { setMessage(''); setAfterAuth(null); setPanel('account'); }}>
              {account ? 'Account' : 'Sign in'}
            </button>
          </div>
        </div>
      </header>

      <main className="shell main-content">
        <WorldMap selection={mapSelection} onSelect={setMapSelection}
          onDetails={setPanel} favoriteIds={favoriteIds} onFavorite={toggleFavorite} />
        <div className="map-trip-footer">
          <button className="primary" type="button" onClick={() => openPlanner(mapSelection?.city ?? null)}>
            <Sparkles size={18} /> Plan a trip <ArrowRight size={17} />
          </button>
          {mapSelection && <p className="planner-note"><MapPin size={15} /> {mapSelection.city.name}</p>}
        </div>
      </main>

      <footer className="shell footer">
        <span>TripWise AI</span>
        <span className="service"><i className={health === 'ok' ? 'online' : ''} />{health === 'ok' ? 'Backend connected' : health === 'checking' ? 'Checking backend' : 'Backend unavailable'}</span>
      </footer>

      <dialog ref={dialog} onClose={() => setPanel(null)} aria-labelledby="dialog-title" onClick={event => { if (event.target === dialog.current) setPanel(null); }}>
        <div className="dialog-body">
          <button className="close icon-button" type="button" aria-label="Close dialog" onClick={() => setPanel(null)}><X size={22} /></button>

          {detail && <>
            {detail.image && <img className="detail-image" src={detail.image} alt={detail.name} />}
            <p className="location"><MapPin size={15} />{detail.state}{detail.country && detail.country !== 'India' && detail.country !== detail.state ? ', ' + detail.country : ''}</p>
            <h2 id="dialog-title">{detail.name}</h2>
            <p>{detail.description}</p>
            <div className="facts"><span><CalendarDays size={17} /> {detail.days} suggested days</span><span><Wallet size={17} /> {money(detail.daily)} per day, estimated</span></div>
            <h3>Things to do</h3>
            <ul>{detail.activities.slice(0, 4).map(activity => <li key={activity}>{activity}</li>)}</ul>
            <div className="actions">
              <button className="primary" type="button" onClick={() => openPlanner(detail.id)}>Plan a trip <ArrowRight size={17} /></button>
              <a className="secondary" href={'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(detail.map)} target="_blank" rel="noreferrer">Open map <MapPin size={17} /></a>
              <button className="secondary" type="button" aria-pressed={visitedIds.includes(detail.id)} onClick={() => toggleVisited(detail.id)}>
                {visitedIds.includes(detail.id) ? 'Remove from history' : 'Mark visited'}
              </button>
              {detail.source && <a href={detail.source} target="_blank" rel="noreferrer">Travel guide</a>}
              {detail.photo && <a href={detail.photo} target="_blank" rel="noreferrer">Photo credit</a>}
              {account && <button className="secondary" type="button" disabled={busy} onClick={() => run(async () => {
                await api('/destinations/' + detail.id + '/history/rejected', 'PUT');
                setMessage('This destination will be excluded from your recommendations.');
              })}>Hide from recommendations</button>}
              {detail.latitude != null && <button className="secondary" type="button" aria-expanded={mapOpen} onClick={() => setMapOpen(!mapOpen)}>{mapOpen ? 'Hide map' : 'Preview map'}</button>}
              {detail.latitude != null && <button className="secondary" type="button" disabled={busy} onClick={() => run(async () => setWeather(await api('/destinations/' + detail.id + '/weather')))}>Check weather</button>}
            </div>
            {mapOpen && detail.latitude != null && <iframe className="destination-map" title={'Map of ' + detail.name}
              src={mapPreview(detail)} loading="lazy" referrerPolicy="no-referrer" />}
            {weather && <div className="notice">
              {weather.status !== 'forecast' ? weather.reason : <>
                <strong>Five-day forecast</strong>
                <ul>{weather.data.time.map((date, index) => <li key={date}>{date} · {weather.data.temperature_2m_min[index]}–{weather.data.temperature_2m_max[index]} °C · {weather.data.precipitation_probability_max[index]}% rain</li>)}</ul>
                <a href={weather.source} target="_blank" rel="noreferrer">Open-Meteo forecast source</a>
              </>}
            </div>}
          </>}

          {panel === 'planner' && <>
            <h2 id="dialog-title">{trip ? destinationName + ' itinerary' : editingSearch ? 'Edit trip search' : 'Enter trip details'}</h2>
            <button type="button" className="text-button more" disabled={busy} onClick={openSearchHistory}>Trip search history <ArrowRight size={16} /></button>
            {trip ? <>
              <p className="planner-note">{trip.schedule.length} days{trip.origin && ' · Departing from ' + trip.origin}
                {total === null ? ' · Local cost unavailable' : ' · ' + money(total) + ' estimated local costs of ' + money(trip.budget) + ' budget.'}</p>
              {trip.schedule_origin === 'ai' && <p className="planner-note">Day-by-day schedule generated from your description.</p>}
              {trip.schedule_origin === 'local' && <div className="notice">
                <p>TripWise couldn’t use the AI schedule for this request. This is a local draft.</p>
                {!trip.id && trip.query && <button type="button" className="text-button more" disabled={busy}
                  onClick={retrySchedule}>{busy ? 'Retrying…' : 'Retry AI schedule'}</button>}
              </div>}
              <p className="planner-note">{trip.assumptions?.[0] || 'Estimates cover local spending per person and exclude intercity travel.'}</p>
              {trip.costs && <div className="facts"><span>Stay {money(trip.costs.lodging)}</span><span>Food {money(trip.costs.food)}</span><span>Local transport {money(trip.costs.local_transport)}</span><span>Activities {money(trip.costs.activities)}</span></div>}
              {trip.start_date && <p className="planner-note">Starts {trip.start_date}{trip.end_date && ' · Returns ' + trip.end_date}</p>}
              {trip.start_date && trip.origin && (trip.destination_city || selected) && <button type="button" className="secondary" disabled={busy}
                onClick={() => checkTransport(trip)}>Compare flights and trains</button>}
              {trip.trek && <section className="trek-guide" aria-label="Trek logistics">
                <h3>{trip.trek.name || 'Trek planning from ' + trip.trek.base}</h3>
                {trip.trek.message && <p className="notice">{trip.trek.message}</p>}
                {trip.trek.date_notice && <p className="notice">{trip.trek.date_notice}</p>}
                <dl>
                  {trip.trek.trailhead && <><dt>Trailhead</dt><dd>{trip.trek.trailhead}</dd></>}
                  <dt>Getting there from {trip.trek.base}</dt><dd>{trip.trek.approach}</dd>
                  <dt>On the trail</dt><dd>{trip.trek.route}</dd>
                  <dt>Getting back</dt><dd>{trip.trek.return_plan}</dd>
                  {trip.trek.preparation && <><dt>Before you go</dt><dd>{trip.trek.preparation}</dd></>}
                </dl>
                {trip.assumptions?.[2] && <p className="planner-note">{trip.assumptions[2]}</p>}
                {trip.trek.source && <a className="text-button" href={trip.trek.source} target="_blank" rel="noreferrer">Trek source <ArrowRight size={15} /></a>}
                {trip.trek.references?.map(reference => <a className="text-button trek-reference" key={reference.url}
                  href={reference.url} target="_blank" rel="noreferrer">{reference.label} <ArrowRight size={15} /></a>)}
              </section>}
              {trip.sources?.filter(url => url !== trip.trek?.source).map(url => <a className="source-link" href={url} key={url} target="_blank" rel="noreferrer">Destination source</a>)}
              {trip.schedule.map((day, index) => <fieldset className="day" key={index}>
                <legend>Day {index + 1}{trip.trek?.stages?.[index]?.label ? ' · ' + trip.trek.stages[index].label : ''}</legend>
                {slots.map(slot => <label key={slot}>{slot}<input value={day[slot]} maxLength={120} onChange={event => updateActivity(index, slot, event.target.value)} /></label>)}
              </fieldset>)}
              <div className="actions"><button className="primary" type="button" disabled={busy} onClick={saveTrip}><Bookmark size={17} /> Save itinerary</button><button className="secondary" type="button" onClick={() => { setMessage(''); setTrip(null); setTransport(null); }}>Start over</button></div>
              {account && trip.revision && <form className="planner-form" onSubmit={event => {
                event.preventDefault();
                const rating = Number(new FormData(event.currentTarget).get('rating'));
                void run(async () => {
                  await api('/itineraries/' + trip.id + '/feedback', 'POST', { rating });
                  setMessage('Your rating was recorded.');
                });
              }}><label>Rating (1–5)<input name="rating" type="number" min="1" max="5" required /></label>
              <button className="secondary" type="submit" disabled={busy}>Rate itinerary</button></form>}
            </> : <>
              <form className="planner-form" onSubmit={plan}>
                <CityPicker label="Starting city" city={form.originCity}
                  suggestions={originSuggestions} onSelect={city => changeTravel('originCity', city)} />
                <CityPicker label="Destination city" city={form.destinationCity}
                  suggestions={destinations.slice(0, 8).map(asCity)} onSelect={city => changeTravel('destinationCity', city)} />
                <label>Trip description (optional)
                  <textarea rows={3} value={description} maxLength={1200}
                    placeholder="I want to do a trek. Include how to reach the trailhead, what to do, and how to get back."
                    onChange={event => setDescription(event.target.value)} />
                </label>
                <details className="trip-options" open={editingSearch?.kind === 'transport' ? true : undefined}>
                  <summary>Dates, budget and transport</summary>
                  <div className="planner-form">
                <div className="travel-dates">
                  <label>Start date<input type="date" value={form.startDate} onInput={event => changeTravel('startDate', event.currentTarget.value)} /></label>
                  <label>End date (optional)<input type="date" min={form.startDate || undefined} value={form.endDate} onInput={event => changeTravel('endDate', event.currentTarget.value)} /></label>
                </div>
                {form.startDate && form.endDate
                  ? <p className="planner-note">{Math.round((Date.parse(form.endDate) - Date.parse(form.startDate)) / 86400000) + 1} itinerary days</p>
                  : <label>Days <input type="number" min="1" max="14" required value={form.days} onChange={event => setForm({ ...form, days: event.target.value })} /></label>}
                <label>Local budget per person (₹) <input type="number" min="1" max="10000000" step="1" required value={form.budget} onChange={event => setForm({ ...form, budget: event.target.value })} /></label>
                <button className="secondary" type="button" disabled={busy || !form.originCity || !form.destinationCity || !form.startDate}
                  onClick={() => checkTransport()}>Compare flights and trains</button>
                {(!form.originCity || !form.destinationCity || !form.startDate) &&
                  <p className="planner-note">Choose both cities and a start date to compare fares. Add an end date for a return trip.</p>}
                  </div>
                </details>
                <button className="primary" type="submit" disabled={busy}><Sparkles size={17} /> {busy ? 'Creating itinerary…' : 'Create itinerary'}</button>
              </form>
            </>}
            {!trip && editingSearch && <button type="button" className="secondary more" disabled={busy}
              onClick={saveSearchChanges}>Save search changes</button>}
            <TransportOptions result={transport} />
            {trip && account && trip.revision && <form className="planner-form chat-form" onSubmit={chat}>
              <label>Ask to change this saved itinerary
                <input value={chatText} onChange={event => setChatText(event.target.value)} required maxLength={1200}
                  placeholder="Set lodging to ₹900 per night" />
              </label>
              <button className="secondary" type="submit" disabled={busy}>{busy ? 'Working…' : 'Send request'} <ArrowRight size={16} /></button>
            </form>}
          </>}

          {panel === 'trip-search-history' && <TripHistory items={searchHistory} busy={busy}
            onEdit={editSearch} onNew={() => openPlanner()} onRemove={removeSearch}
            onMore={olderSearches !== null ? loadOlderSearches : null} />}

          {panel === 'saved' && <>
            <h2 id="dialog-title">Saved trips & destinations</h2>
            <p className="planner-note">{account ? "Saved to your TripWise account." : "Saved in this browser."}</p>
            <div className="actions">
              <button className="text-button" type="button" onClick={openSearchHistory}>Trip search history <ArrowRight size={16} /></button>
              <button className="text-button" type="button" onClick={() => setPanel('history')}>Visited destinations <ArrowRight size={16} /></button>
            </div>
            <h3>Itineraries</h3>
            {savedTrips.length === 0 && <p className="planner-note">No saved itineraries yet.</p>}
            {savedTrips.map(item => <div className="saved-row" key={item.id}>
              <button className="text-button" type="button" onClick={() => { setTrip(item); setTransport(null); setMessage(''); setPanel('planner'); }}>{item.destination || destinations.find(destination => destination.id === item.destinationId)?.name} · {item.schedule.length} days <ArrowRight size={16} /></button>
              <button className="secondary" type="button" disabled={busy} onClick={() => removeTrip(item)}>Remove</button>
            </div>)}
            <h3>Saved destinations</h3>
            {favoriteIds.length === 0 && <p className="planner-note">No saved destinations yet.</p>}
            {destinations.filter(item => favoriteIds.includes(item.id)).map(item => <div className="saved-row" key={item.id}>
              <button className="text-button" type="button" onClick={() => setPanel(item.id)}>{item.name} <ArrowRight size={16} /></button>
              <button className="secondary" type="button" onClick={() => toggleFavorite(item.id)}>Remove</button>
            </div>)}
          </>}

          {panel === 'history' && <>
            <h2 id="dialog-title">Travel history</h2>
            <p className="planner-note">Destinations you’ve marked as visited.</p>
            {visitedIds.length === 0 && <p className="planner-note">Open a destination and select Mark visited to add it.</p>}
            {destinations.filter(item => visitedIds.includes(item.id)).map(item => <div className="saved-row" key={item.id}>
              <button className="text-button" type="button" onClick={() => setPanel(item.id)}>{item.name} <ArrowRight size={16} /></button>
              <button className="secondary" type="button" onClick={() => toggleVisited(item.id)}>Remove</button>
            </div>)}
          </>}

          {panel === 'profile' && <>
            <h2 id="dialog-title">Travel preferences</h2>
            <p className="planner-note">Set your interests and budget to personalize future trips.</p>
            <form className="planner-form" onSubmit={event => {
              event.preventDefault();
              const values = new FormData(event.currentTarget);
              saveProfile({ origin: String(values.get('origin')).trim(), budget: Number(values.get('budget')), interests: values.getAll('interest'),
                food: String(values.get('food')), accommodation: String(values.get('accommodation')),
                transportation: String(values.get('transportation')), pace: String(values.get('pace')),
              });
            }}>
              <label>Starting city <input name="origin" defaultValue={profile.origin} maxLength={80} /></label>
              <label>Local budget per person (₹) <input name="budget" type="number" defaultValue={profile.budget} min="1" max="10000000" required /></label>
              <fieldset><legend>Interests</legend><div className="checkboxes">{interests.map(item => <label key={item}><input type="checkbox" name="interest" value={item} defaultChecked={profile.interests.includes(item)} />{item}</label>)}</div></fieldset>
              <label>Food preferences<input name="food" defaultValue={profile.food || ''} maxLength={100} /></label>
              <label>Accommodation preferences<input name="accommodation" defaultValue={profile.accommodation || ''} maxLength={100} /></label>
              <label>Preferred transportation<input name="transportation" defaultValue={profile.transportation || ''} maxLength={100} /></label>
              <label>Travel pace<select name="pace" defaultValue={profile.pace || 'balanced'}><option>relaxed</option><option>balanced</option><option>packed</option></select></label>
              <button className="primary" type="submit" disabled={busy}>Save preferences</button>
              <button className="secondary" type="button" disabled={busy} onClick={() => saveProfile(defaultProfile)}>Reset preferences</button>
            </form>
          </>}
          {panel === 'bills' && <>
            <h2 id="dialog-title">Split bills</h2>
            <BillSplitter />
          </>}
          {panel === 'groups' && <Groups account={account} pendingInvite={pendingInvite}
            onSignIn={() => { setAfterAuth('groups'); setPanel('account'); }}
            onJoined={() => {
              setPendingInvite('');
              if (window.location.hash.startsWith('#join=')) window.history.replaceState(null, '', window.location.pathname + window.location.search);
            }} />}
          {panel === 'account' && <>
            <h2 id="dialog-title">{account ? 'Your account' : authMode === 'login' ? 'Sign in' : 'Create an account'}</h2>
            {account ? <>
              <p className="planner-note">{account.email}</p>
              <div className="actions">
                <button className="secondary" type="button" disabled={busy} onClick={() => run(async () => { await api('/auth/logout', 'POST'); switchToGuest(); })}>Sign out</button>
                <button className="secondary" type="button" onClick={() => setPanel('delete-account')}>Delete account</button>
              </div>
            </> : <>
              <p className="planner-note">Keep itineraries and preferences in your TripWise account.</p>
              <form className="planner-form" onSubmit={event => {
                event.preventDefault();
                const fields = Object.fromEntries(new FormData(event.currentTarget));
                void run(async () => {
                  const user = await api('/auth/' + authMode, 'POST', fields);
                  if (user.confirmation_required) {
                    setAuthMode('login');
                    setMessage('Check your email to confirm your account, then sign in here to import your guest trips.');
                    return;
                  }
                  await syncAccount(user);
                  setPanel(afterAuth);
                  setAfterAuth(null);
                });
              }}>
                <label>Email<input type="email" name="email" autoComplete="email" maxLength={254} required /></label>
                <label>Password<input type="password" name="password" minLength={12} maxLength={128} autoComplete={authMode === 'login' ? 'current-password' : 'new-password'} required /></label>
                <button className="primary" type="submit" disabled={busy}>{authMode === 'login' ? 'Sign in' : 'Create account'}</button>
              </form>
              <button className="text-button more" type="button" onClick={() => { setMessage(''); setAuthMode(authMode === 'login' ? 'register' : 'login'); }}>{authMode === 'login' ? 'Create an account' : 'Back to sign in'}</button>
            </>}
          </>}
          {panel === 'delete-account' && <>
            <h2 id="dialog-title">Delete your account</h2>
            <p className="planner-note">This permanently deletes your account and its itineraries, preferences and history.</p>
            <div className="actions">
              <button type="button" className="secondary" onClick={() => setPanel('account')}>Cancel</button>
              <button type="button" className="primary" disabled={busy} onClick={() => run(async () => { await api('/users/me', 'DELETE'); switchToGuest(); })}>Permanently delete account</button>
            </div>
          </>}
          {message && panel && <p className="notice" role="status">{message}</p>}
        </div>
      </dialog>
      {message && !panel && <p className="toast notice" role="status">{message}</p>}
    </>
  );
}
