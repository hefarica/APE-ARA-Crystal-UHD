#!/usr/bin/env python3
"""Verify the host SDK contains only the admitted effect and resources."""
from pathlib import Path
import argparse,hashlib,io,json,zipfile,xml.etree.ElementTree as ET
def sha(data):return hashlib.sha256(data).hexdigest()
def verify(path):
    lab=Path(__file__).resolve().parents[1]/"renderer-actuator/app/src/main"
    raw=path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=set(z.namelist())
        assets={n for n in names if n.startswith("assets/") and not n.endswith("/")}
        expected={"assets/shaders/rea_adaptive.glsl","assets/shaders/rea_vertex.glsl"}
        if assets!=expected:raise ValueError("unexpected or missing assets: "+str(assets))
        for n in expected:
            if z.read(n)!=(lab/n).read_bytes():raise ValueError("shader bytes do not match canonical "+n)
        root=ET.fromstring(z.read("AndroidManifest.xml"))
        forbidden={"uses-permission","uses-permission-sdk-23","activity","activity-alias","receiver","service","provider","instrumentation"}
        if any(el.tag.split("}")[-1] in forbidden for el in root.iter()):raise ValueError("manifest grants access or declares executable component")
        if any(n.endswith((".apk",".dex",".mp4",".so",".jks",".keystore")) for n in names):raise ValueError("unexpected bundled binary")
        with zipfile.ZipFile(io.BytesIO(z.read("classes.jar"))) as j:
            classes={n for n in j.namelist() if n.endswith(".class")}
            expected_class={"com/ape/rea/ReaAdaptiveEffect.class","com/ape/rea/ReaState.class","com/ape/rea/partner/HostAdmission.class","com/ape/rea/partner/ApeSpatialHostAdapter.class"}
            if not expected_class.issubset(classes):raise ValueError("missing effect or host adapter")
            if any(not n.startswith("com/ape/rea/") for n in classes):raise ValueError("unexpected class")
    return {"schema":"ape.ott.host-sdk.build/1","file":path.name,"sha256":sha(raw),"bytes":len(raw),
        "class_count":len(classes),"shaders":{n:sha((lab/n).read_bytes()) for n in sorted(expected)},
        "media3":"1.3.1","manifest_has_permissions_or_components":False,"bundled_media":False,
        "scope":"cooperating_host_sdk_preview","ott_integration_verified":False,
        "gpu_execution_verified":False,"requires_host_developer_authorization":True}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("aar",type=Path);p.add_argument("--receipt",type=Path);a=p.parse_args()
    r=verify(a.aar);data=json.dumps(r,indent=2)+"\n"
    if a.receipt:a.receipt.write_text(data,encoding="utf-8")
    print(data,end="")
