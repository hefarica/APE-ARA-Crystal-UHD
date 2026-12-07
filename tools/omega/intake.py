"""Lossless visual intake from the operator OMEGA master; never imports provider headers."""
import hashlib,json,re,sys
from pathlib import Path
IDS={f"P{i}{s}" for i in range(6) for s in ("",".5")}
def digest(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def split_graph(s):
    parts=[]; start=depth=0; quote=None; escaped=False
    for i,c in enumerate(s):
        if escaped:escaped=False;continue
        if c=="\\":escaped=True;continue
        if quote:
            if c==quote:quote=None
            continue
        if c in "'\"":quote=c
        elif c=="(":depth+=1
        elif c==")":depth-=1
        elif c=="," and depth==0:parts.append(s[start:i]);start=i+1
        if depth<0:raise ValueError("unbalanced graph")
    if quote or depth or escaped:raise ValueError("unbalanced graph")
    parts.append(s[start:])
    return [x for x in parts if x]
def normalize_filter(s):
    # SCD is an enum, not a threshold. Preserve raw master; only compile its intended semantics.
    if s.startswith("minterpolate="):
        s=re.sub(r"(?<=:)scd=5(?=:|$)","scd=fdiff:scd_threshold=5",s)
    if s.startswith("zscale="):
        s=re.sub(r"(?<=\btransfer=)st2084(?=:|$)","smpte2084",s)
        s=re.sub(r"(?<=\bmatrix=)2020ncl(?=:|$)","bt2020nc",s)
    return s
def stage_number(key):
    m=re.match(r"L([1-7])_",key)
    if not m:raise ValueError("stage key")
    return int(m.group(1))
def intake(master,base):
    raw=Path(master).read_bytes(); d=json.loads(raw); old=json.loads(Path(base).read_bytes())
    assert set(d["profiles"])==set(old["profiles"])==IDS
    assert d["_meta"]["doctrine"]==old["_meta"]["doctrine"]
    assert d["_meta"]["ott_navigator_api"]==old["_meta"]["ott_navigator_api"]
    assert d["_meta"]["display_cascade"]==old["_meta"]["display_cascade"]
    rows={r["perfil"]:r for r in d["validation_table"]["rows"]}
    assert set(rows)==IDS
    profiles={}
    for pid in sorted(IDS,key=lambda x:float(x[1:])):
        p=d["profiles"][pid]; o=old["profiles"][pid]; r=rows[pid]
        for k in ("settings","prefetch_config","buffer_policy","output_scale","execution","resolution","source_truth","headers","hlsjs"):
            assert p.get(k)==o.get(k),f"{pid}:{k} changed"
        im=p["image_engine"]; order=im["execution_order"]; stages=im["stages"]
        actual={stage_number(k):v for k,v in stages.items()}
        assert len(actual)==7 and [stage_number(k) for k in order]==list(range(1,8))
        raw_graph=p["vlcopt"]["video-filter"]; tokens=split_graph(raw_graph)
        assert raw_graph==r["vlcopt_video_filter"]
        assert ",".join(im["dnr_calibration"]["params"])==r["cadena_dnr"]
        assert actual[7]["filter"]==r["memc"]==tokens[-1]
        assert tokens[-1].endswith(":scd=5")
        assert p["headerOverrides"]["X-APE-Quality-Threshold"]==r["quality_threshold"]
        filters6=actual[6].get("filters",[actual[6].get("filter")])
        assert ",".join(filters6)==r["color_science"]
        quality={}
        for k,v in p.get("quality_levels",{}).items():
            if re.fullmatch(r"L[1-7]",k):
                g=v.get("video_filter","")
                quality[k]={"raw_filter":g,"compiled_filters":[normalize_filter(x) for x in split_graph(g)],
                            "condition":v.get("condition"),"action":v.get("action"),"label":v.get("label")}
        # A .5 profile without a quality ladder does not silently acquire invented levels.
        profiles[pid]={"profile_id":pid,"declared_input":p["resolution"],"declared_base_px":p["output_scale"]["real_source_px"],
            "route":p["output_scale"]["route"],"target_canvas_px":p["output_scale"]["canvas_px"],
            "base_profile":im["dnr_calibration"]["base_profile"],"source_class":r["clase"],
            "quality_threshold":r["quality_threshold"],"raw_graph":raw_graph,
            "compiled_filters":[normalize_filter(t) for t in tokens],
            "stages":{str(n):actual[n] for n in range(1,8)},"stage_order":order,"quality_levels":quality,
            "declaration":p["execution"],"source_truth":p["source_truth"]}
    empty=json.loads(raw); embedded=empty["_meta"]["integrity"]["self_sha256"];empty["_meta"]["integrity"]["self_sha256"]=""
    return {"schema":"ape.omega.visual-manifest/1","version":d["_meta"]["version"],"operator_input_sha256":digest(raw),
        "operator_embedded_self_hash_valid":digest(canonical(empty))==embedded,"base_master_sha256":digest(Path(base).read_bytes()),
        "profile_count":12,"image_stage_count":84,"doctrine":d["_meta"]["doctrine"]["id"],
        "routes":d["_meta"]["display_cascade"]["routes"],"profiles":profiles,
        "runtime_distinction":"The operator declarations are preserved; measured renderer receipts are separate.",
        "normalizations":{"scd=5":"scd=fdiff:scd_threshold=5","zscale transfer=st2084":"transfer=smpte2084","zscale matrix=2020ncl":"matrix=bt2020nc"},
        "excluded":"provider headers, credentials, evasion pool and unrelated transport data"}
if __name__=="__main__":
    m=intake(sys.argv[1],sys.argv[2])
    Path(sys.argv[3]).write_text(json.dumps(m,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("OMEGA intake",m["version"],m["profile_count"],m["image_stage_count"],"source self hash valid:",m["operator_embedded_self_hash_valid"])
