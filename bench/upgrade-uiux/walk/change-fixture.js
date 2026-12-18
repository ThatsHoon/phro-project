const box = document.createElement('section'); box.id='t';
box.innerHTML = `<p id="tick" role="status">Live: 0</p><div id="car"><span>Slide A</span></div>
<button id="late">Save</button><button id="vlate">Export</button><button id="off">Send</button>
<button id="tog" aria-expanded="false">Filters</button><button id="rer">Refresh</button><button id="noop">Nothing</button>
<p id="msg"></p><div style="height:1500px"></div><p id="err"></p>`;
document.body.prepend(box);
let n=0; setInterval(()=>{tick.textContent='Live: '+(++n)},200);
const slides=['Slide A','Slide B','Slide C']; let s=0; setInterval(()=>{car.innerHTML='<span>'+slides[++s%3]+'</span>'},2000);
late.onclick=()=>setTimeout(()=>msg.textContent='Saved',1500);
vlate.onclick=()=>setTimeout(()=>msg.textContent='Export ready',5000);
off.onclick=()=>{err.textContent='Could not send: address missing'};
tog.onclick=()=>tog.setAttribute('aria-expanded', tog.getAttribute('aria-expanded')==='true'?'false':'true');
rer.onclick=()=>{const p=document.querySelector('#msg'); p.replaceWith(p.cloneNode(true));};
