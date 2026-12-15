#!/usr/bin/env python3
"""The phone app's builds (mobile/, spec d3121706 §9): one script, steps in order, the first failure stops it, and a
build sheet with the versions and sha256 of what it made.

    tools/package/mobile.py android [--release | --e2e] [--out DIR] [--google-services FILE]
                                                              the APK of a test build, or the release AAB signed with
                                                              the upload key (through the hub's secrets); FILE — the
                                                              project's Firebase config, put in for the build only;
                                                              --e2e — the APK the device tests run on (mobile/e2e): the
                                                              release as R8 shrinks it, with a test build's doors
    tools/package/mobile.py android-key                       make the upload key once and put it into the hub's
                                                              secrets (mobile-upload-keystore, mobile-upload-pass)
    tools/package/mobile.py check <aab|apk>                   the release checks alone
    tools/package/mobile.py ios-kit --out KIT [--store]       (a Mac with Xcode) the unsigned debug app for one iPhone,
                                                              with sign.py beside it: the Mac holding an Apple
                                                              Development certificate signs it (ios_sign.py);
                                                              --store — the Release app for the App Store (TestFlight),
                                                              signed there with Apple Distribution into an .ipa
    tools/package/mobile.py ios-finish KIT [--signed DIR]     (a Mac) what came back (KIT/signed): the same app but
                                                              for what a signature adds, the team's group, the profiles

Tools: Node 24 (`npm`), JDK 21 and the Android SDK — HUB_MOBILE_NODE, JAVA_HOME, ANDROID_HOME, or ~/.cache/hub-mobile.
A release build comes only from a clean tree; nothing of a test build (the debug door for pushes, WebView debugging)
may be in it, and only the permissions listed here — anything else is a refusal, not a warning. The upload key never
shows: `hub secret exec` gives it to this script's own `sign` step in its environment, the keystore lives in a 0600
file only while jarsigner runs. Google keeps the app's signing key (Play App Signing); a lost upload key is reset
through Play's support."""
import argparse
import base64
import hashlib
import json
import os
import plistlib
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MOBILE = os.path.join(ROOT, "mobile")
ANDROID = os.path.join(MOBILE, "android")
TOOLS = os.path.join(os.path.expanduser("~"), ".cache", "hub-mobile")
KEYSTORE_SECRET = "mobile-upload-keystore"
PASS_SECRET = "mobile-upload-pass"
ALIAS = "upload"
# what the release may ask of the phone: the network, the voice, the camera (its QR scanner and photos), notifications;
# the rest come from the libraries and are checked by name too
PERMISSIONS = {
    "android.permission.INTERNET", "android.permission.RECORD_AUDIO", "android.permission.MODIFY_AUDIO_SETTINGS",
    "android.permission.CAMERA", "android.permission.POST_NOTIFICATIONS", "android.permission.ACCESS_NETWORK_STATE",
    "android.permission.WAKE_LOCK", "com.google.android.c2dm.permission.RECEIVE",
    "android.permission.ACCESS_LOCAL_NETWORK",   # the direct way to the hub at home
    "com.icons8.hub.mobile.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION",
}
SIZE_BUDGET = 40 * 1024 * 1024   # bytes of the AAB; more is a question to ask before a store sees it
# The hosts of the hub-connect servers whose pairing QR (https://<host>/pair#…) the phone's camera hands to this app
# (iOS Associated Domains, Android App Links): the build's, not the code's — `--link-hosts` or HUB_MOBILE_LINK_HOSTS,
# comma-separated, at most two (prod and stage). None — the app still pairs from its own scanner.
LINK_HOST = re.compile(r"(?=.{1,200}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")


def link_hosts(given):
    hosts = [h.strip().lower() for h in (given or os.environ.get("HUB_MOBILE_LINK_HOSTS") or "").split(",") if h.strip()]
    bad = [h for h in hosts if not LINK_HOST.fullmatch(h)]
    if bad or len(hosts) > 2:
        raise Refused(f"--link-hosts: one or two host names, not {hosts}")
    if not hosts:
        print("mobile.py: no --link-hosts — the phone's camera will not open a hub's pairing QR in this build "
              "(its own scanner does)", file=sys.stderr)
    return hosts


class Refused(Exception):
    pass


