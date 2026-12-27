/// The shell opens a hub that has a window already, by the same way: is that window the answer, or is a new one made?
public enum OpenAgain {
    /// `ready` — its page is there; `coming` — its page is on its way (the first load, or brought back after iOS took its
    /// process): shown as it is, never loaded a second time beside itself. A window whose open the shell still waits for
    /// (`asked`: its hello is not in — a shell that lost that ask has no answer to it), one that failed or whose hub refused
    /// this phone (`refused`) opens anew.
    public static func same(ready: Bool, coming: Bool, asked: Bool, refused: Bool) -> Bool {
        !refused && (ready || coming && !asked)
    }
}
