'use client';

import { useEffect, useRef, useState } from 'react';
import { api } from './api';
import { ArrowRight, Heart, MapPin, Sparkles } from './icons';
import { money } from './destinations';

export default function WorldMap({ selection, onSelect, onDetails, favoriteIds, onFavorite }) {
  const container = useRef(null);
  const map = useRef(null);
  const lookup = useRef(null);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let alive = true;
    let sequence = 0;
    let marker = null;
    setError('');
    import('leaflet').then(module => {
      if (!alive || !container.current) return;
      const L = module.default ?? module;
      const instance = L.map(container.current, {
        minZoom: 1, maxZoom: 12, zoomSnap: 0.25, scrollWheelZoom: false,
        worldCopyJump: true, attributionControl: true,
      });
      map.current = instance;
      instance.fitBounds([[-57, -174], [75, 174]]);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 12,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      }).addTo(instance);

      function pin(lat, lon) {
        if (marker) marker.remove();
        marker = L.circleMarker([lat, lon], {
          radius: 9, color: '#fff', weight: 3, fillColor: '#396b49', fillOpacity: 1, interactive: false,
        }).addTo(instance);
      }

      lookup.current = async ({ position, exclude }) => {
        const request = ++sequence;
        let endpoint;
        if (position) {
          const point = position.wrap();
          const lat = Math.max(-85.05, Math.min(85.05, point.lat));
          const lon = point.lng;
          pin(lat, lon);
          endpoint = '/map/destination?' + new URLSearchParams({
            lat: lat.toFixed(5), lon: lon.toFixed(5),
          });
        } else {
          endpoint = '/map/random?' + new URLSearchParams({ exclude });
        }
        setBusy(true);
        setError('');
        try {
          const result = await api(endpoint);
          if (!alive || request !== sequence) return;
          if (!position) {
            const { latitude, longitude } = result.city;
            pin(latitude, longitude);
            instance.panTo([latitude, longitude], { animate: false });
          }
          onSelect(result);
        } catch (failure) {
          if (alive && request === sequence) setError(failure.message);
        } finally {
          if (alive && request === sequence) setBusy(false);
        }
      };
      instance.on('click', event => lookup.current({ position: event.latlng }));
      setReady(true);
    }).catch(() => { if (alive) setError('The map could not load.'); });
    return () => {
      alive = false;
      lookup.current = null;
      map.current?.remove();
      map.current = null;
    };
  }, [onSelect]);

  const city = selection?.city;
  const details = selection?.details;

  return <section id="destinations" className="world-map-section" aria-labelledby="world-map-title">
    <div className="section-heading">
      <div><h1 id="world-map-title">Explore <span>the world</span></h1><p>Click the map to discover the nearest destination.</p></div>
      <button className="secondary" type="button" disabled={!ready || busy}
        onClick={() => lookup.current?.({ exclude: city?.catalog_id || '' })}><Sparkles size={17} /> Surprise me</button>
    </div>
    <div className="world-map-grid">
      <div ref={container} className="world-map-canvas" aria-label="Interactive world map" role="region" />
      <div className="world-map-details" aria-live="polite">
        {busy ? <p className="planner-note" role="status">Finding a destination…</p> : error ? <p className="notice">{error}</p> : city ? <>
          {details?.image && <img src={details.image} alt={city.name} />}
          <p className="location"><MapPin size={16} />{city.country || city.country_code}</p>
          <h3>{city.name}</h3>
          {city.admin && city.admin !== city.name && <p className="planner-note">{city.admin}</p>}
          {selection.distance_km > 0 && <p className="planner-note">{new Intl.NumberFormat('en-IN').format(selection.distance_km)} km from the selected point</p>}
          {details ? <>
            <p className="planner-note">{details.activities.slice(0, 3).join(' · ')}</p>
            <p className="planner-note"><strong>{money(details.daily_budget)}</strong> estimated per day</p>
            <div className="actions">
              <button className="text-button" type="button" onClick={() => onDetails(city.catalog_id)}>Destination guide <ArrowRight size={16} /></button>
              <button className="secondary" type="button" aria-pressed={favoriteIds.includes(city.catalog_id)}
                onClick={() => onFavorite(city.catalog_id)}><Heart size={16} /> {favoriteIds.includes(city.catalog_id) ? 'Saved' : 'Save'}</button>
            </div>
          </> : <>
            {selection.population && <p className="planner-note">Population {new Intl.NumberFormat('en-IN').format(selection.population)}</p>}
            <a className="text-button source-link" href={selection.source} target="_blank" rel="noreferrer">Place details on GeoNames <ArrowRight size={16} /></a>
          </>}
        </> : <div className="world-map-empty">
          <span className="map-empty-pin"><MapPin size={26} /></span>
          <h3>Destination</h3>
          <p className="planner-note">Your selected city will appear here.</p>
        </div>}
      </div>
    </div>
    <p className="map-data-credit">Place lookup by <a href="https://www.geonames.org/" target="_blank" rel="noreferrer">GeoNames</a></p>
  </section>;
}
