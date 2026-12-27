package com.icons8.hub.mobile.hubview

import java.io.File
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test

/** The shared table mobile/test/links.json: the same cases every implementation of the policy must pass. */
class LinkPolicyTest {
    private val table: JSONObject by lazy {
        val f = listOf("../../test/links.json", "../test/links.json", "mobile/test/links.json").map { File(it) }.first { it.exists() }
        JSONObject(f.readText())
    }
    private val hub by lazy {
        val h = table.getJSONObject("hub")
        HubOrigins(h.getString("web"), h.getString("files"))
    }

    private fun strings(a: JSONArray) = (0 until a.length()).map { a.getString(it) }

    @Test
    fun externalOnlyHttpHttpsMailtoAndNeverThisPhone() {
        for (u in strings(table.getJSONArray("external_ok"))) assertEquals(u, true, LinkPolicy.externalOk(u))
        for (u in strings(table.getJSONArray("external_bad"))) assertEquals(u, false, LinkPolicy.externalOk(u))
        val long = "https://" + "a".repeat(table.getInt("external_max"))
        assertEquals(false, LinkPolicy.externalOk(long))
        assertEquals(false, LinkPolicy.externalOk(null))
    }

    @Test
    fun theTopFrameStaysOnTheHubsTwoOrigins() {
        val cases = table.getJSONArray("navigation")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONArray(i)
            assertEquals(c.toString(), c.getString(2), LinkPolicy.navigation(c.getString(0), hub, c.getBoolean(1)))
        }
    }

    @Test
    fun windowOpenLoadsTheHubHereAndTheRestInTheBrowser() {
        val cases = table.getJSONArray("window_open")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONArray(i)
            assertEquals(c.toString(), c.getString(1), LinkPolicy.windowOpen(c.getString(0), hub))
        }
    }

    @Test
    fun thePageAndItsSignInAreCoveredWhenTheyReloadAPictureIsNot() {
        val cases = table.getJSONArray("page")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONArray(i)
            assertEquals(c.toString(), c.getBoolean(1), LinkPolicy.isPage(c.getString(0)))
        }
        assertEquals(false, LinkPolicy.isPage(null))
    }

    @Test
    fun theHubsLinkIsTheCardsOwnAddressOnlyAndAnEarlierAppRefusesItLikeAnyScheme() {
        val cases = table.getJSONArray("hubs_link")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONArray(i)
            assertEquals(c.toString(), c.getBoolean(1), LinkPolicy.isHubsLink(c.getString(0)))
        }
        assertEquals(false, LinkPolicy.isHubsLink(null))
        assertEquals("deny", LinkPolicy.navigation(LinkPolicy.HUBS_LINK, hub, true))
    }
}
