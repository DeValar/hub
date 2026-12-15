package com.icons8.hub.mobile.hubview

import org.junit.Assert.assertEquals
import org.junit.Test

/** The page's bottom padding under the keyboard: counted once, whether or not the phone also resized the window. */
class KeyboardTest {
    // a 2400 px screen, the keyboard (with the gesture bar under it) 880 px high: its top is at 1520
    private fun pad(ime: Int, containerBottom: Int, bars: Int = 60) = Keyboard.padding(bars, ime, containerBottom, 2400)

    @Test
    fun aWindowLeftWholeIsPaddedByTheKeyboard() {
        assertEquals(880, pad(ime = 880, containerBottom = 2400))
    }

    @Test
    fun aWindowResizedAboveTheKeyboardIsNotPaddedAgain() {
        // the phone cut the window to the keyboard's top and still reports the inset: the old padding (the inset as it
        // came, 880) left a strip of the page under the header and the black window below it
        assertEquals(0, pad(ime = 880, containerBottom = 1520))
        assertEquals(0, pad(ime = 880, containerBottom = 1520, bars = 0))
    }

    @Test
    fun aHalfResizedWindowIsPaddedByTheRest() {
        assertEquals(440, pad(ime = 880, containerBottom = 1960))
    }

    @Test
    fun noKeyboardIsTheBars() {
        assertEquals(60, pad(ime = 0, containerBottom = 2400))
        assertEquals(60, pad(ime = 0, containerBottom = 1520))
    }

    /**
     * The container as Android lays it out: a padding set inside its own layout pass (from a layout listener) is kept, but
     * View.layout clears the request for a new pass right after its listeners, so the children stay where the old padding
     * put them until something else asks for a layout.
     */
    private class Container(var height: Int) {
        var padding = 0
        var childBottom = 0
        var inLayout = false
        var wanted = false
        val posted = ArrayDeque<() -> Unit>()
        var listener: () -> Unit = {}

        fun padTo(p: Int) { if (p != padding) { padding = p; wanted = true } }
        fun layout() {
            inLayout = true
            childBottom = height - padding
            listener()
            wanted = false   // PFLAG_FORCE_LAYOUT is cleared after the listeners
            inLayout = false
        }
        /** the main loop: posted work, then a layout pass while one is asked for */
        fun settle() {
            repeat(10) {
                while (posted.isNotEmpty()) posted.removeFirst()()
                if (wanted) layout() else return
            }
            throw AssertionError("the padding never settles")
        }
    }

    @Test
    fun aWindowResizedAfterTheInsetMovesThePageOnce() {
        // the emulator's case: the inset (796) comes while the container is still the whole screen (2215), then the system
        // cuts the root above the keyboard (1419) — the listener finds the padding is now 0 inside that layout pass
        val c = Container(height = 2215)
        var ime = 0
        fun pad() {
            val p = Keyboard.padding(0, ime, c.height, 2215)
            Keyboard.apply(p != c.padding, c.inLayout, { c.posted.add(::pad) }, { c.padTo(p) })
        }
        c.listener = ::pad
        c.layout()
        ime = 796
        pad()
        c.settle()
        assertEquals(796, c.padding)
        c.height = 1419
        c.layout()
        c.settle()
        assertEquals(0, c.padding)
        assertEquals(1419, c.childBottom)   // the old code left the page at 1419 - 796: a strip under the header
    }

    @Test
    fun aPaddingFoundOutsideALayoutIsSetAtOnce() {
        val c = Container(height = 2400)
        var set = 0
        Keyboard.apply(true, c.inLayout, { c.posted.add {} }, { set++ })
        assertEquals(1, set)
        assertEquals(0, c.posted.size)
        Keyboard.apply(false, c.inLayout, { c.posted.add {} }, { set++ })   // unchanged: nothing to do
        Keyboard.apply(false, true, { c.posted.add {} }, { set++ })
        assertEquals(1, set)
        assertEquals(0, c.posted.size)
    }

    @Test
    fun aWindowAboveTheKeyboardIsNotCovered() {
        // the top half of a split screen: the keyboard is under it, the inset the system gives is none or less than the gap
        assertEquals(0, pad(ime = 880, containerBottom = 1200))
    }
}
