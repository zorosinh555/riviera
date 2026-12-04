import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Compass,
  DoorOpen,
  Pause,
  Play,
} from 'lucide-react';
import { FloorInfo } from '../data/buildingData';
import { TOUR_ROOMS, TourRoom } from '../data/roomTourData';

interface RoomWalkthroughProps {
  selectedFloor: FloorInfo;
  onBackToHero: () => void;
}

const CATEGORIES: ('All' | TourRoom['category'])[] = [
  'All',
  'Arrival',
  'Social',
  'Outdoor',
  'Culinary',
  'Suites',
  'Baths',
];

export const RoomWalkthrough: React.FC<RoomWalkthroughProps> = ({
  selectedFloor,
  onBackToHero,
}) => {
  const [currentIdx, setCurrentIdx] = useState(0);
  const [activeCategory, setActiveCategory] = useState<'All' | TourRoom['category']>('All');
  const [autoTour, setAutoTour] = useState(false);
  const [parallax, setParallax] = useState({ x: 0, y: 0 });
  const [isTransitioning, setIsTransitioning] = useState(false);

  const stageRef = useRef<HTMLDivElement>(null);
  const wheelLockRef = useRef(0);
  const currentRoom = TOUR_ROOMS[currentIdx];

  const goToRoomById = (roomId: string) => {
    const idx = TOUR_ROOMS.findIndex((r) => r.id === roomId);
    if (idx !== -1 && idx !== currentIdx) {
      triggerRoomChange(idx);
    }
  };

  const triggerRoomChange = (nextIdx: number) => {
    const wrapped = (nextIdx + TOUR_ROOMS.length) % TOUR_ROOMS.length;
    setIsTransitioning(true);
    if (stageRef.current) {
      gsap.fromTo(
        stageRef.current,
        { scale: 1.07, opacity: 0.72 },
        {
          scale: 1.0,
          opacity: 1,
          duration: 0.85,
          ease: 'power3.out',
          onComplete: () => setIsTransitioning(false),
        }
      );
    } else {
      setIsTransitioning(false);
    }
    setCurrentIdx(wrapped);
  };

  // Keyboard navigation
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight' || e.key === 'd' || e.key === 'D') {
        triggerRoomChange(currentIdx + 1);
      } else if (e.key === 'ArrowLeft' || e.key === 'a' || e.key === 'A') {
        triggerRoomChange(currentIdx - 1);
      } else if (e.key === 'Escape') {
        onBackToHero();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [currentIdx, onBackToHero]);

  // Auto-tour progression
  useEffect(() => {
    if (!autoTour) return;
    const timer = setInterval(() => {
      triggerRoomChange(currentIdx + 1);
    }, 4200);
    return () => clearInterval(timer);
  }, [autoTour, currentIdx]);

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const nx = e.clientX / window.innerWidth - 0.5;
    const ny = e.clientY / window.innerHeight - 0.5;
    setParallax({ x: -nx * 28, y: -ny * 16 });
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    const now = Date.now();
    if (now - wheelLockRef.current < 550) return;
    if (Math.abs(e.deltaY) < 15) return;
    wheelLockRef.current = now;
    if (e.deltaY > 0) {
      triggerRoomChange(currentIdx + 1);
    } else {
      triggerRoomChange(currentIdx - 1);
    }
  };

  const filteredRooms =
    activeCategory === 'All'
      ? TOUR_ROOMS
      : TOUR_ROOMS.filter((r) => r.category === activeCategory);

  return (
    <div
      className="fixed inset-0 z-20 flex flex-col justify-between overflow-hidden bg-[#0b0c0e]"
      onMouseMove={handleMouseMove}
      onWheel={handleWheel}
    >
      {/* Full-Bleed Parallax Room Stage */}
      <div
        ref={stageRef}
        className="absolute inset-0 z-0 will-change-transform"
        style={{
          transform: `scale(1.06) translate3d(${parallax.x}px, ${parallax.y}px, 0)`,
          transition: 'transform 0.18s ease-out',
        }}
      >
        <img
          src={currentRoom.image}
          alt={currentRoom.name}
          className="h-full w-full object-cover select-none"
          draggable={false}
        />
        {/* Subtle cinematic edge gradient for HUD legibility */}
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              'linear-gradient(180deg, rgba(11,12,14,0.62) 0%, transparent 22%, transparent 64%, rgba(11,12,14,0.88) 100%)',
          }}
        />
      </div>

      {/* Interactive Doorway Hotspots inside the Room */}
      <div className="pointer-events-none absolute inset-0 z-10">
        {currentRoom.hotspots.map((hs) => (
          <button
            key={`${currentRoom.id}-${hs.targetRoomId}`}
            type="button"
            onClick={() => goToRoomById(hs.targetRoomId)}
            style={{ left: `${hs.xPercent}%`, top: `${hs.yPercent}%` }}
            className="pointer-events-auto group absolute -translate-x-1/2 -translate-y-1/2 cursor-pointer"
          >
            <div className="relative flex items-center gap-2 rounded-full border border-[#e5c37b]/70 bg-[#0b0c0e]/80 px-3.5 py-2 shadow-2xl backdrop-blur-md transition-all duration-200 group-hover:scale-105 group-hover:bg-[#c8a96e] group-hover:text-[#0b0c0e]">
              <span className="relative flex h-2.5 w-2.5">
                <span className="animate-pulse-ring absolute inline-flex h-full w-full rounded-full bg-[#e5c37b] opacity-80" />
                <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-[#e5c37b] group-hover:bg-[#0b0c0e]" />
              </span>
              <DoorOpen className="h-3.5 w-3.5 text-[#e5c37b] group-hover:text-[#0b0c0e]" />
              <span className="font-mono-tech text-[11px] font-medium tracking-wider">
                {hs.label}
              </span>
            </div>
          </button>
        ))}
      </div>

      {/* Top Walkthrough Bar */}
      <header className="relative z-20 flex flex-wrap items-center justify-between gap-4 p-5 md:p-7">
        <div className="flex items-center gap-3 rounded-full border border-white/15 bg-[#0b0c0e]/80 px-4 py-2 backdrop-blur-xl">
          <button
            onClick={onBackToHero}
            className="flex items-center gap-1.5 font-mono-tech text-[11px] tracking-wider text-[#f5f2eb] transition hover:text-[#e5c37b]"
          >
            <ArrowLeft className="h-3.5 w-3.5 text-[#c8a96e]" />
            TOWER
          </button>
          <span className="text-white/20">/</span>
          <span className="font-mono-tech text-[11px] tracking-widest text-[#a5a096]">
            FLOOR {selectedFloor.label}
          </span>
          <span className="text-white/20">/</span>
          <span className="font-mono-tech text-[11px] tracking-widest text-[#e5c37b]">
            ROOM TOUR ({currentIdx + 1}/{TOUR_ROOMS.length})
          </span>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={() => triggerRoomChange(currentIdx - 1)}
            className="rounded-full border border-white/15 bg-[#0b0c0e]/80 p-2.5 text-[#f5f2eb] backdrop-blur-xl transition hover:border-[#c8a96e] hover:text-[#e5c37b]"
            aria-label="Previous Room"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button
            onClick={() => setAutoTour((v) => !v)}
            className={`flex items-center gap-2 rounded-full border px-4 py-2 font-mono-tech text-[11px] tracking-wider backdrop-blur-xl transition ${
              autoTour
                ? 'border-[#e5c37b] bg-[#c8a96e] font-semibold text-[#0b0c0e]'
                : 'border-white/15 bg-[#0b0c0e]/80 text-[#f5f2eb] hover:border-[#c8a96e]'
            }`}
          >
            {autoTour ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {autoTour ? 'PAUSE TOUR' : 'AUTO WALKTHROUGH'}
          </button>
          <button
            onClick={() => triggerRoomChange(currentIdx + 1)}
            className="rounded-full border border-white/15 bg-[#0b0c0e]/80 p-2.5 text-[#f5f2eb] backdrop-blur-xl transition hover:border-[#c8a96e] hover:text-[#e5c37b]"
            aria-label="Next Room"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* Bottom Room Info + Category Filter + Filmstrip */}
      <footer className="relative z-20 flex flex-col gap-3 p-5 md:p-7">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-lg rounded-2xl border border-white/10 bg-[#0b0c0e]/80 p-4 backdrop-blur-xl">
            <div className="flex items-center gap-2">
              <Compass className="h-3.5 w-3.5 text-[#c8a96e]" />
              <span className="font-mono-tech text-[10px] tracking-widest text-[#c8a96e]">
                FLOOR {selectedFloor.label} · {currentRoom.code}
                {currentRoom.dimensions ? ` · ${currentRoom.dimensions}` : ''}
              </span>
            </div>
            <h2 className="font-serif-display mt-1 text-3xl font-semibold text-[#f5f2eb]">
              {currentRoom.name}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-[#c6c0b6]">
              {currentRoom.description}
            </p>
          </div>

          {/* Category Filter Pills */}
          <div className="flex flex-wrap items-center gap-1.5 rounded-full border border-white/10 bg-[#0b0c0e]/80 p-1.5 backdrop-blur-xl">
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                onClick={() => setActiveCategory(cat)}
                className={`rounded-full px-3 py-1 font-mono-tech text-[10px] tracking-wider transition ${
                  activeCategory === cat
                    ? 'bg-[#c8a96e] font-semibold text-[#0b0c0e]'
                    : 'text-[#a5a096] hover:text-[#f5f2eb]'
                }`}
              >
                {cat.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        {/* Room-by-Room Thumbnail Filmstrip */}
        <div className="flex items-center gap-2 overflow-x-auto rounded-2xl border border-white/10 bg-[#0b0c0e]/80 p-2 backdrop-blur-xl">
          {filteredRooms.map((room) => {
            const isCurrent = room.id === currentRoom.id;
            return (
              <button
                key={room.id}
                onClick={() => goToRoomById(room.id)}
                className={`group relative flex shrink-0 items-center gap-2.5 rounded-xl border p-1.5 pr-3 text-left transition ${
                  isCurrent
                    ? 'border-[#e5c37b] bg-[#c8a96e]/20'
                    : 'border-white/10 bg-white/[0.02] hover:border-white/30 hover:bg-white/[0.06]'
                }`}
              >
                <img
                  src={room.image}
                  alt={room.name}
                  className="h-11 w-16 rounded-lg object-cover"
                />
                <div>
                  <div
                    className={`font-mono-tech text-[10px] font-semibold tracking-wider ${
                      isCurrent ? 'text-[#e5c37b]' : 'text-[#c8a96e]'
                    }`}
                  >
                    {room.code}
                  </div>
                  <div className="max-w-[110px] truncate text-[11px] text-[#f5f2eb]">
                    {room.name}
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        <div className="flex items-center justify-between font-mono-tech text-[10px] tracking-widest text-[#a5a096]">
          <span>CLICK DOORWAY PINS OR SCROLL TO WALK ROOM TO ROOM · MOVE CURSOR TO LOOK</span>
          <span>{isTransitioning ? 'GLIDING...' : `${selectedFloor.areaSqFt.toLocaleString()} SQ.FT SBU`}</span>
        </div>
      </footer>
    </div>
  );
};
