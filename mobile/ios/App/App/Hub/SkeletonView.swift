import UIKit

/// The list's skeleton as the hub's page draws it before its first snapshot: the same plates, at the same places, in the
/// same colours: the app opens on the screen that is coming, never an empty window that reads as a hang. Nothing is drawn anew here — the
/// plates are the shell's skeleton.json (copied into the app with the shell, `public/`), which mobile/tools/skeleton.py
/// measures from the page's own skeleton and tests/test_web_e2e.py checks against it; the launch screen's pictures are shot
/// from the same page. Only the plates: the head of the list (the hub's name, the chips, ☰) is the page's own type and comes
/// with the page, in place. The page's band of light sweeps the list here too, the same band (its colour, width, sweep and
/// curve are the file's, measured from the page) on the same phase — the wall clock's, as the page runs its own — so when
/// the page's skeleton takes the place of this one the band goes on where it was; none with Reduce Motion, as on the page.
/// The same view as the Android SkeletonView.
final class SkeletonView: UIView {
    struct Plate { let x: CGFloat?, end: CGFloat?, y: CGFloat, w: CGFloat, h: CGFloat, r: CGFloat }
    /// The band of light: `width` a part of the list's, sweeping from `from` to `to` band widths in `ms`, linear, endless.
    struct Shine { let light: UIColor, dark: UIColor, width: CGFloat, from: CGFloat, to: CGFloat, ms: Double }
    struct Spec {
        let plates: [Plate]
        let listTop: CGFloat, listStart: CGFloat, listEnd: CGFloat, fadeIn: CGFloat, fadeOut: CGFloat
        let ground: (light: UIColor, dark: UIColor)
        let plate: (light: UIColor, dark: UIColor)
        let shine: Shine?
    }

    /// The file of this build (nil — not there or not readable: no plates, the ground alone).
    static let spec: Spec? = Bundle.main.url(forResource: "skeleton", withExtension: "json", subdirectory: "public")
        .flatMap { try? Data(contentsOf: $0) }.flatMap(parse)

    static func parse(_ data: Data) -> Spec? {
        guard let o = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let list = o["list"] as? [String: Any], let plates = o["plates"] as? [[String: Any]],
              let ground = o["ground"] as? [String: Any], let plate = o["plate"] as? [String: Any],
              let gl = color(ground["light"]), let gd = color(ground["dark"]),
              let pl = color(plate["light"]), let pd = color(plate["dark"]) else { return nil }
        let n = { (v: Any?) in (v as? NSNumber).map { CGFloat(truncating: $0) } }
        let all = plates.compactMap { p -> Plate? in
            guard let y = n(p["y"]), let w = n(p["w"]), let h = n(p["h"]) else { return nil }
            let x = n(p["x"]), end = n(p["end"])
            guard x != nil || end != nil else { return nil }
            return Plate(x: x, end: end, y: y, w: w, h: h, r: n(p["r"]) ?? 0)
        }
        return Spec(plates: all, listTop: n(list["top"]) ?? 0, listStart: n(list["start"]) ?? 0, listEnd: n(list["end"]) ?? 0, fadeIn: n(list["fadeIn"]) ?? 0, fadeOut: n(list["fadeOut"]) ?? 0,
                    ground: (gl, gd), plate: (pl, pd), shine: shine(o["shine"]))
    }

    /// The file's band, or nil (none in the file, or one this view cannot run: only a linear sweep is drawn, as the page has it).
    static func shine(_ v: Any?) -> Shine? {
        let n = { (v: Any?) in (v as? NSNumber).map { CGFloat(truncating: $0) } }
        guard let o = v as? [String: Any], o["easing"] as? String == "linear", let light = color(o["light"]), let dark = color(o["dark"]),
              let w = n(o["width"]), w > 0, let from = n(o["from"]), let to = n(o["to"]), let ms = n(o["ms"]), ms > 0 else { return nil }
        return Shine(light: light, dark: dark, width: w, from: from, to: to, ms: Double(ms))
    }

    /// Where the band is at a moment, 0..<1 of its sweep: the wall clock's phase (Unix ms % one sweep), the page's own
    /// (js/skeleton.js alignListBand) — two skeletons on one phone show one band.
    static func phase(nowMs: Double, sweepMs: Double) -> Double {
        let p = nowMs.truncatingRemainder(dividingBy: sweepMs) / sweepMs
        return p < 0 ? p + 1 : p
    }

    /// [r, g, b, a] — 0…255 and an alpha 0…1, as the page's CSS has it.
    static func color(_ v: Any?) -> UIColor? {
        guard let a = v as? [NSNumber], a.count == 4 else { return nil }
        return UIColor(red: CGFloat(truncating: a[0]) / 255, green: CGFloat(truncating: a[1]) / 255,
                       blue: CGFloat(truncating: a[2]) / 255, alpha: CGFloat(truncating: a[3]))
    }

    /// The hub's ground in both looks (Clean's --c-shell): the window's colour before a page has given its own.
    static let ground = UIColor { t in t.userInterfaceStyle == .dark ? (spec?.ground.dark ?? .black) : (spec?.ground.light ?? .white) }

    /// Where the page's viewport begins in this view (under the status bar and the window's strip): the plates' 0.
    var top: CGFloat = 0 { didSet { if top != oldValue { setNeedsLayout() } } }
    /// Where it ends (the list runs to it and fades out above it).
    var bottomInset: CGFloat = 0 { didSet { if bottomInset != oldValue { setNeedsLayout() } } }
    /// The ground the plates lie on: their colour is the dark one on a dark ground (a hub whose page is in Clean dark on a
    /// phone in the light look, too), the light one else.
    var ground: UIColor = SkeletonView.ground { didSet { setNeedsLayout() } }

