/* World-airport browser, schematic projection. Markers indicate airport locations, not navigational data. */
(() => {
'use strict';
const DATA = './data/airports.json', GEO = './data/world-outline.json';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fields = ['id','name','icao','iata','localCode','country','countryCode','lat','lon','type','militaryClassifiedInSource','fieldElevationFt','elevationSource','scheduledService','facilityClass','sourceEditDate','osmUrl','matchKind'];
let airports = [], outline = null, origin = null, destination = null, pick = 'origin', filter = 'all', query = '', frame = 0;
const canvas = document.getElementById('flightAirportMap'), ctx = canvas?.getContext('2d');
const byId = id => document.getElementById(id);
function unpack(row) { return Object.fromEntries(fields.map((key,i)=>[key,row[i]])); }
function project(lon,lat,w,h) { return [(lon+180)/360*w, (85-Math.max(-60,Math.min(85,lat)))/145*h]; }
function drawMap() {
 if (!ctx || !canvas) return;
 const w=canvas.clientWidth||canvas.width,h=Math.max(220,Math.round(w/2));
 if(canvas.width!==Math.round(w*devicePixelRatio)||canvas.height!==Math.round(h*devicePixelRatio)){canvas.width=Math.round(w*devicePixelRatio);canvas.height=Math.round(h*devicePixelRatio);}
 ctx.setTransform(devicePixelRatio,0,0,devicePixelRatio,0,0);
 ctx.fillStyle='#091827';ctx.fillRect(0,0,w,h);
 ctx.strokeStyle='rgba(158,189,214,.09)';ctx.lineWidth=1;
 for(let lon=-180;lon<=180;lon+=30){let[x]=project(lon,0,w,h);ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke();}
 for(let lat=-60;lat<=90;lat+=30){let[,y]=project(0,lat,w,h);ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();}
 if(outline?.land) {ctx.fillStyle='#18344a';ctx.strokeStyle='#35566d';ctx.lineWidth=.6; for(const poly of outline.land){for(const ring of poly){ctx.beginPath();let active=false;for(const [lon,lat] of ring){if(lat < -60 || lat > 85)continue;const [x,y]=project(lon,lat,w,h);if(!active){ctx.moveTo(x,y);active=true}else ctx.lineTo(x,y);}if(active){ctx.closePath();ctx.fill();ctx.stroke();}}}}
 const drawPoint=(a,color,r)=>{const [x,y]=project(a.lon,a.lat,w,h);ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();ctx.strokeStyle='#07131f';ctx.lineWidth=1;ctx.stroke();};
 for(const a of airports){if(!Number.isFinite(a.lat)||!Number.isFinite(a.lon))continue;const chosen=a.id===origin?.id||a.id===destination?.id; if(chosen)continue; if(filter==='civil'&&a.type==='military')continue; if(filter==='military'&&a.type==='civil')continue;drawPoint(a,a.type==='military'?'#ff796c':a.type==='dual'?'#c49bff':'#69c5ee',a.type==='military'?2:1.4);}
 if(origin)drawPoint(origin,'#60edbd',6); if(destination)drawPoint(destination,'#ffd374',6);
 const loading=byId('flightMapLoading'); if(loading)loading.hidden=airports.length>0;
}
function name(a){return `${a.name} · ${a.iata||a.icao||a.localCode||a.countryCode||''}`;}
function renderResults(){const box=byId('flightAirportResults');if(!box)return;const needle=query.trim().toLowerCase();let list=airports.filter(a=>Number.isFinite(a.lat)&&Number.isFinite(a.lon)&&(filter==='all'||filter==='military'&&a.type!=='civil'||filter==='civil'&&a.type!=='military'));if(needle)list=list.filter(a=>[a.name,a.iata,a.icao,a.localCode,a.country,a.countryCode].some(v=>String(v||'').toLowerCase().includes(needle)));list.sort((a,b)=>{const score=x=>needle&&[x.iata,x.icao,x.localCode].some(v=>String(v||'').toLowerCase()===needle)?-1:0;return score(a)-score(b)||Number(b.scheduledService)-Number(a.scheduledService)||a.name.localeCompare(b.name)});list=list.slice(0,45);box.innerHTML=list.length?list.map(a=>`<button class="airport-result" data-airport-id="${esc(a.id)}" type="button"><span><b>${esc(a.name)}</b><small>${esc([a.iata,a.icao,a.country].filter(Boolean).join(' · ')||a.country)}</small></span><i class="airport-kind ${esc(a.type)}">${a.type==='military'?'عسكري':a.type==='dual'?'مدني + عسكري':'مدني'}</i></button>`).join(''):`<p class="airport-empty">لا توجد نتائج مطابقة.</p>`;box.querySelectorAll('[data-airport-id]').forEach(btn=>btn.addEventListener('click',()=>{const a=airports.find(x=>x.id===btn.dataset.airportId);if(a)choose(a);}));}
function choose(a){if(pick==='origin')origin=a;else destination=a;byId('routeOrigin').textContent=origin?name(origin):'—';byId('routeDestination').textContent=destination?name(destination):'—';if(origin&&destination){const rad=d=>d*Math.PI/180,dl=rad(destination.lon-origin.lon),lat1=rad(origin.lat),lat2=rad(destination.lat);const h=Math.sin((lat2-lat1)/2)**2+Math.cos(lat1)*Math.cos(lat2)*Math.sin(dl/2)**2;byId('routeDistance').textContent=`${Math.round(6371*2*Math.asin(Math.sqrt(h))).toLocaleString()} km`;}else byId('routeDistance').textContent='—';drawMap();}
function setPick(which){pick=which;byId('flightPickOrigin').classList.toggle('active',pick==='origin');byId('flightPickDestination').classList.toggle('active',pick==='destination');}
function nearest(px,py){let best=null,dist=Infinity;for(const a of airports){const[x,y]=project(a.lon,a.lat,canvas.clientWidth,canvas.clientHeight);const d=(x-px)**2+(y-py)**2;if(d<dist){dist=d;best=a;}}return dist<18**2?best:null;}
async function start(){try{const [ar,gr]=await Promise.all([fetch(DATA),fetch(GEO)]);if(!ar.ok||!gr.ok)throw Error('data load');const [ad,gd]=await Promise.all([ar.json(),gr.json()]);airports=ad.airports.map(unpack);outline=gd;const count=byId('airportDatasetCount');if(count)count.textContent=`AIRPORT RECORDS · ${Number(ad.recordCount).toLocaleString()} · CIVIL ${ad.counts.civil} · MIL ${ad.counts.military} · DUAL ${ad.counts.dual} · SOURCE-TAGGED MILITARY/DUAL ${ad.counts.military+ad.counts.dual} · 177 COUNTRY OUTLINES`;drawMap();renderResults();}catch(e){const l=byId('flightMapLoading');if(l)l.textContent='تعذر تحميل بيانات المطارات. افتح التطبيق عبر خادم ويب.';}}
byId('flightPickOrigin')?.addEventListener('click',()=>setPick('origin'));byId('flightPickDestination')?.addEventListener('click',()=>setPick('destination'));
byId('flightAirportSearch')?.addEventListener('input',e=>{query=e.target.value;renderResults();});document.querySelectorAll('[data-airport-filter]').forEach(b=>b.addEventListener('click',()=>{filter=b.dataset.airportFilter;document.querySelectorAll('[data-airport-filter]').forEach(x=>x.classList.toggle('active',x===b));drawMap();renderResults();}));
canvas?.addEventListener('click',e=>{if(!airports.length)return;const r=canvas.getBoundingClientRect(),a=nearest(e.clientX-r.left,e.clientY-r.top);if(a){choose(a);byId('flightAirportSearch').value=a.iata||a.icao||a.name;query=byId('flightAirportSearch').value;renderResults();}});window.addEventListener('resize',()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(drawMap);});
window.AirportMap={getRoute:()=>({origin,destination}),getAirportData:()=>airports,draw:drawMap};start();
})();
