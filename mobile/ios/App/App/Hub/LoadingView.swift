import UIKit

/// The window's own screen. While the hub is on its way — connecting, the page's files — it is the list's skeleton, the
/// page's own plates at the page's places (SkeletonView), as the launch screen before it, so the app goes from its launch
/// to the page with one picture; a half-built page (its stylesheets in, its scripts not yet) is never seen. Once the page
/// has drawn its first screen — its head and the same skeleton — this one fades out over it and nothing moves. A wait
/// longer than `late` gets the hub's name and what it waits for ("Connecting…", "Loading the hub…"), coming in quietly
/// over the plates: a slow hub is told from a hung one, and which hub it is. For VoiceOver it is one element the whole
/// wait (the plates): the hub's name and "Loading the hub…". A hub that could not open gets the hub's name, why it stopped, "Try again"
/// and "Back to hubs" on the bare ground. The stages are kept: the window's gestures and its watch of the page go by them.
/// The same screen as the Android LoadingView.
final class LoadingView: UIView {
    enum Stage { case connecting, loading, state, failed, ready }

    static let fade: TimeInterval = 0.18

    private(set) var stage = Stage.connecting
    var onRetry: (() -> Void)?
    var onBack: (() -> Void)?
    /// The plates; the window keeps their top, their bottom and their ground as its page's (HubWindow.viewDidLayoutSubviews).
    let skeleton = SkeletonView()
    private let body = UIStackView()
    private let title = UILabel()
    private let status = UILabel()
    private let actions = UIStackView()

    static func text(_ key: String) -> String { NSLocalizedString(key, tableName: "HubStrings", comment: "") }

    // the same blues as the Android screen: text in the accent of the theme (4.6:1 on white, 6.8:1 on the dark ground),
    // the filled button one blue in both themes (white on it 4.6:1; on the system's dark blue 3.7:1)
    static let accent = UIColor { t in t.userInterfaceStyle == .dark
        ? UIColor(red: 0x5E / 255, green: 0x9B / 255, blue: 0xFF / 255, alpha: 1)
        : UIColor(red: 0x1F / 255, green: 0x6F / 255, blue: 0xEB / 255, alpha: 1) }
    static let fill = UIColor(red: 0x1F / 255, green: 0x6F / 255, blue: 0xEB / 255, alpha: 1)

