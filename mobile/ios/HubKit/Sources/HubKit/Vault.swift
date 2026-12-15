import CryptoKit
import Foundation
import Security

/// What the app keeps of a paired hub, all in the Keychain and only on this device (no backup, no other phone, §7):
/// the device's key (in the Secure Enclave where the phone has one) and the hub's certificate for it, the push key,
/// the device id, the channel (s, pin) and the hub's cookie jar. The push key, id and channel sit in the app group's
/// access group too, so the notification extension can open a push without the app.
public enum Vault {
    /// The keychain group shared with the notification extension (from the entitlements; empty in an unsigned build).
    public static var group: String? {
        Bundle.main.object(forInfoDictionaryKey: "HubKeychainGroup") as? String
    }

    public static func service(_ route: String) -> String { "hub.\(route)" }

    // ---- slots: what one pairing wrote — the device key, its certificate, the push key, the device id, the channel.
    // Pairing again writes the next slot beside the one in use and turns "slot" to it only when all of it is in, so a
    // refused code, an expired QR or a broken network leaves the pairing that works (the audit, 08.12). "" — the
    // names of before slots (a phone paired by an earlier build).
    static let slotted: Set<String> = ["push", "device", "channel"]

    public static func slot(_ route: String) -> String {
        raw(route, "slot").map { String(decoding: $0, as: UTF8.self) }.flatMap { ["a", "b"].contains($0) ? $0 : nil } ?? ""
    }

    public static func nextSlot(_ route: String) -> String { slot(route) == "a" ? "b" : "a" }

    static func scoped(_ name: String, _ slot: String) -> String { slot.isEmpty ? name : "\(name).\(slot)" }

    public static func tag(_ route: String, slot: String? = nil) -> Data {
        Data(scoped("hub.device.\(route)", slot ?? Self.slot(route)).utf8)
    }

    static func certLabel(_ route: String, _ slot: String) -> String { scoped("hub.cert.\(route)", slot) }

    // ---- small secrets: generic password items

