import React from 'react';
import { FLOORS, FloorInfo } from '../data/buildingData';

interface TowerHeroSectionProps {
  scrollProgress: number;
  hoveredFloor: number | null;
  selectedFloor: FloorInfo;
  onHoverFloor: (floor: number | null) => void;
  onSelectFloor: (floor: FloorInfo) => void;
}

export const TowerHeroSection: React.FC<TowerHeroSectionProps> = ({
  scrollProgress,
  hoveredFloor,
  selectedFloor,
  onHoverFloor,
  onSelectFloor,
}) => {
  // Smooth scroll-driven zoom & vertical elevation sweep across the 33-storey tower
  const scale = 1.0 + scrollProgress * 0.26;
  const translateY = (0.5 - scrollProgress) * 9;

  const activeFloorNum = hoveredFloor ?? selectedFloor.floor;
  const activeFloor = FLOORS.find((f) => f.floor === activeFloorNum) ?? selectedFloor;

  return (
    <div className="fixed inset-0 z-0 flex items-center justify-center overflow-hidden bg-[linear-gradient(180deg,#f2ebe1_0%,#e5dacb_45%,#222428_100%)]">
      {/* Ambient blurred backdrop so wide screens fill seamlessly */}
      <img
        src="/assets/riviera-tower-clean.jpg"
        alt=""
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 h-full w-full scale-110 object-cover opacity-55 blur-2xl"
      />
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(circle at 50% 45%, rgba(11,12,14,0.12) 0%, rgba(11,12,14,0.68) 100%)',
        }}
      />

      {/* Exact Aspect-Locked Hero Tower Container (scroll-animated + 33 floor bands) */}
      <div
        className="relative h-[96vh] max-w-full aspect-[3/4] will-change-transform"
        style={{
          transform: `scale(${scale}) translate3d(0, ${translateY}%, 0)`,
          transition: 'transform 0.08s linear',
        }}
      >
        <img
          src="/assets/riviera-tower-clean.jpg"
          alt="Riviera Crown 33-Storey Tower"
          className="h-full w-full rounded-none object-cover shadow-[0_30px_120px_rgba(0,0,0,0.6)] select-none"
          draggable={false}
        />

        {/* Precision-Mapped 33 Interactive Floor Selection Bands */}
        <div
          className="absolute flex flex-col-reverse"
          style={{
            left: '29.3%',
            width: '40.6%',
            top: '22.8%',
            height: '60.4%',
          }}
        >
          {FLOORS.map((fl) => {
            const isHovered = hoveredFloor === fl.floor;
            const isSelected = selectedFloor.floor === fl.floor && hoveredFloor === null;
            const isActive = isHovered || isSelected;

            return (
              <button
                key={fl.floor}
                type="button"
                onMouseEnter={() => onHoverFloor(fl.floor)}
                onMouseLeave={() => onHoverFloor(null)}
                onClick={() => onSelectFloor(fl)}
                aria-label={`Select Floor ${fl.label}`}
                className={`relative w-full flex-1 cursor-pointer transition-all duration-150 ${
                  isActive
                    ? 'bg-[#e5c37b]/35 shadow-[inset_0_1px_0_rgba(255,232,178,0.95),inset_0_-1px_0_rgba(255,232,178,0.95)]'
                    : 'hover:bg-[#e5c37b]/20'
                }`}
              >
                {isActive && (
                  <div className="pointer-events-none absolute left-full top-1/2 z-30 ml-4 -translate-y-1/2 whitespace-nowrap rounded-xl border border-[#c8a96e]/70 bg-[#0b0c0e]/90 px-3.5 py-2.5 text-left shadow-2xl backdrop-blur-md">
                    <div className="flex items-center gap-2">
                      <span className="h-2 w-2 rounded-full bg-[#e5c37b]" />
                      <span className="font-mono-tech text-[11px] font-semibold tracking-widest text-[#e5c37b]">
                        FLOOR {activeFloor.label} / 33 · {activeFloor.elevationM}M
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs font-medium text-[#f5f2eb]">
                      {activeFloor.areaSqFt.toLocaleString()} SQ.FT · {activeFloor.priceCr}
                    </div>
                    <div className="mt-0.5 text-[10px] text-[#a5a096]">
                      Click for Room-by-Room Walkthrough →
                    </div>
                  </div>
                )}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
