import 'leaflet/dist/leaflet.css';
import './style.css';

export const metadata = {
  title: 'TripWise AI | Explore the world',
  description: 'Discover destinations in India and abroad and plan a trip around your budget.',
};

export default function Layout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
