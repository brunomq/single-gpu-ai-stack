import base64
import io
import threading
import time
import numpy as np
import torch
import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel
from qwen_tts import Qwen3TTSModel

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
print("Loading Qwen3-TTS...", flush=True)
model = Qwen3TTSModel.from_pretrained(MODEL_ID, device_map="cuda:0", dtype=torch.bfloat16)
print("Qwen3-TTS loaded.", flush=True)

# Voice cloning lives on the Base checkpoint (CustomVoice explicitly refuses
# generate_voice_clone). GPU is free by policy: the voice lane runs one service
# at a time (dashboard toggles), so both checkpoints live on the card.
CLONE_MODEL_ID = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
print("Loading clone model on GPU...", flush=True)
clone_model = Qwen3TTSModel.from_pretrained(CLONE_MODEL_ID, device_map="cuda:0", dtype=torch.bfloat16)
print("Clone model loaded (GPU).", flush=True)
clone_lock = threading.Lock()  # one clone generation at a time: torch on one card is not thread-safe

app = FastAPI(title="Qwen3-TTS 0.6B CustomVoice")

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><title>Qwen3-TTS 0.6B</title>
<style>
:root{--bg:#0d1017;--line:#232a36;--fg:#e6e9ef;--mut:#8b93a3;--acc:#7c9cff;--err:#ff6b7a}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(1200px 500px at 80% -10%,#1a2233 0%,var(--bg) 55%);color:var(--fg);font:15px/1.5 ui-sans-serif,system-ui,"Segoe UI",sans-serif;min-height:100vh}
.wrap{max-width:760px;margin:0 auto;padding:48px 20px}
.kicker{color:var(--mut);letter-spacing:.12em;text-transform:uppercase;font-size:11px;margin:0 0 6px}
h1{font-size:26px;margin:0 0 4px}h1 span{color:var(--acc)}
.sub{color:var(--mut);margin:0 0 28px}
.card{background:linear-gradient(180deg,#161c27,#12161f);border:1px solid var(--line);border-radius:16px;padding:22px;box-shadow:0 20px 60px rgba(0,0,0,.35)}
label{display:block;font-size:12px;color:var(--mut);margin:14px 0 6px;text-transform:uppercase;letter-spacing:.08em}
textarea,select,input{width:100%;background:#0e1219;border:1px solid var(--line);color:var(--fg);border-radius:10px;padding:11px 12px;font:inherit;outline:none}
textarea:focus,select:focus,input:focus{border-color:var(--acc)}
.row{display:flex;gap:12px;flex-wrap:wrap}.row>div{flex:1;min-width:180px}
button{margin-top:18px;width:100%;padding:13px;border:0;border-radius:11px;background:linear-gradient(90deg,#5d7cff,#8a5cff);color:#fff;font-weight:600;font-size:15px;cursor:pointer}
button:disabled{opacity:.5;cursor:wait}
.audio{margin-top:18px;display:none}.audio.on{display:block}
audio{width:100%;margin-top:8px}
.meta{display:flex;justify-content:space-between;color:var(--mut);font-size:12px;margin-top:8px}
a.dl{color:var(--acc);text-decoration:none}
.err{margin-top:14px;color:var(--err);white-space:pre-wrap;display:none}
.foot{color:var(--mut);font-size:12px;margin-top:18px}
</style></head><body><div class="wrap">
<p class="kicker">gpu-host · GPU voice lane</p>
<h1>Qwen3-TTS <span>0.6B</span> CustomVoice</h1>
<p class="sub">Nine built-in voices · ten languages · API on <code>/tts</code></p>
<div class="card">
<label for="text">Text</label>
<textarea id="text" rows="4">Hello Master! This is the Qwen three T T S engine, speaking from your own GPU server. Nine voices, ten languages, all yours.</textarea>
<div class="row">
<div><label for="lang">Language</label><select id="lang"></select></div>
<div><label for="spk">Speaker</label><select id="spk"></select></div>
</div>
<label for="instr">Instruct (optional)</label>
<input id="instr" placeholder="e.g. speak with a warm, playful tone - note: 0.6B may ignore this">
<button id="go">Generate speech</button>
<div class="audio" id="out">
<audio id="player" controls></audio>
<div class="meta"><span id="time"></span><a class="dl" id="dl" download="qwen-tts.wav">Download WAV</a></div>
</div>
<div class="err" id="err"></div>
</div>
<h2 style="font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--mut);margin:34px 0 10px">or clone a voice</h2>
<div class="card">
<label for="ref">Reference clip (3-10 s of clean speech, WAV best)</label>
<input id="ref" type="file" accept="audio/*" style="padding:9px">
<label for="reftext">Transcript of the clip (optional - fill ONLY if you know it exactly)</label>
<input id="reftext" placeholder="what the reference clip says, word for word">
<p style="color:var(--mut);font-size:12px;margin:6px 0 0">A wrong transcript can stall the model. For video/rip audio, leave this empty (x-vector mode) - it works great.</p>
<label for="ctext">Text to speak</label>
<textarea id="ctext" rows="3">Hello Master! This is my cloned voice speaking from your own GPU server.</textarea>
<label for="clang">Language</label>
<select id="clang"></select>
<button id="cgo" style="background:linear-gradient(90deg,#1f9e73,#3ddc97);color:#04140d">Generate with cloned voice</button>
<p style="color:var(--mut);font-size:12px;margin:10px 0 0">Cloning uses the Base checkpoint on the GPU — same speed as the presets.</p>
<div class="audio" id="cout">
<audio id="cplayer" controls></audio>
<div class="meta"><span id="ctime"></span><a class="dl" id="cdl" download="qwen-clone.wav">Download WAV</a></div>
</div>
<div class="err" id="cerr"></div>
</div>
<p class="foot">Served by the qwen-tts container · FastAPI + Qwen3-TTS 12Hz</p>
</div>
<script>
const $=id=>document.getElementById(id);
fetch("/speakers").then(r=>r.json()).then(d=>{
  const L=(d.languages&&d.languages.length)?d.languages:["auto"];
  const S=(d.speakers&&d.speakers.length)?d.speakers:["ryan"];
  $("lang").innerHTML=L.map(function(x){return '<option'+(x==="english"?" selected":"")+'>'+x+'</option>';}).join("");
  $("clang").innerHTML=L.map(function(x){return '<option'+(x==="english"?" selected":"")+'>'+x+'</option>';}).join("");
  $("spk").innerHTML=S.map(function(x){return '<option'+(x==="aiden"?" selected":"")+'>'+x+'</option>';}).join("");
}).catch(function(){});
var url=null;
$("go").onclick=async function(){
  $("err").style.display="none";$("go").disabled=true;$("go").textContent="Generating...";
  var t0=performance.now();
  try{
    var body={text:$("text").value,language:$("lang").value||"Auto",speaker:$("spk").value||"Ryan"};
    var ins=$("instr").value.trim(); if(ins) body.instruct=ins;
    var r=await fetch("/tts",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    if(!r.ok){throw new Error((await r.text()).slice(0,400));}
    var blob=await r.blob();
    if(url)URL.revokeObjectURL(url);
    url=URL.createObjectURL(blob);
    $("player").src=url;$("player").play().catch(function(){});
    $("dl").href=url;
    $("time").textContent=((performance.now()-t0)/1000).toFixed(1)+" s · "+(blob.size/1024).toFixed(0)+" KB";
    $("out").classList.add("on");
  }catch(e){$("err").style.display="block";$("err").textContent=String(e.message||e);}
  $("go").disabled=false;$("go").textContent="Generate speech";
};
function toB64(file){
  return new Promise(function(res,rej){
    var r=new FileReader();
    r.onload=function(){res(String(r.result).split(",")[1]||"");};
    r.onerror=rej;
    r.readAsDataURL(file);
  });
}
var curl=null;
$("cgo").onclick=async function(){
  if(!$("ref").files[0]){$("cerr").style.display="block";$("cerr").textContent="Pick a reference clip first.";return;}
  $("cerr").style.display="none";$("cgo").disabled=true;$("cgo").textContent="Cloning...";
  var t0=performance.now();
  var ctl=new AbortController();var tid=setTimeout(function(){ctl.abort();},240000);
  try{
    var b64=await toB64($("ref").files[0]);
    var body={text:$("ctext").value,language:$("clang").value||"Auto",ref_audio_b64:b64};
    var rt=$("reftext").value.trim(); if(rt) body.ref_text=rt;
    var r=await fetch("/tts/clone",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),signal:ctl.signal});
    if(!r.ok){throw new Error((await r.text()).slice(0,400));}
    var blob=await r.blob();
    if(curl)URL.revokeObjectURL(curl);
    curl=URL.createObjectURL(blob);
    $("cplayer").src=curl;$("cplayer").play().catch(function(){});
    $("cdl").href=curl;
    $("ctime").textContent=((performance.now()-t0)/1000).toFixed(1)+" s · "+(blob.size/1024).toFixed(0)+" KB";
    $("cout").classList.add("on");
  }catch(e){$("cerr").style.display="block";$("cerr").textContent=(e.name==="AbortError")?"Timed out after 4 minutes - the GPU may be busy. Restart qwen-tts from the dashboard and try again.":String(e.message||e);}
  clearTimeout(tid);
  $("cgo").disabled=false;$("cgo").textContent="Generate with cloned voice";
};
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE


class TTSRequest(BaseModel):
    text: str
    language: str = "Auto"
    speaker: str = "Ryan"
    instruct: str | None = None

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.get("/speakers")
def speakers():
    try:
        return {"speakers": model.get_supported_speakers(), "languages": model.get_supported_languages()}
    except Exception:
        return {"speakers": ["Vivian", "Serena", "Uncle_Fu", "Dylan", "Eric", "Ryan", "Aiden", "Ono_Anna", "Sohee"]}

@app.post("/tts")
def tts(req: TTSRequest):
    try:
        kwargs = {}
        if req.instruct:
            kwargs["instruct"] = req.instruct
        wavs, sr = model.generate_custom_voice(text=req.text, language=req.language, speaker=req.speaker, **kwargs)
        buf = io.BytesIO()
        sf.write(buf, wavs[0], sr, format="WAV")
        buf.seek(0)
        return StreamingResponse(buf, media_type="audio/wav")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class CloneRequest(BaseModel):
    text: str
    language: str = "Auto"
    ref_audio_b64: str
    ref_text: str | None = None


@app.post("/tts/clone")
def tts_clone(req: CloneRequest):
    try:
        raw = base64.b64decode(req.ref_audio_b64)
        with sf.SoundFile(io.BytesIO(raw)) as f:
            sr_in = f.samplerate
            arr = f.read(dtype="float32")
        if arr.ndim > 1:
            arr = arr.mean(axis=1)
        dur = len(arr) / sr_in
        if dur > 15.0:  # long refs add latency without quality gain: clamp to 15 s
            arr = arr[: int(15.0 * sr_in)]
            dur = 15.0
        t_start = time.time()
        print(f"[clone] ref {dur:.1f}s, text {len(req.text)} chars, transcript={'yes' if req.ref_text else 'no'}", flush=True)
        lang = None if req.language.strip().lower() in ("", "auto") else req.language
        kwargs = {}
        if req.ref_text and req.ref_text.strip():
            kwargs.update(ref_text=req.ref_text.strip(), x_vector_only_mode=False)
        else:
            kwargs.update(x_vector_only_mode=True)
        with clone_lock:
            wavs, out_sr = clone_model.generate_voice_clone(
                text=req.text, language=lang, ref_audio=(arr, sr_in), **kwargs
            )
        print(f"[clone] done in {time.time() - t_start:.1f}s", flush=True)
        buf = io.BytesIO()
        sf.write(buf, wavs[0], out_sr, format="WAV")
        buf.seek(0)
        return StreamingResponse(buf, media_type="audio/wav")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