def tools_env():
    env = dict(os.environ)
    node = os.environ.get("HUB_MOBILE_NODE") or os.path.join(TOOLS, "node", "bin")
    env.setdefault("JAVA_HOME", os.path.join(TOOLS, "jdk"))
    env.setdefault("ANDROID_HOME", os.path.join(TOOLS, "android-sdk"))
    env["PATH"] = os.pathsep.join([node, os.path.join(env["JAVA_HOME"], "bin"), env["PATH"]])
    return env


def run(cmd, cwd, env, quiet=False):
    print(f"$ {' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=quiet, text=True)
    if r.returncode != 0:
        raise Refused(f"{cmd[0]} failed ({r.returncode})" + (f": {(r.stdout + r.stderr)[-2000:]}" if quiet else ""))
    return r.stdout if quiet else ""


def out(cmd, cwd=ROOT, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=True).stdout.strip()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def versions(env):
    def v(cmd):
        try:
            return out(cmd, env=env).splitlines()[0]
        except (OSError, subprocess.CalledProcessError, IndexError):
            return None
    pkg = json.load(open(os.path.join(MOBILE, "package.json")))
    lock = json.load(open(os.path.join(MOBILE, "package-lock.json")))
    cap = lock.get("packages", {}).get("node_modules/@capacitor/android", {}).get("version")
    return {"app": pkg["version"], "capacitor": cap, "node": v(["node", "--version"]), "javac": v(["javac", "-version"]),
            "compile_sdk": re.search(r"compileSdkVersion = (\d+)",
                                     open(os.path.join(ANDROID, "variables.gradle")).read()).group(1)}


def clean_tree():
    return out(["git", "status", "--porcelain", "--untracked-files=no"]) == ""


def version_code():
    """Grows with every build of the history: the commits up to this one. HUB_MOBILE_BUILD gives it when the tree is a
    copy with a history of its own (a Mac's scratch repository): the count of the core's history it was copied from."""
    given = os.environ.get("HUB_MOBILE_BUILD", "")
    if given:
        if not given.isdigit() or not 0 < int(given) < 2 ** 31:
            raise Refused(f"HUB_MOBILE_BUILD {given!r}: a whole number above zero")
        return int(given)
    return int(out(["git", "rev-list", "--count", "HEAD"]))


def android(args):
    if args.release and args.e2e:
        raise Refused("--release or --e2e, not both: the e2e build has a test build's doors")
    env = tools_env()
    if args.release and not clean_tree():
        raise Refused("a release build only from a clean tree (git status shows changes)")
    run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], MOBILE, env)
    run(["npm", "run", "-s", "texts"], MOBILE, env)
    run(["npx", "cap", "sync", "android"], MOBILE, env)
    # FCM: the project's Firebase config is put in for this build only (not in git); without it the app has no pushes
    gs = os.path.join(ANDROID, "app", "google-services.json")
    if args.google_services:
        shutil.copyfile(args.google_services, gs)
        os.chmod(gs, 0o600)
    elif os.path.exists(gs):
        os.remove(gs)   # a leftover of an earlier build does not slip into this one
    if args.release and not args.google_services:
        raise Refused("a release without --google-services would have no pushes")
    with open(os.path.join(ANDROID, "local.properties"), "w") as f:
        f.write(f"sdk.dir={env['ANDROID_HOME']}\n")
    pkg = json.load(open(os.path.join(MOBILE, "package.json")))
    props = [f"-PhubVersionName={pkg['version']}", f"-PhubVersionCode={version_code()}"]
    hosts = link_hosts(args.link_hosts)
    if args.release and not hosts:
        raise Refused("a release without --link-hosts: the camera would not open a hub's pairing QR in the app")
    if hosts:
        props.append(f"-PhubLinkHosts={','.join(hosts)}")
    # the e2e build type (build.gradle): initWith release, so what R8 removes or renames breaks a device test
    kind = "release" if args.release else "e2e" if args.e2e else "debug"
    task = {"release": "bundleRelease", "e2e": "assembleE2e", "debug": "assembleDebug"}[kind]
    run(["./gradlew", "--no-daemon", "-q", task, "testDebugUnitTest", *props], ANDROID, env)
    os.makedirs(args.out, exist_ok=True)
    if args.release:
        built = os.path.join(ANDROID, "app", "build", "outputs", "bundle", "release", "app-release.aab")
        target = os.path.join(args.out, f"hub-{pkg['version']}-{version_code()}.aab")
        shutil.copyfile(built, target)
        sign_via_secrets(target)
        check(target)
    else:
        built = os.path.join(ANDROID, "app", "build", "outputs", "apk", kind, f"app-{kind}.apk")
        target = os.path.join(args.out, f"hub-{pkg['version']}-{version_code()}-{'e2e' if args.e2e else 'test'}.apk")
        shutil.copyfile(built, target)
    sheet = {"made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "core": out(["git", "rev-parse", "HEAD"]),
             "clean": clean_tree(), "kind": {"release": "release", "e2e": "e2e", "debug": "test"}[kind],
             "version_code": version_code(),
             "versions": versions(env), "link_hosts": hosts, "file": os.path.basename(target),
             "bytes": os.path.getsize(target),
             "sha256": sha256(target)}
    with open(target + ".json", "w") as f:
        json.dump(sheet, f, indent=1)
        f.write("\n")
    print(json.dumps(sheet, indent=1))