    init(name: String, background: UIColor) {
        super.init(frame: .zero)
        backgroundColor = background
        isUserInteractionEnabled = true   // the page below is not there yet: nothing reaches it
        skeleton.ground = background
        skeleton.frame = bounds
        skeleton.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        addSubview(skeleton)
        body.isHidden = true   // the skeleton until a long wait or a failure has words to say
        body.axis = .vertical
        body.alignment = .center
        body.spacing = 8
        body.translatesAutoresizingMaskIntoConstraints = false
        title.text = name
        title.font = .systemFont(ofSize: UIFont.preferredFont(forTextStyle: .title2).pointSize, weight: .bold)
        title.adjustsFontForContentSizeCategory = true
        title.textColor = .label
        title.textAlignment = .center
        title.numberOfLines = 2
        status.font = .preferredFont(forTextStyle: .subheadline)
        status.adjustsFontForContentSizeCategory = true
        status.textColor = .secondaryLabel
        status.textAlignment = .center
        status.numberOfLines = 0
        actions.axis = .vertical
        actions.spacing = 8
        actions.addArrangedSubview(button(Self.text("loading_retry"), primary: true) { [weak self] in self?.onRetry?() })
        actions.addArrangedSubview(button(Self.text("loading_back"), primary: false) { [weak self] in self?.onBack?() })
        body.addArrangedSubview(title)
        body.addArrangedSubview(status)
        body.setCustomSpacing(24, after: status)
        body.addArrangedSubview(actions)
        addSubview(body)
        NSLayoutConstraint.activate([
            body.centerYAnchor.constraint(equalTo: centerYAnchor),
            body.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 32),
            body.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -32),
            actions.widthAnchor.constraint(equalToConstant: 220),
        ])
        // the hello's wait from the open: its words after `late` and its one VoiceOver label, as the Android screen's
        connecting()
    }

    required init?(coder: NSCoder) { fatalError("not from a storyboard") }

    private func button(_ text: String, primary: Bool, tap: @escaping () -> Void) -> UIButton {
        var c: UIButton.Configuration = primary ? .filled() : .plain()
        c.title = text
        c.cornerStyle = .large
        c.buttonSize = .large
        if primary {
            c.baseBackgroundColor = Self.fill
            c.baseForegroundColor = .white
        } else {
            c.baseForegroundColor = Self.accent
        }
        c.titleTextAttributesTransformer = UIConfigurationTextAttributesTransformer { a in
            var a = a
            a.font = .preferredFont(forTextStyle: .headline)   // semibold, and it follows the reader's text size
            return a
        }
        let b = UIButton(configuration: c, primaryAction: UIAction { _ in tap() })
        b.heightAnchor.constraint(greaterThanOrEqualToConstant: 48).isActive = true
        return b
    }

    /// The screen's ground, the plates' too.
    override var backgroundColor: UIColor? {
        didSet { if let c = backgroundColor { skeleton.ground = c } }
    }

    /// The skeleton over the page (again after "Try again": the failure's words go).
    private func ground() {
        going = false   // first: the fade's completion, called by the removal below, then leaves the screen as it is
        layer.removeAllAnimations()
        skeleton.isHidden = false
        isHidden = false
        alpha = 1
    }

    /// On its way out (the fade runs): away() starts it once — a second start would end the first early (its completion
    /// called unfinished) and cut the fade.
    private var going = false

    /// It is on the window and not on its way out: the window looks at the page often while it is (watchState).
    var covering: Bool { !isHidden && !going }

    /// The screen goes, the page under it shows: the same plates at the same places on the same ground, so it fades (ease
    /// out, short), nothing jumps; with Reduce Motion it goes at once. Once: ground() and failed() stop it.
    private func away() {
        guard covering else { return }
        going = true
        waited()
        let gone = {
            guard self.going else { return }   // stopped by ground() or failed(): the screen they set stays
            self.going = false
            self.isHidden = true
            self.alpha = 1
        }
        if UIAccessibility.isReduceMotionEnabled { return gone() }
        UIView.animate(withDuration: Self.fade, delay: 0, options: [.curveEaseOut],
                       animations: { self.alpha = 0 }, completion: { _ in gone() })
    }

    /// A wait is counted (since the open, "Try again" or the screen's return): its words are on their way or there.
    private var late: DispatchWorkItem?

    /// The wait's words follow its stage; a wait not counted yet starts its count: after `late` seconds the hub's name and
    /// what it waits for come in over the plates (ease out; at once with Reduce Motion).
    private func waitWords() {
        status.text = Self.text(stage == .connecting ? "loading_connecting" : "loading_page")
        actions.isHidden = true
        // one element for VoiceOver, the whole wait: the plates, named by the hub's name and that it loads (the words
        // over them say the same and are not read twice)
        skeleton.isAccessibilityElement = true
        skeleton.accessibilityElementsHidden = false
        skeleton.accessibilityLabel = (title.text ?? "") + ", " + Self.text("loading_page")
        body.accessibilityElementsHidden = true
        guard late == nil else { return }
        body.alpha = 0
        body.isHidden = false
        let w = DispatchWorkItem { [weak self] in
            guard let self, self.covering, self.stage != .failed, self.stage != .ready else { return }
            if UIAccessibility.isReduceMotionEnabled { self.body.alpha = 1; return }
            UIView.animate(withDuration: Self.wordsFade, delay: 0, options: [.curveEaseOut], animations: { self.body.alpha = 1 })
        }
        late = w
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.late, execute: w)
    }

    /// The wait's count ends (the screen goes, or it failed): the next one counts anew.
    private func waited() {
        late?.cancel()
        late = nil
    }

    static let late: TimeInterval = 3        // a wait before the hub's name and what it waits for come in
    static let wordsFade: TimeInterval = 0.3   // their fade in: quiet, they come over plates already there

    /// The hub's hello on its way (again after "Try again").
    func connecting() {
        stage = .connecting
        ground()
        waitWords()
    }

    /// The page on its way.
    func loading() {
        stage = .loading
        ground()
        waitWords()
    }

    /// The page anew in a window already shown (iOS took its process): as at the open.
    func again() {
        loading()
    }

    /// The page's document is in, the hub's state on its way by the page's stream; the ground stays until the page has
    /// drawn its first screen (drawn()), then the page's skeleton shows.
    func waitingState() {
        stage = .state
    }

    /// The page has drawn its first screen — the header and the skeleton of the list: the ground goes, the watch of the
    /// hub's state goes on (a failure still comes over the page).
    func drawn() {
        guard stage == .state else { return }
        away()
    }

    /// It stopped: the reason in words, "Try again", "Back to hubs", over the page; shown at once.
    func failed(_ reason: String) {
        stage = .failed
        status.text = Self.text(reason == "offline" ? "loading_err_offline"
                                : reason == "unreachable" ? "loading_err_unreachable"
                                : reason == "state" ? "loading_err_state" : "loading_err_channel")
        going = false
        waited()
        layer.removeAllAnimations()
        body.layer.removeAllAnimations()
        skeleton.isHidden = true   // the words on the bare ground: plates under them would read as a list that is there
        actions.isHidden = false
        body.isHidden = false
        body.alpha = 1
        body.accessibilityElementsHidden = false   // the name, why and the buttons, each its own element for VoiceOver
        isHidden = false
        alpha = 1
        UIAccessibility.post(notification: .screenChanged, argument: status)   // VoiceOver reads why, then the buttons
    }

    /// The page is there: the screen goes.
    func ready() {
        stage = .ready
        away()
    }
}
