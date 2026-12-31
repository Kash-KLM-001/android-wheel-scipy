#!/usr/bin/env python3
import os, re, sys, zipfile, hashlib, base64, csv, shutil, subprocess
from pathlib import Path

def sha256_record(path: Path):
    data = path.read_bytes()
    h = hashlib.sha256(data).digest()
    b64 = base64.urlsafe_b64encode(h).rstrip(b'=').decode()
    return f'sha256={b64}', str(len(data))

def strip_termux_strings(p: Path):
    old = b'/data/data/com.termux/files/usr/lib'
    new = b'/system/lib64/xxxxxxxxxxxxxxxxxxxxx'[:len(old)]
    b = p.read_bytes()
    if old in b:
        p.write_bytes(b.replace(old, new))

def main():
    pyver = sys.argv[1]  # e.g. 3.12
    pymaj, pymin = pyver.split('.')
    cp = f'cp{pymaj}{pymin}'
    wheel = sorted(Path('/tmp/wheels').glob('*.whl'))[-1]
    work = Path('/tmp/fixwheel')
    if work.exists(): shutil.rmtree(work)
    work.mkdir()
    with zipfile.ZipFile(wheel) as z: z.extractall(work)

    distinfos = list(work.glob('*.dist-info'))
    assert len(distinfos) == 1
    dist = distinfos[0]
    namever = dist.name[:-len('.dist-info')]
    pkg, ver = namever.rsplit('-', 1)
    pkgdir = pkg.replace('-', '_')
    newtag = f'{cp}-{cp}-android_24_arm64_v8a'

    # remove any shared libc++ (we static-link libc++)
    for libcxx in work.rglob('libc++_shared.so'):
        print('removing', libcxx)
        libcxx.unlink()

    # bundle Termux openblas + complex-math with all Termux paths stripped
    libsdir = work / f'{pkgdir}.libs'
    libsdir.mkdir(exist_ok=True)
    for name in ['libopenblas.so', 'libandroid-complex-math.so']:
        src = Path('/tmp/android-libs/lib') / name
        if not src.exists():
            continue
        dst = libsdir / name
        shutil.copy2(src, dst)
        strip_termux_strings(dst)
        subprocess.check_call(['patchelf', '--remove-rpath', str(dst)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.check_call(['patchelf', '--set-rpath', '$ORIGIN', str(dst)])
        assert 'com.termux' not in subprocess.check_output(['strings', str(dst)], text=True, errors='ignore')
        print('bundled', dst.name)

    bundled = {p.name for p in libsdir.glob('*.so')}
    for so in sorted(work.rglob('*.so')):
        if so.parent == libsdir or so.name in bundled:
            continue
        old = so.name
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
        subprocess.check_call(['patchelf', '--remove-rpath', str(so)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        rel = os.path.relpath(so.parent, work)
        depth = 0 if rel == '.' else len(rel.split(os.sep))
        ups = '/'.join(['..'] * depth)
        rpath = '$ORIGIN' + (f':$ORIGIN/{ups}/{pkgdir}.libs' if depth else f':$ORIGIN/{pkgdir}.libs')
        subprocess.check_call(['patchelf', '--set-rpath', rpath, str(so)])
        needed = subprocess.check_output(['patchelf', '--print-needed', str(so)], text=True).strip().split()
        add = []
        if 'cpython-' in so.name:
            add.append(f'libpython{pyver}.so.1.0')
        add += sorted(bundled)
        for lib in add:
            if lib not in needed:
                subprocess.check_call(['patchelf', '--add-needed', lib, str(so)])
                print('added needed', lib, 'to', so.name)
        needed2 = subprocess.check_output(['patchelf', '--print-needed', str(so)], text=True).strip().split()
        assert 'libc++_shared.so' not in needed2
        out = subprocess.check_output(['readelf', '-d', str(so)], text=True, errors='ignore')
        assert 'com.termux' not in out, so
        print(so.name, 'NEEDED:', needed2)

    wheel_file = dist / 'WHEEL'
    txt = wheel_file.read_text()
    txt = re.sub(r'^Tag: .*$', 'Tag: ' + newtag, txt, flags=re.M)
    txt = txt.replace('Root-Is-Purelib: true', 'Root-Is-Purelib: false')
    wheel_file.write_text(txt)

    record = dist / 'RECORD'
    rows = []
    for p in sorted(work.rglob('*')):
        if p.is_dir(): continue
        rel = p.relative_to(work).as_posix()
        if rel == f'{dist.name}/RECORD':
            rows.append((rel, '', ''))
        else:
            h, sz = sha256_record(p)
            rows.append((rel, h, sz))
    with record.open('w', newline='') as f:
        csv.writer(f).writerows(rows)

    outdir = Path('/tmp/out'); outdir.mkdir(exist_ok=True)
    outpath = outdir / f'{pkg}-{ver}-{newtag}.whl'
    with zipfile.ZipFile(outpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(work.rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(work).as_posix())
    print('FINAL:', outpath)

if __name__ == '__main__':
    main()
