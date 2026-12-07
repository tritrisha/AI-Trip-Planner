export const destinations = [
  {
    id: 'bir', name: 'Bir Billing', state: 'Himachal Pradesh', category: 'Adventure',
    image: '/bir.jpg', photo: 'https://unsplash.com/photos/2OAiXSRFxLo',
    daily: 2000, days: 3, tags: ['Mountains', 'Adventure'],
    description: 'Slow mornings in the Himalayan foothills, monastery courtyards and open skies.',
    activities: ['Explore the Tibetan Colony', 'Visit Chokling Monastery', 'Watch paragliders at the landing site', 'Explore the village cafés', 'Visit Deer Park Institute', 'Walk around the village'],
    map: '32.040,76.724',
  },
  {
    id: 'udaipur', name: 'Udaipur', state: 'Rajasthan', category: 'Culture',
    image: '/udaipur.jpg', photo: 'https://unsplash.com/photos/o1DgtmWLeoE',
    daily: 2600, days: 3, tags: ['Culture', 'Relaxation'],
    description: 'Lakeside sunsets, winding old-city lanes and Rajasthan’s royal architecture.',
    activities: ['Explore the City Palace area', 'Visit Jagdish Temple', 'Stroll along Gangaur Ghat', 'Explore the old-city markets', 'Visit Saheliyon Ki Bari', 'Spend time by Fateh Sagar Lake'],
    map: '24.585,73.713',
  },
  {
    id: 'munnar', name: 'Munnar', state: 'Kerala', category: 'Nature',
    image: '/munnar.jpg', photo: 'https://unsplash.com/photos/on0ffdRXOyk',
    daily: 2400, days: 4, tags: ['Mountains', 'Nature', 'Relaxation'],
    description: 'Rolling tea gardens, misty viewpoints and unhurried days in the Western Ghats.',
    activities: ['Explore Munnar town', 'Visit the Tea Museum area', 'Spend time by Mattupetty Dam', 'Visit Echo Point', 'Look for a guided tea estate walk', 'Explore local tea shops', 'Visit a nearby viewpoint', 'Spend time at a local café'],
    map: '10.089,77.059',
  },
  {
    id: 'pahalgam', name: 'Pahalgam', state: 'Jammu and Kashmir', category: 'Nature',
    image: '/valley.jpg', photo: 'https://unsplash.com/photos/5G5TKIemoWI',
    daily: 2800, days: 4, tags: ['Mountains', 'Nature', 'Relaxation'],
    description: 'Pine forests, riverside walks and green valleys framed by the Himalayas.',
    activities: ['Explore Pahalgam town', 'Walk along the Lidder River', 'Explore the Aru Valley area', 'Spend time at a village café', 'Visit Betaab Valley', 'Explore the local market', 'Take a short riverside walk', 'Explore the town centre'],
    map: '34.016,75.316',
  },
];

export const interests = ['Mountains', 'Nature', 'Culture', 'Adventure', 'Relaxation'];
export const money = value => '₹' + new Intl.NumberFormat('en-IN').format(value);
