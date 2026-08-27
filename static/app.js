let CONFIG = null;
let currentJob = null;
let pollTimer = null;
let waveformAudioBuffer = null;

const $ = (id) => document.getElementById(id);
const languageEl = $("language");
const engineEl = $("engine");
const genderEl = $("gender");
const voiceEl = $("voice");
const speedEl = $("speed");
const formatEl = $("format");
const textEl = $("text");
const instructEl = $("instruct");

const SAMPLES = {
  "ka-GE": "გამარჯობა. ეს არის სრულიად ლოკალური ქართული ტექსტიდან ხმის გენერაციის ტესტი. სისტემა არ იყენებს ფასიან API-ს, კრედიტებს ან ღრუბლოვან ტექსტიდან ხმის სერვისს.",
  "en-US": "In springtime, the garden comes alive with colorful flowers and singing birds. This narration is generated entirely on your own machine.",
  "en-GB": "This is a local British English text-to-speech demonstration.",
  "es-ES": "Esta es una demostración local de síntesis de voz.",
  "fr-FR": "Ceci est une démonstration locale de synthèse vocale.",
  "hi-IN": "यह पूरी तरह स्थानीय टेक्स्ट टू स्पीच का एक उदाहरण है।",
  "it-IT": "Questa è una dimostrazione locale di sintesi vocale.",
  "pt-BR": "Esta é uma demonstração local de síntese de voz."
};

function engineName(id) {
  return ({"kokoro":"Kokoro","omnivoice-georgian":"OmniVoice","piper":"Piper"})[id] || id;
}

function selectedLanguage() {
  return CONFIG?.languages?.find(x => x.id === languageEl.value) || {};
}

function selectedVoiceInfo() {
  const opt = voiceEl.options[voiceEl.selectedIndex];
  return opt ? {
    id: opt.value,
    gender: opt.dataset.gender || "",
    label: opt.dataset.label || opt.textContent || opt.value,
    style: opt.dataset.style || ""
  } : {id:"",gender:"",label:"",style:""};
}

function voicePayload() {
  const info = selectedVoiceInfo();
  const payload = {
    type: "voice",
    model: engineEl.value,
    language: languageEl.value,
    voice: voiceEl.value,
    gender: info.gender || (genderEl.value === "all" ? "" : genderEl.value),
    text: textEl.value.trim(),
    speed: Number(speedEl.value),
    format: formatEl.value
  };
  if (engineEl.value === "omnivoice-georgian" && instructEl.value.trim()) payload.instruct = instructEl.value.trim();
  return payload;
}

function friendlyVoiceName(label, id) {
  if (!label) return id || "Voice";
  return label.split("—")[0].trim() || label;
}

function voiceInitial(label, id) {
  const name = friendlyVoiceName(label, id);
  return (name[0] || "V").toUpperCase();
}

function parseVoiceDescriptor(label, info = {}) {
  const descriptor = label?.includes("—") ? label.split("—").slice(1).join("—").trim() : "";
  return descriptor || [info.gender, info.style].filter(Boolean).join(" · ") || "Local voice";
}

function isGeorgian() { return languageEl.value === "ka-GE"; }

function normalizeGeorgianMkhedruli(value) {
  // Convert Georgian Mtavruli capitals (U+1C90–U+1CBF) to
  // standard Mkhedruli (U+10D0–U+10FF) without touching Latin text.
  return String(value ?? "").replace(/[\u1C90-\u1CBF]/g, ch =>
    String.fromCodePoint(ch.codePointAt(0) - 0xBC0)
  );
}

function normalizeGeorgianEditor() {
  textEl.lang = isGeorgian() ? "ka" : "";
  if (!isGeorgian()) return false;

  const before = textEl.value;
  const after = normalizeGeorgianMkhedruli(before);
  if (before === after) return false;

  const start = textEl.selectionStart;
  const end = textEl.selectionEnd;
  textEl.value = after;
  try {
    if (Number.isInteger(start) && Number.isInteger(end)) textEl.setSelectionRange(start, end);
  } catch (_) {}
  return true;
}

