"""Local DS2 diagnostics comparison. Usage: python compare_buffers.py one.zip two.zip --last 6
Read known log fields only. Each input and each selected session stay separate.
P95 is the worst *window's* reported P95, never an average of percentiles.
"""
import argparse, collections, json, math, re, statistics, sys, zipfile
from pathlib import Path

MIB=1024*1024
MODES={0:"original", 1:"ordered", 2:"staged", 3:"index-only", 4:"vertex-only", 5:"sync-map", 6:"original-timed",
       7:"merge-ordered",8:"merge-staged",9:"bus-map",10:"draw-page",11:"draw-write",12:"draw-fresh",
       13:"draw-tiny",14:"draw-wide",15:"merge-bus-map"}
MENU={v:k for k,v in zip([1,2,3,4,None,None,None,*range(5,14)],(MODES[i] for i in [0,5,2,1,6,3,4,*range(7,16)]))}
LAB=("vLocks","small","joined","barriers","deferred","direct","directBytes","stores","rejected","exhausted")
BACKEND=re.compile(r"\[backend\] requested=(system-gles|angle-vulkan) active=(system-gles|angle-vulkan|failed) reason=([a-zA-Z0-9_-]{1,64})(?: |$)")
KNOWN={"default","probe-passed","load","resolver","platform","display","initialize","config","context","pbuffer",
       "renderer","es31","base-vertex","draw-buffers-indexed","probe-alloc","probe-link","probe-pixel","surface","size"}
DRAW=re.compile(r", ([0-9.]{1,10}) draws, ")
ALLOWED=set(MODES.values())|{'ordered-fallback'}
FIELDS=("n","calls","cpu_us","peakFrame_us","peakCall_us","gapP50_ms","gapP95_ms","gapMax_ms","ge50","ge50Upload4","staged","directLarge","failed")
STATS=("vb","ib","bytes","ordered","mapped","fallback","unmapFail")
GL=re.compile(r"\[gl\] frame (\d{1,10}): ([\d.]{1,10}) fps; per frame ([\d.]{1,10}) ms wall, ([\d.]{1,10}) ms cpu, [^,]{1,50}, [\d.]{1,10} draws, ([\d.]{1,10}) ms swap")
RT=re.compile(r"\[rt\] frame (\d{1,10}): render thread ([\d.]{1,10}) ms busy, [^;]{1,60}; game waits per frame ([\d.]{1,10}) ms for frames, [^,]{1,80}, ([\d.]{1,10}) ms for ring/buffers")
META=re.compile(r"(?:^|\s)(launch|severed|stripeProbe|renderBackend|bufferCompat|resolution|fps|fxaa|supersample|vsync)=(\d{1,5}(?:\.\d{1,5}){0,2}|true|false)(?=\s|$)")
LINE=re.compile(r"\[buffer-(time|test|mode|lab)\] (.{0,800})")
NUM=re.compile(r"(?:^| )([a-zA-Z0-9_]{1,25})=(\d{1,20})(?= |$)")
def sessions(path):
    if path.stat().st_size>64*MIB:raise ValueError("input exceeds 64 MiB")
    if path.suffix.lower()==".log":
        yield "raw", "",path.read_bytes().decode("utf-8","replace")
        return
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)>100 or len(set(names))!=len(names):raise ValueError("duplicate or too many members")
        if sum(f.file_size for f in z.infolist())>64*MIB:raise ValueError("unpacked data too large")
        keys=[k for k in names if re.fullmatch(r"(?:(?:previous|current|older-[2-4]|last-fault)/)?ds2\.log",k)]
        if not keys:raise ValueError("missing ds2.log")
        def load(k,limit):
            if k not in names:return ""
            if z.getinfo(k).file_size>limit:raise ValueError("member too large")
            with z.open(k) as f:s=f.read(limit+1)
            if len(s)>limit:raise ValueError("member too large")
            return s.decode("utf-8","replace")
        for k in keys:
            prefix=k[:-7]
            yield prefix.rstrip("/") or "selected",load(prefix+"run.txt",65536),load(k,8*MIB)