def sign_via_secrets(aab):
    """The upload key through the hub's secrets: this script's own `sign` step gets them in its environment."""
    r = subprocess.run(["hub", "secret", "exec", "--env", f"HUB_UPLOAD_KEYSTORE={KEYSTORE_SECRET}",
                        "--env", f"HUB_UPLOAD_PASS={PASS_SECRET}", "--", sys.executable, os.path.abspath(__file__),
                        "sign", aab], env=tools_env())
    if r.returncode != 0:
        raise Refused(f"signing failed ({r.returncode}): is the upload key in the hub's secrets? "
                      f"(tools/package/mobile.py android-key makes it once)")


def sign(aab):
    keystore = os.environ.get("HUB_UPLOAD_KEYSTORE")
    if not keystore or not os.environ.get("HUB_UPLOAD_PASS"):
        raise Refused("no upload key in the environment: run through `hub secret exec` (mobile.py android --release)")
    env = tools_env()
    with tempfile.TemporaryDirectory() as d:
        ks = os.path.join(d, "upload.p12")
        fd = os.open(ks, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(base64.b64decode(keystore))
        run(["jarsigner", "-keystore", ks, "-storetype", "PKCS12", "-storepass:env", "HUB_UPLOAD_PASS",
             "-sigalg", "SHA256withRSA", "-digestalg", "SHA-256", aab, ALIAS], ROOT, env, quiet=True)
    # the upload certificate is self-signed by design (Play pins it, no CA): -strict would refuse that, so the check is
    # that every entry is signed and verifies
    said = run(["jarsigner", "-verify", aab], ROOT, env, quiet=True)
    if "jar verified." not in said or "unsigned" in said:
        raise Refused("the signature does not verify")


def android_key():
    """The upload key, made once on this machine: RSA 2048 (Play's floor; a secret of the hub is one line of at most 4096
    characters, and a 4096-bit keystore in base64 does not fit), 30 years; straight into the hub's secrets."""
    env = tools_env()
    password = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory() as d:
        ks = os.path.join(d, "upload.p12")
        run(["keytool", "-genkeypair", "-alias", ALIAS, "-keyalg", "RSA", "-keysize", "2048", "-validity", "10950",
             "-storetype", "PKCS12", "-keystore", ks, "-storepass:env", "PW", "-dname", "CN=Hub upload key"],
            ROOT, {**env, "PW": password}, quiet=True)
        cert = os.path.join(ROOT, "dist", "mobile", "upload-cert.pem")
        os.makedirs(os.path.dirname(cert), exist_ok=True)
        run(["keytool", "-exportcert", "-rfc", "-alias", ALIAS, "-keystore", ks, "-storepass:env", "PW", "-file", cert],
            ROOT, {**env, "PW": password}, quiet=True)
        blob = base64.b64encode(open(ks, "rb").read()).decode()
        for name, value, note in ((KEYSTORE_SECRET, blob, "the phone app's Play upload key (PKCS12, base64)"),
                                  (PASS_SECRET, password, "the password of mobile-upload-keystore")):
            r = subprocess.run(["hub", "secret", "add", name, "--from-file", "-", "--commands", "--note", note],
                               input=value, text=True, capture_output=True)
            if r.returncode != 0:
                raise Refused(f"hub secret add {name}: {r.stdout}{r.stderr}")
    print(f"the upload key is in the hub's secrets ({KEYSTORE_SECRET}, {PASS_SECRET}); its certificate for Play: {cert}")


MERGED = os.path.join(ANDROID, "app", "build", "intermediates", "merged_manifests", "release",
                      "processReleaseManifest", "AndroidManifest.xml")


def merged_manifest():
    """The release's final merged manifest as Gradle wrote it for the bundle (plain XML: what the AAB carries)."""
    if not os.path.exists(MERGED):
        raise Refused("no merged release manifest: build with `android --release` first")
    return open(MERGED).read()


def check(path, manifest=None):
    """The release checks: no test door, not debuggable, only the listed permissions, within the size budget."""
    import xml.etree.ElementTree as ET
    text = manifest if manifest is not None else merged_manifest()
    ns = "{http://schemas.android.com/apk/res/android}"
    tree = ET.fromstring(text)
    found = {e.get(ns + "name") for e in tree.iter("uses-permission")}
    extra = sorted(p for p in found if p not in PERMISSIONS)
    problems = []
    if "PushTestReceiver" in text or "TEST_PUSH" in text:
        problems.append("the debug door for test pushes is in the release")
    app = tree.find("application")
    if app is not None and app.get(ns + "debuggable") == "true":
        problems.append("the release is debuggable")
    if extra:
        problems.append("permissions beyond the list: " + ", ".join(extra))
    size = os.path.getsize(path)
    if size > SIZE_BUDGET:
        problems.append(f"{size} bytes, over the budget of {SIZE_BUDGET}")
    if problems:
        raise Refused("; ".join(problems))
    print(f"release checks: OK ({size} bytes, {len(found)} permissions)")


IOS = os.path.join(MOBILE, "ios", "App")
KIT_TEAM = "KIT_TEAM"   # the team's prefix, written in by sign.py from the profiles
IOS_GROUP = f"{KIT_TEAM}.com.icons8.hub.mobile.shared"
# what the debug app for one iPhone asks: the keychain the app shares with its push extension, development pushes
IOS_BUNDLES = {
    "app": {"id": "com.icons8.hub.mobile", "path": "",
            "entitlements": {"aps-environment": "development", "keychain-access-groups": [IOS_GROUP]}},
    "push": {"id": "com.icons8.hub.mobile.push", "path": "PlugIns/HubPush.appex",
             "entitlements": {"keychain-access-groups": [IOS_GROUP]}},
}


def ios_bundles(hosts, store=False):
    """IOS_BUNDLES with the app's Associated Domains: iOS gives the app a hub's pairing QR of these hosts (a profile
    without the capability is refused by sign.py, naming it); a store build's pushes are production's"""
    out = json.loads(json.dumps(IOS_BUNDLES))
    if store:
        out["app"]["entitlements"]["aps-environment"] = "production"
    if hosts:
        out["app"]["entitlements"]["com.apple.developer.associated-domains"] = [f"applinks:{h}" for h in hosts]
    return out


# what a signature adds to a bundle: these differ between the kit's app and the signed one, nothing else does
SIGNATURE_PARTS = ("_CodeSignature/CodeResources", "embedded.mobileprovision")


def tree(root):
    """{relative path: sha256} of every file under root (links by their target's name)."""
    found = {}
    for d, _, files in os.walk(root):
        for n in files:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, root)
            found[rel] = "link:" + os.readlink(p) if os.path.islink(p) else sha256(p)
    return found


