'use client';

import { money } from './destinations';

function travelDate(value) {
  if (!value) return '';
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(value + 'T00:00:00Z'));
}

export default function TransportOptions({ result }) {
  if (!result) return null;
  const { flight, train } = result;
  return <section className="transport-results" aria-label="Transport results">
    <h3>Transport options</h3>
    <p className="planner-note">{travelDate(result.start_date)}{result.end_date && ' – ' + travelDate(result.end_date)} · 1 adult · INR</p>
    <article>
      <h4>Flights {flight.status === 'live' && <span className="fare-tag">Live quote</span>}
        {flight.status === 'estimate' && <span className="fare-tag">Budget estimate</span>}</h4>
      {flight.origin_airport && flight.destination_airport && <p className="planner-note">
        {flight.origin_airport.iata} → {flight.destination_airport.iata} · {flight.trip_type === 'round_trip' ? 'Round trip' : 'One way'}
      </p>}
      {flight.options.map((offer, index) => <div className="fare-row" key={offer.carrier + index}>
        <span>{offer.carrier || 'Flight offer'} · {offer.stops ? offer.stops + ' stop(s) outbound' : 'Nonstop outbound'}
          {offer.departure && <small>{offer.departure}{offer.arrival && ' → ' + offer.arrival}</small>}</span>
        <strong>{money(offer.price_inr)}</strong>
      </div>)}
      {flight.low_inr != null && <p><strong>{money(flight.low_inr)}–{money(flight.high_inr)}</strong> {flight.trip_type === 'round_trip' ? 'round trip' : 'one way'}</p>}
      {flight.message && <p className="planner-note">{flight.message}</p>}
      <a className="secondary" href={flight.source} target="_blank" rel="noreferrer">Check on Google Flights</a>
    </article>
    <article>
      <h4>Trains {train.status === 'estimate' && <span className="fare-tag">Fare estimate</span>}</h4>
      {train.options.map(leg => <div className="fare-row" key={leg.direction}>
        <span>{leg.direction}<small>{travelDate(leg.date)}</small></span>
        <strong>{money(leg.low_inr)}–{money(leg.high_inr)}</strong>
      </div>)}
      {train.options.length > 1 && <div className="fare-row"><span>Round-trip estimate</span><strong>{money(train.low_total_inr)}–{money(train.high_total_inr)}</strong></div>}
      <p className="planner-note">{train.message}</p>
      {train.source && <a className="secondary" href={train.source} target="_blank" rel="noreferrer">Check fares with the rail operator</a>}
    </article>
  </section>;
}