    public static func base(_ route: String, _ name: String) -> [String: Any] {
        var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: service(route), kSecAttrAccount as String: name,
                                kSecUseDataProtectionKeychain as String: true]
        if let g = group, !g.isEmpty { q[kSecAttrAccessGroup as String] = g }
        return q
    }

    /// A value of the slot in use ("push", "device", "channel") or of the hub ("cookies", "open", …).
    @discardableResult
    public static func put(_ route: String, _ name: String, _ value: Data) -> Bool {
        putRaw(route, slotted.contains(name) ? scoped(name, slot(route)) : name, value)
    }

    /// In place when the item is there (one step: "slot" is never missing between two values), else added.
    @discardableResult
    static func putRaw(_ route: String, _ name: String, _ value: Data) -> Bool {
        let q = base(route, name)
        var rc = SecItemUpdate(q as CFDictionary, [kSecValueData as String: value] as CFDictionary)
        if rc == errSecItemNotFound {
            var a = q
            a[kSecValueData as String] = value
            a[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            rc = SecItemAdd(a as CFDictionary, nil)
        }
        if rc != errSecSuccess { NSLog("HubVault put \(name): \(rc)") }
        return rc == errSecSuccess
    }

    public static func get(_ route: String, _ name: String) -> Data? {
        raw(route, slotted.contains(name) ? scoped(name, slot(route)) : name)
    }

    static func raw(_ route: String, _ name: String) -> Data? {
        var q = base(route, name)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        return SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess ? out as? Data : nil
    }

    static func drop(_ route: String, _ name: String) {
        SecItemDelete(base(route, name) as CFDictionary)
    }

    /// Every paired hub's route, as the Keychain lists them (the extension walks them to open a push): a device id in
    /// the slot in use.
    public static func routes() -> [String] {
        var found = Set<String>()
        for account in ["device", "device.a", "device.b"] {
            var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrAccount as String: account,
                                    kSecReturnAttributes as String: true, kSecMatchLimit as String: kSecMatchLimitAll,
                                    kSecUseDataProtectionKeychain as String: true]
            if let g = group, !g.isEmpty { q[kSecAttrAccessGroup as String] = g }
            var out: CFTypeRef?
            guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let items = out as? [[String: Any]] else {
                continue
            }
            for i in items {
                if let s = i[kSecAttrService as String] as? String, s.hasPrefix("hub.") { found.insert(String(s.dropFirst(4))) }
            }
        }
        return found.filter { LinkPolicy.matches($0, "^[a-z2-7]{26}$") && get($0, "device") != nil }.sorted()
    }

    // ---- the device key and its certificate

    /// A new P-256 signing key for this hub: in the Secure Enclave when there is one (never leaves it), else (the
    /// simulator) an ordinary Keychain key of this device only. Either way it is not extractable by the app. In `slot`
    /// (pairing writes the next one): the key in use stays until the pairing turns to it.
    public static func makeDeviceKey(_ route: String, slot: String) throws -> SecKey {
        forgetDeviceKey(route, slot: slot)
        let tag = tag(route, slot: slot)
        func attrs(_ enclave: Bool) -> [String: Any] {
            var flags: SecAccessControlCreateFlags = []
            if enclave { flags.insert(.privateKeyUsage) }
            let access = SecAccessControlCreateWithFlags(nil, kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly, flags, nil)!
            var a: [String: Any] = [kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
                                    kSecAttrKeySizeInBits as String: 256,
                                    kSecPrivateKeyAttrs as String: [kSecAttrIsPermanent as String: true,
                                                                    kSecAttrApplicationTag as String: tag,
                                                                    kSecAttrAccessControl as String: access],
                                    kSecUseDataProtectionKeychain as String: true]
            if enclave { a[kSecAttrTokenID as String] = kSecAttrTokenIDSecureEnclave }
            return a
        }
        var err: Unmanaged<CFError>?
        #if !targetEnvironment(simulator)
        if let k = SecKeyCreateRandomKey(attrs(true) as CFDictionary, &err) { return k }
        #endif
        guard let k = SecKeyCreateRandomKey(attrs(false) as CFDictionary, &err) else {
            throw err!.takeRetainedValue() as Error
        }
        return k
    }

    public static func deviceKey(_ route: String, slot: String? = nil) -> SecKey? {
        let q: [String: Any] = [kSecClass as String: kSecClassKey, kSecAttrApplicationTag as String: tag(route, slot: slot),
                                kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
                                kSecReturnRef as String: true, kSecUseDataProtectionKeychain as String: true]
        var out: CFTypeRef?
        return SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess ? (out as! SecKey) : nil
    }

    /// The hub's certificate for the device key, next to it: the Keychain then gives the identity for mutual TLS.
    public static func keepCertificate(_ route: String, _ cert: SecCertificate, slot: String) throws {
        let label = certLabel(route, slot)
        SecItemDelete([kSecClass as String: kSecClassCertificate, kSecAttrLabel as String: label,
                       kSecUseDataProtectionKeychain as String: true] as CFDictionary)
        let rc = SecItemAdd([kSecClass as String: kSecClassCertificate, kSecValueRef as String: cert,
                             kSecAttrLabel as String: label,
                             kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
                             kSecUseDataProtectionKeychain as String: true] as CFDictionary, nil)
        if rc != errSecSuccess { throw NSError(domain: NSOSStatusErrorDomain, code: Int(rc)) }
    }

    public static func identity(_ route: String, slot: String? = nil) -> SecIdentity? {
        guard let key = deviceKey(route, slot: slot), let pub = SecKeyCopyPublicKey(key),
              let attrs = SecKeyCopyAttributes(pub) as? [String: Any],
              let label = attrs[kSecAttrApplicationLabel as String] as? Data else { return nil }
        let q: [String: Any] = [kSecClass as String: kSecClassIdentity, kSecAttrApplicationLabel as String: label,
                                kSecReturnRef as String: true, kSecUseDataProtectionKeychain as String: true]
        var out: CFTypeRef?
        return SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess ? (out as! SecIdentity) : nil
    }

    public static func forgetDeviceKey(_ route: String, slot: String) {
        SecItemDelete([kSecClass as String: kSecClassKey, kSecAttrApplicationTag as String: tag(route, slot: slot),
                       kSecUseDataProtectionKeychain as String: true] as CFDictionary)
        SecItemDelete([kSecClass as String: kSecClassCertificate, kSecAttrLabel as String: certLabel(route, slot),
                       kSecUseDataProtectionKeychain as String: true] as CFDictionary)
    }

    /// One pairing's all: its key, certificate, push key, device id and channel (the hub's cookies stay).
    public static func forgetSlot(_ route: String, _ slot: String) {
        forgetDeviceKey(route, slot: slot)
        for n in slotted { drop(route, scoped(n, slot)) }
    }

    /// What a pairing made in `slot` becomes the hub's: written whole, then "slot" turns to it, then the slot of before
    /// goes. -> false (nothing turned, `slot` dropped) when a write failed or the identity is not there.
    public static func turn(_ route: String, to slot: String, push: Data, device: Data, channel: Data) -> Bool {
        let was = Self.slot(route)
        guard slot != was, !slot.isEmpty else { return false }   // never the slot in use
        guard putRaw(route, scoped("push", slot), push), putRaw(route, scoped("device", slot), device),
              putRaw(route, scoped("channel", slot), channel), identity(route, slot: slot) != nil,
              putRaw(route, "slot", Data(slot.utf8)), Self.slot(route) == slot else {
            if Self.slot(route) == was { forgetSlot(route, slot) }
            return false
        }
        forgetSlot(route, was)
        return true
    }

    /// Forget a hub here: its keys, certificate, push key, id, channel and cookies.
    public static func forget(_ route: String) {
        for s in ["", "a", "b"] { forgetDeviceKey(route, slot: s) }
        var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service(route),
                                kSecUseDataProtectionKeychain as String: true]
        if let g = group, !g.isEmpty { q[kSecAttrAccessGroup as String] = g }
        SecItemDelete(q as CFDictionary)
    }

    // ---- the key of what the hub's page keeps on the phone (DataStore, spec d3626933 §5): one per hub, this device
    // only, made at its first use and gone with forget() — a store's files left on the disk open no more

    /// The hub's data key; made now when there is none. nil — the Keychain refused (the store keeps nothing then).
    public static func dataKey(_ route: String) -> SymmetricKey? {
        if let d = raw(route, "data"), d.count == 32 { return SymmetricKey(data: d) }
        let k = SymmetricKey(size: .bits256)
        var a = base(route, "data")
        a[kSecValueData as String] = k.withUnsafeBytes { Data($0) }
        a[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        let rc = SecItemAdd(a as CFDictionary, nil)
        // made at the same moment by another caller: its key is the one (never replaced — what it sealed would not open)
        if rc == errSecDuplicateItem, let d = raw(route, "data"), d.count == 32 { return SymmetricKey(data: d) }
        if rc != errSecSuccess { NSLog("HubVault data key: \(rc)") }
        return rc == errSecSuccess ? k : nil
    }

    /// The channel of a paired hub as pairing wrote it.
    public static func channel(_ route: String, dialPort: Int? = nil) -> Channel? {
        guard let d = get(route, "channel"), let j = try? JSONSerialization.jsonObject(with: d) as? [String: Any],
              let s = j["s"] as? String, let k = j["k"] as? String else { return nil }
        return try? Channel(route: route, s: s, pin: k, dialPort: dialPort ?? (j["dial"] as? Int))
    }
}