def plain(info):
    """A plist as JSON keeps it (dates and data as text): what the receipt holds and finish compares."""
    return json.loads(json.dumps(info, default=str))


def macho(path):
    with open(path, "rb") as f:
        return f.read(4) in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")


def code_sha(path):
    """A thin 64-bit Mach-O's sha256 of what a signature leaves alone: every segment's bytes from its first section
    (the header and its load commands go: a signature adds its own command there, and a build with no signing at all
    has none, so the padding after them is 16 bytes shorter), and __LINKEDIT without the signature at its end and the
    zeros the signer aligns it with. The same program unsigned, signed by the linker or by the team — the same
    digest; another program — another."""
    import struct
    data = open(path, "rb").read()
    if data[:4] != b"\xcf\xfa\xed\xfe":
        raise Refused(f"{path}: not a thin 64-bit Mach-O")
    ncmds, sizeofcmds = struct.unpack_from("<II", data, 16)
    at, segments, sig = 32, [], None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, at)
        if cmd == 0x19:   # LC_SEGMENT_64, its section_64 entries after it (80 bytes each, the file offset at 48)
            name = data[at + 8:at + 24].rstrip(b"\0")
            fileoff, filesize = struct.unpack_from("<QQ", data, at + 40)
            nsects = struct.unpack_from("<I", data, at + 64)[0]
            offs = [o for o in (struct.unpack_from("<I", data, at + 72 + 80 * i + 48)[0] for i in range(nsects)) if o]
            segments.append((fileoff, filesize, name, min(offs) if offs else None))
        elif cmd == 0x1d:   # LC_CODE_SIGNATURE
            sig = struct.unpack_from("<I", data, at + 8)[0]
        at += size
    h = hashlib.sha256()
    for fileoff, filesize, name, first in sorted(segments):
        start, end = max(fileoff, first or 0, 32 + sizeofcmds), fileoff + filesize
        part = data[start:end] if end > start else b""
        if name == b"__LINKEDIT":
            part = data[start:min(end, sig) if sig is not None else end].rstrip(b"\0")
        h.update(name + b"\0" + part)
    return h.hexdigest()


