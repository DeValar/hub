package com.icons8.hub.mobile.proxy

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

/** What the proxy answers (Answer), without sockets: every way a request goes and every reading of the hub's reply. */
class AnswerTest {
    /** Kept files as a test sets them; every ask is written down, in order. */
    private class Files(val first: Boolean = true, val copies: Map<String, String> = emptyMap(), val any: Boolean = false) : Answer.Kept {
        val asked = mutableListOf<String>()
        override fun first(name: String): Boolean { asked += "first $name"; return first }
        override fun copy(name: String, lang: String): PageStore.Entry? {
            asked += "copy $name $lang"
            return if (copies[name] == lang) PageStore.Entry(emptyList(), ByteArray(1), lang, "W/\"1\"") else null
        }
        override fun has(name: String): Boolean { asked += "has $name"; return any }
    }

    private fun hub(kept: String?, whole: Boolean = false, stream: Boolean = false) = Answer.Route.Hub(kept, whole, stream)

    @Test
    fun theWindowsCspReportStaysHereOnlyOnThePagesPort() {
        val f = Files()
        assertSame(Answer.Route.Report, Answer.route(true, "POST", "/api/app/csp", "", f))
        assertSame(Answer.Route.Report, Answer.route(true, "POST", "/api/app/csp?x=1", "", null))
        assertEquals(hub(null), Answer.route(false, "POST", "/api/app/csp", "", f))
        assertEquals(listOf<String>(), f.asked)   // no kept file asked for a report
    }

    @Test
    fun theFirstAskOfAKeptFileWithACopyInItsLanguageIsAnsweredFromThePhone() {
        val f = Files(copies = mapOf("doc" to "el"), any = true)
        val r = Answer.route(true, "GET", "/", "el", f)
        assertTrue(r is Answer.Route.Copy)
        assertEquals("doc", (r as Answer.Route.Copy).name)
        assertEquals(listOf("first doc", "copy doc el"), f.asked)
        assertTrue(Answer.route(true, "GET", "/i18n.json", "el", Files(copies = mapOf("i18n" to "el"))) is Answer.Route.Copy)
    }

    @Test
    fun aFirstAskWithACopyOfAnotherLanguageGoesToTheHubWithItsConditions() {
        val f = Files(copies = mapOf("doc" to "en"), any = true)
        assertEquals(hub("doc", whole = false), Answer.route(true, "GET", "/", "el", f))
        assertEquals(listOf("first doc", "copy doc el", "has doc"), f.asked)
    }

    @Test
    fun nothingKeptYetAsksTheHubForTheWholeAnswer() {
        val f = Files(any = false)
        assertEquals(hub("i18n", whole = true), Answer.route(true, "GET", "/i18n.json", "el", f))
        assertEquals(listOf("first i18n", "copy i18n el", "has i18n"), f.asked)
    }

    @Test
    fun aLaterAskGoesToTheHubAndNoCopyIsRead() {
        val f = Files(first = false, copies = mapOf("doc" to "el"), any = true)
        assertEquals(hub("doc", whole = false), Answer.route(true, "GET", "/", "el", f))
        assertEquals(listOf("first doc", "has doc"), f.asked)
        assertEquals(hub("doc", whole = true), Answer.route(true, "GET", "/", "el", Files(first = false)))
    }

    @Test
    fun onlyAGetOfThePagesOwnTwoFilesOnItsPortIsKept() {
        for ((web, method, target) in listOf(Triple(false, "GET", "/"), Triple(true, "POST", "/"), Triple(true, "HEAD", "/"),
            Triple(true, "GET", "/?x=1"), Triple(true, "GET", "/app.js"))) {
            val f = Files(copies = mapOf("doc" to ""), any = true)
            assertEquals("$web $method $target", hub(null), Answer.route(web, method, target, "", f))
            assertEquals(listOf<String>(), f.asked)
        }
        assertEquals(hub(null), Answer.route(true, "GET", "/", "", null))   // the phone keeps nothing
    }

    @Test
    fun theHubsPageStreamIsWatchedOnThePagesPortOnly() {
        assertEquals(hub(null, stream = true), Answer.route(true, "GET", "/api/stream?since=3", "", Files()))
        assertEquals(hub(null), Answer.route(false, "GET", "/api/stream", "", Files()))
        assertEquals(hub(null), Answer.route(true, "GET", "/api/state", "", Files()))
    }

