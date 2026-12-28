"""Fetch pinned upstream Android ANGLE sources into an isolated build directory."""
from pathlib import Path,PurePosixPath
import urllib.request as req, hashlib, tarfile, shutil, sys, json, time
root=Path(__file__).resolve().parent
commit='8b39631d6ab5a2efa21629c6fa94a80381720950'
url='https://android.googlesource.com/platform/external/angle/+archive/'+commit+'.tar.gz'
def digest(file):
    h=hashlib.sha256()
    with file.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def fetch(url,dest,sha=None):
    temp=dest.with_suffix('.part')
    if not dest.exists():
        for i in range(3):
            try:
                with req.urlopen(url,timeout=90) as r, temp.open('wb') as f:
                    while b:=r.read(1024*512):
                        f.write(b)
                        if f.tell()>320*1024*1024:raise ValueError('Source archive over budget')
                if sha and digest(temp)!=sha:raise ValueError('Source digest')
                with tarfile.open(temp,'r:gz') as a:
                    for t in a: pass
                temp.replace(dest)
                break
            except Exception as e:
                print('retry',i,e,flush=True)
                if i==2:raise
                time.sleep(2+i)
    h=digest(dest)
    if sha:assert h==sha
    print('archive',dest.name,dest.stat().st_size,h,flush=True)
    return h
def unpack(archive,dest):
    skipped=0;total=0
    with tarfile.open(archive,'r:gz') as a:
        for t in a:
            if not t.isfile():continue
            pp=PurePosixPath(t.name)
            if pp.is_absolute() or '..' in pp.parts or any(x in t.name for x in (':','\\')):raise ValueError(t.name)
            if t.size>48*1024*1024:raise ValueError(t.name)
            if t.name.startswith(('src/tests/','samples/','infra/','scripts/','doc/','third_party/deqp/','third_party/spirv-tools/src/test/','third_party/glslang/src/Test/','third_party/spirv-tools/src/examples/','third_party/abseil-cpp/absl/testing/')):
                skipped+=1;continue
            path=dest/pp
            if len(str(path))>=256:skipped+=1;continue
            path.parent.mkdir(parents=True,exist_ok=True)
            if not path.is_file() or path.stat().st_size!=t.size:
                with a.extractfile(t) as fi,path.open('wb') as fo:shutil.copyfileobj(fi,fo)
            total+=t.size
    print('unpacked',total,'skipped',skipped)
def zlib_helpers():
    import base64
    pin='f29fc757b1f27c182f36790eb0ccc6cf8ec27e8e'
    base='https://android.googlesource.com/platform/external/zlib/+/'+pin+'/'
    hashes={
       'google/compression_utils_portable.cc':'5213dd083af3d7099251413e0fe8988ffe998b0dbee68722899910c480aea933',
       'google/compression_utils_portable.h':'ad6e83438a781734e0b8873b846b3cafaE5ca31e1bf2c56a3d8c7ea2d9dc0c19'.lower(),
       'LICENSE':'e1cfcc55c325b3f78cf55df9664abaa066e2271dffe8213347d9fccdfbac8f2c',
       'LICENSE.chromium':'368cca1106be99d39ecd32a38d8305585d802a475effb66380b91ffc9bcf709b'}
    for name,h in hashes.items():
        p=root/'zlib'/name
        if not p.is_file():
            origin=base+name if name!='LICENSE.chromium' else 'https://chromium.googlesource.com/chromium/src/+/main/LICENSE'
            with req.urlopen(origin+'?format=TEXT',timeout=60) as f:buf=base64.b64decode(f.read(512*1024))
            assert hashlib.sha256(buf).hexdigest()==h,name
            p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(buf)
        assert digest(p)==h,name
    return dict(commit=pin,base=base,files=hashes)
if __name__=='__main__':
    f=root/'angle.tar.gz'
    h=fetch(url,f,'2d4b985ca5d4d1e9c124186c66e5bdf162d1667a884cf24eee82755b8f749701')
    unpack(f,root/'src')
    if not (root/'Android.bp').is_file():shutil.copyfile(root/'src/Android.bp',root/'Android.bp')
    assert digest(root/'Android.bp')==digest(root/'src/Android.bp')
    rec={'source':url,'sha256':h,'commit':commit,'androidBpSha256':digest(root/'src/Android.bp'),'helpers':zlib_helpers()}
    (root/'origin.json').write_text(json.dumps(rec,indent=2)+'\n')
