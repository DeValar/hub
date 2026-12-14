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
        guard let file = downloads.removeValue(forKey: download), let window else { return }
        let share = UIActivityViewController(activityItems: [file], applicationActivities: nil)
        share.popoverPresentationController?.sourceView = window.view
        share.completionWithItemsHandler = { _, _, _, _ in try? FileManager.default.removeItem(at: file.deletingLastPathComponent()) }
        window.present(share, animated: true)
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let f = downloads.removeValue(forKey: download) { try? FileManager.default.removeItem(at: f) }
        // the error's domain and code only: its text names the file and the address (the system log, the audit 08.12)
        let e = error as NSError
        NSLog("HubWindow download failed: %@ %d", e.domain, e.code)
    }
}