function updateEditor() {
  const text = textEl.value;
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  const seconds = Math.max(0, Math.round((words / 145) * 60 / Number(speedEl.value)));
  $("charCount").textContent = `${text.length.toLocaleString()} chars`;
  $("wordCount").textContent = `${words.toLocaleString()} words`;
  $("estimate").textContent = seconds < 60 ? `~${seconds} sec` : `~${Math.ceil(seconds / 60)} min`;
  $("speedValue").textContent = `${Number(speedEl.value).toFixed(2)}×`;
  $("jsonPreview").textContent = JSON.stringify(voicePayload(), null, 2);
  updateVoiceSummary();
}

function updateVoiceSummary() {
  if (!CONFIG) return;
  const info = selectedVoiceInfo();
  const lang = selectedLanguage();
  const name = friendlyVoiceName(info.label, info.id);
  const avatar = $("currentVoiceAvatar");
  avatar.textContent = voiceInitial(info.label, info.id);
  avatar.classList.toggle("female", info.gender === "female");
  $("currentVoiceName").textContent = name || "Select a voice";
  $("currentVoiceMeta").textContent = [capitalize(info.gender), lang.name, parseVoiceDescriptor(info.label, info)].filter(Boolean).join(" · ");
  $("currentEnginePill").textContent = engineName(engineEl.value);
  $("generateSubtext").textContent = engineEl.value === "omnivoice-georgian" ? "Georgian voice design · local inference" : "Runs entirely on your machine";
}

function toast(message, timeout = 3000) {
  const el = $("toast");
  el.textContent = message;
  el.classList.remove("hidden");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.add("hidden"), timeout);
}

function populateLanguages() {
  languageEl.innerHTML = CONFIG.languages.map(l => `<option value="${escapeHtml(l.id)}">${l.flag} ${escapeHtml(l.name)}</option>`).join("");
  languageEl.value = "en-US";
}

function populateEngines(keepCurrent = false) {
  const geo = isGeorgian();
  const options = [];
  if (geo) {
    if (CONFIG.engines["omnivoice-georgian"]?.installed) options.push({id:"omnivoice-georgian", label:"OmniVoice Georgian · Male / Female"});
    else options.push({id:"omnivoice-georgian", label:"OmniVoice Georgian · Not installed"});
    if (CONFIG.engines.piper?.installed) options.push({id:"piper", label:"Piper · Georgian lightweight"});
  } else {
    options.push({id:"kokoro", label:"Kokoro · Local"});
  }
  const previous = engineEl.value;
  engineEl.innerHTML = options.map(o => `<option value="${o.id}">${escapeHtml(o.label)}</option>`).join("");
  if (keepCurrent && options.some(x => x.id === previous)) engineEl.value = previous;
  else engineEl.value = options[0]?.id || "";
  $("georgianInfo").classList.toggle("hidden", !geo);
  populateVoices();
}

function getAvailableVoices() {
  const engine = engineEl.value;
  const filterGender = genderEl.value;
  let voices = [];
  if (engine === "kokoro") {
    const language = selectedLanguage();
    voices = CONFIG.engines.kokoro.voices.filter(v => v.lang_code === language.kokoro_code);
  } else if (engine === "omnivoice-georgian") {
    voices = CONFIG.engines["omnivoice-georgian"].voices || [];
  } else if (engine === "piper") {
    const gv = CONFIG.engines.piper.georgian_voice;
    if (CONFIG.engines.piper.georgian_ready && gv) voices = [{...gv, style:"lightweight"}];
  }
  if (filterGender !== "all") voices = voices.filter(v => v.gender === filterGender);
  return voices;
}

function populateVoices() {
  const voices = getAvailableVoices();
  voiceEl.innerHTML = "";
  voices.forEach(v => {
    const opt = document.createElement("option");
    opt.value = v.id;
    opt.textContent = v.label || v.id;
    opt.dataset.label = v.label || v.id;
    opt.dataset.gender = v.gender || "";
    opt.dataset.style = v.style || "";
    voiceEl.appendChild(opt);
  });
  const preferred = voices.find(v => v.id === "af_heart") || voices[0];
  if (preferred) voiceEl.value = preferred.id;
  renderVoiceCards();
  $("advancedVoice").classList.toggle("hidden", engineEl.value !== "omnivoice-georgian");
  $("voiceHint").textContent = engineEl.value === "omnivoice-georgian" ? "Preset names are local UI profiles mapped to supported OmniVoice attributes." : "Choose a local voice profile for this language.";
  updateEditor();
}

