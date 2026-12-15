package com.icons8.hub.mobile.proxy

/**
 * What the proxy answers, apart from how the bytes move (LoopbackProxy carries them): where a request goes — the CSP
 * report kept here, the page's kept copy, or the hub — and what the hub's reply means — the sign-in passed, this phone
 * revoked, the copy kept or dropped, a body or none. Pure functions of the request and the reply: the page's kept files
 * are asked through [Kept], in the order and only as far as the decision needs them. JVM tests go through every branch.
 */
object Answer {
    /** The page's kept files (PageStore and the window's first asks), asked by [route] only as far as it needs. */
    interface Kept {
        /** The window's first ask of this file (true once per name: the ask is counted). */
        fun first(name: String): Boolean
        /** The copy kept for this language, or null. */
        fun copy(name: String, lang: String): PageStore.Entry?
        /** Any copy kept, whatever its language. */
        fun has(name: String): Boolean
    }

    sealed interface Route {
        /** The window's CSP report: logged here, 204, never to the hub. */
        object Report : Route
        /** The window's first ask of a kept file with a copy: the copy at once, the hub asked beside. */
        class Copy(val name: String, val entry: PageStore.Entry) : Route
        /**
         * To the hub. [kept] — a kept file (its answer decides the next start's copy); [whole] — nothing kept yet:
         * without the WebView's conditional headers, so that the whole answer comes, not a 304; [stream] — the hub's
         * page stream (ended when silent).
         */
        data class Hub(val kept: String?, val whole: Boolean, val stream: Boolean) : Route
    }

    /** What happens to the kept copy of a file after the hub's answer. */
    enum class CopyAct {
        /** Left as it is (not a kept file, or the hub's 304). */
        NONE,
        /** The answer is the new copy — if it fits (PageStore.MAX), else the copy goes. */
        KEEP,
        /** The copy goes (a refusal, a sign-in, any other answer). */
        DROP,
    }

    /** What the hub's reply means. */
    data class Reply(val signedIn: Boolean, val revoked: Boolean, val copy: CopyAct, val noBody: Boolean)

    /** What a revalidation of a kept copy decides: the copy's fate and whether this phone is revoked. */
    data class Recheck(val copy: CopyAct, val revoked: Boolean)

    /** Where a request goes. [web] — it came to the page's port; [kept] — null when the phone keeps no files. */
    fun route(web: Boolean, method: String, target: String, lang: String, kept: Kept?): Route {
        if (web && target.substringBefore('?') == Rules.REPORT) return Route.Report
        val name = if (kept != null && web && method == "GET") PageStore.name(target) else null
        if (name != null && kept!!.first(name)) kept.copy(name, lang)?.let { return Route.Copy(name, it) }
        val whole = name != null && !kept!!.has(name)
        return Route.Hub(name, whole, web && target.startsWith("/api/stream"))
    }

    /** The window shows a failed request's reason only for the page's own document (Files' is their sheet's). */
    fun failTells(web: Boolean, dest: String?): Boolean = dest == "document" && web

    /**
     * The hub's reply to a request that went to it ([kept] from its [Route.Hub]); [peek] — the start of its body, read
     * only for a JSON 403.
     */
    fun reply(web: Boolean, method: String, target: String, kept: String?, code: Int, contentType: String?,
              peek: () -> String): Reply {
        // the form passed: 303 to the page (its cookie is in the jar already); a wrong try is the form again (401, 429)
        val signedIn = web && method == "POST" && target.substringBefore('?') == LoopbackProxy.SIGNIN && code == 303
        val copy = when {
            kept == null || code == 304 -> CopyAct.NONE
            code == 200 -> CopyAct.KEEP
            else -> CopyAct.DROP
        }
        val noBody = method == "HEAD" || code == 204 || code == 304 || code in 100..199
        return Reply(signedIn, revoked(code, contentType, peek), copy, noBody)
    }

    /** The hub's answer to a kept copy asked beside: unchanged (304) — kept; another (200) — the new copy; else dropped. */
    fun recheck(code: Int, contentType: String?, peek: () -> String): Recheck = when (code) {
        304 -> Recheck(CopyAct.NONE, false)
        200 -> Recheck(CopyAct.KEEP, false)
        else -> Recheck(CopyAct.DROP, revoked(code, contentType, peek))
    }

    /** The hub no longer knows this phone: 403 with its JSON reason device_revoked. */
    fun revoked(code: Int, contentType: String?, peek: () -> String): Boolean =
        code == 403 && contentType?.startsWith("application/json") == true && peek().contains("\"device_revoked\"")
}
