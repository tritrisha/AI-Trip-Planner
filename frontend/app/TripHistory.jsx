import { Bookmark, ChevronDown } from './icons';
import { money } from './destinations';

const kinds = { itinerary: 'Itinerary', description: 'Description', transport: 'Flights & trains' };

export default function TripHistory({ items, busy, onEdit, onNew, onRemove, onMore }) {
  return <>
    <h2 id="dialog-title">Trip search history</h2>
    <p className="planner-note">Reopen any search to change its cities, dates, budget or description.</p>
    <button className="primary more" type="button" onClick={onNew}>New trip search</button>
    {!items.length && <p className="planner-note">{busy ? 'Loading searches…' : 'Your submitted trip searches will appear here.'}</p>}
    <ul className="search-history">
      {items.map(item => {
        const request = item.request;
        const route = (request.origin_city?.name || request.origin || 'Anywhere') + ' → ' +
          (request.destination_city?.name || 'Anywhere');
        return <li key={item.id}>
          <div className="history-heading"><Bookmark size={15} /><strong>{kinds[item.kind]}</strong>
            <time dateTime={new Date(item.updated_at).toISOString()}>
              {new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(item.updated_at)}
            </time>
          </div>
          <p>{route}</p>
          {item.description && <p className="history-description">{item.description}</p>}
          <p className="history-meta">
            {request.start_date ? request.start_date + (request.end_date ? ' → ' + request.end_date : '') : request.days + ' days'}
            {item.kind !== 'transport' && ' · ' + money(request.budget) + ' local budget'}
          </p>
          <div className="actions">
            <button className="secondary" type="button" disabled={busy} onClick={() => onEdit(item)}>Edit search</button>
            <button className="text-button" type="button" disabled={busy} onClick={() => onRemove(item)}>Remove search</button>
          </div>
        </li>;
      })}
    </ul>
    {onMore && <button className="secondary" type="button" disabled={busy} onClick={onMore}>Load older searches <ChevronDown size={16} /></button>}
  </>;
}
