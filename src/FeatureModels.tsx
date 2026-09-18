import { useRef, useState, type CSSProperties, type PointerEvent } from 'react';
import './feature-models.css';

type ModelStyle = CSSProperties & {'--part': number};
const partStyle = (index: number): ModelStyle => ({'--part': index});

function Foundation(){
 return <svg viewBox="0 0 320 340" fill="none" aria-hidden="true" className="foundation-model">
  {Array.from({length:6},(_,index)=>{
   const y=150-index*19;
   return <g key={index} className="foundation-layer model-part" style={partStyle(index)}>
    <path className="model-surface" d={`M155 ${y+1} Q160 ${y-1} 165 ${y+1} L286 ${y+61} Q290 ${y+63} 290 ${y+67} V${y+83} Q290 ${y+87} 286 ${y+89} L166 ${y+149} Q160 ${y+152} 154 ${y+149} L34 ${y+89} Q30 ${y+87} 30 ${y+83} V${y+67} Q30 ${y+63} 34 ${y+61} Z`}/>
    <path className="model-inner" d={`M31 ${y+66} L155 ${y+128} Q160 ${y+131} 165 ${y+128} L289 ${y+66}`}/>
    <path className="model-edge" d={`M34 ${y+89} L154 ${y+149} Q160 ${y+152} 166 ${y+149} L286 ${y+89}`}/>
    {index===5&&<g className="foundation-emblem"><path d={`M101 ${y+65} C101 ${y+45} 127 ${y+35} 160 ${y+35} S219 ${y+45} 219 ${y+65} Z`}/><path d={`M103 ${y+71} H217 M110 ${y+77} H210 M120 ${y+83} H200 M137 ${y+89} Q160 ${y+94} 183 ${y+89}`}/></g>}
   </g>
  })}
 </svg>;
}

function Block({x,y,height,index}:{x:number;y:number;height:number;index:number}){
 const width=59,roof=30;
 return <g className={'agent-block agent-block-'+index+' model-part'} style={partStyle(index)}>
  <path className="model-surface" d={`M${x-4} ${y+2} Q${x} ${y} ${x+4} ${y+2} L${x+width-3} ${y+roof-2} Q${x+width} ${y+roof} ${x+width} ${y+roof+3} V${y+roof+height-3} Q${x+width} ${y+roof+height} ${x+width-3} ${y+roof+height+2} L${x+4} ${y+roof*2+height-1} Q${x} ${y+roof*2+height+1} ${x-4} ${y+roof*2+height-1} L${x-width+3} ${y+roof+height+2} Q${x-width} ${y+roof+height} ${x-width} ${y+roof+height-3} V${y+roof+3} Q${x-width} ${y+roof} ${x-width+3} ${y+roof-2} Z`}/>
  <path className="model-inner" d={`M${x-width+5} ${y+roof+3} L${x-4} ${y+roof*2-2} Q${x} ${y+roof*2} ${x+4} ${y+roof*2-2} L${x+width-5} ${y+roof+3}`}/>
  <path className="model-seam" d={`M${x} ${y+roof*2+2} V${y+roof*2+height}`}/>
  <g className="agent-indicator" transform={`translate(${x-5} ${y+12}) skewY(-26)`}>{Array.from({length:9},(_,i)=><circle key={i} cx={(i%3)*3.5} cy={Math.floor(i/3)*2} r=".6" style={{animationDelay:`${i*70+index*180}ms`}}/>)}</g>
 </g>;
}
function Agents(){return <svg viewBox="0 0 320 340" fill="none" aria-hidden="true" className="agents-model"><Block x={160} y={29} height={90} index={0}/><Block x={91} y={105} height={25} index={1}/><Block x={91} y={83} height={81} index={2}/><Block x={229} y={128} height={63} index={3}/><Block x={229} y={107} height={20} index={4}/><Block x={160} y={210} height={35} index={5}/></svg>}

function Cascade(){
 const heights=[18,26,37,54,79,114,162,114,79,54,37,26,18];
 return <svg viewBox="0 0 320 340" fill="none" aria-hidden="true" className="cascade-model">{heights.map((height,index)=>{
  const x=142-index*9,y=190+index*4.5-height;
  return <g className="cascade-panel model-part" key={index} style={partStyle(index)}>
   <path className="model-surface" d={`M${x+2} ${y} L${x+139} ${y+68.5} Q${x+142} ${y+70} ${x+142} ${y+74} V${y+height+73} Q${x+142} ${y+height+75} ${x+140} ${y+height+76} L${x+137} ${y+height+77.5} L${x+2} ${y+height+10} Q${x} ${y+height+9} ${x} ${y+height+6} V${y+3} Q${x} ${y+1} ${x+2} ${y} Z`}/>
   <path className="model-inner" d={`M${x+3} ${y+4} L${x+134} ${y+69.5} Q${x+138} ${y+71.5} ${x+138} ${y+75} V${y+height+73}`}/>
  </g>;
 })}</svg>;
}

const labels=['Purpose-built foundation','Agent collaboration','Clarity and momentum'];
export default function FeatureModel({index}:{index:number}){
 const root=useRef<HTMLButtonElement>(null);
 const [active,setActive]=useState(false);
 function move(event:PointerEvent<HTMLButtonElement>){
  if(event.pointerType==='touch')return;
  const bounds=event.currentTarget.getBoundingClientRect();
  const x=(event.clientX-bounds.left)/bounds.width-.5,y=(event.clientY-bounds.top)/bounds.height-.5;
  root.current?.style.setProperty('--model-rotate-x',`${-y*9}deg`);
  root.current?.style.setProperty('--model-rotate-y',`${x*12}deg`);
 }
 function reset(){root.current?.style.setProperty('--model-rotate-x','0deg');root.current?.style.setProperty('--model-rotate-y','0deg');}
 return <button ref={root} type="button" className={'interactive-feature-model model-'+index+(active?' model-active':'')} aria-label={`Animate ${labels[index]} model`} aria-pressed={active} onPointerMove={move} onPointerLeave={reset} onBlur={reset} onClick={()=>setActive(!active)}><span className="model-perspective">{index===0?<Foundation/>:index===1?<Agents/>:<Cascade/>}</span><span className="model-interaction-hint">{active?'Click to reset':'Hover or click to explore'}</span></button>;
}