def ios_kit(args):
    """The unsigned debug app (--store: the Release one; Xcode's iphoneos build, no signing) zipped by ditto, kit.json naming it and the
    entitlements of each bundle, sign.py beside them; the receipt (every file of the app) at <kit>.receipt.json."""
    store = bool(getattr(args, "store", False))
    hosts = link_hosts(args.link_hosts)
    if store and not hosts:
        raise Refused("a store build without --link-hosts: the camera would not open a hub's pairing QR in the app")
    if store and not clean_tree():
        raise Refused("a store build only from a clean tree (git status shows changes)")
    bundles = ios_bundles(hosts, store)
    config = "Release" if store else "Debug"
    pkg = json.load(open(os.path.join(MOBILE, "package.json")))
    env = tools_env()
    run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], MOBILE, env)
    run(["npm", "run", "-s", "texts"], MOBILE, env)
    run(["npx", "cap", "sync", "ios"], MOBILE, env)
    dd = tempfile.mkdtemp(prefix="hub-ios-kit-")
    run(["xcodebuild", "-project", "App.xcodeproj", "-scheme", "App", "-sdk", "iphoneos", "-configuration", config,
         "-destination", "generic/platform=iOS", "-derivedDataPath", dd, "CODE_SIGNING_ALLOWED=NO",
         # one program per bundle: a debug build's stub with App.debug.dylib and __preview.dylib beside it is Xcode's
         # own signing's to sign — signed outside, a dylib left with the linker's signature is refused by the phone
         # (another team than the app's) and the app dies at its start
         "ENABLE_DEBUG_DYLIB=NO", f"HUB_KEYCHAIN_GROUP={IOS_GROUP}",
         # the store wants every upload's build number higher than the last: the commits up to this one, as Android's
         f"CURRENT_PROJECT_VERSION={version_code()}", f"MARKETING_VERSION={pkg['version']}", "build"], IOS, env, quiet=True)
    app = os.path.join(dd, "Build", "Products", f"{config}-iphoneos", "App.app")
    loose = [os.path.relpath(os.path.join(d, n), app) for d, _, fs in os.walk(app) for n in fs
             if n.endswith(".dylib") and "/Frameworks/" not in "/" + os.path.relpath(d, app) + "/"]
    if loose:
        raise Refused(f"dylibs beside the programs: {loose}")
    for b in bundles.values():
        info = plistlib.load(open(os.path.join(app, b["path"], "Info.plist"), "rb"))
        if info.get("CFBundleIdentifier") != b["id"] or info.get("HubKeychainGroup") != IOS_GROUP:
            raise Refused(f"{b['path'] or 'App.app'}: {info.get('CFBundleIdentifier')}, {info.get('HubKeychainGroup')}")
    kit = os.path.abspath(args.out)
    os.makedirs(kit, exist_ok=True)
    z = os.path.join(kit, "Hub.zip")
    run(["ditto", "-c", "-k", "--keepParent", app, z], kit, env)
    sheet = {"made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "core": out(["git", "rev-parse", "HEAD"]),
             "version": pkg["version"], "build": version_code(), "configuration": config, "store": store,
             "app": {"name": "App.app", "zip": "Hub.zip", "size": os.path.getsize(z), "sha256": sha256(z)},
             "bundles": bundles}
    raw = json.dumps(sheet, indent=1).encode() + b"\n"
    with open(os.path.join(kit, "kit.json"), "wb") as f:
        f.write(raw)
    shutil.copyfile(os.path.join(ROOT, "tools", "package", "ios_sign.py"), os.path.join(kit, "sign.py"))
    files = tree(app)
    receipt = {"kit_json": hashlib.sha256(raw).hexdigest(), "files": files,
               "info": {os.path.join(b["path"], "Info.plist"): plain(plistlib.load(
                   open(os.path.join(app, b["path"], "Info.plist"), "rb"))) for b in bundles.values()},
               "unsigned": {rel: code_sha(os.path.join(app, rel)) for rel in files
                            if not files[rel].startswith("link:") and macho(os.path.join(app, rel))}}
    with open(kit + ".receipt.json", "w") as f:
        json.dump(receipt, f, indent=1)
    for d, dirs, fs in os.walk(kit):   # the Mac's other account reads it (a launchd job's umask is 077)
        for n in dirs + fs:
            os.chmod(os.path.join(d, n), 0o755 if n in dirs or n == "sign.py" else 0o644)
    os.chmod(kit, 0o755)
    os.chmod(kit + ".receipt.json", 0o644)
    shutil.rmtree(dd, ignore_errors=True)
    print(json.dumps(sheet, indent=1))