    private let head = CALayer()     // the limits' plate in the chips' row: above the list, no fade
    private let list = CALayer()     // the rows and the groups' headings, faded at both ends as the page's list (its mask)
    private let fade = CAGradientLayer()
    private let lane = CALayer()           // the list's box across (its sides), which holds and clips the band
    private let band = CAGradientLayer()   // the band of light, in the list: under its fade, as the page's
    private var drawn: (CGSize, CGFloat, CGFloat, Bool, Bool, Bool)?

    override init(frame: CGRect) {
        super.init(frame: frame)
        isUserInteractionEnabled = false
        #if DEBUG
        // the UI tests see where it stands (VoiceOver of a release build reads nothing: plates say nothing)
        isAccessibilityElement = true
        accessibilityIdentifier = "hub-skeleton"
        #else
        isAccessibilityElement = false
        accessibilityElementsHidden = true
        #endif
        layer.addSublayer(head)
        layer.addSublayer(list)
        fade.colors = [UIColor.clear.cgColor, UIColor.black.cgColor, UIColor.black.cgColor, UIColor.clear.cgColor]
        list.mask = fade
        // the system's look switched while it shows: the ground's colour (dynamic) and with it the plates' are drawn again
        registerForTraitChanges([UITraitUserInterfaceStyle.self, UITraitLayoutDirection.self]) { (v: SkeletonView, _: UITraitCollection) in
            v.setNeedsLayout()
        }
        lane.masksToBounds = true
        lane.addSublayer(band)
        band.startPoint = CGPoint(x: 0, y: 0.5)
        band.endPoint = CGPoint(x: 1, y: 0.5)
        // Reduce Motion switched while it shows: the band goes or comes
        NotificationCenter.default.addObserver(self, selector: #selector(motionChanged),
                                               name: UIAccessibility.reduceMotionStatusDidChangeNotification, object: nil)
    }

    @objc private func motionChanged() { setNeedsLayout() }

    required init?(coder: NSCoder) { fatalError("not from a storyboard") }

    private var dark: Bool {
        var w: CGFloat = 0, a: CGFloat = 0
        ground.resolvedColor(with: traitCollection).getWhite(&w, alpha: &a)
        return w < 0.5
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        guard let s = Self.spec else { return }
        let size = bounds.size, dark = self.dark, still = UIAccessibility.isReduceMotionEnabled
        // a right-to-left language: the page mirrors its plates and its band (inline start, sk-shine-rtl) — so does this
        let rtl = effectiveUserInterfaceLayoutDirection == .rightToLeft
        if let d = drawn, d.0 == size, d.1 == top, d.2 == bottomInset, d.3 == dark, d.4 == still, d.5 == rtl { return }
        drawn = (size, top, bottomInset, dark, still, rtl)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        head.sublayers?.forEach { $0.removeFromSuperlayer() }
        list.sublayers?.forEach { $0.removeFromSuperlayer() }
        let fill = (dark ? s.plate.dark : s.plate.light).cgColor
        let listTop = top + s.listTop, listHeight = max(0, size.height - bottomInset - listTop)
        head.frame = bounds
        list.frame = CGRect(x: 0, y: listTop, width: size.width, height: listHeight)
        fade.frame = list.bounds
        if listHeight > 0 {
            fade.locations = [0, NSNumber(value: Double(min(1, s.fadeIn / listHeight))),
                              NSNumber(value: Double(max(0, (listHeight - s.fadeOut) / listHeight))), 1]
        }
        for p in s.plates {
            let ltr = p.x ?? (size.width - (p.end ?? 0) - p.w), x = rtl ? size.width - ltr - p.w : ltr
            let l = CALayer()
            l.backgroundColor = fill
            l.cornerRadius = p.r
            l.cornerCurve = .circular   // CSS's border-radius
            if p.y >= s.listTop {
                l.frame = CGRect(x: x, y: p.y - s.listTop, width: p.w, height: p.h)
                list.addSublayer(l)
            } else {
                l.frame = CGRect(x: x, y: top + p.y, width: p.w, height: p.h)
                head.addSublayer(l)
            }
        }
        band.removeAnimation(forKey: "shine")
        if let sh = s.shine, !still, listHeight > 0 {
            let c = dark ? sh.dark : sh.light, across = max(0, size.width - s.listStart - s.listEnd), w = across * sh.width
            band.colors = [c.withAlphaComponent(0).cgColor, c.cgColor, c.withAlphaComponent(0).cgColor]
            // right to left: the list's box from its other side, the band from its right end leftwards
            lane.frame = CGRect(x: rtl ? s.listEnd : s.listStart, y: 0, width: across, height: listHeight)
            band.frame = CGRect(x: rtl ? across - w : 0, y: 0, width: w, height: listHeight)
            list.addSublayer(lane)   // over the plates
            let a = CABasicAnimation(keyPath: "transform.translation.x")
            a.fromValue = (rtl ? -sh.from : sh.from) * w
            a.toValue = (rtl ? -sh.to : sh.to) * w
            a.duration = sh.ms / 1000
            a.repeatCount = .infinity
            a.timingFunction = CAMediaTimingFunction(name: .linear)
            a.isRemovedOnCompletion = false
            // begun as long ago as the wall clock's phase says: the band stands where the page's stands at this moment
            a.beginTime = band.convertTime(CACurrentMediaTime(), from: nil)
                - Self.phase(nowMs: Date().timeIntervalSince1970 * 1000, sweepMs: sh.ms) * a.duration
            band.add(a, forKey: "shine")
        }
        CATransaction.commit()
    }
}