function renderVoiceCards() {
  const voices = getAvailableVoices();
  const grid = $("voiceCards");
  if (!voices.length) {
    grid.innerHTML = `<div class="voice-card" style="grid-column:1/-1;cursor:default"><div class="voice-card-top"><div class="voice-avatar">!</div><div><strong>No local voice available</strong><small>${engineEl.value === "piper" ? "Download Natia on the System page" : "Check engine installation"}</small></div></div></div>`;
    return;
  }
  grid.innerHTML = voices.map(v => {
    const selected = v.id === voiceEl.value;
    const name = friendlyVoiceName(v.label, v.id);
    const desc = parseVoiceDescriptor(v.label, v);
    return `<button class="voice-card ${selected ? "selected" : ""}" data-voice="${escapeHtml(v.id)}">
      <span class="check">✓</span>
      <span class="voice-card-top"><span class="voice-avatar ${v.gender === "female" ? "female" : ""}">${escapeHtml(voiceInitial(v.label,v.id))}</span><span><strong>${escapeHtml(name)}</strong><small>${escapeHtml(desc)}</small></span></span>
    </button>`;
  }).join("");
  grid.querySelectorAll(".voice-card[data-voice]").forEach(card => card.addEventListener("click", () => {
    voiceEl.value = card.dataset.voice;
    renderVoiceCards();
    updateEditor();
  }));
}

function setGender(gender) {
  genderEl.value = gender;
  document.querySelectorAll(".gender-tab").forEach(btn => btn.classList.toggle("active", btn.dataset.gender === gender));
  populateVoices();
}

function setProgress(job) {
  $("jobBox").classList.remove("hidden");
  $("jobStage").textContent = job.stage || job.status || "Working…";
  $("jobPercent").textContent = `${job.progress || 0}%`;
  $("progressBar").style.width = `${job.progress || 0}%`;
  const status = $("renderStatus");
  status.className = "render-status";
  if (job.status === "error") {
    $("jobMessage").textContent = job.error || "Generation failed.";
    status.classList.add("error"); status.innerHTML = "<i></i> Error";
  } else if (job.status === "done") {
    $("jobMessage").textContent = "Audio rendered locally and saved to history.";
    status.classList.add("done"); status.innerHTML = "<i></i> Complete";
  } else {
    $("jobMessage").textContent = "Local model inference is running. No TTS credits are being used.";
    status.classList.add("active"); status.innerHTML = "<i></i> Rendering";
  }
}

async function showOutput(job) {
  $("emptyPlayer").classList.add("hidden");
  $("readyPlayer").classList.remove("hidden");
  const audio = $("audioPlayer");
  const src = `${job.audio_url}?t=${Date.now()}`;
  audio.src = src;
  audio.load();
  const meta = [job.language, capitalize(job.gender), engineName(job.engine), job.format?.toUpperCase(), job.duration ? `${job.duration}s` : null, job.sample_rate ? `${Math.round(job.sample_rate/1000)} kHz` : null].filter(Boolean).join(" · ");
  $("outputMeta").textContent = meta;
  $("downloadBtn").href = job.download_url;
  $("downloadBtn").download = job.filename || "voice-output";
  await drawWaveformFromUrl(src).catch(() => drawIdleWaveform(true));
}

async function drawWaveformFromUrl(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error("Waveform fetch failed");
  const bytes = await response.arrayBuffer();
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!Ctx) throw new Error("AudioContext unavailable");
  const context = new Ctx();
  waveformAudioBuffer = await context.decodeAudioData(bytes.slice(0));
  drawDecodedWaveform(waveformAudioBuffer);
  await context.close();
}