def parse(meta,log,limit=0,min_draws=0):
    context=dict(META.findall(meta)); warnings=[]
    drivers=set()
    data=collections.defaultdict(dict)
    dropped=0; declared=None; broke=False
    for line in log.splitlines():
        if len(line)>16384:continue
        if "[backend]" in line:
            driver=BACKEND.search(line)
            if driver:drivers.add((driver[1],driver[2],driver[3] if driver[3] in KNOWN else "entry"))
            continue
        if "[report] ... middle omitted ..." in line:broke=True;continue
        if "[gl] frame " in line or "[rt] frame " in line:
            m=GL.search(line) or RT.search(line)
            if m:
                try: vals=list(map(float,m.groups()[1:]))
                except ValueError:continue
                if not all(math.isfinite(v) and v>=0 for v in vals):continue
                keys=["fps","wall_ms","cpuGame_ms","swap_ms"] if len(vals)==4 else ["busy_ms","waitFrame_ms","waitBuffers_ms"]
                data[int(m[1])].update(zip(keys,vals))
                draw=DRAW.search(line)
                if draw and 'fps' in keys:
                    try:data[int(m[1])]['draws']=float(draw[1])
                    except ValueError:pass
            continue
        if "[buffer-" not in line:continue
        m=LINE.search(line)
        if not m:continue
        kind,rest=m.groups()
        vals={k:int(n) for k,n in NUM.findall(rest)}
        if kind=="mode" and vals.get("id") in MODES:
            declared=MODES[vals["id"]]
            if vals.get("pixelProbe"):context["stripeProbe"]="1"
            continue
        if "compatibility test stopped" in rest:
            warnings.append("Driver error, falling back to ordered for this run")
            continue
        if "frame" not in vals:continue
        name=re.search(r"(?:^| )mode=([a-z-]{1,28})(?: |$)",rest)
        if not name or name[1] not in ALLOWED:continue
        required=FIELDS if kind=="time" else LAB if kind=="lab" else STATS
        if not all(k in vals for k in required):dropped+=1;continue
        if kind=="time" and (not 0<vals["n"]<=1000000 or not vals["ge50Upload4"]<=vals["ge50"]<=vals["n"] or not vals["gapP50_ms"]<=vals["gapP95_ms"]<=250):
            dropped+=1;continue
        row=data[vals["frame"]]
        row["path"]=name[1];row.update((k,vals[k]) for k in required)
    requested=declared or MODES.get(int(context['bufferCompat']) if context.get('bufferCompat','').isdigit() else -1)
    saved={"1":"angle-vulkan","0":"system-gles"}.get(context.get('renderBackend'))
    driver,actual,why=next(iter(drivers)) if len(drivers)==1 else (saved,None,None)
    if len(drivers)>1:warnings.append("Multiple backend reports in the same log. Do not rank it.")
    if saved and driver!=saved:warnings.append("Saved backend differs from the runtime request")
    if driver=="angle-vulkan" and actual!="angle-vulkan":
        warnings.append("Vulkan was not confirmed. Exclude this run from Vulkan results.")
    if driver and actual and driver!=actual:warnings.append("Backend fallback or failure ("+why+")")
    if context.get("stripeProbe")=="1":warnings.append("Pixel probe enabled, timing is not comparable")
    if dropped:warnings.append("%d incomplete timing/counter records skipped"%dropped)
    if broke:warnings.append("Export omitted the middle of this session")
    rows=[dict(frame=k,**data[k]) for k in sorted(data) if 'fps' in data[k] or 'n' in data[k]]
    if len(rows)>1 and rows[0].get("n")==1 and 'fps' not in rows[0]:rows=rows[1:]
    if min_draws:rows=[r for r in rows if r.get('draws',0)>=min_draws]
    if limit:rows=rows[-limit:]
    timed=[r for r in rows if 'n' in r]
    paths=sorted({r['path'] for r in rows if r.get('path')})
    if not rows:warnings.append("No frame summaries found")
    if not timed:warnings.append("No per-window upload timing. Use Timing only to measure original uploads.")
    if timed and len(timed)<4:warnings.append("Short timing sample")
    if len(paths)>1:warnings.append("Mixed paths, inspect individual windows")
    if "ordered-fallback" in paths or any(r["failed"] for r in timed):warnings.append("Fallback active, not a clean run of the selected mode")
    if requested and set(paths)-{requested,'ordered-fallback'}:warnings.append("Requested and recorded paths disagree")
    if timed and not any(r["calls"] for r in timed):warnings.append("No partial uploads in selected windows")
    if timed and any(r['gapP95_ms']==250 for r in timed):warnings.append("P95 at upper bin means 250 ms or more")
    def metric(name,op=max):
        vals=[r[name] for r in rows if name in r]
        return round(op(vals),3) if vals else None
    frames=sum(r["n"] for r in timed)
    calls=sum(r["calls"] for r in timed)
    summary=dict(requested=requested,paths=paths,windows=len(rows),timedFrames=frames or None,
        medianWindowFps=metric('fps',statistics.median),minWindowFps=metric('fps',min),
        worstWindowP95ms=metric("gapP95_ms"),maxGapMs=metric("gapMax_ms"),
        ge50=metric("ge50",sum),ge50WithUpload4=metric("ge50Upload4",sum),
        uploadCalls=calls if timed else None,uploadMsPerFrame=round(sum(r['cpu_us'] for r in timed)/frames/1000,4) if frames else None,
        peakUploadFrameUs=metric("peakFrame_us"),peakCallUs=metric("peakCall_us"),
        maxWaitBuffersMs=metric("waitBuffers_ms"),maxSwapMs=metric("swap_ms"),
        vertexCallsCumulative=metric("vb"),indexCallsCumulative=metric("ib"),
        stagedCumulative=metric("staged"),oversizeCumulative=metric("directLarge"),warnings=warnings)
    lab={k:metric(k,sum) for k in LAB}
    menu=MENU.get(requested)
    if menu and menu>=5 and lab['vLocks'] is None:warnings.append("Missing extended counters")
    elif menu in (5,6,13) and not lab['joined']:warnings.append("No adjacent locks merged in this sample")
    elif menu in (8,9,10,11,12) and not lab['direct']:warnings.append("No eligible direct draws in this sample")
    if lab["exhausted"]:warnings.append("Scratch budget reached. Some draws used regular uploads.")
    summary.update(menu=menu,backendRequest=driver,backend=actual,reason=why,medianDraws=metric("draws",statistics.median),
                   minDrawsFilter=min_draws,lab=lab,callsPerFrame=round(calls/frames,3) if frames else None)
    return dict(settings=context,summary=summary,windows=rows)
