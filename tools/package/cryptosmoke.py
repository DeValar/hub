"""The smoke run of a cryptography wheel the release builds from source (build.py, "build" of a wheel part: mac-x64),
in the environment's own Python — on an arm Mac under Rosetta. More than an import: the answers the upstream wheel of
the same version gives on another platform (AES-GCM, ChaCha20-Poly1305, an HPKE box it sealed — opened here), the
RFC vectors of what the hub calls (X25519, Ed25519, HKDF, scrypt), forgeries refused, and the bus's own self-check
(core/bus.py) — a miscompiled build fails here, not on a person's Intel Mac.

  python -I cryptosmoke.py <repo> <version> <openssl version> <machine>   → "smoke ok: …", exit 0; or the failed
                                                                           check, exit 1

The stdlib and the library under test only; <repo> — where core/bus.py is (the tree of the build)."""
import platform
import sys

# made by the upstream cryptography 50.0.2 wheel (OpenSSL 4.0.3) on Linux x86_64: key bytes 0..31, nonce 0..11,
# aad "hub", text "agents hub smoke"; the HPKE box (X25519, HKDF-SHA256, ChaCha20-Poly1305, info "smoke") is sealed for
# the private key of bytes 100..131
KNOWN = {
    "aesgcm": "2665b375b196e273f823b7f8dc861308ce50f9fc9043ce95cb7d2c66f5d124f3",
    "chacha": "e89c6d6e5d648528c2e11f80f57265066af727aba05808eb385f10bae8a382cd",
    "hpke": "cc6f52c59691acd7f9a8b97b942d10767e1ce09dd5f279f04af05d78fd1c24737ee149bfd0aef6ead885284af8227415aa344d371d8"
            "122d3e2c68dc922a8ba31",
}
# RFC 7748 §6.1, RFC 8032 §7.1 (test 1), RFC 5869 A.1, RFC 7914 §12 (the first vector)
X25519 = ("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a",
          "de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f",
          "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742")
ED25519 = ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
           "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
           "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe"
           "24655141438e7a100b")
HKDF = ("0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b", "000102030405060708090a0b0c", "f0f1f2f3f4f5f6f7f8f9", 42,
        "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865")
SCRYPT = ("77d6576238657b203b19ca42c18a0497f16b4844e3074ae8dfdffa3fede21442fcd0069ded0948f8326a753a0fc81f17e8d3e0fb2e0d"
          "3628cf35e20c38d18906")


def refused(fn, *errors):
    try:
        fn()
    except errors:
        return True
    return False


def checks(repo, version, openssl, machine):
    yield "processor", platform.machine().lower() == machine.lower(), platform.machine()
    import cryptography
    from cryptography.exceptions import InvalidSignature, InvalidTag
    from cryptography.hazmat.backends.openssl.backend import backend
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ed25519, x25519
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF as Hkdf
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    h = bytes.fromhex
    yield "version", cryptography.__version__ == version, cryptography.__version__
    yield "openssl", backend.openssl_version_text().startswith(f"OpenSSL {openssl} "), backend.openssl_version_text()
    key, nonce, aad, text = bytes(range(32)), bytes(range(12)), b"hub", b"agents hub smoke"
    for name, aead in (("aesgcm", AESGCM(key)), ("chacha", ChaCha20Poly1305(key))):
        sealed = aead.encrypt(nonce, text, aad)
        yield name, sealed.hex() == KNOWN[name], sealed.hex()
        bad = sealed[:-1] + bytes([sealed[-1] ^ 1])
        yield f"{name} forged", refused(lambda: aead.decrypt(nonce, bad, aad), InvalidTag) and refused(
            lambda: aead.decrypt(nonce, sealed, b"other"), InvalidTag), "a changed tag or aad opens"
    a = x25519.X25519PrivateKey.from_private_bytes(h(X25519[0]))
    shared = a.exchange(x25519.X25519PublicKey.from_public_bytes(h(X25519[1])))
    yield "x25519", shared.hex() == X25519[2], shared.hex()
    sk = ed25519.Ed25519PrivateKey.from_private_bytes(h(ED25519[0]))
    pub = sk.public_key()
    sig = sk.sign(b"")
    yield "ed25519", pub.public_bytes_raw().hex() == ED25519[1] and sig.hex() == ED25519[2], sig.hex()
    yield "ed25519 forged", refused(lambda: pub.verify(sig, b"x"), InvalidSignature) and refused(
        lambda: pub.verify(sig[:-1] + bytes([sig[-1] ^ 1]), b""), InvalidSignature), "a changed text or signature verifies"
    ikm, salt, info, n, okm = HKDF
    got = Hkdf(hashes.SHA256(), n, h(salt), h(info)).derive(h(ikm))
    yield "hkdf", got.hex() == okm, got.hex()
    got = Scrypt(salt=b"", length=64, n=16, r=1, p=1).derive(b"")
    yield "scrypt", got.hex() == SCRYPT, got.hex()
    sys.path.insert(0, repo)
    from core import bus
    lib = bus.crypto()
    box = h(KNOWN["hpke"])
    rk = x25519.X25519PrivateKey.from_private_bytes(bytes(range(100, 132)))
    yield "hpke (upstream's box)", lib.suite.decrypt(box, rk, info=b"smoke") == text, "does not open"
    yield "hpke forged", refused(lambda: lib.suite.decrypt(box[:40] + bytes([box[40] ^ 1]) + box[41:], rk, info=b"smoke"),
                                 InvalidTag) and refused(lambda: lib.suite.decrypt(box, rk, info=b"smokE"), InvalidTag), \
        "a changed box or info opens"
    why = bus.selfcheck(lib)
    yield "bus selfcheck", why is None, why


def main(argv):
    repo, version, openssl, machine = argv
    failed = []
    try:
        for name, ok, got in checks(repo, version, openssl, machine):
            if not ok:
                failed.append(f"{name}: {got}")
    except Exception as e:  # noqa: BLE001 — any failure of the library is a failed smoke, said
        failed.append(f"{type(e).__name__}: {e}")
    if failed:
        print(f"smoke failed ({platform.machine()}): " + "; ".join(failed))
        return 1
    print(f"smoke ok: cryptography {version}, OpenSSL {openssl}, {platform.machine()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
