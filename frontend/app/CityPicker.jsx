'use client';

import { useEffect, useId, useState } from 'react';
import { MapPin } from './icons';
import { api } from './api';

export function cityLabel(city) {
  if (!city) return '';
  return [city.name, city.admin !== city.name && city.admin, city.country !== city.name && city.country]
    .filter(Boolean).join(', ');
}

export default function CityPicker({ label, city, onSelect, suggestions = [] }) {
  const listId = useId();
  const [text, setText] = useState(cityLabel(city));
  const [expanded, setExpanded] = useState(false);
  const [results, setResults] = useState(null);
  const [active, setActive] = useState(0);
  const [loading, setLoading] = useState(false);

  useEffect(() => { setText(cityLabel(city)); }, [city]);

  useEffect(() => {
    const query = text.trim();
    if (!expanded || query.length < 2 || text === cityLabel(city)) {
      setResults(null);
      setLoading(false);
      return;
    }
    let current = true;
    setLoading(true);
    const timer = setTimeout(() => {
      api('/places/cities?q=' + encodeURIComponent(query))
        .then(data => { if (current) setResults(data.results); })
        .catch(() => { if (current) setResults([]); })
        .finally(() => { if (current) setLoading(false); });
    }, 240);
    return () => { current = false; clearTimeout(timer); };
  }, [text, expanded, city]);

  const local = suggestions.filter(item => (
    !text || text === cityLabel(city) || cityLabel(item).toLowerCase().includes(text.trim().toLowerCase())
  )).slice(0, 5);
  const options = [null, ...(results ?? local)];

  function choose(item) {
    setExpanded(false);
    setText(cityLabel(item));
    setActive(0);
    onSelect(item);
  }

  return <div className="city-picker">
    <label>{label}
      <span className="city-field"><MapPin size={16} /><input
        role="combobox" aria-autocomplete="list" aria-controls={listId} aria-expanded={expanded}
        aria-activedescendant={expanded && options[active] !== undefined ? listId + '-' + active : undefined}
        value={text} placeholder="Anywhere · search a city" autoComplete="off" maxLength={100}
        onFocus={event => { setExpanded(true); setActive(0); if (city) event.target.select(); }}
        onClick={() => { setExpanded(true); setActive(0); }}
        onBlur={event => {
          if (event.relatedTarget && event.currentTarget.closest('.city-picker')?.contains(event.relatedTarget)) return;
          setExpanded(false);
          setText(cityLabel(city));
        }}
        onChange={event => { setText(event.target.value); setExpanded(true); setActive(0); setResults(null); }}
        onKeyDown={event => {
          if (event.key === 'Escape' && expanded) {
            event.preventDefault();
            event.stopPropagation();
            setExpanded(false);
            setText(cityLabel(city));
          } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            setExpanded(true);
            setActive(index => (index + (event.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length);
          } else if (event.key === 'Enter' && expanded) {
            event.preventDefault();
            choose(options[active] || null);
          }
        }}
      /></span>
    </label>
    {expanded && <div className="city-menu">
      <ul id={listId} role="listbox" aria-label={label + ' suggestions'}>
        {options.map((item, index) => <li id={listId + '-' + index} role="option" aria-selected={index === active}
          key={item ? [item.name, item.admin, item.country, item.latitude, item.longitude].join('|') : 'anywhere'}
          onPointerDown={event => event.preventDefault()} onMouseDown={event => event.preventDefault()} onClick={() => choose(item)}>
          <strong>{item?.name || 'Anywhere'}</strong>
          {item && <small>{[item.admin !== item.name && item.admin, item.country !== item.name && item.country].filter(Boolean).join(', ')}</small>}
        </li>)}
      </ul>
      {loading && <small className="city-hint" role="status">Searching cities…</small>}
      {!loading && text.length >= 2 && options.length === 1 && <small className="city-hint">No matching cities.</small>}
    </div>}
  </div>;
}
