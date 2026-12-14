package com.icons8.hub.mobile.hubview

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The list's skeleton the window draws is the shell's skeleton.json, read whole (the page's plates, both looks). */
class SkeletonViewTest {
    private fun file() = listOf("../../shell/skeleton.json", "../shell/skeleton.json", "mobile/shell/skeleton.json")
        .map(::File).first { it.isFile }.readText()

    @Test
    fun theShellsFileIsReadPlateByPlate() {
        val text = file()
        val s = SkeletonView.parse(text)
        assertNotNull(s)
        s!!
        val count = Regex("\\{\"(x|y)\"").findAll(text.substringAfter("\"plates\"")).count()
        assertEquals(count, s.plates.size)
        assertTrue(s.plates.all { (it.x == null) != (it.end == null) && it.w > 0 && it.h > 0 })
        assertTrue(s.listTop > 0 && s.fadeIn > 0 && s.fadeOut > 0)
        assertEquals(0xFFF1F1F3.toInt(), s.groundLight)
        assertEquals(0xFF121214.toInt(), s.groundDark)
        assertEquals(0x0F000000, s.plateLight)   // black at 0.06
        assertEquals(0x14FFFFFF, s.plateDark)    // white at 0.08
    }

    @Test
    fun theShellsFileHasThePagesBand() {
        val s = SkeletonView.parse(file())!!
        val b = s.shine
        assertNotNull("the band of light of the page's skeleton", b)
        b!!
        assertEquals(0x80FFFFFF.toInt(), b.light)   // white at 0.5 (127.5 rounds up)
        assertEquals(0x0FFFFFFF, b.dark)    // white at 0.06
        assertTrue(b.width > 0f && b.width < 1f && b.from < 0f && b.to > 1f && b.ms > 0L)
        assertTrue(s.listStart >= 0f && s.listEnd >= 0f)
    }

    @Test
    fun theBandIsWhereTheWallClockSaysAsOnThePage() {
        assertEquals(0.0, SkeletonView.phase(1_400_000L, 1400L), 1e-9)
        assertEquals(0.5, SkeletonView.phase(1_400_700L, 1400L), 1e-9)
        assertEquals(0.25, SkeletonView.phase(350L, 1400L), 1e-9)
    }

    @Test
    fun theBarIsLeftFreeOnlyWhereTheViewReachesUnderIt() {
        // the launch's cover takes its plates' top from where it stands in the window: edge to edge it leaves the whole
        // status bar free; inside a window padded by the bars (Capacitor's SystemBars before viewport-fit=cover), nothing —
        // also in the frame that changes one to the other, drawn before it is laid out
        assertEquals(136, SkeletonView.under(136, 0))
        assertEquals(0, SkeletonView.under(136, 136))
        assertEquals(36, SkeletonView.under(136, 100))
        assertEquals(0, SkeletonView.under(136, 200))
        assertEquals(0, SkeletonView.under(0, 0))
    }

    @Test
    fun aBandOtherThanALinearSweepIsNotDrawn() {
        val base = "{\"light\": [255, 255, 255, 0.5], \"dark\": [255, 255, 255, 0.06], \"width\": 0.4, \"from\": -1, \"to\": 2.5, \"ms\": 1400"
        assertNotNull(SkeletonView.shine(org.json.JSONObject("$base, \"easing\": \"linear\"}")))
        assertNull(SkeletonView.shine(org.json.JSONObject("$base, \"easing\": \"ease\"}")))
        assertNull(SkeletonView.shine(org.json.JSONObject("$base}")))
        assertNull(SkeletonView.shine(null))
    }

    @Test
    fun aBrokenFileDrawsNoPlates() {
        for (bad in listOf("", "{}", "[]", "{\"plates\": []}", "not json")) assertNull(bad, SkeletonView.parse(bad))
    }
}
