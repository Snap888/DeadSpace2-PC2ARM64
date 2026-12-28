"""NDK cross-build of a pinned AOSP libGLESv2_angle target, private Vulkan-only entry."""
import hashlib, os, sys, subprocess, json, re, time, functools
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
root=Path(__file__).resolve().parent
src=root/'src'
gen=root/'gen'
obj=root/'obj'
for d in (gen,obj):d.mkdir(exist_ok=True)
ndk=Path(os.environ['ANDROID_NDK_HOME']).resolve()
tools=ndk/'toolchains/llvm/prebuilt/windows-x86_64/bin'
opt='--target=aarch64-linux-android29'
def put(p,s):
    b=s if isinstance(s,bytes) else s.encode('utf8')
    if not p.exists() or p.read_bytes()!=b:p.write_bytes(b)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(root/'Android.bp')==sha(src/'Android.bp')==json.loads((root/'origin.json').read_bytes())['androidBpSha256']
bp=(root/'Android.bp').read_text()
blocks={re.search('name: "([^"]+)',z)[1]:z for z in bp.split('\n}') if re.search('name: "([^"]+)',z)}
def vals(n,key):return [v for x in re.findall('^    '+key+': \\[([^]]*)\\]',blocks.get(n,''),re.M) for v in json.loads('['+x.rstrip().rstrip(',')+']')]
seen=set()
def deps(n):
 if n in seen:return
 seen.add(n)
 for k in vals(n,'defaults')+vals(n,'static_libs'):deps(k)
deps('libGLESv2_angle')

assert seen-blocks.keys()=={'zlib_google_compression_utils_portable','cpufeatures'}
def generate():
    targets=sorted({k for n in seen for k in vals(n,'generated_headers')})
    for n in targets:
        outs=vals(n,'out')
        f,=vals(n,'tool_files')
        assert f in ('src/program_serialize_data_version.py','third_party/spirv-tools/src/utils/generate_grammar_tables.py','third_party/spirv-tools/src/utils/generate_registry_tables.py','third_party/spirv-tools/src/utils/generate_language_headers.py')
        if n=='angle_program_version_id':
            put(gen/'serialize.txt',' '.join(vals(n,'srcs'))+'\n')
            cmd=[f,gen/outs[0],gen/'serialize.txt']
        else:
            line=re.search('cmd: "(.+)"',blocks[n])[1]
            assert line.startswith('$(location) ') and not any(k in line for k in (';','&','|','>','<'))
            def sub(m):
                token=m.group(1)
                if token in outs: return (gen/token).as_posix()
                assert token.startswith('third_party/') and (src/token).exists(),token
                return token
            cmd=[f]+re.sub(r'\$\(location ([^)]+)\)',sub,line[len('$(location) '):]).split()
        subprocess.run([sys.executable,'-I','-B','-X','utf8',*cmd],cwd=src,check=True)
        for fn in outs:assert (gen/fn).is_file()
    print('generated',len(targets),flush=True)
@functools.cache
def closure(n):
    d={n}
    for sub in vals(n,'defaults'):d.update(closure(sub))
    return sorted(d)
@functools.cache
def flags(n):
    defs=sorted({k for x in closure(n) for k in vals(x,'cflags') if k.startswith('-D') and not k.startswith(('-D_LIBCPP_','-D__ANDROID_UNAVAILABLE','-DCR_CLANG_REVISION','-DANGLE_USE_ANDROID_TLS_SLOT','-DANGLE_TEST_ENABLE_SYSTEM_EGL'))})
    return defs
headers=[gen,src,src/'include',src/'src',src/'src/common/base',src/'src/common/third_party/xxhash',src/'src/third_party/volk',root/'zlib/google',ndk/'sources/android/cpufeatures']+[src/q for q in sorted(set(i for n in seen for i in vals(n,'local_include_dirs') if i.startswith('third_party/')))]
options=[opt,'-O2','-fPIC','-ffunction-sections','-fdata-sections','-fvisibility=hidden','-DNDEBUG','-DANDROID','-fstack-protector-strong','-Wno-unknown-warning-option','-Wno-deprecated-declarations','-Wno-macro-redefined','-Wno-invalid-offsetoF','-Wno-undefined-var-template','-fno-strict-aliasing','-fno-ident','-g0','-ffile-prefix-map='+str(root)+'=angle-private']+['-I'+str(p) for p in headers]
def specs():
    files={}
    for n in sorted(seen):
        for path in vals(n,'srcs'):
            assert path not in files and (src/path).exists(),path
            files[path]=n
    files['../zlib/google/compression_utils_portable.cc']='angle_common'
    files['../bridge.cpp']='libGLESv2_angle'
    return files
