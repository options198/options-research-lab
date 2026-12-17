"""Private, bounded acquisition of the vendor's free historical evaluation sample."""
import argparse, hashlib, json, os, tempfile, zipfile
from pathlib import Path
from urllib.request import Request, urlopen

SAMPLE_URL="https://historicaldata.net/file/options_sample_2022H2_v4.zip"
MAX_BYTES=350_000_000

def acquire(destination, *, opener=urlopen):
    target=Path(destination)
    if target.exists():
        raise FileExistsError("Existing archive preserved")
    target.parent.mkdir(parents=True,exist_ok=True)
    digest=hashlib.sha256()
    total=0
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as output:
            temp=Path(output.name)
            with opener(Request(SAMPLE_URL,headers={"User-Agent":"Ameiva-Private-Research/1.0"}),timeout=60) as response:
                while chunk:=response.read(1024*1024):
                    total+=len(chunk)
                    if total>MAX_BYTES:
                        raise ValueError("archive size limit")
                    digest.update(chunk)
                    output.write(chunk)
        if not zipfile.is_zipfile(temp):
            raise ValueError("response is not a ZIP archive")
        with zipfile.ZipFile(temp) as archive:
            if len(archive.namelist())>1000 or sum(i.file_size for i in archive.infolist())>3_000_000_000:
                raise ValueError("archive expansion limit")
            if "day_by_date/manifest.json" not in archive.namelist():
                raise ValueError("missing expected manifest")
        os.link(temp,target)
        return {"status":"DOWNLOADED_UNVERIFIED","bytes":total,"sha256":digest.hexdigest(),
                "source":SAMPLE_URL,"independent_validation":False}
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination")
    p.add_argument("--evaluate-free-sample",action="store_true",required=True)
    p.add_argument("--audit-out")
    a=p.parse_args()
    print(json.dumps(acquire(a.destination)))
    if a.audit_out:
        from real_study import load
        _,_,audit=load(a.destination)
        with Path(a.audit_out).open("x",encoding="utf-8") as f:
            json.dump(audit,f,indent=2,allow_nan=False)
