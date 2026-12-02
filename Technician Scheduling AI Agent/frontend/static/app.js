const $ = (sel) => document.querySelector(sel);
const chat = $('#chat');
const insights = $('#insights');
const form = $('#chatForm');
const messageField = $('#message');
const send = $('#send');
let sessionId = null;
let busy = false;
let lastItinerary = null;
let initialSuggestions = ''; // No fixed-date suggestions
let pendingPortChoices = null;

const niceDate = (iso) => {
  if (!iso) return '—';
  const d = new Date(iso + 'T12:00:00');
  return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleDateString('en-AU',{day:'numeric',month:'short',year:'numeric'});
};
function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = String(text);
  return el;
}
function scrollChat() { chat.scrollTop = chat.scrollHeight; }
function addMessage(who, content='') {
  const wrap=element('div','message '+(who==='user'?'user-message':'assistant-message'));
  if(who!=='user') wrap.append(element('div','message-avatar','✦'));
  const group=element('div','message-content');
  if(who!=='user') group.append(element('span','message-byline','VOYAGE ASSISTANT'));
  const bubble=element('div','bubble',content); group.append(bubble); wrap.append(group);chat.append(wrap);scrollChat();return bubble;
}
function updateInsightTitle(text) {
  const existing=insights.querySelector('.empty-state');if(existing)existing.remove();
}
function addInsight(title, kicker) {
  updateInsightTitle();
  const card=element('div','tool-card');card.append(element('div','tool-kicker',kicker));card.append(element('div','tool-heading',title));insights.prepend(card);return card;
}
function addRoute(where, option, index, withAction=false) {
  const card=element('div','option-card');const row=element('div','option-top');
  row.append(element('span','option-number','OPTION '+(index+1)));
  row.append(element('span','option-days',`${option.onboard_days ?? option.days ?? '?'} days onboard`));card.append(row);
  const route=element('div','port-route');
  const embark=element('div','port-half');embark.append(element('span','','EMBARKATION'));embark.append(element('b','',niceDate(option.embarkation ?? option.boarding)));embark.append(element('span','',option.embarkation_port || option.boarding_port ||'—'));
  const disembark=element('div','port-half');disembark.append(element('span','','DISEMBARKATION'));disembark.append(element('b','',niceDate(option.disembarkation)));disembark.append(element('span','',option.disembarkation_port||'—'));
  route.append(embark,element('span','port-arrow','→'),disembark);card.append(route);
  if(withAction){const button=element('button','check-option','Check live cabin availability');button.type='button';button.onclick=()=>submitText(`Please check real cabin availability for option ${index+1}.`);card.append(button);}
  where.append(card);
}
function renderTool(tool, result) {
  if(tool==='check_itinerary'){
    const options=Array.isArray(result.options)?result.options:[];
    if(options.length) lastItinerary=result;
    const card=addInsight(`${result.ship || 'Ship'} · Voyage options`,'VERIFIED ITINERARY');
    if(result.nearby_search_used)card.append(element('div','status-pill zero','Nearby alternatives'));
    if(result.error){card.append(element('div','result-footnote',result.error));return;}
    if(result.status==='OUTSIDE_ITINERARY_RANGE'){
      card.append(element('div','status-pill failed','Outside itinerary data range'));
      card.append(element('div','result-footnote',`Requested: ${niceDate(result.requested_start)} – ${niceDate(result.requested_end)}`));
      card.append(element('div','result-footnote',`Excel coverage: ${niceDate(result.data_start)} – ${niceDate(result.data_end)}`));
      card.append(element('div','result-footnote','No itinerary result is available from the loaded Excel data for these dates. Cabin availability was not checked.'));
      return;
    }
    if(!options.length){card.append(element('div','result-footnote','No eligible port-to-port options were returned for the searched period.'));return;}
    options.forEach((o,i)=>addRoute(card,o,i,true));
    return;
  }
  if(tool==='check_cabin_availability'){
    const card=addInsight(`${result.ship || 'Ship'} · Cabin pre-check`,'CABIN AVAILABILITY PRE-CHECK');
    if(result.status!=='PRE_CHECK'){
      card.append(element('div','status-pill failed','Unable to verify'));
      card.append(element('div','result-footnote',result.message||'Live availability check failed. No zero-capacity claim is made.'));return;
    }
    card.append(element('div','result-footnote',`${niceDate(result.start)} – ${niceDate(result.end)}`));
    const grid=element('div','result-grid');
    for(const [label,value] of [['Double',result.double],['Single',result.single],['Beds',result.beds]]){
      const tile=element('div','result-tile');tile.append(element('strong','',value??'—'),element('small','',label));grid.append(tile);
    }
    card.append(grid);
    card.append(element('div','status-pill', 'Provisional capacity'));
    card.append(element('div','result-footnote','Read-only pre-check. US team confirmation is required; no booking has been made.'));
  }
}
function showPortChoices(bubble, ports) {
  if (!Array.isArray(ports) || !ports.length) return;
  const group = bubble.parentElement;
  if (!group) return;
  const old = group.querySelector('.port-choice-area');
  if (old) old.remove();
  const area = element('div', 'port-choice-area');
  area.append(element('div', 'port-choice-title', 'OPTIONAL EMBARKATION / DISEMBARKATION PORTS'));
  const actions = element('div', 'port-choice-actions');
  for (const port of ports) {
    const name = port.split(',')[0];
    const button = element('button', 'port-choice-button', name);
    button.type = 'button';
    button.addEventListener('click', () => {
      if (busy) return;
      area.remove();
      submitText(`Include ${name} only`);
    });
    actions.append(button);
  }
  const all = element('button', 'port-choice-button', 'All listed ports');
  all.type = 'button';
  all.addEventListener('click', () => {
    if (busy) return;
    area.remove();
    submitText('all');
  });
  actions.append(all);
  const none = element('button', 'port-choice-button', 'Main ports only');
  none.type = 'button';
  none.addEventListener('click', () => {
    if (busy) return;
    area.remove();
    submitText('no');
  });
  actions.append(none);
  area.append(actions);
  area.append(element('div', 'port-choice-note', 'Optional ports are scheduled stops; crew boarding requires operational approval.'));
  group.append(area);
  scrollChat();
}
async function ensureSession(){
  if(sessionId)return;
  const response=await fetch('/api/session',{method:'POST'});
  if(!response.ok)throw new Error('Unable to create session');
  const data=await response.json();sessionId=data.session_id;
}
async function submitText(value){
  const question=String(value||'').trim();if(!question||busy)return;
  document.querySelectorAll('.port-choice-area').forEach(el => el.remove());
  busy=true;send.disabled=true;messageField.disabled=true;
  $('#suggestions')?.remove();addMessage('user',question);messageField.value='';messageField.style.height='auto';
  const bubble=addMessage('assistant','Thinking…');let started=false;let offeredPorts=null;
  try{
    await ensureSession();
    const response=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session_id:sessionId,message:question})});
    if(!response.ok)throw new Error(response.status===404?'Session expired. Start a new chat.':'Request failed');
    const reader=response.body.getReader();const decoder=new TextDecoder();let buffer='';
    while(true){
      const {value:bytes,done}=await reader.read();if(done)break;
      buffer+=decoder.decode(bytes,{stream:true});const lines=buffer.split('\n');buffer=lines.pop();
      for(const line of lines){
        if(!line.trim())continue;
        let event;try{event=JSON.parse(line);}catch{continue;}
        if(event.type==='text'){
          if(!started){bubble.textContent='';started=true;}
          bubble.textContent+=event.value||'';
          scrollChat();
        } else if(event.type==='port_offer'){
          if(Array.isArray(event.ports)) offeredPorts=event.ports;
        } else if(event.type==='tool'){
          renderTool(event.tool,event.result||{});
          if(!started)bubble.textContent='Reviewing the latest ship data…';
        } else if(event.type==='status'&&!started){bubble.textContent=event.message||'Working…';}
        else if(event.type==='error'){bubble.textContent=event.message||'The request failed.';started=true;}
      }
    }
    if(!started && bubble.textContent==='Thinking…')bubble.textContent='Completed. Review the results on the right.';
    if(offeredPorts?.length) showPortChoices(bubble,offeredPorts);
  } catch(err){bubble.textContent=err.message||'Connection issue. Is the local Python server running?';}
  finally{busy=false;send.disabled=false;messageField.disabled=false;messageField.focus();scrollChat();}
}
form.addEventListener('submit',event=>{event.preventDefault();submitText(messageField.value);});
messageField.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();submitText(messageField.value);}});
messageField.addEventListener('input',()=>{messageField.style.height='auto';messageField.style.height=Math.min(messageField.scrollHeight,160)+'px';});
document.addEventListener('click',e=>{const btn=e.target.closest('[data-query]');if(btn)submitText(btn.dataset.query);});
$('#newChat').addEventListener('click',async()=>{
  if(busy)return;
  sessionId=null;lastItinerary=null;
  chat.innerHTML='';
  addMessage('assistant',"Hello! I'm your technician planning assistant. Tell me which ship you're considering, when you'd like to travel, and how long your technicians need onboard. I can find port-to-port options and check live cabin availability when you're ready.");
  chat.insertAdjacentHTML('beforeend',initialSuggestions);
  insights.innerHTML='';
  const empty=element('div','empty-state');empty.append(element('div','empty-orbit','⌖'),element('b','','Awaiting your first mission'),element('p','','Your voyage options and live cabin results will appear here as you chat.'));insights.append(empty);
  await ensureSession();messageField.focus();
});
