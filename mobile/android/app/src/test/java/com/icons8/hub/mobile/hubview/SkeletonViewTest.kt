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
    fun aBrokenFileDrawsNoPlates() {
        for (bad in listOf("", "{}", "[]", "{\"plates\": []}", "not json")) assertNull(bad, SkeletonView.parse(bad))
    }
}
