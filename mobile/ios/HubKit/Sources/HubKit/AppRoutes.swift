import Foundation

/// The paths the window's proxy answers itself, never the hub (spec d3626933 §2.1): /__app/… on the page's own origin,
/// behind the same launch secret as every request of the window. What it answers is decided here, apart from moving the
/// bytes (the proxy calls answer() for a target under `prefix` and writes what it gets):
///
///     GET    /__app/kv?keys=a,b,feeds.*   200 {"values": {name: text}} — the kept ones of these (a missing one is absent)
///     PUT    /__app/kv/<name>             204 once on the disk; 400 a bad name, 413 {"error": "too_big" | "full"}
///     DELETE /__app/kv/<name>             204
///
/// No store (a window whose hub keeps nothing, the Files port): 404, as a hub without these paths would say. The same as
/// Android's AppRoutes; the cases both check are mobile/test/app-routes.json.
public enum AppRoutes {
    public static let prefix = "/__app/"
    /// The names one GET may ask for.
    public static let mostNames = 200

    public struct Answer {
        public let status: Int
        public let body: Data
        public var type: String? { body.isEmpty ? nil : "application/json" }
    }

    public static func mine(_ target: String) -> Bool { target.hasPrefix(prefix) }

    public static func answer(_ store: DataStore?, method: String, target: String, body: Data?) -> Answer {
        let path = target.split(separator: "?", maxSplits: 1, omittingEmptySubsequences: false).first.map(String.init) ?? target
        guard let store else { return refuse(404, "not_found") }
        if path == "/__app/kv" {
            guard method == "GET" else { return refuse(405, "method") }
            guard let q = keys(target).removingPercentEncoding else { return refuse(400, "bad_name") }
            let names = q.split(separator: ",").map(String.init).filter { !$0.isEmpty }
            guard names.count <= mostNames,
                  names.allSatisfy({ DataStore.valid($0.hasSuffix(".*") ? String($0.dropLast(2)) : $0) }) else {
                return refuse(400, "bad_name")
            }
            var values: [String: String] = [:]
            for (k, v) in store.get(names) { values[k] = String(decoding: v, as: UTF8.self) }
            return json(200, ["values": values])
        }
        if path.hasPrefix("/__app/kv/") {
            guard let name = String(path.dropFirst("/__app/kv/".count)).removingPercentEncoding else { return refuse(400, "bad_name") }
            do {
                switch method {
                case "PUT": try store.put(name, body ?? Data())
                case "DELETE": try store.delete(name)
                default: return refuse(405, "method")
                }
                return Answer(status: 204, body: Data())
            } catch DataStore.Failure.badName {
                return refuse(400, "bad_name")
            } catch DataStore.Failure.tooBig {
                return refuse(413, "too_big")
            } catch DataStore.Failure.full {
                return refuse(413, "full")
            } catch {
                return refuse(507, "disk")
            }
        }
        return refuse(404, "not_found")
    }

    /// The query's `keys` as it came (percent-encoded), "" when there is none.
    private static func keys(_ target: String) -> String {
        guard let q = target.firstIndex(of: "?") else { return "" }
        for part in target[target.index(after: q)...].split(separator: "&") {
            let kv = part.split(separator: "=", maxSplits: 1, omittingEmptySubsequences: false)
            if kv.count == 2, kv[0] == "keys" { return String(kv[1]) }
        }
        return ""
    }

    private static func json(_ status: Int, _ o: [String: Any]) -> Answer {
        Answer(status: status, body: (try? JSONSerialization.data(withJSONObject: o)) ?? Data())
    }

    private static func refuse(_ status: Int, _ code: String) -> Answer { json(status, ["error": code]) }
}