def compare(files,last=0,min_draws=0):
    runs=[]
    for i,path in enumerate(files,1):
        for slot,meta,log in sessions(path):
            r=parse(meta,log,last,min_draws);r.update(input=i,session=slot);runs.append(r)
    for key in ['resolution','fps','fxaa','supersample','vsync','severed','launch']:
        if len({r['settings'][key] for r in runs if key in r['settings']})>1:
            for r in runs:r['summary']['warnings'].append(key+' differs across sessions')
    return runs
def display(runs):
    print("Input / session | Path | Median / min FPS | Worst P95 / max frame (ms) | >=50 ms / also >=4 ms upload | upload ms/frame | peak upload call (us)")
    def val(x):return '-' if x is None else str(x)
    for r in runs:
        s=r['summary']; label="/".join(s["paths"]) or s.get('requested') or "unknown"
        label=(s['backend'] or 'unverified')+' '+(str(s['menu'])+' ' if s['menu'] else '')+label
        print("%d / %s | %s | %s / %s | %s / %s | %s / %s | %s | %s"%(r["input"],r["session"],label,*[val(s[k]) for k in ("medianWindowFps","minWindowFps","worstWindowP95ms","maxGapMs","ge50","ge50WithUpload4","uploadMsPerFrame","peakCallUs")]))
        print("  windows",s["windows"],"median draws",val(s["medianDraws"]),"partial calls/frame",val(s["callsPerFrame"]))
        if s["lab"]["vLocks"] is not None:
            print("  "+" ".join(k+"="+str(v) for k,v in s["lab"].items()))
        for warning in s["warnings"]:print("  !",warning)
    print("Reported CPU intervals include frame pacing. 250 ms P95 is a lower bound. Compare the same scene and duration. Check corruption visually.")
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("logs",type=Path,nargs="+");a.add_argument("--last",type=int,default=0,help="Last N summary windows from each run (default all)")
    a.add_argument("--json",type=Path,help="Create a new local numeric report, with no input filenames or raw log lines")
    a.add_argument("--min-draws",type=int,default=0,help="Only include windows at or above this many draws per frame, before --last")
    o=a.parse_args()
    if o.min_draws<0:a.error("Invalid --min-draws")
    if o.last<0:a.error("Invalid --last")
    try:
        runs=compare(o.logs,o.last,o.min_draws)
        display(runs)
        if o.json:
            with o.json.open('x',encoding='utf-8') as f:json.dump(runs,f,indent=2,allow_nan=False)
    except (OSError,zipfile.BadZipFile,ValueError,RuntimeError,NotImplementedError) as ex:
        print('Could not read diagnostic ZIP/log or create output:',type(ex).__name__,file=sys.stderr)
        return 1
    return 0
if __name__=="__main__":raise SystemExit(main())
