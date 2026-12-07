function createIcon(path, circles = []) {
  return function Icon({ size = 24 }) {
    return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {path && <path d={path} />}
      {circles.map(([cx, cy, r]) => <circle key={cx + ':' + cy} cx={cx} cy={cy} r={r} />)}
    </svg>;
  };
}

export const ArrowRight = createIcon('M4 12h15m-6-6 6 6-6 6');
export const ArrowDownRight = createIcon('m6 6 12 12m0-8v8h-8');
export const Bookmark = createIcon('M6 4h12v16l-6-4-6 4z');
export const CalendarDays = createIcon('M4 6h16v14H4zM8 3v6m8-6v6M4 11h16m-12 4h1m3 0h1m3 0h1');
export const ChevronDown = createIcon('m6 9 6 6 6-6');
export const Compass = createIcon('m16.5 7.5-2.8 6.2-6.2 2.8 2.8-6.2z', [[12, 12, 9]]);
export const Heart = createIcon('M20.8 8.8c0 4-8.8 9.8-8.8 9.8S3.2 12.8 3.2 8.8A4.5 4.5 0 0 1 12 7.5a4.5 4.5 0 0 1 8.8 1.3Z');
export const MapPin = createIcon('M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z', [[12, 10, 2.2]]);
export const Mountain = createIcon('m2 19 7-13 5 9 3-5 5 9H2z');
export const Search = createIcon('m16 16 4 4', [[10.5, 10.5, 6.5]]);
export const SlidersHorizontal = createIcon('M3 6h5m4 0h9M3 12h10m4 0h4M3 18h4m4 0h10M8 3v6m9 0v6m-6 0v6');
export const Sparkles = createIcon('m11 3 2.1 5.9L19 11l-5.9 2.1L11 19l-2.1-5.9L3 11l5.9-2.1L11 3zm7 14 1 2.5 2.5 1-2.5 1-1 2.5-1-2.5-2.5-1 2.5-1z');
export const Wallet = createIcon('M20 8V6H5a2 2 0 0 1 0-4h13m-15 2v14a2 2 0 0 0 2 2h15V8H5a2 2 0 0 1-2-2m17 6h-5v4h5');
export const X = createIcon('m6 6 12 12M18 6 6 18');

export const Users = createIcon('M3 20v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2m2-6a4 4 0 0 1 4 4v2', [[9, 8, 3], [17, 9, 2]]);
