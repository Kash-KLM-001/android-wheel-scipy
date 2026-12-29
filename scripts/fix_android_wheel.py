#!/usr/bin/env python3
import os, re, sys, zipfile, hashlib, base64, csv, shutil, subprocess, tempfile
from pathlib import Path

def sha256_record(path: Path) -> str:
    data = path.read_bytes()
    h = hashlib.sha256(data).digest()
    b64 = base64.urlsafe_b64encode(h).rstrip(b'=').decode()
    return f'sha256={b64}', str(len(data))

def main():
    pyver = sys.argv[1]  # e.g. 3.12
    pymaj, pymin = pyver.split('.')
    cp = f'cp{pymaj}{pymin}'
    wheel = sorted(Path('/tmp/wheels').glob('*.whl'))[-1]
    work = Path('/tmp/fixwheel')
    if work.exists(): shutil.rmtree(work)
    work.mkdir()
    with zipfile.ZipFile(wheel) as z: z.extractall(work)

    # retag
    distinfos = list(work.glob('*.dist-info'))
    assert len(distinfos)==1
    dist = distinfos[0]
    namever = dist.name[:-len('.dist-info')]
    pkg, ver = namever.rsplit('-',1)
    newtag = f'{cp}-{cp}-android_24_arm64_v8a'
    # rename dist-info? keep version name but WHEEL tag changes; also wheel filename changes

    # fix .so names and DT_NEEDED
    for so in work.rglob('*.so'):
        old = so.name
        # normalize to cpython-<ver>-aarch64-linux-android.so
        m = re.search(r'\.cpython-(\d+)[^.]*\.so$', old)
        if m:
            new = re.sub(r'\.cpython-(\d+)[^.]*\.so$', f'.cpython-{pymaj}{pymin}-aarch64-linux-android.so', old)
        else:
            m2 = re.search(r'\.cp\d+[^.]*\.so$', old)
            if m2:
                new = re.sub(r'\.cp\d+[^.]*\.so$', f'.cpython-{pymaj}{pymin}-aarch64-linux-android.so', old)
            else:
                new = old
        if new != old:
            so.rename(so.with_name(new))
            so = so.with_name(new)
            print('renamed', old, '->', new)
        # remove termux rpath
        try:
            subprocess.check_call(['patchelf','--remove-rpath', str(so)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        # ensure rpath $ORIGIN (relative)
        rel = os.path.relpath(so.parent, work)
        depth = 0 if rel=='.' else len(rel.split(os.sep))
        # find package root
        # set rpath to $ORIGIN plus $ORIGIN/.. as needed
        if depth == 0:
            rpath='$ORIGIN'
        else:
            ups = '/'.join(['..']*depth)
            rpath=f'$ORIGIN:$ORIGIN/{ups}'
        subprocess.check_call(['patchelf','--set-rpath', rpath, str(so)])
        needed = subprocess.check_output(['patchelf','--print-needed', str(so)], text=True).strip().split()
        libname = f'libpython{pyver}.so'
        # add libpython if missing (for cpython extensions)
        if 'cpython-' in so.name:
            if libname not in needed and f'libpython{pyver}.so.1.0' not in needed:
                # prefer versioned if exists in prefix; but use plain
                try:
                    subprocess.check_call(['patchelf','--add-needed', libname, str(so)])
                    print('added needed', libname, 'to', so.name)
                except Exception as e:
                    print('warn add-needed', e)
        needed2 = subprocess.check_output(['patchelf','--print-needed', str(so)], text=True).strip().split()
        print(so.name, 'NEEDED:', needed2)
        # fail if termux path remains
        out = subprocess.check_output(['readelf','-d', str(so)], text=True, errors='ignore')
        assert 'com.termux' not in out, so

    # update WHEEL
    wheel_file = dist/'WHEEL'
    txt = wheel_file.read_text()
    txt = re.sub(r'^Tag: .*$','Tag: '+newtag, txt, flags=re.M)
    if 'Root-Is-Purelib: true' in txt:
        txt = txt.replace('Root-Is-Purelib: true','Root-Is-Purelib: false')
    wheel_file.write_text(txt)

    # RECORD
    record = dist/'RECORD'
    rows=[]
    for p in sorted(work.rglob('*')):
        if p.is_dir(): continue
        rel = p.relative_to(work).as_posix()
        if rel == f'{dist.name}/RECORD':
            rows.append((rel,'',''))
        else:
            h,sz = sha256_record(p)
            rows.append((rel,h,sz))
    with record.open('w', newline='') as f:
        csv.writer(f).writerows(rows)

    outdir = Path('/tmp/out'); outdir.mkdir(exist_ok=True)
    outname = f'{pkg}-{ver}-{newtag}.whl'
    outpath = outdir/outname
    with zipfile.ZipFile(outpath,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(work.rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(work).as_posix())
    print('FINAL:', outpath)

if __name__=='__main__':
    main()
