export interface RoomHotspot {
  targetRoomId: string;
  label: string;
  xPercent: number;
  yPercent: number;
}

export interface TourRoom {
  id: string;
  code: string;
  name: string;
  category: 'Arrival' | 'Social' | 'Culinary' | 'Suites' | 'Baths' | 'Outdoor';
  dimensions?: string;
  image: string;
  description: string;
  hotspots: RoomHotspot[];
}

export const TOUR_ROOMS: TourRoom[] = [
  {
    id: 'foyer',
    code: 'FOYER',
    name: 'Private Lift Foyer',
    category: 'Arrival',
    image: '/assets/rooms/18_Foyer.png',
    description: 'Biometric elevator arrival opening into warm Botticino marble, backlit walnut console, and brass mirror.',
    hotspots: [
      { targetRoomId: 'living', label: 'Enter Living Salon', xPercent: 60, yPercent: 52 },
      { targetRoomId: 'kitchen', label: 'Service Entry to Kitchen', xPercent: 90, yPercent: 58 },
    ],
  },
  {
    id: 'living',
    code: 'ROOM 2',
    name: 'Grand Living Area',
    category: 'Social',
    dimensions: "30.0' × 21.0'",
    image: '/assets/rooms/02_Room_2_Living_Area.png',
    description: 'Expansive formal salon with three linen sofas, walnut coffee table, indoor palms, and cove-lit ceiling.',
    hotspots: [
      { targetRoomId: 'terrace', label: 'Step onto Sky Terrace', xPercent: 22, yPercent: 48 },
      { targetRoomId: 'dining', label: 'Move to Dining Area', xPercent: 80, yPercent: 56 },
      { targetRoomId: 'passage', label: 'Walk to Central Passage', xPercent: 88, yPercent: 45 },
    ],
  },
  {
    id: 'dining',
    code: 'ROOM 6',
    name: 'Dining & Common Area',
    category: 'Social',
    image: '/assets/rooms/08_Room_6_Dining_Common_Area.png',
    description: 'Eight-seater dining gallery framed by travertine walls and direct flow to the terrace and kitchen.',
    hotspots: [
      { targetRoomId: 'terrace', label: 'Open Sky Terrace', xPercent: 26, yPercent: 46 },
      { targetRoomId: 'kitchen', label: 'Enter Main Kitchen', xPercent: 74, yPercent: 56 },
      { targetRoomId: 'passage', label: 'Gallery Passage', xPercent: 88, yPercent: 50 },
    ],
  },
  {
    id: 'terrace',
    code: 'TERRACE',
    name: 'Panoramic Sky Terrace',
    category: 'Outdoor',
    dimensions: "12.7' × 12.9'",
    image: '/assets/rooms/17_Terrace.png',
    description: 'Double-aspect outdoor deck with limestone pavers, tropical planter beds, teak seating, and warm sconces.',
    hotspots: [
      { targetRoomId: 'living', label: 'Back into Living Salon', xPercent: 78, yPercent: 52 },
      { targetRoomId: 'bed4a', label: 'Enter Master Suite 4A', xPercent: 88, yPercent: 48 },
    ],
  },
  {
    id: 'sitting5a',
    code: 'ROOM 5A',
    name: 'Family Sitting Lounge',
    category: 'Social',
    image: '/assets/rooms/06_Room_5A_Sitting_Area.png',
    description: 'Intimate acoustic media & family lounge tucked beside the main living salon.',
    hotspots: [
      { targetRoomId: 'kitchen', label: 'Step into Main Kitchen', xPercent: 76, yPercent: 55 },
      { targetRoomId: 'living', label: 'Return to Living Salon', xPercent: 22, yPercent: 55 },
    ],
  },
  {
    id: 'kitchen',
    code: 'ROOM 5',
    name: 'Chef Main Kitchen',
    category: 'Culinary',
    image: '/assets/rooms/07_Room_5_Main_Kitchen.png',
    description: 'Walnut & greige modular cabinetry, veined marble backsplash, integrated oven tower, and under-cabinet LED glow.',
    hotspots: [
      { targetRoomId: 'utility10a', label: 'Utility & Dry Kitchen', xPercent: 66, yPercent: 46 },
      { targetRoomId: 'dining', label: 'Serve to Dining Area', xPercent: 24, yPercent: 58 },
    ],
  },
  {
    id: 'passage',
    code: 'PASSAGE',
    name: 'Central Gallery Passage',
    category: 'Arrival',
    image: '/assets/rooms/19_Central_Passage.png',
    description: 'Sunlit marble corridor with fluted wood paneling linking the social core to all five private bedroom wings.',
    hotspots: [
      { targetRoomId: 'bed11', label: 'Bedroom Suite 11', xPercent: 32, yPercent: 52 },
      { targetRoomId: 'bed10', label: 'Bedroom Suite 10', xPercent: 52, yPercent: 52 },
      { targetRoomId: 'bed8', label: 'Grand Master Suite 8', xPercent: 78, yPercent: 52 },
    ],
  },
  {
    id: 'bed4a',
    code: 'ROOM 4A',
    name: 'West Terrace Master',
    category: 'Suites',
    dimensions: "12.0' × 14.0'",
    image: '/assets/rooms/03_Room_4A_Master_Bedroom.png',
    description: 'Corner master bedroom with upholstered headboard, oak paneling, and private glass terrace doors.',
    hotspots: [
      { targetRoomId: 'bathtoa', label: 'Attached Bath TOA', xPercent: 80, yPercent: 56 },
      { targetRoomId: 'terrace', label: 'Step onto Terrace', xPercent: 20, yPercent: 48 },
    ],
  },
  {
    id: 'bathtoa',
    code: 'TOA',
    name: 'Attached Bath TOA',
    category: 'Baths',
    dimensions: "7.0' × 6.0'",
    image: '/assets/rooms/04_Room_TOA_Attached_Bathroom.png',
    description: 'Marble-clad en-suite bath with backlit vanity mirror and frameless glass rain shower.',
    hotspots: [
      { targetRoomId: 'bed4a', label: 'Back to Master 4A', xPercent: 22, yPercent: 55 },
      { targetRoomId: 'bath7a', label: 'Guest Bath 7A', xPercent: 78, yPercent: 55 },
    ],
  },
  {
    id: 'bed11',
    code: 'ROOM 11',
    name: 'North Bedroom Suite',
    category: 'Suites',
    dimensions: "12.0' × 14.0'",
    image: '/assets/rooms/16_Room_11_Bedroom.png',
    description: 'Quiet north-facing bedroom suite with window lounge chairs and bespoke wardrobe.',
    hotspots: [
      { targetRoomId: 'bath1a', label: 'Ensuite Bath 1A', xPercent: 22, yPercent: 56 },
      { targetRoomId: 'bed10', label: 'Next: Suite 10', xPercent: 80, yPercent: 52 },
    ],
  },
  {
    id: 'bath1a',
    code: 'ROOM 1A',
    name: 'Ensuite Bath 1A',
    category: 'Baths',
    dimensions: "7.0' × 9.0'",
    image: '/assets/rooms/01_Room_1A_Ensuite_Bathroom.png',
    description: 'Travertine stone bathroom with floating vanity and concealed cove lighting.',
    hotspots: [
      { targetRoomId: 'bed11', label: 'Return to Suite 11', xPercent: 76, yPercent: 55 },
    ],
  },
  {
    id: 'bed10',
    code: 'ROOM 10',
    name: 'East Garden Suite',
    category: 'Suites',
    dimensions: "12.0' × 14.0'",
    image: '/assets/rooms/14_Room_10_Bedroom.png',
    description: 'Spacious suite with twin-vanity dressing alcove and morning east skyline light.',
    hotspots: [
      { targetRoomId: 'utility10a', label: 'Utility & Balcony 10A', xPercent: 80, yPercent: 52 },
      { targetRoomId: 'bed9', label: 'Next: Suite 9', xPercent: 50, yPercent: 60 },
    ],
  },
  {
    id: 'utility10a',
    code: 'ROOM 10A',
    name: 'Utility & Wet Kitchen',
    category: 'Culinary',
    dimensions: "10.0' × 9.6'",
    image: '/assets/rooms/15_Room_10A_Utility_Kitchen.png',
    description: 'Dedicated service pantry, laundry station, and ventilated utility deck.',
    hotspots: [
      { targetRoomId: 'bed10', label: 'Back to Suite 10', xPercent: 22, yPercent: 55 },
      { targetRoomId: 'kitchen', label: 'Main Kitchen 5', xPercent: 78, yPercent: 55 },
    ],
  },
  {
    id: 'bed9',
    code: 'ROOM 9',
    name: 'Botanical Bedroom Suite',
    category: 'Suites',
    image: '/assets/rooms/12_Room_9_Bedroom.png',
    description: 'Serene east-wing suite framed by warm oak wall paneling and full-height greenery.',
    hotspots: [
      { targetRoomId: 'bath9a', label: 'Attached Bath 9A', xPercent: 78, yPercent: 52 },
      { targetRoomId: 'bed8', label: 'Enter Grand Master 8', xPercent: 24, yPercent: 58 },
    ],
  },
  {
    id: 'bath9a',
    code: 'ROOM 9A',
    name: 'Attached Bath 9A',
    category: 'Baths',
    dimensions: "5.0' × 6.0'",
    image: '/assets/rooms/13_Room_9A_Attached_Bathroom.png',
    description: 'Compact luxury stone bath serving Bedroom Suite 9.',
    hotspots: [
      { targetRoomId: 'bed9', label: 'Return to Suite 9', xPercent: 24, yPercent: 55 },
    ],
  },
  {
    id: 'bed8',
    code: 'ROOM 8',
    name: 'Grand Master Suite',
    category: 'Suites',
    image: '/assets/rooms/11_Room_8_Bedroom.png',
    description: 'Corner flagship master sanctuary with king bed, glass-front lit wardrobes, and dual-aspect windows.',
    hotspots: [
      { targetRoomId: 'bath8a', label: 'Master Spa Bath 8A', xPercent: 24, yPercent: 54 },
      { targetRoomId: 'passage', label: 'Exit to Gallery Passage', xPercent: 78, yPercent: 55 },
    ],
  },
  {
    id: 'bath8a',
    code: 'ROOM 8A',
    name: 'Master Spa Bathroom',
    category: 'Baths',
    image: '/assets/rooms/10_Room_8A_Bathroom.png',
    description: 'Expansive grey-and-cream marble spa bath with walk-in dressing and double vanity.',
    hotspots: [
      { targetRoomId: 'bed8', label: 'Back to Master Suite 8', xPercent: 78, yPercent: 55 },
    ],
  },
  {
    id: 'bath7',
    code: 'ROOM 7',
    name: 'Common Bathroom 7',
    category: 'Baths',
    image: '/assets/rooms/09_Room_7_Bathroom.png',
    description: 'Guest bathroom with stone finishes and warm architectural lighting.',
    hotspots: [
      { targetRoomId: 'passage', label: 'Back to Passage', xPercent: 50, yPercent: 58 },
    ],
  },
  {
    id: 'bath7a',
    code: 'ROOM 7A',
    name: 'Powder Room 7A',
    category: 'Baths',
    dimensions: "7.0' × 6.0'",
    image: '/assets/rooms/20_Room_7A_Bathroom.png',
    description: 'Refined guest powder room positioned off the arrival gallery.',
    hotspots: [
      { targetRoomId: 'foyer', label: 'Return to Foyer', xPercent: 50, yPercent: 58 },
    ],
  },
  { id: 'bed12', code: 'ROOM 12', name: 'Guest Bedroom', category: 'Suites', image: '/assets/rooms/05_Bedroom_Area.png', description: 'Guest quarters beside the lift foyer.', hotspots: [{ targetRoomId: 'foyer', label: 'Foyer', xPercent: 50, yPercent: 58 }] },
];

