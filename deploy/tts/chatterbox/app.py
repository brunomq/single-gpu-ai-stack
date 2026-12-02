import base64, io, os, tempfile
import torchaudio as ta
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel
from chatterbox.tts_turbo import ChatterboxTurboTTS

# GPU: the voice lane runs one service at a time (dashboard toggles), so the
# whole 8G card is available to whichever model is switched on.
print("Loading Chatterbox-Turbo...", flush=True)
model = ChatterboxTurboTTS.from_pretrained(device="cuda")
print("Chatterbox-Turbo loaded.", flush=True)

app = FastAPI(title="Chatterbox-Turbo 350M (retired project, experimental lane)")

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><title>Chatterbox-Turbo</title>
<style>
:root{--bg:#0d1017;--line:#232a36;--fg:#e6e9ef;--mut:#8b93a3;--acc:#3ddc97;--err:#ff6b7a}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(1200px 500px at 80% -10%,#17251f 0%,var(--bg) 55%);color:var(--fg);font:15px/1.5 ui-sans-serif,system-ui,"Segoe UI",sans-serif;min-height:100vh}
.wrap{max-width:760px;margin:0 auto;padding:48px 20px}
.kicker{color:var(--mut);letter-spacing:.12em;text-transform:uppercase;font-size:11px;margin:0 0 6px}
h1{font-size:26px;margin:0 0 4px}h1 span{color:var(--acc)}
.sub{color:var(--mut);margin:0 0 28px}
.card{background:linear-gradient(180deg,#151d1a,#11161a);border:1px solid var(--line);border-radius:16px;padding:22px;box-shadow:0 20px 60px rgba(0,0,0,.35)}
label{display:block;font-size:12px;color:var(--mut);margin:14px 0 6px;text-transform:uppercase;letter-spacing:.08em}
textarea,input{width:100%;background:#0e1219;border:1px solid var(--line);color:var(--fg);border-radius:10px;padding:11px 12px;font:inherit;outline:none}
textarea:focus,input:focus{border-color:var(--acc)}
input[type=file]{padding:9px}
.hint{color:var(--mut);font-size:12px;margin:6px 0 0}
button{margin-top:18px;width:100%;padding:13px;border:0;border-radius:11px;background:linear-gradient(90deg,#1f9e73,#3ddc97);color:#04140d;font-weight:700;font-size:15px;cursor:pointer}
button:disabled{opacity:.5;cursor:wait}
.audio{margin-top:18px;display:none}.audio.on{display:block}
audio{width:100%;margin-top:8px}
.meta{display:flex;justify-content:space-between;color:var(--mut);font-size:12px;margin-top:8px}
a.dl{color:var(--acc);text-decoration:none}
.err{margin-top:14px;color:var(--err);white-space:pre-wrap;display:none}
.foot{color:var(--mut);font-size:12px;margin-top:18px}
</style></head><body><div class="wrap">
<p class="kicker">gpu-host · experimental voice lane (CPU)</p>
<h1>Chatterbox <span>Turbo</span> 350M</h1>
<p class="sub">Zero-shot voice cloning · paralinguistic tags like <code>[laugh]</code>, <code>[chuckle]</code></p>
<div class="card">
<label for="text">Text</label>
<textarea id="text" rows="4">Hey there! [chuckle] This is Chatterbox Turbo, voice cloned from your reference clip. What a time to be a server.</textarea>
<p class="hint">Tags render as sounds: [laugh] [chuckle] [sigh] [gasp] - lowercase, in brackets.</p>
<label for="ref">Reference clip (optional - a few seconds of clean speech to clone)</label>
<input id="ref" type="file" accept="audio/*">
<p class="hint">Without a clip it tries a default voice; cloning quality is best with a 3-10 s sample.</p>
<button id="go">Generate speech</button>
<div class="audio" id="out">
<audio id="player" controls></audio>
<div class="meta"><span id="time"></span><a class="dl" id="dl" download="chatterbox.wav">Download WAV</a></div>
</div>
<div class="err" id="err"></div>
</div>
<p class="foot">Served by the chatterbox-tts container · FastAPI + Chatterbox-Turbo (retired project, MIT, CPU)</p>
</div>
<script>
const $=id=>document.getElementById(id);
function toB64(file){
  return new Promise(function(res,rej){
    var r=new FileReader();
    r.onload=function(){res(String(r.result).split(",")[1]||"");};
    r.onerror=rej;
    r.readAsDataURL(file);
  });
}
var url=null;
$("go").onclick=async function(){
  $("err").style.display="none";$("go").disabled=true;$("go").textContent="Generating... (CPU, be patient~)";
  var t0=performance.now();
  try{
    var body={text:$("text").value};
    var f=$("ref").files[0];
    if(f){body.audio_prompt_b64=await toB64(f);}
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
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE


class TTSRequest(BaseModel):
    text: str
    audio_prompt_b64: str | None = None

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.post("/tts")
def tts(req: TTSRequest):
    prompt_path = None
    try:
        if req.audio_prompt_b64:
            fd, prompt_path = tempfile.mkstemp(suffix=".wav")
            with os.fdopen(fd, "wb") as f:
                f.write(base64.b64decode(req.audio_prompt_b64))
        kwargs = {"audio_prompt_path": prompt_path} if prompt_path else {}
        wav = model.generate(req.text, **kwargs)
        buf = io.BytesIO()
        ta.save(buf, wav, model.sr, format="wav")
        buf.seek(0)
        return StreamingResponse(buf, media_type="audio/wav")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if prompt_path and os.path.exists(prompt_path):
            os.unlink(prompt_path)
