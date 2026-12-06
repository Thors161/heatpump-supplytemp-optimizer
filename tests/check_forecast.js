const assert=require('assert');
const fs=require('fs');
const dashboard=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const view=dashboard.views.find(v=>v.path==='forecast');
const charts=view.sections.flatMap(s=>s.cards).filter(c=>c.type==='custom:plotly-graph');
assert.equal(charts.length,6);
assert.equal(charts.reduce((n,c)=>n+c.entities.length-1,0),8);
const now=Date.parse('2026-01-15T12:07:00Z');
Date.now=()=>now;
const q0=Math.floor(now/900000)*900;
const rows=Array.from({length:25},(_,i)=>({start:q0+i*900,
 house_heat_demand_kw:3,heat_demand_kw:2,ventilation_contribution_kw:1,
 pv_kw:.5,outdoor:-2,import_price:-.1,heat_cost:-.03,cop:4}));
let count=0;
function evaluate(expression,hass,vars,get){
 assert(expression.startsWith('$ex '));
 const source=expression.slice(4).trim();
 return new Function('hass','vars','get',source.startsWith('{')?source:'return ('+source+');')(hass,vars,get);
}
for(const c of charts){
 assert.equal(c.hours_to_show,'6h');
 assert.equal(c.time_offset,'6h');
 assert.equal(c.entities.at(-1).name,'Now');
}
for(const c of charts)for(const s of c.entities.slice(0,-1)){
 const run=f=>{
  const hass={states:{'sensor.demo_forecast':{attributes:{result:f}}}};
  const vars={};
  const x=evaluate(s.x,hass,vars);
  const y=evaluate(s.y,hass,vars);
  assert.equal(x.length,y.length);
  return x.map((date,i)=>[+date,y[i]]);
 };
 const f={complete:true,valid_until:now/1000+1200,quarters:rows};
 const points=run(f);
 assert.equal(points[0][0],now);
 assert.equal(points.at(-1)[0],now+21600000);
 assert(points.every(p=>Number.isFinite(p[0])&&Number.isFinite(p[1])));
 assert.deepEqual(run({...f,complete:false}),[]);
 assert.deepEqual(run({...f,valid_until:now/1000}),[]);
 assert.deepEqual(run({...f,valid_until:undefined}),[]);
 assert.deepEqual(run({...f,quarters:[]}),[]);
 const unit=c.layout.yaxis.title.text;
 if(unit.startsWith('EUR/')||unit==='°C')assert(points[0][1]<0);
 assert(s.hovertemplate.includes(unit.startsWith('EUR/')?'%{y:.2f}':'%{y:.1f}'));
 assert.equal(s.line.shape,'hv');
 count++;
}
console.log(`Forecast: ${charts.length} graphs / ${count} series; valid coverage, expiry, missing and negative values passed.`);

const savings=dashboard.views.find(v=>v.path==='savings');
const bars=savings.sections.flatMap(s=>s.cards).filter(c=>c.type==='custom:plotly-graph');
assert.equal(bars.length,2);
for(const card of [...charts,...bars]){
  assert.equal(card.layout.dragmode,false);
  assert.equal(card.layout.xaxis.fixedrange,true);
  assert.equal(card.layout.yaxis.fixedrange,true);
  assert.equal(card.config.scrollZoom,false);
  assert.equal(card.config.doubleClick,false);
  assert.deepEqual(card.extended_touch_support,{
    pinch_to_zoom:false,double_tap_drag_to_zoom:false,hold_to_scan:true,
  });
}
for(const [i,card] of bars.entries()){
  assert.equal(card.layout.barmode,'group');
  const today={baseline_kwh:1.5,actual_kwh:1,baseline_eur:-0.03,actual_eur:-0.02};
  const hass={config:{time_zone:'Europe/Amsterdam'},states:{
    'sensor.demo_saved_kwh':{attributes:{days:{'2026-01-15':today}}},
  }};
  const values=card.entities.map(s=>{
    assert.equal(s.type,'bar');
    const dates=evaluate(s.x,hass,{});
    assert.deepEqual(dates,Array.from({length:7},(_,i)=>'2026-01-'+(9+i).toString().padStart(2,'0')));
    const values=evaluate(s.y,hass,{},path=>{assert.equal(path,'.x');return dates;});
    assert.deepEqual(values.slice(0,-1),Array(6).fill(null));
    return values.at(-1);
  });
  assert.deepEqual(values, i===0 ? [1.5,1] : [-0.03,-0.02]);
}
console.log('Savings: both paired daily bar charts passed.');