    @Test
    fun aFailedRequestIsToldOnlyForThePagesOwnDocument() {
        assertTrue(Answer.failTells(true, "document"))
        assertFalse(Answer.failTells(false, "document"))   // Files' document: their sheet's
        assertFalse(Answer.failTells(true, "script"))
        assertFalse(Answer.failTells(true, null))
    }

    private val never: () -> String = { throw AssertionError("the body is read only for a JSON 403") }

    @Test
    fun theSignInPassesOnlyByTheFormsRedirectOnThePagesPort() {
        assertTrue(Answer.reply(true, "POST", "/signin", null, 303, null, never).signedIn)
        assertTrue(Answer.reply(true, "POST", "/signin?next=%2F", null, 303, null, never).signedIn)
        assertFalse(Answer.reply(true, "POST", "/signin", null, 401, null, never).signedIn)   // a wrong try: the form again
        assertFalse(Answer.reply(true, "POST", "/signin", null, 429, null, never).signedIn)
        assertFalse(Answer.reply(false, "POST", "/signin", null, 303, null, never).signedIn)
        assertFalse(Answer.reply(true, "GET", "/signin", null, 303, null, never).signedIn)
        assertFalse(Answer.reply(true, "POST", "/signin/x", null, 303, null, never).signedIn)
    }

    @Test
    fun aPhoneIsRevokedOnlyByTheHubsJsonRefusalSayingSo() {
        val json = "application/json; charset=utf-8"
        assertTrue(Answer.reply(false, "GET", "/x", null, 403, json) { "{\"error\":\"device_revoked\"}" }.revoked)
        assertFalse(Answer.reply(true, "GET", "/x", null, 403, json) { "{\"error\":\"forbidden\"}" }.revoked)
        assertFalse(Answer.reply(true, "GET", "/x", null, 403, "text/html", never).revoked)
        assertFalse(Answer.reply(true, "GET", "/x", null, 403, null, never).revoked)
        assertFalse(Answer.reply(true, "GET", "/x", null, 401, json, never).revoked)
    }

    @Test
    fun aKeptFilesCopyIsKeptByA200LeftByA304AndDroppedByAnythingElse() {
        val json = "application/json"
        assertEquals(Answer.CopyAct.KEEP, Answer.reply(true, "GET", "/", "doc", 200, "text/html", never).copy)
        assertEquals(Answer.CopyAct.NONE, Answer.reply(true, "GET", "/", "doc", 304, null, never).copy)
        assertEquals(Answer.CopyAct.DROP, Answer.reply(true, "GET", "/", "doc", 401, "text/html", never).copy)   // the sign-in
        assertEquals(Answer.CopyAct.DROP, Answer.reply(true, "GET", "/", "doc", 403, json) { "{\"error\":\"device_revoked\"}" }.copy)
        assertEquals(Answer.CopyAct.DROP, Answer.reply(true, "GET", "/", "doc", 500, null, never).copy)
        assertEquals(Answer.CopyAct.NONE, Answer.reply(true, "GET", "/x", null, 200, null, never).copy)
    }

    @Test
    fun anAnswerWithNoBodyIsSaidWithALengthOfNothing() {
        assertTrue(Answer.reply(true, "HEAD", "/x", null, 200, null, never).noBody)
        for (code in listOf(100, 101, 199, 204, 304)) assertTrue("$code", Answer.reply(true, "GET", "/x", null, code, null, never).noBody)
        for (code in listOf(200, 205, 303, 404, 500)) assertFalse("$code", Answer.reply(true, "GET", "/x", null, code, null, never).noBody)
    }

    @Test
    fun aCopyAskedBesideIsKeptReplacedOrDroppedAndARevokedPhoneIsSaid() {
        val json = "application/json"
        assertEquals(Answer.Recheck(Answer.CopyAct.NONE, false), Answer.recheck(304, null, never))
        assertEquals(Answer.Recheck(Answer.CopyAct.KEEP, false), Answer.recheck(200, "text/html", never))
        assertEquals(Answer.Recheck(Answer.CopyAct.DROP, true), Answer.recheck(403, json) { "{\"error\":\"device_revoked\"}" })
        assertEquals(Answer.Recheck(Answer.CopyAct.DROP, false), Answer.recheck(403, json) { "{}" })
        assertEquals(Answer.Recheck(Answer.CopyAct.DROP, false), Answer.recheck(401, "text/html", never))
        assertEquals(Answer.Recheck(Answer.CopyAct.DROP, false), Answer.recheck(500, null, never))
    }
}