function canvasSetup() {
  const canvas = $("waveformCanvas");
  const ratio = Math.max(1, window.devicePixelRatio || 1);
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(300, Math.floor(rect.width * ratio));
  canvas.height = Math.max(100, Math.floor(rect.height * ratio));
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio,0,0,ratio,0,0);
  return {canvas,ctx,width:rect.width,height:rect.height};
}

function drawDecodedWaveform(buffer) {
  const {ctx,width,height} = canvasSetup();
  ctx.clearRect(0,0,width,height);
  const data = buffer.getChannelData(0);
  const bars = Math.max(55, Math.floor(width / 5.5));
  const block = Math.max(1, Math.floor(data.length / bars));
  const mid = height/2;
  const gradient = ctx.createLinearGradient(0,0,width,0);
  gradient.addColorStop(0,"#4f8ed6"); gradient.addColorStop(.5,"#83bdff"); gradient.addColorStop(1,"#4f8ed6");
  ctx.fillStyle = gradient;
  for (let i=0;i<bars;i++) {
    let sum=0, peak=0;
    const start=i*block, end=Math.min(start+block,data.length);
    for(let j=start;j<end;j++){const v=Math.abs(data[j]);sum+=v;if(v>peak)peak=v;}
    const avg=sum/Math.max(1,end-start);
    const amp=Math.min(1,Math.max(avg*3.2,peak*.42));
    const h=Math.max(3,amp*(height*.72));
    const x=i*(width/bars)+1;
    const w=Math.max(2,(width/bars)-2.2);
    roundRect(ctx,x,mid-h/2,w,h,Math.min(2,w/2));
    ctx.fill();
  }
}

function drawIdleWaveform(active=false) {
  const {ctx,width,height}=canvasSetup();
  ctx.clearRect(0,0,width,height);
  const bars=Math.max(50,Math.floor(width/6));
  ctx.fillStyle=active?"rgba(102,169,255,.40)":"rgba(65,86,109,.42)";
  const mid=height/2;
  for(let i=0;i<bars;i++){
    const envelope=Math.sin((i/(bars-1))*Math.PI);
    const pattern=.28+.72*Math.abs(Math.sin(i*.73)+Math.cos(i*.27))*.5;
    const h=4+envelope*pattern*height*.45;
    const x=i*(width/bars)+1,w=Math.max(2,(width/bars)-2.5);
    roundRect(ctx,x,mid-h/2,w,h,Math.min(2,w/2));ctx.fill();
  }
}

function roundRect(ctx,x,y,w,h,r){const rr=Math.min(r,w/2,h/2);ctx.beginPath();ctx.moveTo(x+rr,y);ctx.arcTo(x+w,y,x+w,y+h,rr);ctx.arcTo(x+w,y+h,x,y+h,rr);ctx.arcTo(x,y+h,x,y,rr);ctx.arcTo(x,y,x+w,y,rr);ctx.closePath();}

async function pollJob(id) {
  try {
    const res = await fetch(`/api/jobs/${id}`);
    const job = await res.json();
    if (!res.ok) throw new Error(job.error || "Could not read job status.");
    currentJob = job; setProgress(job);
    if (job.status === "done") {
      clearInterval(pollTimer); pollTimer = null; $("generateBtn").disabled = false;
      await showOutput(job); toast("Audio generation complete."); loadHistory();
    } else if (job.status === "error") {
      clearInterval(pollTimer); pollTimer = null; $("generateBtn").disabled = false;
      toast(job.error || "Generation failed.", 6500);
    }
  } catch (err) {
    clearInterval(pollTimer); pollTimer = null; $("generateBtn").disabled = false;
    toast(err.message, 6500);
  }
}

