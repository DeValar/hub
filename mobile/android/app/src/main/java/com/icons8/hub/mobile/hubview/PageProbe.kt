package com.icons8.hub.mobile.hubview

/**
 * What a document of the hub's own origin, finished loading, tells the window. The probe's answer is
 * "<style sheets>,<html.app-switch>,<meta hub-app-switcher>" (the script in HubWindow.onPageFinished). Pure, so the JVM
 * tests check it without a WebView.
 */
object PageProbe {
    /**
     * stripGone: whether the strip with the hub's name goes (null: not the hub's page — no styles, the proxy's error page;
     * the window shows the strip over it, HubWindow.onPageFinished). It is decided for every such document, the loading screen gone or not: a hub behind a sign-in
     * on another origin is shown (ready) before its own page arrives, and its page decides the strip then.
     * waits: whether the loading screen moves on to waiting for the hub's first state (only while it still loads).
     */
    data class Steps(val stripGone: Boolean?, val waits: Boolean)

    fun steps(answer: String?, loading: Boolean, hubs: Int, listener: Boolean): Steps {
        val seen = answer?.trim('"')?.split(',') ?: emptyList()
        if ((seen.getOrNull(0)?.toIntOrNull() ?: 0) <= 0) return Steps(null, false)
        val pageHasHubs = seen.getOrNull(1) == "true"
        // the page draws its switcher wherever it has the channel (the message listener), with any number of hubs and
        // without the hub's name from the document-start script too (it falls back to its own); no listener: only "Hubs"
        val pageSwitches = seen.getOrNull(2) == "page" && listener
        return Steps(pageSwitches || (pageHasHubs && hubs <= 1), loading)
    }
}