def actions():
    for name,n in specs().items():
        cpp=not name.endswith('.c')
        exe=tools/('clang++.exe' if cpp else 'clang.exe')
        cc=['-std=c++20','-fvisibility-inlines-hidden','-fno-rtti','-fno-exceptions'] if cpp else ['-std=gnu11']
        cmd=[str(exe),*options,*cc,*flags(n),'-c',name]
        source=src/name
        h=hashlib.sha256(('\n'.join(cmd)+'\n'+sha(source)).encode()).hexdigest()
        oid=hashlib.sha256(name.encode()).hexdigest()[:10]+'-'+Path(name).stem[:45]
        yield name,cmd,h,oid
def compile_one(a):
    name,cmd,h,oid=a
    o=obj/(oid+'.o')
    p=o.with_suffix('.sha')
    log=o.with_suffix('.log')
    if o.exists() and p.exists() and p.read_text()==h and '--force' not in sys.argv: return 'kept'
    with log.open('wb') as f:r=subprocess.run([*cmd,'-o',o],cwd=src,stdout=f,stderr=subprocess.STDOUT)
    if r.returncode:
        print('FAIL',name,log.name,flush=True)
        return 'error'
    put(p,h)
    return 'built'
def build(jobs):
    items=list(actions())
    if '--sample' in sys.argv:
        picks=('angle_version_info.cpp','global_state.cpp','RendererVk.cpp','ContextVk.cpp','spirv_tools.cpp','libGLESv2_autogen.cpp','compression_utils_portable.cc','bridge.cpp','angletypes.cpp','volk.c','assembly_grammar.cpp','GlslangToSpv.cpp','vulkan_android.cpp','DisplayVkAndroid.cpp','ShaderLang.cpp','raw_hash_set.cc')
        items=[a for a in items if a[0].split('/')[-1] in picks]
    print(len(items),'compile units',jobs,'jobs',flush=True)
    counts={'kept':0,'built':0,'error':0}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures={pool.submit(compile_one,a):a for a in items}
        for i,f in enumerate(as_completed(futures),1):
            if f.cancelled():continue
            counts[f.result()]+=1
            if not i%32:print('status',i,counts,flush=True)
            if counts['error']>=14:
                for future in futures:future.cancel()
    print(counts,flush=True)
    if counts['error']: raise SystemExit(1)
def link():
    objs=[obj/(a[-1]+'.o') for a in actions()]
    assert all(x.exists() for x in objs)
    put(root/'link.rsp',''.join('"'+x.as_posix()+'"\n' for x in objs))
    out=root/'libds2angle.so'
    cmd=[tools/'clang++.exe',opt,'-shared','-static-libstdc++','-Wl,-z,defs,-z,max-page-size=16384,-z,relro,-z,now,--gc-sections,--icf=safe,--exclude-libs,ALL,-soname,libds2angle.so,--version-script=exports.map.txt','@link.rsp','-llog','-lnativewindow','-landroid','-lm','-ldl','-lz','-o',out]
    with (root/'link.log').open('wb') as f:r=subprocess.run(cmd,cwd=root,stdout=f,stderr=subprocess.STDOUT)
    if r.returncode:print((root/'link.log').read_text()[:1050]);raise SystemExit(r.returncode)
    subprocess.run([tools/'llvm-strip.exe','--strip-unneeded',out],check=True)
    print('linked',out.name,out.stat().st_size,sha(out))
    put(root/'built.json',json.dumps(dict(lib=out.name,sha256=sha(out),size=out.stat().st_size,objects=len(objs),arch=opt,source=json.loads((root/'origin.json').read_bytes()),inputs={a[0]:a[2] for a in actions()}),indent=2)+'\n')
if __name__=='__main__':
    if '--gen' in sys.argv:generate()
    if '--compile' in sys.argv:build(int(os.getenv('ANGLE_JOBS','3')))
    if '--link' in sys.argv:link()
