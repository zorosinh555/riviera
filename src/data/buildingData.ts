export interface FloorInfo {
  floor: number;
  label: string;
  elevationM: number;
  areaSqFt: number;
  config: string;
  priceCr: string;
  status: 'Available' | 'Limited' | 'Reserved';
  view: string;
}

export const TOTAL_FLOORS = 33;

export const FLOORS: FloorInfo[] = Array.from({ length: TOTAL_FLOORS }, (_, idx) => {
  const floor = idx + 1;
  const isPenthouse = floor >= 31;
  const isSky = floor >= 20 && floor < 31;
  const isMid = floor >= 9 && floor < 20;

  return {
    floor,
    label: floor < 10 ? `0${floor}` : `${floor}`,
    elevationM: Math.round(floor * 3.6 + 6),
    areaSqFt: isPenthouse ? 7450 : 6450,
    config: isPenthouse ? '5 BHK Sky Crown + Private Deck' : '5 BHK Ultra-Luxurious Residence',
    priceCr: isPenthouse
      ? `₹${(6.85 + (floor - 31) * 0.45).toFixed(2)} Cr`
      : `₹${(4.67 + (floor - 1) * 0.06).toFixed(2)} Cr`,
    status: floor % 8 === 0 ? 'Reserved' : floor % 5 === 0 ? 'Limited' : 'Available',
    view: isPenthouse
      ? '360° Panoramic Skyline & Horizon'
      : isSky
        ? 'Unobstructed Skyline & Canopy Vista'
        : isMid
          ? 'Central Greens & Avenue View'
          : 'Podium Gardens & Boulevard',
  };
});

export const SCROLL_CHAPTERS = [
  {
    id: 'approach',
    eyebrow: '01 / 33 STOREYS · SKYLINE LIVING',
    title: 'RIVIERA CROWN',
    subtitle: '5 BHK Ultra-Luxurious Residences · 6,450 Sq. Ft. SBU. Scroll smoothly to ascend the tower.',
    progressStart: 0,
    progressEnd: 0.34,
  },
  {
    id: 'elevation',
    eyebrow: '02 / ARCHITECTURAL ELEVATION',
    title: 'SCULPTED IN LIMESTONE',
    subtitle: 'Thirty-three private levels with cantilevered terraces, recessed bronze glazing, and podium gardens.',
    progressStart: 0.34,
    progressEnd: 0.68,
  },
  {
    id: 'selection',
    eyebrow: '03 / FLOOR SELECTION',
    title: 'CHOOSE YOUR LEVEL',
    subtitle: 'Hover or click any floor directly on the tower — or use the 33-storey rail — to begin your room-by-room tour.',
    progressStart: 0.68,
    progressEnd: 1.0,
  },
];
