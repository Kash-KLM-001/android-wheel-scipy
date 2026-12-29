# android-wheel-scipy

Android arm64 (`aarch64`) wheels for **SciPy 1.18.1** built for Pydroid3 / any Android Python IDE (API 24+, Android 7+).

## Wheels

- `scipy-1.18.1-cp312-cp312-android_24_arm64_v8a.whl`
- `scipy-1.18.1-cp313-cp313-android_24_arm64_v8a.whl`
- `scipy-1.18.1-cp314-cp314-android_24_arm64_v8a.whl`

(Only cp312-cp314 because SciPy 1.18.1 requires Python >= 3.12.)

## What’s bundled / stripped

- Built against NDK r27c + Termux `ndk-toolchain-clang-with-flang` (r27c) for Fortran, and Termux OpenBLAS (`libopenblas`) + `libandroid-complex-math`.
- Termux-specific paths (`/data/data/com.termux/...` RUNPATHs) are stripped from bundled native libs; no Termux runtime path dependency intended.
- Fortran runtime is linked/bundled for Android (no separate Termux Fortran runtime required on Pydroid).
- NumPy is a runtime dependency (use `np4android` wheels matching your CPython).

## Install (example, Pydroid/Android)

```sh
pip install --no-deps --platform android_24_arm64_v8a --only-binary=:all: scipy-1.18.1-cp312-cp312-android_24_arm64_v8a.whl
# also install a matching np4android numpy wheel for your Python version
```

## Build

GitHub Actions workflow: `.github/workflows/build.yml` (manual `workflow_dispatch`).

## License

This repo contains build scripts (MIT). SciPy itself is BSD-3-Clause; see `LICENSE.scipy`.