def ios_finish(kit, signed_dir=None):
    """The signed app against the receipt of the kit that stayed here: every file the same but what a signature adds,
    Mach-O the same without their signatures, the team's group in both Info.plists, the kit's entitlements of the team.
    signed_dir — where the signer put signed/ back (it signs a copy of the kit in its own account)."""
    signed_dir = signed_dir or os.path.join(kit, "signed")
    kit = os.path.abspath(kit)
    receipt = json.load(open(kit + ".receipt.json"))
    raw = open(os.path.join(kit, "kit.json"), "rb").read()
    if hashlib.sha256(raw).hexdigest() != receipt["kit_json"]:
        raise Refused("kit.json is not the one this kit was made with")
    sheet = json.loads(raw)
    signed = json.load(open(os.path.join(signed_dir, "signed.json")))
    z = os.path.join(signed_dir, signed["zip"])
    if sha256(z) != signed["sha256"]:
        raise Refused(f"{z} is not the zip signed.json names")
    team = signed["team"]
    if not re.fullmatch(r"[A-Z0-9]{10}", team):
        raise Refused(f"team {team!r}")
    work = tempfile.mkdtemp(prefix="hub-ios-finish-")
    subprocess.run(["ditto", "-x", "-k", z, work], check=True)
    app = os.path.join(work, sheet["app"]["name"])
    kit_zip = os.path.join(kit, sheet["app"]["zip"])   # the unsigned app, as kit.json (held by the receipt) names it
    if sha256(kit_zip) != sheet["app"]["sha256"]:
        raise Refused(f"{kit_zip} is not the zip kit.json names")
    os.makedirs(os.path.join(work, "kit"))
    subprocess.run(["ditto", "-x", "-k", kit_zip, os.path.join(work, "kit")], check=True)
    unsigned = os.path.join(work, "kit", sheet["app"]["name"])
    got = tree(app)
    problems = []
    inner = {b["path"] for b in sheet["bundles"].values()}
    allowed_new = {os.path.join(p, s) if p else s for p in inner for s in SIGNATURE_PARTS}
    for rel in sorted(set(got) | set(receipt["files"])):
        if rel in allowed_new or "/_CodeSignature/" in "/" + rel:
            continue
        if rel not in got or rel not in receipt["files"]:
            problems.append(f"{rel}: {'gone' if rel not in got else 'new'}")
        elif rel in receipt["unsigned"]:   # the program of the kit's own zip (kit.json holds its sha256)
            if code_sha(os.path.join(app, rel)) != code_sha(os.path.join(unsigned, rel)):
                problems.append(f"{rel}: another program")
        elif rel in receipt["info"]:
            a = plain(plistlib.load(open(os.path.join(app, rel), "rb")))
            if sheet.get("store") and a.get("TFInternalTestingOnly") is True:
                # Xcode's export "for TestFlight internal testing only" marks the app so: the store's own flag, it
                # keeps the build from external testers and App Review
                a.pop("TFInternalTestingOnly")
            if a != dict(receipt["info"][rel], HubKeychainGroup=IOS_GROUP.replace(KIT_TEAM, team)):
                problems.append(f"{rel}: more than the team's group changed")
        elif got[rel] != receipt["files"][rel]:
            problems.append(f"{rel}: changed")
    for b in sheet["bundles"].values():
        path = os.path.join(app, b["path"])
        r = subprocess.run(["codesign", "-d", "--entitlements", "-", "--xml", path], capture_output=True)
        ent = plistlib.loads(r.stdout) if r.stdout.strip() else {}
        want = json.loads(json.dumps(b["entitlements"]).replace(KIT_TEAM, team))
        want.update({"application-identifier": f"{team}.{b['id']}", "com.apple.developer.team-identifier": team,
                     "get-task-allow": not sheet.get("store")})
        if sheet.get("store") and ent.get("beta-reports-active") is True:   # an App Store profile's TestFlight flag
            want["beta-reports-active"] = True
        if ent != want:
            problems.append(f"{b['path'] or 'App.app'}: entitlements {ent}")
        d = subprocess.run(["codesign", "-dv", path], capture_output=True, text=True).stderr
        if f"TeamIdentifier={team}" not in d:
            problems.append(f"{b['path'] or 'App.app'}: signed by another team")
    for rel in receipt["unsigned"]:   # every program by the team: --verify takes an ad hoc dylib for a good one
        d = subprocess.run(["codesign", "-dv", os.path.join(app, rel)], capture_output=True, text=True).stderr
        if f"TeamIdentifier={team}" not in d:
            problems.append(f"{rel}: not signed by the team")
    v = subprocess.run(["codesign", "--verify", "--deep", "--strict", app], capture_output=True, text=True)
    if v.returncode != 0:
        problems.append("codesign --verify: " + v.stderr.strip()[-300:])
    if sheet.get("store"):   # the .ipa that goes to the store: the very app checked above, file for file
        ipa = signed.get("ipa") or {}
        name = str(ipa.get("name", ""))
        path = os.path.join(signed_dir, name)
        if not re.fullmatch(r"[\w.-]+\.ipa", name) or not os.path.isfile(path) or sha256(path) != ipa.get("sha256"):
            problems.append("no .ipa as signed.json names it")
        else:
            os.makedirs(os.path.join(work, "ipa"))
            if subprocess.run(["ditto", "-x", "-k", path, os.path.join(work, "ipa")], capture_output=True).returncode:
                problems.append(f"{name} does not unpack")
            elif tree(os.path.join(work, "ipa", "Payload", sheet["app"]["name"])) != got:
                problems.append("the .ipa holds another app than the signed zip")
    shutil.rmtree(work, ignore_errors=True)
    if problems:
        raise Refused("; ".join(problems[:20]))
    print(f"ios-finish: OK ({len(got)} files, team {team}, certificate {signed['identity']})")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("android")
    a.add_argument("--release", action="store_true")
    a.add_argument("--e2e", action="store_true", help="the APK the device tests run on: the release as R8 shrinks it, "
                   "with a test build's doors (mobile/e2e)")
    a.add_argument("--out", default=os.path.join(ROOT, "dist", "mobile"))
    a.add_argument("--google-services", help="the Firebase config of the project (google-services.json): FCM pushes")
    a.add_argument("--link-hosts", help="the hub-connect servers' hosts whose pairing QR opens this app (h1,h2)")
    sub.add_parser("android-key")
    s = sub.add_parser("sign")
    s.add_argument("path")
    c = sub.add_parser("check")
    c.add_argument("path")
    k = sub.add_parser("ios-kit")
    k.add_argument("--out", required=True)
    k.add_argument("--link-hosts", help="the hub-connect servers' hosts whose pairing QR opens this app (h1,h2)")
    k.add_argument("--store", action="store_true", help="the App Store's build (Release, production pushes) for "
                   "TestFlight: sign.py --store signs it with Apple Distribution and makes the .ipa")
    f = sub.add_parser("ios-finish")
    f.add_argument("kit")
    f.add_argument("--signed")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "android":
            android(args)
        elif args.cmd == "ios-kit":
            ios_kit(args)
        elif args.cmd == "ios-finish":
            ios_finish(args.kit, args.signed)
        elif args.cmd == "android-key":
            android_key()
        elif args.cmd == "sign":
            sign(args.path)
        else:
            check(args.path)
    except Refused as e:
        print(f"mobile.py: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
