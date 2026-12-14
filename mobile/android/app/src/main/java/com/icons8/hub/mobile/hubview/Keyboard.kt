package com.icons8.hub.mobile.hubview

/**
 * How much of the hub's page the keyboard really covers. The window is edge to edge and the keyboard comes as an inset,
 * so the page is padded by it — but some phones (a Xiaomi HyperOS one reported it) also resize the window above the
 * keyboard and still report the inset: taken as it is, the keyboard is subtracted twice and the page is a thin strip
 * under the header with the black window below it. So the keyboard is placed on the screen (the display's bottom less
 * its height) and the page is padded only by what reaches over it, whichever view the phone resized.
 */
object Keyboard {
    /**
     * The padding at the page's bottom, in pixels: the system bars with no keyboard, else the part of the page below the
     * keyboard's top. [containerBottom] is the page's own bottom edge on the screen, [displayBottom] the screen's.
     */
    fun padding(bars: Int, ime: Int, containerBottom: Int, displayBottom: Int): Int =
        if (ime <= 0) bars else maxOf(0, containerBottom - (displayBottom - ime))

    /**
     * Sets a changed padding [now], or [later] when it was found inside a layout pass. The system cuts the window's root
     * above the keyboard after the inset has come, and the page's layout listener finds then that the padding must drop:
     * a padding set right there is kept, but View.layout clears the request for a new pass after its listeners, so the
     * page stays where the old padding put it — the keyboard taken off twice, a strip under the header. [later] puts it
     * on the main loop's next turn, outside the pass.
     */
    fun apply(changed: Boolean, inLayout: Boolean, later: () -> Unit, now: () -> Unit) {
        if (!changed) return
        if (inLayout) later() else now()
    }
}
