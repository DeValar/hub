import UIKit

/// The window's own screen while the hub's page is not there yet (it covers the WebView, in the window's colours): the
/// hub's name, what is happening — connecting, then loading the page with a bar by the files the proxy has brought —
/// or why it stopped, with "Try again" and "Back to hubs". It shows only after a moment (delay): a page that comes
/// fast — a hub opened again, its files cached — never flashes it. The same screen as the Android LoadingView.
final class LoadingView: UIView {
    enum Stage { case connecting, loading, state, failed, ready }

    static let delay: TimeInterval = 0.3   // a page faster than this never shows the screen
    static let fade: TimeInterval = 0.18
    static let firstGuess = 110            // the files of a hub's page, when this phone has never opened it

    private(set) var stage = Stage.connecting
    var onRetry: (() -> Void)?
    var onBack: (() -> Void)?
    private let body = UIStackView()
    private let title = UILabel()
    private let status = UILabel()
    private let bar = UIProgressView(progressViewStyle: .default)
    private let spinner = UIActivityIndicatorView(style: .medium)
    private let actions = UIStackView()
    private var expected = 0

    static func text(_ key: String) -> String { NSLocalizedString(key, tableName: "HubStrings", comment: "") }

    // the same blues as the Android screen: text and the bar in the accent of the theme (4.6:1 on white, 6.8:1 on the
    // dark ground), the filled button one blue in both themes (white on it 4.6:1; on the system's dark blue 3.7:1)
    static let accent = UIColor { t in t.userInterfaceStyle == .dark
        ? UIColor(red: 0x5E / 255, green: 0x9B / 255, blue: 0xFF / 255, alpha: 1)
        : UIColor(red: 0x1F / 255, green: 0x6F / 255, blue: 0xEB / 255, alpha: 1) }
    static let fill = UIColor(red: 0x1F / 255, green: 0x6F / 255, blue: 0xEB / 255, alpha: 1)

    init(name: String, background: UIColor) {
        super.init(frame: .zero)
        backgroundColor = background
        isUserInteractionEnabled = true   // the page below is not there yet: nothing reaches it
        body.axis = .vertical
        body.alignment = .center
        body.spacing = 8
        body.alpha = 0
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
        bar.progressTintColor = Self.accent
        spinner.color = Self.accent
        bar.trackTintColor = .tertiarySystemFill
        bar.layer.cornerRadius = 2
        bar.clipsToBounds = true
        bar.translatesAutoresizingMaskIntoConstraints = false
        actions.axis = .vertical
        actions.spacing = 8
        actions.isHidden = true
        actions.addArrangedSubview(button(Self.text("loading_retry"), primary: true) { [weak self] in self?.onRetry?() })
        actions.addArrangedSubview(button(Self.text("loading_back"), primary: false) { [weak self] in self?.onBack?() })
        body.addArrangedSubview(title)
        body.addArrangedSubview(status)
        body.setCustomSpacing(20, after: status)
        body.addArrangedSubview(spinner)
        body.addArrangedSubview(bar)
        body.setCustomSpacing(24, after: bar)
        body.addArrangedSubview(actions)
        addSubview(body)
        NSLayoutConstraint.activate([
            body.centerYAnchor.constraint(equalTo: centerYAnchor),
            body.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 32),
            body.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -32),
            bar.widthAnchor.constraint(equalToConstant: 220),
            bar.heightAnchor.constraint(equalToConstant: 4),
            actions.widthAnchor.constraint(equalToConstant: 220),
        ])
        connecting()
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.delay) { [weak self] in
            guard let self, self.stage != .ready else { return }
            UIView.animate(withDuration: Self.fade) { self.body.alpha = 1 }
        }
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

    /// The hub's hello on its way (again after "Try again").
    func connecting() {
        stage = .connecting
        status.text = Self.text("loading_connecting")
        status.accessibilityTraits = .updatesFrequently   // VoiceOver follows the status as it changes
        bar.isHidden = true
        spinner.isHidden = false
        spinner.startAnimating()
        actions.isHidden = true
    }

    /// The page on its way: expected — the files of this hub's page last time (0 — never opened: it takes longer).
    func loading(expected: Int) {
        stage = .loading
        self.expected = expected > 0 ? expected : Self.firstGuess
        status.text = Self.text(expected > 0 ? "loading_page" : "loading_first")
        spinner.stopAnimating()
        spinner.isHidden = true
        bar.isHidden = false
        bar.setProgress(0, animated: false)
        actions.isHidden = true
    }

    /// The page anew in a window already shown (iOS took its process): the screen over it again, after a moment, as at
    /// the open — a page back fast never shows it.
    func again(expected: Int) {
        loading(expected: expected)
        body.layer.removeAllAnimations()
        layer.removeAllAnimations()
        body.alpha = 0
        alpha = 1
        isHidden = false
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.delay) { [weak self] in
            guard let self, self.stage != .ready else { return }
            UIView.animate(withDuration: Self.fade) { self.body.alpha = 1 }
        }
    }

    /// n files of the page have come: the bar by them, never full before the page is there.
    func progress(_ n: Int) {
        guard stage == .loading else { return }
        bar.setProgress(Float(min(0.95, Double(n) / Double(expected))), animated: true)
    }

    /// The page's files are in, the hub's state on its way by the page's stream (a big hub's is megabytes): the screen
    /// stays, with a spinner — how much of it has come the page does not say.
    func waitingState() {
        stage = .state
        status.text = Self.text("loading_state")
        bar.isHidden = true
        spinner.isHidden = false
        spinner.startAnimating()
        actions.isHidden = true
    }

    /// It stopped: the reason in words, "Try again", "Back to hubs"; shown at once (no delay for a failure).
    func failed(_ reason: String) {
        stage = .failed
        status.text = Self.text(reason == "offline" ? "loading_err_offline"
                                : reason == "unreachable" ? "loading_err_unreachable"
                                : reason == "state" ? "loading_err_state" : "loading_err_channel")
        spinner.stopAnimating()
        spinner.isHidden = true
        bar.isHidden = true
        actions.isHidden = false
        body.layer.removeAllAnimations()
        body.alpha = 1
        isHidden = false
        alpha = 1
        UIAccessibility.post(notification: .screenChanged, argument: status)   // VoiceOver reads why, then the buttons
    }

    /// The page is there: the screen goes (faded when it was seen).
    func ready() {
        stage = .ready
        if body.alpha == 0 {
            isHidden = true
            return
        }
        bar.setProgress(1, animated: true)
        UIView.animate(withDuration: Self.fade, animations: { self.alpha = 0 }, completion: { _ in
            if self.stage == .ready { self.isHidden = true }
        })
    }
}
