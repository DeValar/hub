package com.icons8.hub.mobile.hubview

import java.net.URI

/**
 * What a window of a hub may load, and what it may hand to the system browser. Pure functions over URL strings, so the
 * JVM tests check every decision against the shared table mobile/test/links.json without a WebView. The WebView hands
 * over URLs it has already parsed (the WHATWG way); whatever java.net.URI cannot read is refused.
 *
 * A hub: its page and its Files, each an origin "http://127.0.0.1:<port>" of the app's loopback proxy.
 */
data class HubOrigins(val web: String, val files: String?) {
    val origins: List<String> = listOfNotNull(origin(web), files?.let { origin(it) })
}

object LinkPolicy {
    const val EXTERNAL_MAX = 2048
    private val EXTERNAL_SCHEMES = setOf("http", "https", "mailto")
    private val LOOPBACK_NAMES = setOf("localhost", "127.0.0.1", "::1", "0.0.0.0", "::")

    fun parse(url: String?): URI? {
        if (url.isNullOrEmpty()) return null
        return try {
            val u = URI(url)
            if (u.scheme == null) null else u
        } catch (e: Exception) {
            null
        }
    }

    /**
     * This phone by any spelling: localhost (and *.localhost), 127.x, ::1, 0.0.0.0, a v4 inside v6, and a host written
     * as one number (2130706433, 0x7f.1 — a browser reads it as an address). Another program on the phone may listen
     * there: an address of this machine never leaves the window.
     */
    fun isLoopback(u: URI): Boolean {
        val host = (u.host ?: u.rawAuthority?.substringAfterLast('@')?.substringBefore(':') ?: return false)
            .lowercase().removeSurrounding("[", "]").removeSuffix(".")
        if (host in LOOPBACK_NAMES || host.endsWith(".localhost")) return true
        if (Regex("""^127\.\d{1,3}\.\d{1,3}\.\d{1,3}$""").matches(host)) return true
        if (Regex("""^::(ffff:)?[0-9a-f.:]+$""").matches(host)) return true
        // a number, or dotted parts in hex or octal: not a name a person writes, a browser turns it into an address
        if (Regex("""^(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+)){0,3}$""").matches(host)) {
            return !Regex("""^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$""").matches(host) || host.startsWith("0.")
        }
        return false
    }

    /** May the system browser open it: http, https, mailto, short, no user or password, never this phone. */
    fun externalOk(url: String?): Boolean {
        if (url == null || url.isEmpty() || url.length > EXTERNAL_MAX) return false
        val u = parse(url) ?: return false
        val scheme = u.scheme.lowercase()
        if (scheme !in EXTERNAL_SCHEMES) return false
        if (scheme == "mailto") return true
        if (u.rawUserInfo != null || (u.rawAuthority ?: "").contains('@')) return false
        if (u.rawAuthority.isNullOrEmpty()) return false
        if (u.host == null && !(u.rawAuthority ?: "").startsWith("[")) {
            // java.net.URI leaves the host empty for names it does not take (underscores, a port glued to a name):
            // the browser would still read them — refuse, rather than guess
            return false
        }
        return !isLoopback(u)
    }

    fun isHub(url: String?, hub: HubOrigins): Boolean {
        val o = origin(url) ?: return false
        return o in hub.origins
    }

    /** A navigation of the window: "allow" (stays), "external" (the system browser), "deny". */
    fun navigation(url: String?, hub: HubOrigins, mainFrame: Boolean = true): String {
        val u = parse(url) ?: return if (!mainFrame && url == "about:blank") "allow" else "deny"
        if (isHub(url, hub)) return "allow"
        if (!mainFrame) {
            return if (u.scheme.equals("https", true) || url == "about:blank" || url == "about:srcdoc") "allow" else "deny"
        }
        return if (externalOk(url)) "external" else "deny"
    }

    /**
     * The page's own way to its list of hubs (the "Hubs" item of its ☰ menu, shown only to a window that says so in its
     * User-Agent): a main-frame link to this address, nothing after it. It closes the window like the back gesture does and
     * carries no data. An earlier app refuses the address as any other scheme.
     */
    const val HUBS_LINK = "hub-app:hubs"
    /** The hub's page or its sign-in form, not another document of its origin (a picture, a video, a file shown in the window). */
    fun isPage(url: String?): Boolean = parse(url)?.rawPath?.let { it in setOf("", "/", "/signin") } ?: false

    fun isHubsLink(url: String?): Boolean = url == HUBS_LINK

    /** window.open from the page: "hub" (loads in this window), "trampoline", "external", "deny". */
    fun windowOpen(url: String?, hub: HubOrigins): String {
        if (url == null || url == "" || url == "about:blank") return "trampoline"
        if (isHub(url, hub)) return "hub"
        return if (externalOk(url)) "external" else "deny"
    }
}

/** "scheme://host:port" of an http(s) URL with its port spelled out, or null. */
fun origin(url: String?): String? {
    val u = LinkPolicy.parse(url) ?: return null
    val scheme = u.scheme.lowercase()
    if (scheme != "http" && scheme != "https") return null
    val host = u.host?.lowercase() ?: return null
    val port = if (u.port != -1) u.port else if (scheme == "https") 443 else 80
    return "$scheme://$host:$port"
}
