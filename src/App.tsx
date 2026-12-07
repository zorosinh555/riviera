import React, { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUpRight, Box, Building2, Check, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Expand, Hand, Image as Photo, Layers3, Maximize, Minimize, Mouse, Rotate3d, X } from 'lucide-react';
import { FLOORS } from './data/buildingData';
import { TOUR_ROOMS } from './data/roomTourData';

const SpatialViewer = lazy(() => import('./components/SpatialViewer').then(m => ({default:m.SpatialViewer})));
const media = (file: string) => '/media/' + file.split('/').pop()!.replace(/\.png$/i, '.webp');
const chapters = [
  {name:'Tower exterior', caption:'Architecture', img:'/media/tower.webp'},
  {name:'Floor plan', caption:'Spatial overview', img:'/media/plan.webp'},
  {name:'Room walkthrough', caption:'Interiors', img:media(TOUR_ROOMS[1].image)},
  {name:'Rooftop', caption:'Open air', img:'/media/17_Terrace.webp'},
];
type Mode = 'overview' | 'tower' | 'plan' | 'walk' | 'roof';
const pad = (n:number) => String(n).padStart(2,'0');

export default function App(){
  const [mode, setMode] = useState<Mode>('overview');
  const [floor,setFloor] = useState(18);
  const [roomId,setRoomId] = useState('foyer');
  const [roomEntry,setRoomEntry]=useState({id:'foyer'});
  const [panel,setPanel] = useState<null|'floors'|'rooms'|'help'>(null);
  const [still,setStill] = useState(false);
  const [ready,setReady] = useState(false);
  const [preloadViewer,setPreloadViewer] = useState(false);
  const [loadPct,setLoadPct] = useState<number|null>(null);
  const [error,setError] = useState('');
  const [full,setFull] = useState(false);
  const [floorDive,setFloorDive] = useState<{floor:number;key:number}|null>(null);
  const [roomDive,setRoomDive] = useState<{id:string;key:number}|null>(null);
  const diveSeq = useRef(0);
  const warmed = useRef({ tower: false, apartment: false });
  const opener = useRef<HTMLElement|null>(null);
  const dialog = useRef<HTMLDivElement>(null);
  const roomIndex = Math.max(0, TOUR_ROOMS.findIndex(r=>r.id===roomId));
  const room = TOUR_ROOMS[roomIndex];
  const chapter = ['overview','tower'].includes(mode)?0:mode==='plan'?1:mode==='walk'?2:3;
  const isIntro = mode==='overview';
  const actualStill = still || Boolean(error);
  const poster = mode==='plan'?chapters[1].img:mode==='walk'?(actualStill?'/media/references/'+room.id+'.webp':media(room.image)):mode==='roof'?chapters[3].img:chapters[0].img;
  const isModelWarmed = (target: Mode) => (target==='tower'||target==='roof') ? warmed.current.tower : (target==='plan'||target==='walk') ? warmed.current.apartment : false;
  function openPanel(value:typeof panel){opener.current=document.activeElement as HTMLElement;setPanel(value);}
  function closePanel(){setPanel(null);requestAnimationFrame(()=>opener.current?.focus());}
  function go(next:Mode){setFloorDive(null);setRoomDive(null);if(next!==mode || still || error){const cached=isModelWarmed(next)&&!error;setReady(cached);setLoadPct(null);}setStill(false);setError('');setPanel(null);setMode(next);}
  function arriveAtFloorPlan(n:number){setFloor(n);setFloorDive(null);setRoomDive(null);setStill(false);setError('');setPanel(null);setReady(true);setMode('plan');}
  function arriveAtWalkRoom(id:string){setFloorDive(null);setRoomDive(null);setRoomEntry({id});setRoomId(id);setStill(false);setError('');setPanel(null);setReady(true);setMode('walk');}
  function chooseRoom(id:string){setFloorDive(null);setRoomDive(null);setRoomEntry({id});setRoomId(id);if(mode!=='walk')go('walk');else setPanel(null);}
  function chooseFloor(n:number){
    setFloor(n);setPanel(null);setStill(false);setError('');setRoomDive(null);
    if(mode==='walk'){setFloorDive(null);go('plan');return;}
    if(mode==='overview'){
      if(warmed.current.tower){
        setReady(true);setLoadPct(null);setMode('tower');
        setFloorDive({floor:n,key:++diveSeq.current});
      }else{
        setReady(warmed.current.apartment);setLoadPct(null);setFloorDive(null);setMode('plan');
      }
      return;
    }
    setFloorDive({floor:n,key:++diveSeq.current});
  }
  function enterResidence(){
    if(mode==='plan'){setFloorDive(null);setRoomDive({id:roomId,key:++diveSeq.current});}
    else go('walk');
  }
  function shiftRoom(dir:number){chooseRoom(TOUR_ROOMS[(roomIndex+dir+TOUR_ROOMS.length)%TOUR_ROOMS.length].id);}
  useEffect(()=>{
    const mobile = matchMedia('(pointer: coarse)').matches || window.innerWidth < 800;
    const towerAsset = mobile ? __MOBILE_TOWER_URL__ : __TOWER_URL__;
    const apartmentAsset = mobile ? __MOBILE_APARTMENT_URL__ : __APARTMENT_URL__;
    const bootTimer = window.setTimeout(()=>{
      import('./components/SpatialViewer').catch(()=>{});
      setPreloadViewer(true);
      for (const url of [towerAsset, '/media/exterior-sky.hdr', '/media/park-tree.png']) {
        fetch(url).catch(()=>{});
      }
    }, 80);
    const aptTimer = window.setTimeout(()=>{
      for (const url of [apartmentAsset, '/models/rooms.json', '/models/navigation.json']) {
        fetch(url, { priority: 'low' } as RequestInit).catch(()=>{});
      }
    }, 260);
    return ()=>{window.clearTimeout(bootTimer);window.clearTimeout(aptTimer);};
  },[]);
  useEffect(()=>{const change=()=>setFull(!!document.fullscreenElement);document.addEventListener('fullscreenchange',change);return()=>document.removeEventListener('fullscreenchange',change);},[]);
  useEffect(()=>{
    if(!panel)return;
    const el=dialog.current;
    el?.querySelector<HTMLButtonElement>('button')?.focus();
    const keyboard=(e:KeyboardEvent)=>{
      if(e.key==='Escape'){closePanel();return;}
      if(e.key!=='Tab'||!el)return;
      const buttons=[...el.querySelectorAll<HTMLButtonElement>('button')];
      if(e.shiftKey&&document.activeElement===buttons[0]){e.preventDefault();buttons.at(-1)?.focus();}
      if(!e.shiftKey&&document.activeElement===buttons.at(-1)){e.preventDefault();buttons[0]?.focus();}
    };
    window.addEventListener('keydown',keyboard);return()=>window.removeEventListener('keydown',keyboard);
  },[panel]);
  const selectChapter=(i:number)=>{
    if(i===1 && (mode==='tower' || mode==='roof')) chooseFloor(floor);
    else go((['tower','plan','walk','roof'] as const)[i]);
  };
  const introScroll = useRef(0);
  const touchStart = useRef(0);
  return <main className="explorer">
    <header className="mast">
      <button className="brand" aria-label="Riviera Crown overview" onClick={()=>go('overview')}><span className="monogram" aria-hidden="true">R</span><span>RIVIERA <b>CROWN</b></span></button>
      <div className="headerRight"><span className="experience"><i/> Residence explorer</span><span className="divider"/><button className="headerIcon" title="How to explore" aria-label="How to explore" onClick={()=>openPanel('help')}><CircleHelp size={18}/></button>
      {document.fullscreenEnabled&&<button className="headerIcon" aria-label="Toggle fullscreen" title="Fullscreen" onClick={()=>{(full?document.exitFullscreen():document.documentElement.requestFullscreen()).catch(()=>{});}}>{full?<Minimize size={18}/>:<Expand size={18}/>}</button>}</div>
    </header>
    <section className={'scene '+(isIntro?'intro':'immersive')} aria-label="Architectural viewer"
      onWheel={e=>{if(isIntro&&!panel&&e.deltaY>0){introScroll.current+=e.deltaY;if(introScroll.current>80){introScroll.current=0;go('tower');}}}}
      onTouchStart={e=>touchStart.current=e.touches[0].clientY} onTouchEnd={e=>{if(isIntro&&touchStart.current-e.changedTouches[0].clientY>65)go('tower');}}>
      <picture>
        {poster===chapters[0].img && <source media="(max-width: 760px)" srcSet="/media/tower-portrait.webp"/>}
        <img className={'poster '+(mode==='plan'?'contain':'')} src={poster} fetchPriority="high" alt={mode==='walk'?room.name:chapters[chapter].name}/>
      </picture>
      {(preloadViewer||!isIntro)&&!actualStill&&<div className={'render '+(isIntro?'preload':ready?'shown':'')}><Suspense fallback={null}><SpatialViewer paused={!!panel} mode={mode} floor={floor} floorDive={floorDive} roomDive={roomDive} roomEntry={roomEntry} initialRoom={roomId} onWalkIntoRoom={setRoomId} onFloorSelect={arriveAtFloorPlan} onRoomSelect={arriveAtWalkRoom} onWarm={k=>{warmed.current[k]=true;}} onProgress={setLoadPct} onReady={()=>{setLoadPct(null);setReady(true);}} onError={msg=>{if(!isIntro)setError(msg);}}/></Suspense></div>}
      <div className="shade"/>
      {isIntro?<><div className="sceneTag"><span className="locator"/> EXTERIOR VIEW</div>
        <div className="introText"><div className="eyebrow"><i/> THE RESIDENCES</div><h1>Riviera<br/><em>Crown</em></h1>
        <p>A private tour of the tower, from the<br className="desktop"/> first arrival to the open sky.</p>
        <button className="primary" onClick={()=>go('tower')}><Box size={17}/> Explore in 3D <ArrowUpRight size={17}/></button></div>
        <div className="buildingMark" aria-hidden="true"><i/> <span>TOWER 01</span></div>
        <button className="floorChip" onClick={()=>openPanel('floors')}><Layers3 size={16}/> Select floor <ChevronDown size={15}/></button>
        <div className="sceneFoot"><Mouse size={15}/> Scroll to explore</div>
      </>:<>
        <div className="sceneToolbar"><button className="glass" onClick={()=>go('overview')} aria-label="Return to overview"><ArrowLeft size={17}/></button><button className="glass" onClick={()=>openPanel('floors')}><Layers3 size={15}/>Floor {pad(floor)}<ChevronDown size={13}/></button>
        {mode==='walk'&&<button className="glass" onClick={()=>openPanel('rooms')}>Rooms <ChevronDown size={13}/></button>}</div>
        {(mode==='plan'||mode==='walk')&&<button className="modeToggle glass" onClick={()=>{setError('');setStill(!actualStill);setReady(false);}}>{actualStill?<Box size={15}/>:<Photo size={15}/>} {actualStill?'3D view':'Reference'}</button>}
        {error&&<div className="status" role="status">3D view unavailable. Showing reference image.</div>}
        {!ready&&!actualStill&&<div className="status" role="status">{loadPct!==null&&loadPct>0&&loadPct<100?`Loading 3D view… ${loadPct}%`:'Loading 3D view…'}</div>}
        <div key={mode==='plan'?`plan-${floor}`:mode==='walk'?`walk-${room.id}`:mode} className="viewTitle"><div className="eyebrow"><i/>{mode==='walk'?room.category.toUpperCase():chapters[chapter].caption.toUpperCase()}</div><h2>{mode==='walk'?room.name:mode==='plan'?'Residence '+pad(floor):mode==='tower'?'Tower exterior':'Rooftop terrace'}</h2>
        <div className="viewActions">{mode==='walk'?<><button className="glass" aria-label="Previous room" onClick={()=>shiftRoom(-1)}><ChevronLeft size={17}/></button><button className="glass" onClick={()=>openPanel('rooms')}>{pad(roomIndex+1)} / {TOUR_ROOMS.length}</button><button className="glass" aria-label="Next room" onClick={()=>shiftRoom(1)}><ChevronRight size={17}/></button></>:<button className="primary small" onClick={()=>mode==='tower'?openPanel('floors'):mode==='plan'?enterResidence():go('tower')}>{mode==='tower'?'Choose a floor':mode==='plan'?'Enter residence':'Back to tower'}<ArrowRight size={15}/></button>}</div></div>
        {!actualStill&&<div className="gesture"><Hand size={15}/>{mode==='walk'?(window.matchMedia('(pointer:coarse)').matches?'Left drag to walk · Right drag to look':'WASD to walk · Click for mouse look'):'Drag to orbit · Scroll to explore'}</div>}
      </>}
    </section>
    <footer><div className="footLabel"><div className="eyebrow"><i/> GUIDED TOUR</div><h2>Explore the<br/><em>residence.</em></h2></div>
      <nav aria-label="Tour chapters">{chapters.map((ch,i)=><button key={ch.name} className={'chapter '+(chapter===i?'active':'')} aria-current={chapter===i?'step':undefined} onClick={()=>selectChapter(i)}><div className="thumb"><img src={'/media/chapter-'+i+'.webp'} alt=""/><span>{pad(i+1)}</span></div><div className="chapterName">{ch.name}{chapter===i&&<i/>}</div></button>)}</nav>
    </footer>
    {panel&&<div className="backdrop" onClick={closePanel}><div className="dialog" ref={dialog} role="dialog" aria-modal="true" aria-labelledby="dialogTitle" onClick={e=>e.stopPropagation()}><header><div className="eyebrow"><i/> RIVIERA CROWN</div><button className="headerIcon" aria-label="Close dialog" onClick={closePanel}><X size={20}/></button></header><h2 id="dialogTitle">{panel==='floors'?'Select a floor':panel==='rooms'?'Explore the rooms':'How to explore'}</h2>
      {panel==='floors'?<><p>Choose a level to open its furnished floor plan.</p><div className="floorGrid">{[...FLOORS].reverse().map(f=><button aria-label={'Floor '+f.floor} aria-pressed={floor===f.floor} key={f.floor} onClick={()=>chooseFloor(f.floor)}>{f.label}</button>)}</div></>:panel==='rooms'?<div className="roomGrid">{TOUR_ROOMS.map(r=><button key={r.id} onClick={()=>chooseRoom(r.id)}><img loading="lazy" src={media(r.image)} alt=""/><span>{r.name}</span>{r.id===roomId&&<Check size={14}/>}</button>)}</div>:<div className="helpRows"><p><Rotate3d/> Drag the tower or floor plan to orbit. Use the wheel or pinch to adjust your view.</p><p><Building2/> Select a tower level to see its floor plan. Tap a room to enter.</p><p><Mouse/> Use W and S to walk forward and back, A and D to step sideways, and drag to look. Hold Shift to walk faster. On touchscreens, drag the left side to walk and the right side to look.</p><p><Photo/> Choose Reference to see the supplied plan or room render.</p></div>}
    </div></div>}
  </main>;
}