async function generate() {
  const payload = voicePayload();
  if (!payload.text) return toast("Enter narration text first.");
  if (!payload.voice) return toast("Select an available local voice.");
  $("generateBtn").disabled = true;
  $("readyPlayer").classList.add("hidden");
  $("emptyPlayer").classList.add("hidden");
  drawIdleWaveform(true);
  setProgress({status:"queued",progress:0,stage:"Submitting local job…"});
  try {
    const res = await fetch("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
    const job = await res.json();
    if (!res.ok) {
      const detail=Array.isArray(job.details)&&job.details.length?` ${job.details.join("; ")}`:"";
      throw new Error((job.error||"Could not start generation.")+detail);
    }
    currentJob=job;setProgress(job);clearInterval(pollTimer);pollTimer=setInterval(()=>pollJob(job.id),700);pollJob(job.id);
  } catch(err) {
    $("generateBtn").disabled=false;setProgress({status:"error",progress:0,stage:"Could not start",error:err.message});toast(err.message,6500);$("emptyPlayer").classList.remove("hidden");
  }
}

async function loadHistory() {
  const list=$("historyList");
  try {
    const res=await fetch("/api/history?limit=50");const items=await res.json();
    if(!items.length){list.innerHTML=`<div class="empty-state">No local generations yet. Create your first voice in Studio.</div>`;return;}
    list.innerHTML=items.map(item=>{
      const gender=item.gender||"";const label=item.voice||"Voice";const name=friendlyVoiceName(label,label);
      return `<article class="history-item"><div class="history-top"><div class="voice-avatar ${gender==="female"?"female":""}">${escapeHtml(voiceInitial(label,label))}</div><div><strong>${escapeHtml(name)}</strong><small>${escapeHtml([item.language,capitalize(gender),engineName(item.engine)].filter(Boolean).join(" · "))}</small></div></div><p>${escapeHtml(item.text_preview||"")}</p><div class="history-tags"><span class="tag">${escapeHtml((item.format||"").toUpperCase())}</span><span class="tag">${Number(item.characters||0).toLocaleString()} chars</span>${item.duration?`<span class="tag">${item.duration}s</span>`:""}</div><div class="history-actions"><button onclick="playHistory('${item.audio_url}')">Play</button><a href="${item.download_url}">Download</a><button class="delete" onclick="deleteHistory('${item.id}')">×</button></div></article>`;
    }).join("");
  } catch {list.innerHTML=`<div class="empty-state">Could not load local history.</div>`;}
}

window.playHistory=async function(url){showView("studio");$("emptyPlayer").classList.add("hidden");$("readyPlayer").classList.remove("hidden");$("audioPlayer").src=url;$("audioPlayer").play().catch(()=>{});await drawWaveformFromUrl(url).catch(()=>drawIdleWaveform(true));};
window.deleteHistory=async function(id){if(!confirm("Delete this local audio file?"))return;const res=await fetch(`/api/history/${id}`,{method:"DELETE"});if(res.ok){toast("Local audio deleted.");loadHistory();}};

function renderSystem() {
  const s=CONFIG.system;
  const rows=[
    ["Kokoro",CONFIG.engines.kokoro.installed?"Installed":"Missing",CONFIG.engines.kokoro.installed],
    ["OmniVoice Georgian",CONFIG.engines["omnivoice-georgian"].installed?"Installed":"Missing",CONFIG.engines["omnivoice-georgian"].installed],
    ["Piper",CONFIG.engines.piper.installed?"Installed":"Missing",CONFIG.engines.piper.installed],
    ["Georgian Natia",CONFIG.engines.piper.georgian_ready?"Downloaded":"Optional",CONFIG.engines.piper.georgian_ready],
    ["FFmpeg",s.ffmpeg?"MP3 ready":"WAV only",s.ffmpeg],
    ["eSpeak NG",s.espeak_ng?"Installed":"Missing",s.espeak_ng],
    ["CUDA",s.cuda?(s.cuda_name||"Available"):"CPU mode",true],
    ["Python",s.python,true]
  ];
  $("systemCards").innerHTML=rows.map(([name,value,ok])=>`<div class="system-row"><div class="system-name"><span class="system-dot ${ok?"good":"bad"}"></span>${escapeHtml(name)}</div><div class="system-value">${escapeHtml(value)}</div></div>`).join("");
  const required=rows.slice(0,2).concat(rows.slice(4,6));const ready=required.filter(x=>x[2]).length;$("systemScore").textContent=`${ready}/${required.length} READY`;
  $("computeTitle").textContent=s.cuda?"GPU acceleration":"CPU inference";$("computeSubtitle").textContent=s.cuda?(s.cuda_name||"CUDA available"):"CUDA not detected";
  if(!s.ffmpeg){formatEl.value="wav";const mp3=formatEl.querySelector('option[value="mp3"]');if(mp3)mp3.disabled=true;}
}

async function downloadPiper(){const status=$("piperDownloadStatus");$("downloadPiperBtn").disabled=true;status.textContent="Downloading ka_GE-natia-medium locally…";try{const res=await fetch("/api/piper/download-georgian",{method:"POST"});const data=await res.json();if(!res.ok)throw new Error(data.error||"Download failed.");status.textContent="Natia is ready locally.";await loadConfig(false);if(engineEl.value==="piper")populateVoices();}catch(err){status.textContent=err.message;}finally{$("downloadPiperBtn").disabled=false;}}

function showView(name) {
  document.querySelectorAll(".view").forEach(v=>v.classList.add("hidden"));
  document.querySelectorAll(".nav-item").forEach(v=>v.classList.remove("active"));
  $(`${name}View`).classList.remove("hidden");document.querySelector(`.nav-item[data-view="${name}"]`)?.classList.add("active");
  const meta={studio:["Voice Studio","Create natural narration locally, including Georgian male and female voices."],history:["History","Review and manage audio generated on this machine."],system:["System","Check local model, codec, and compute readiness."]};
  $("pageTitle").textContent=meta[name][0];$("pageSubtitle").textContent=meta[name][1];$("breadcrumbView").textContent=name.toUpperCase();if(name==="history")loadHistory();
}

function capitalize(value){if(!value)return"";return value.charAt(0).toUpperCase()+value.slice(1);}
function escapeHtml(value){return String(value??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;");}

async function loadConfig(initial=true){const res=await fetch("/api/config");if(!res.ok)throw new Error("Configuration endpoint failed");CONFIG=await res.json();if(initial){populateLanguages();populateEngines();}else{populateEngines(true);}renderSystem();const ready=CONFIG.engines.kokoro.installed&&CONFIG.engines["omnivoice-georgian"].installed;$("engineState").innerHTML=`<span></span> ${ready?"Local engines ready":"Some engines missing"}`;$("engineState").classList.toggle("ok",ready);}

languageEl.addEventListener("change",()=>{setGender("all");populateEngines();normalizeGeorgianEditor();updateEditor();});
engineEl.addEventListener("change",populateVoices);
voiceEl.addEventListener("change",()=>{renderVoiceCards();updateEditor();});
speedEl.addEventListener("input",updateEditor);formatEl.addEventListener("change",updateEditor);textEl.addEventListener("input",()=>{normalizeGeorgianEditor();updateEditor();});instructEl.addEventListener("input",updateEditor);
document.querySelectorAll(".gender-tab").forEach(btn=>btn.addEventListener("click",()=>setGender(btn.dataset.gender)));
$("generateBtn").addEventListener("click",generate);$("clearBtn").addEventListener("click",()=>{textEl.value="";updateEditor();});$("sampleBtn").addEventListener("click",()=>{textEl.value=SAMPLES[languageEl.value]||SAMPLES["en-US"];updateEditor();});
$("copyJsonBtn").addEventListener("click",async()=>{await navigator.clipboard.writeText(JSON.stringify(voicePayload(),null,2));toast("Voice JSON copied.");});
$("refreshHistoryBtn").addEventListener("click",loadHistory);$("downloadPiperBtn").addEventListener("click",downloadPiper);document.querySelectorAll(".nav-item").forEach(btn=>btn.addEventListener("click",()=>showView(btn.dataset.view)));
window.addEventListener("resize",()=>{if(waveformAudioBuffer)drawDecodedWaveform(waveformAudioBuffer);else drawIdleWaveform(false);});

loadConfig().then(()=>{normalizeGeorgianEditor();updateEditor();loadHistory();requestAnimationFrame(()=>drawIdleWaveform(false));}).catch(err=>{$("engineState").innerHTML="<span></span> Backend unavailable";toast(`Could not load backend: ${err.message}`,6500);requestAnimationFrame(()=>drawIdleWaveform(false));});
