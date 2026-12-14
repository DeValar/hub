import UIKit

/// The window's own screen for a hub that could not open: the hub's name, why it stopped, "Try again" and "Back to hubs".
/// While the hub is on its way (connecting, the page's files, its first state) the window shows no screen of its own —
/// no title, no bar, no spinner: the launch screen goes straight to the page, which draws its own skeleton of the list
/// until the hub's first snapshot, as the big apps do (the owner, 14.12). The stages are still kept here, since the
/// window's gestures and its watch of the page go by them. The same screen as the Android LoadingView.
final class LoadingView: UIView {
    enum Stage { case connecting, loading, state, failed, ready }

    static let fade: TimeInterval = 0.18

    private(set) var stage = Stage.connecting
    var onRetry: (() -> Void)?
    var onBack: (() -> Void)?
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
        isHidden = true   // nothing of its own while the hub is on its way: the page under it shows its skeleton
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

    /// The screen of a failure goes when the hub is tried again; on the way nothing of its own shows.
    private func away() {
        layer.removeAllAnimations()
        isHidden = true
        alpha = 1
    }

    /// The hub's hello on its way (again after "Try again").
    func connecting() {
        stage = .connecting
        away()
    }

    /// The page on its way (expected — its files last time: no bar to fill any more, kept for the callers).
    func loading(expected: Int) {
        stage = .loading
        away()
    }

    /// The page anew in a window already shown (iOS took its process): as at the open.
    func again(expected: Int) {
        loading(expected: expected)
    }

    /// n files of the page have come: nothing is drawn by them.
    func progress(_ n: Int) {}

    /// The page's files are in, the hub's state on its way by the page's stream: the page shows its skeleton meanwhile.
    func waitingState() {
        stage = .state
    }

    /// It stopped: the reason in words, "Try again", "Back to hubs", over the page; shown at once.
    func failed(_ reason: String) {
        stage = .failed
        status.text = Self.text(reason == "offline" ? "loading_err_offline"
                                : reason == "unreachable" ? "loading_err_unreachable"
                                : reason == "state" ? "loading_err_state" : "loading_err_channel")
        layer.removeAllAnimations()
        isHidden = false
        alpha = 1
        UIAccessibility.post(notification: .screenChanged, argument: status)   // VoiceOver reads why, then the buttons
    }

    /// The page is there: the screen goes (faded when a failure was on it).
    func ready() {
        stage = .ready
        if isHidden { return }
        UIView.animate(withDuration: Self.fade, animations: { self.alpha = 0 }, completion: { _ in
            if self.stage == .ready { self.isHidden = true; self.alpha = 1 }
        })
    }
}
