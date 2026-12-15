import UIKit
import WebKit

/// The window's downloads: to a file of the app, then the system's share sheet ("Save to Files" among its actions). A
/// download holds its delegate weakly: the window keeps this one.
final class DownloadShare: NSObject, WKDownloadDelegate {
    private weak var window: UIViewController?
    private var downloads: [WKDownload: URL] = [:]

    init(_ window: UIViewController) { self.window = window }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("downloads/\(UUID().uuidString)")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = suggestedFilename.replacingOccurrences(of: "/", with: "_")
        let to = dir.appendingPathComponent(name.isEmpty ? "download" : name)
        downloads[download] = to
        completionHandler(to)
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let file = downloads.removeValue(forKey: download), window != nil else { return }
        show(file)
    }

    /// The file's share sheet, if one is up: its file goes with the window's sheets (closed or ended under it, its own
    /// completion may never run).
    private var shown: URL?

    /// Over whatever the window shows now: a download from Files' sheet comes while the window presents the sheet, and a
    /// controller presents one thing at a time (presented from the window, the share sheet never came). A sheet that is
    /// coming or going presents nothing either: looked at again a moment later; none in a few seconds — the file goes.
    private func show(_ file: URL, tries: Int = 0) {
        guard let window else { return remove(file) }
        var top: UIViewController = window
        while let p = top.presentedViewController { top = p }
        if top.isBeingPresented || top.isBeingDismissed || window.view.window == nil {
            guard tries < 20 else { return remove(file) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { [weak self] in self?.show(file, tries: tries + 1) }
            return
        }
        let share = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        share.popoverPresentationController?.sourceView = top.view
        share.completionWithItemsHandler = { [weak self] _, _, _, _ in
            try? FileManager.default.removeItem(at: file.deletingLastPathComponent())
            if self?.shown == file { self?.shown = nil }
        }
        shown = file
        top.present(share, animated: true)
    }

    /// The window's sheets closed (Files, or the window itself): a share sheet that was up went with them.
    func sheetsClosed() {
        if let f = shown { remove(f) }
    }

    private func remove(_ file: URL) {
        if shown == file { shown = nil }
        try? FileManager.default.removeItem(at: file.deletingLastPathComponent())
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let f = downloads.removeValue(forKey: download) { try? FileManager.default.removeItem(at: f) }
        // the error's domain and code only: its text names the file and the address (the system log, the audit 08.12)
        let e = error as NSError
        NSLog("HubWindow download failed: %@ %d", e.domain, e.code)
    }
}
