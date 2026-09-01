#!/usr/bin/env python3
"""
Patch IPA for MITM - inject SSLKillSwitch2.dylib to disable SSL pinning
Works on Windows without otool/insert_dylib using LIEF
Usage: python patch_mitm.py input.ipa output.ipa [--dylib path/to/SSLKillSwitch2.dylib]
"""
import argparse
import pathlib
import shutil
import zipfile
import tempfile
import sys

def patch_binary_lief(binary_path: pathlib.Path, dylib_load_path: str):
    import lief
    binary = lief.parse(str(binary_path))
    if binary is None:
        print(f"[!] LIEF failed to parse {binary_path}")
        return False
    # check already injected
    for lib in binary.libraries:
        if "SSLKillSwitch" in str(lib.name) or "SSLBypass" in str(lib.name):
            print(f"[+] Already injected in {binary_path.name}: {lib.name}")
            return True
    # Add library as WEAK to avoid crash if missing
    # lief 0.16+ uses add_library with weak flag
    try:
        # Try weak add
        binary.add_library(dylib_load_path, weak=True)
        print(f"[+] Added WEAK load {dylib_load_path} to {binary_path.name}")
    except TypeError:
        # older API without weak param
        binary.add_library(dylib_load_path)
        print(f"[+] Added load {dylib_load_path} to {binary_path.name}")
    except Exception as e:
        print(f"[!] add_library failed: {e}")
        # fallback: try with DylibCommand
        try:
            cmd = lief.MachO.DylibCommand.create(dylib_load_path)
            binary.add(cmd)
            print(f"[+] Fallback add {dylib_load_path}")
        except Exception as e2:
            print(f"[!] Fallback also failed: {e2}")
            return False
    binary.write(str(binary_path))
    print(f"[+] Wrote patched binary {binary_path} ({binary_path.stat().st_size} bytes)")
    return True

def patch_ipa(input_ipa: pathlib.Path, output_ipa: pathlib.Path, dylib_src: pathlib.Path):
    input_ipa = pathlib.Path(input_ipa)
    output_ipa = pathlib.Path(output_ipa)
    dylib_src = pathlib.Path(dylib_src)
    if not input_ipa.exists():
        print(f"[!] Input IPA not found: {input_ipa}")
        sys.exit(1)
    if not dylib_src.exists():
        print(f"[!] Dylib not found: {dylib_src}")
        sys.exit(1)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = pathlib.Path(tmpdir)
        extract_dir = tmp / "extract"
        extract_dir.mkdir()
        print(f"[*] Extracting {input_ipa} ...")
        with zipfile.ZipFile(input_ipa, 'r') as z:
            z.extractall(extract_dir)

        payload = extract_dir / "Payload"
        if not payload.exists():
            print("[!] Payload not found")
            sys.exit(1)
        app_dirs = list(payload.glob("*.app"))
        if not app_dirs:
            print("[!] No .app found in Payload")
            sys.exit(1)
        app_dir = app_dirs[0]
        print(f"[*] Found app: {app_dir.name}")

        frameworks = app_dir / "Frameworks"
        frameworks.mkdir(exist_ok=True)

        # Copy dylib to Frameworks
        dest_dylib = frameworks / "SSLKillSwitch2.dylib"
        # Also copy as SSLBypass for generic name
        shutil.copy2(dylib_src, dest_dylib)
        print(f"[*] Copied dylib to {dest_dylib} ({dest_dylib.stat().st_size} bytes)")

        # Ensure we also keep a copy at root Frameworks for @rpath resolution
        # @rpath = @executable_path/Frameworks, so @rpath/SSLKillSwitch2.dylib == Frameworks/SSLKillSwitch2.dylib

        # Patch main executable
        info_plist = app_dir / "Info.plist"
        # Find executable name from Info.plist or assume first binary
        exe_name = None
        try:
            import plistlib
            with open(info_plist, 'rb') as f:
                pl = plistlib.load(f)
                exe_name = pl.get("CFBundleExecutable")
        except Exception as e:
            print(f"[!] Could not read Info.plist: {e}")
        if exe_name:
            exe_path = app_dir / exe_name
            if exe_path.exists():
                print(f"[*] Patching main executable: {exe_path}")
                patch_binary_lief(exe_path, "@rpath/SSLKillSwitch2.dylib")
            else:
                print(f"[!] Executable {exe_name} not found at {exe_path}")
        else:
            # fallback: largest file without extension?
            candidates = [p for p in app_dir.iterdir() if p.is_file() and not p.suffix]
            for c in candidates:
                print(f"[*] Trying candidate {c.name}")
                patch_binary_lief(c, "@rpath/SSLKillSwitch2.dylib")

        # Optional: patch MusicallyCore framework binary too (some pinning is there)
        # This ensures hooks apply even if core is loaded via dlopen
        mus_core = frameworks / "MusicallyCore.framework" / "MusicallyCore"
        if mus_core.exists():
            print(f"[*] Also patching MusicallyCore binary for extra coverage")
            # MusicallyCore is huge (560MB) - parsing with LIEF may be heavy
            # Only do if you want double injection; skip by default to avoid long processing
            # patch_binary_lief(mus_core, "@rpath/SSLKillSwitch2.dylib")
            print(f"[*] Skipped patching MusicallyCore (leave main exe hook which loads dylib at startup)")
        
        # Remove CodeSignature for resigning (isideload will resign anyway, but clean)
        code_sig = app_dir / "_CodeSignature"
        if code_sig.exists():
            shutil.rmtree(code_sig)
            print("[*] Removed _CodeSignature (will be re-signed by g-injector)")

        # Repackage
        print(f"[*] Repackaging to {output_ipa} ...")
        output_ipa.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_ipa, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for file in extract_dir.rglob("*"):
                if file.is_file():
                    arc = file.relative_to(extract_dir)
                    # store with correct zip path
                    z.write(file, arc.as_posix())
        print(f"[+] Patched IPA created: {output_ipa} ({output_ipa.stat().st_size / 1024 / 1024:.1f} MB)")

def main():
    parser = argparse.ArgumentParser(description="Patch TikTok IPA for MITM (SSL pinning bypass)")
    parser.add_argument("input", help="Chemin vers l'IPA original")
    parser.add_argument("output", help="Chemin vers l'IPA patché")
    parser.add_argument("--dylib", default=None, help="Chemin vers SSLKillSwitch2.dylib")
    args = parser.parse_args()
    dylib = pathlib.Path(args.dylib) if args.dylib else pathlib.Path(__file__).parent.parent / "mitm" / "SSLKillSwitch2.dylib"
    # also try adjacent
    if not dylib.exists():
        alt = pathlib.Path(__file__).parent / "SSLKillSwitch2.dylib"
        if alt.exists():
            dylib = alt
    patch_ipa(pathlib.Path(args.input), pathlib.Path(args.output), dylib)

if __name__ == "__main__":
    main()
