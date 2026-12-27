package com.icons8.hub.mobile.hubview

import android.content.pm.ApplicationInfo
import android.os.SystemClock
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.icons8.hub.mobile.MainActivity
import com.icons8.hub.mobile.channel.Channel
import com.icons8.hub.mobile.channel.DeviceKeys
import com.icons8.hub.mobile.channel.Direct
import com.icons8.hub.mobile.channel.Hello
import com.icons8.hub.mobile.channel.HubClient
import com.icons8.hub.mobile.channel.HubCookies
import com.icons8.hub.mobile.channel.HubPaths
import com.icons8.hub.mobile.channel.LocalNet
import com.icons8.hub.mobile.channel.PathState
import com.icons8.hub.mobile.channel.Seal
import com.icons8.hub.mobile.proxy.LoopbackProxy
import com.icons8.hub.mobile.proxy.PageStore
import java.io.File
import java.net.InetSocketAddress
import java.util.concurrent.atomic.AtomicReference

/**
 * The shell's handle on the hubs' windows: open(hub), close() and drop(hub); back come only events — "closed" (the
 * person went back to the list, or to another hub), "failed" (the channel could not bring the page: its reason) and
 * "revoked" (the hub no longer knows this phone). The bridge lives only in the shell's own WebView: the hub's windows
 * have none.
 *
 * A window whose page is there lives on hidden when the person leaves it (Live): opened again — from the list, the
 * strip's menu, a push — it is shown as it was, with no hello and no loading. At most LIVE windows live; the one shown
 * longest ago goes first, all hidden ones go when the system is short of memory or takes their page's process.
 *
 * A paired hub comes as {id: route, name, channel: {s, k}, ports: {web, files}}: the window loads the loopback proxy,
 * the proxy carries the page over the pinned channel. A debug build also takes channel.dial ("127.0.0.1:<port>", a
 * stand behind `adb reverse`) and a plain loopback hub {id, name, web, files} without a channel.
 */
@CapacitorPlugin(name = "HubView")
class HubViewPlugin : Plugin() {
    /** One hub's window and what serves it; `sig` — what it was opened with (another channel or address: opened anew). */
    private inner class Live(val window: HubWindow, val proxy: LoopbackProxy?, val paths: HubPaths?, val sig: String) {
        val id get() = window.hub.id
        var pending: PluginCall? = null
        var retry: (() -> Unit)? = null
        /** the hello under way (a token of its ask), null — none: answered, failed or out of its time */
        /** taken (set back to null) by whichever comes first, the hello's answer on its thread or the UI thread, or its
         *  time limit on the UI thread: compareAndSet, so never both */
        val asking = AtomicReference<Any?>(null)
        /** the hello's limit beside a kept page: what it says at HELLO_FOR, if anything (UI thread) */
        var limit = HelloLimit()
        val ready get() = window.loading.stage == LoadingView.Stage.READY
        /** the window's refusal ("revoked", a changed key) is said once: the hello, the kept files' ask and the page's
         *  own requests may all meet it */
        val told = java.util.concurrent.atomic.AtomicBoolean()
    }

    /** A window's refusal to the shell, once per window. */
    private fun tell(e: Live, event: String, reason: String? = null) {
        if (!e.told.compareAndSet(false, true)) return
        notifyListeners(event, JSObject().put("id", e.id).apply { reason?.let { put("reason", it) } })
    }

    // by id, the order they were shown in (the last shown last)
    private val live = LinkedHashMap<String, Live>()
    private var shown: Live? = null
    private val ui = android.os.Handler(android.os.Looper.getMainLooper())

    private fun debuggable() = (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0

    override fun load() {
        super.load()
        wipeLeft()   // a store an earlier unpairing could not delete (a window still held it then)
    }

    // the windows are looked at and changed on the main thread only (the plugin's calls come on its own thread)
    @PluginMethod
    fun open(call: PluginCall) = activity.runOnUiThread { openNow(call) }

    /** The shell has started and shows its own screen (no hub opens by itself, a link asks first, a hub failed to open): the
     *  launch's skeleton over it goes. */
    @PluginMethod
    fun launched(call: PluginCall) = activity.runOnUiThread {
        (activity as? MainActivity)?.uncover(true)
        call.resolve()
    }

    private fun openNow(call: PluginCall) {
        val id = call.getString("id")
        val name = call.getString("name") ?: ""
        if (id.isNullOrEmpty()) return call.reject("bad hub", "bad_hub")
        val ch = call.getObject("channel")
        val address = call.getString("address")
        val sig = ch?.let { "c " + it.getString("s") + " " + it.getString("k") + " " + it.getString("dial") }
            ?: address?.let { "a $it" } ?: ("l " + call.getString("web") + " " + call.getString("files"))
        // a paired hub on a WebView without profiles, a second one paired since: none opens, its window kept alive from
        // when it was the only one included (that window would show while the shell says the WebView is too old)
        if (ch != null && !profilesIsolated() && pairedHubs() > 1) {
            return call.reject("the system WebView has no profiles: one store for every hub", "webview_old")
        }
        // its window alive (hidden, or this one): shown as it was, at the place asked
        if (again(call, id, sig)) return
        if (ch != null) return openChannel(call, id, name, ch, sig)
        // a hub by its own address: its page in the window as a browser would load it, no hello, no key, no proxy
        if (address != null) return openAddress(call, id, name, address, sig)
        val web = call.getString("web")
        val files = call.getString("files")
        // without a channel: only a debug build, only this phone's loopback
        if (!debuggable() || origin(web)?.startsWith("http://127.0.0.1:") != true ||
            (files != null && origin(files)?.startsWith("http://127.0.0.1:") != true)) {
            return call.reject("bad hub", "bad_hub")
        }
        show(call, HubWindow.Hub(id, name, web!!, files, to = call.getString("to")), null, null, sig)
    }

    /** A live window of this hub opened the same way: on the screen at once. -> false when there is none. */
    private fun again(call: PluginCall, id: String, sig: String): Boolean {
        val e = live[id] ?: return false
        if (e.sig != sig || !(e.ready || e.window.reloading)) return false
        bringUp(e, call)
        call.getString("to")?.let { e.window.go(it) }
        com.icons8.hub.mobile.push.Pushes(activity).clearHub(id)
        call.resolve(answer(e, false))
        return true
    }

    private fun answer(e: Live, updateApp: Boolean) = JSObject().put("id", e.id).put("web", e.window.hub.web).put("updateApp", updateApp)
        .apply { e.proxy?.let { p -> put("ports", JSObject().put("web", p.webPort).put("files", p.filesPort)) } }

    /** http(s) and a host, nothing else of a link's (no user, no path): the origin the window loads. */
    private fun openAddress(call: PluginCall, id: String, name: String, address: String, sig: String) {
        val u = LinkPolicy.parse(address)
        val scheme = u?.scheme?.lowercase()
        if (u == null || (scheme != "http" && scheme != "https") || u.host.isNullOrEmpty() || u.rawUserInfo != null ||
            !(u.rawPath.isNullOrEmpty() || u.rawPath == "/") || u.rawQuery != null || u.rawFragment != null) {
            return call.reject("bad hub", "bad_hub")
        }
        val web = scheme + "://" + u.rawAuthority
        show(call, HubWindow.Hub(id, name, web, null, direct = true), null, null, sig)
    }

    /** Each hub's window has its own WebView profile (cookies, storage, cache) only where the system WebView has
     * profiles (MULTI_PROFILE, WebView 110+). Without them every hub shares one store: with a single hub there is no
     * other hub's data in it, so it opens; with two or more none opens until the WebView is updated (the audit, 08.12).
     * A debug build takes <files>/e2e-no-multi-profile for a WebView without profiles. */
    private fun profilesIsolated() = androidx.webkit.WebViewFeature.isFeatureSupported(androidx.webkit.WebViewFeature.MULTI_PROFILE) &&
        !(debuggable() && File(context.filesDir, "e2e-no-multi-profile").exists())

    /** A debug build's e2e of a window as it was before anything was kept (<files>/e2e-nothing-kept): its loading screen,
     *  its hello before the page — no kept document, no mark for the page to keep its first screen, no life hidden. */
    private fun keepsNothing() = debuggable() && File(context.filesDir, "e2e-nothing-kept").exists()

    private fun pairedHubs() = File(context.filesDir, "hubs").listFiles()
        ?.count { File(com.icons8.hub.mobile.channel.Slots.dir(it), "device").isFile } ?: 0

    private fun openChannel(call: PluginCall, route: String, name: String, ch: JSObject, sig: String) {
        val dial = ch.getString("dial")?.takeIf { debuggable() }?.let {
            val host = it.substringBeforeLast(':')
            val port = it.substringAfterLast(':').toIntOrNull() ?: return call.reject("bad dial", "bad_hub")
            if (host != "127.0.0.1") return call.reject("bad dial", "bad_hub")
            InetSocketAddress(host, port)
        }
        val channel = try {
            Channel(route, ch.getString("s") ?: "", ch.getString("k") ?: "", dial)
        } catch (e: IllegalArgumentException) {
            return call.reject("bad channel: ${e.message}", "bad_hub")
        }
        // its own ports again: the window of before (a failed one, another channel) lets them go first; the keys, the
        // cookies and the proxy are made off the main thread, the window then on it
        live[route]?.let { end(it, "replaced") }
        kotlin.concurrent.thread(name = "hub-open") {
            try {
                openChannelAnew(call, route, name, channel, sig)
            } catch (e: Exception) {
                call.reject("open: $e", "channel")
            }
        }
    }

    private fun openChannelAnew(call: PluginCall, route: String, name: String, channel: Channel, sig: String) {
        val dir = File(context.filesDir, "hubs/$route").apply { mkdirs() }
        val cookies = HubCookies(File(dir, "cookies.bin"), Seal::seal, Seal::open)
        val keys = DeviceKeys(com.icons8.hub.mobile.channel.Slots.alias(context, route))
        val client = HubClient.build(channel, keys, cookies)
        val store = if (keepsNothing()) null else PageStore(File(dir, "page"))
        val data = if (keepsNothing()) null else com.icons8.hub.mobile.proxy.HubData.of(context, route)
        // the hub's two ways (hub spec d3212826 §5): the direct port at home its last hello named, until hello says again
        val net = localNet()
        var own: HubPaths? = null
        val hubPaths = HubPaths(channel, client, keys, cookies, network = { net.factory() }) { files, way ->
            own?.let { pathChanged(route, it, files, way) }
        }
        own = hubPaths
        ways.add(hubPaths)
        hubPaths.learned(savedDirect(route))
        val ports = call.getObject("ports")
        var me: Live? = null
        val events = object : LoopbackProxy.Events {
            // the page's own document could not come: a changed key is the list's to say (the window closes); the rest
            // — no network, no hub, a broken channel — the window's loading screen says, with "Try again"
            override fun failed(reason: String) {
                if (reason == "key_changed") me?.let { tell(it, "failed", reason) }
                else activity.runOnUiThread { me?.takeIf { live[route] === it }?.window?.loading?.failed(reason) }
            }
            override fun revoked() { me?.let { tell(it, "revoked") } }
            override fun signedIn() { me?.let { signedIn(it, hubPaths, channel.webBase) } }
        }
        // the proxy and the window at once — the person sees the hub's name and "Connecting…" — then the hub's hello:
        // a hub too old, a phone unpaired, a changed key go back to the list; no network or no hub — the window says
        // so with "Try again"; an app below mobile_min opens the hub and is told to update. A hub whose page the phone
        // keeps (PageStore) starts its page at once, its hello beside: its refusals close the window all the same
        if (debuggable()) {   // the e2e's short silence for a dead stream (seconds)
            LoopbackProxy.streamSilence = File(context.filesDir, "e2e-stream-silence").takeIf { it.isFile }
                ?.readText()?.trim()?.toLongOrNull() ?: 45L
        }
        val p = LoopbackProxy(client, channel.webBase, channel.filesBase, events,
            ports?.optInt("web", 0) ?: 0, ports?.optInt("files", 0) ?: 0, hubPaths, store, data)
        p.start()
        val hub = HubWindow.Hub(route, name, p.rules.localWeb, p.rules.localFiles, p.secret, call.getString("to"),
            data = data != null)
        val kept = store != null && store.has("doc") && store.has("i18n")
        show(call, hub, p, hubPaths, sig) { e -> me = e; hello(call, e, hubPaths, channel.webBase, kept) }
    }

    // ---- the direct way at home (hub spec d3212826 §5): the network, the permission, the label, the stream moved

    private var net: LocalNet? = null
    /** every hub's ways from the moment they are made (a window being made is not among `live` yet): the network's news
     *  is theirs too — the first one comes right after LocalNet starts */
    private val ways = java.util.concurrent.CopyOnWriteArraySet<HubPaths>()

    /** both destinations of every hub start over; the pages' streams follow the new way */
    private fun startOver() {
        for (p in ways) p.reset()
        activity?.runOnUiThread { for (e in live.values.toList()) reroute(e) }
    }

    private fun localNet(): LocalNet = net ?: LocalNet(context) { startOver() }   // a new network
        .also { net = it; it.start() }

    /** back from the background: the network may be another one (the phone left home or came back) */
    override fun handleOnResume() {
        super.handleOnResume()
        if (ways.isNotEmpty()) startOver()
    }

    private fun directPrefs() = context.getSharedPreferences("hub-direct", android.content.Context.MODE_PRIVATE)

    /** the direct port the hub's last hello named — at home without the internet hello cannot come, this can */
    private fun savedDirect(route: String): Direct? = try {
        directPrefs().getString(route, null)?.let { Direct.parse(org.json.JSONObject(it)) }
    } catch (e: org.json.JSONException) {
        null
    }

    private fun keepDirect(route: String, d: Direct?) {
        directPrefs().edit().apply { if (d == null) remove(route) else putString(route, d.toJson().toString()) }.apply()
    }

    /** a destination's way changed: the shell's list says how the hub is reached; direct now — the stream moves too */
    // (from the hub's own ways, not its window: the first change comes while the window is still being made)
    private fun pathChanged(route: String, p: HubPaths, files: Boolean, way: PathState.Way) {
        // a direct port known, Wi-Fi there, the local network not allowed: through the service, and the list says why
        val denied = p.direct != null && net?.present() == true && net?.allowed() == false
        notifyListeners("path", JSObject().put("id", route).put("web", if (denied) "relay" else p.web.way.name.lowercase())
            .put("files", p.files.way.name.lowercase()).put("allowed", !denied))
        if (way == PathState.Way.DIRECT && !files) activity?.runOnUiThread { live[route]?.takeIf { it.paths === p }?.let { reroute(it) } }
    }

    /** the page's stream to the way the proxy takes now, with no break: the keeper's connection (spec d3626933 §2.2)
     *  and the page's own (window.__hubReroute; a page following the keeper leaves it to the keeper) */
    private fun reroute(e: Live) {
        e.proxy?.reroute()
        activity?.runOnUiThread { if (live[e.id] === e) e.window.web.evaluateJavascript("window.__hubReroute && window.__hubReroute()", null) }
    }

    /**
     * Android 17+: the local network needs the person's yes. Asked once, the first time the hub named a direct port
     * while the phone is on Wi-Fi — the app's own words first (what it gives), then the system's question; meanwhile
     * the hub comes through the service. Yes — the ways start over (direct now); no — the service, not asked again
     * (the system's settings can still allow it).
     */
    private fun askLocalNetwork(d: Direct?) {
        val n = net ?: return
        if (d == null || n.allowed() || !n.present() || directPrefs().getBoolean(ASKED, false)) return
        directPrefs().edit().putBoolean(ASKED, true).apply()
        val a = activity as? MainActivity ?: return
        a.runOnUiThread {
            android.app.AlertDialog.Builder(a)
                .setTitle(com.icons8.hub.mobile.R.string.direct_ask_title)
                .setMessage(com.icons8.hub.mobile.R.string.direct_ask_text)
                .setPositiveButton(com.icons8.hub.mobile.R.string.direct_ask_yes) { _, _ ->
                    a.askPermission(LocalNet.PERMISSION) { ok -> if (ok) startOver() }
                }
                .setNegativeButton(com.icons8.hub.mobile.R.string.direct_ask_no, null)
                .show()
        }
    }

    /** The hello failed or never came: the window says why, with "Try again" (the hello anew). */
    private fun helloFailed(call: PluginCall, e: Live, hubPaths: HubPaths, webBase: String, reason: String) {
        e.window.loading.failed(reason)
        e.retry = { e.window.loading.connecting(); hello(call, e, hubPaths, webBase, false) }
    }

    /**
     * The hello beside a kept page failed early (a blip of the network): asked again until its limit. One answered — any
     * answer: the hub is there — and the limit says nothing; a big hub's state has its own longer one (STATE_FOR), and a
     * refusal is said by the page's own requests, as after signedIn.
     */
    private fun askAgain(e: Live, hubPaths: HubPaths, webBase: String, ask: Any, until: Long) =
        kotlin.concurrent.thread(name = "hub-hello-again") {
            while (e.asking.get() === ask && SystemClock.elapsedRealtime() + AGAIN_AFTER < until) {
                Thread.sleep(AGAIN_AFTER)
                if (e.asking.get() !== ask) return@thread
                val heard = try {
                    Hello.ask({ hubPaths.execute(false, it) }, webBase, appVersion())
                    true
                } catch (ex: Exception) {
                    false   // a status of something in front of a hub that is out (a 502) is no answer of the hub
                }
                if (heard) return@thread activity.runOnUiThread { if (e.asking.get() === ask) e.limit.heard() }
            }
        }

    /**
     * Asks the hub's hello (again after "Try again"), then loads its page — or says why not. `beside`: the page is
     * started at once (the phone keeps its document) and the hello only says no, or that the app is old.
     */
    private fun hello(call: PluginCall, e: Live, hubPaths: HubPaths, webBase: String, beside: Boolean) {
        e.retry = null
        e.limit = HelloLimit()
        if (beside) {   // the page from the phone at once; the open call is answered when the hello is in
            startPage(e)
            // the page's own failure before the hello is in: "Try again" loads it anew, a wait the limit does not judge
            e.retry = { e.limit.retried(); startPage(e) }
        }
        // a hub that takes the connection and never answers: the hello has HELLO_FOR, then the window says the hub is out
        // of reach, with "Try again" (a late answer is let go). Beside a page from the phone only while the window's screen
        // still covers it: a page shown says the hub's state itself, one held by a hub that takes its requests and never
        // answers would keep the skeleton for the state's whole STATE_FOR (the owner, 16.12)
        val ask = Any()
        e.asking.set(ask)
        val until = SystemClock.elapsedRealtime() + HELLO_FOR
        ui.postDelayed({
            if (live[e.id] !== e || e.asking.get() !== ask) return@postDelayed
            // (a failure the screen says already, a page that was on the screen, a hub that answered a hello asked again:
            // nothing — HelloLimit)
            val l = e.window.loading
            val why = if (beside) e.limit.due(l.covering, l.stage == LoadingView.Stage.FAILED, l.seen) else "unreachable"
            if (why == null) {
                // after an early failure the open was answered already: the hello is over (its asking again too)
                if (e.limit.why != null) e.asking.compareAndSet(ask, null)
                return@postDelayed
            }
            if (!e.asking.compareAndSet(ask, null)) return@postDelayed
            helloFailed(call, e, hubPaths, webBase, why)
        }, HELLO_FOR)
        kotlin.concurrent.thread(name = "hub-hello") {
            val hello = try {
                Hello.ask({ hubPaths.execute(false, it) }, webBase, appVersion())
            } catch (ex: Exception) {
                if (e.asking.get() !== ask) return@thread
                val reason = LoopbackProxy.reason(ex)
                if (reason == "key_changed") {   // (the call answered first: the list's closing would answer "closed")
                    // answered: the hello's time limit must not turn it into "The hub does not answer" (nor come first)
                    if (!e.asking.compareAndSet(ask, null)) return@thread
                    pendingDone(e, call) { it.reject(reason, reason) }
                    return@thread tell(e, "failed", reason)
                }
                return@thread activity.runOnUiThread {
                    if (live[e.id] !== e || e.asking.get() !== ask) return@runOnUiThread
                    // the page on its way from the phone shows the channel's state itself; the call is answered as opened.
                    // The hello's limit stays: a page the screen still covers by then is said out of reach (a request that
                    // gives up before it would otherwise leave the skeleton to the state's longer limit — the owner, 16.12)
                    if (beside) {
                        e.limit.failedEarly(reason)
                        askAgain(e, hubPaths, webBase, ask, until)
                        return@runOnUiThread begin(call, e, false, started = true)
                    }
                    if (!e.asking.compareAndSet(ask, null)) return@runOnUiThread
                    helloFailed(call, e, hubPaths, webBase, reason)
                }
            }
            if (e.asking.get() !== ask) return@thread   // too late: the window said the hub is out of reach
            // answers that end the open here (the app or the hub too old, the phone's key revoked): the hello's time limit
            // must not come after them with "The hub does not answer", nor between the check and the answer; the others take
            // it on the UI thread with their step
            if ((hello == Hello.Answer.HubTooOld || hello == Hello.Answer.Revoked) && !e.asking.compareAndSet(ask, null)) return@thread
            when (hello) {
                Hello.Answer.HubTooOld -> return@thread activity.runOnUiThread {
                    pendingDone(e, call) { it.reject("hub_old", "hub_old") }   // the list says it
                    if (live[e.id] === e) end(e, "hub_old", notify = shown === e)
                }
                Hello.Answer.Revoked -> {
                    pendingDone(e, call) { it.reject("revoked", "revoked") }
                    return@thread tell(e, "revoked")
                }
                // the hub's page has a password: its own form is its page "/" (wrong tries and the lock as in a browser),
                // shown in the window; once passed, the proxy says so (signedIn) and hello is asked again. A page started
                // from the phone's copy goes: it would show the hub as last seen until its stream failed
                Hello.Answer.SignIn -> return@thread activity.runOnUiThread {
                    if (live[e.id] !== e || !e.asking.compareAndSet(ask, null)) return@runOnUiThread
                    e.proxy?.answerFromHub()   // the start below is not answered from the phone either
                    begin(call, e, false)
                }
                is Hello.Answer.Ok -> {
                    hubPaths.learned(hello.direct)
                    keepDirect(e.id, hello.direct)
                    askLocalNetwork(hello.direct)
                }
            }
            activity.runOnUiThread {
                if (live[e.id] !== e || !e.asking.compareAndSet(ask, null)) return@runOnUiThread
                val updateApp = (hello as Hello.Answer.Ok).updateApp
                begin(call, e, updateApp, started = beside)
                if (updateApp) {
                    android.widget.Toast.makeText(activity, com.icons8.hub.mobile.R.string.update_app, android.widget.Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    /**
     * The hub's sign-in form let this phone in (the proxy's jar has the cookie): hello again for what the first one
     * could not say — the direct way at home, an app below the hub's floor — and the push token to this hub, which
     * refused it (401) until now. A refusal of this hello is said by the page's own requests, as for any page.
     */
    private fun signedIn(e: Live, hubPaths: HubPaths, webBase: String) {
        activity.runOnUiThread { if (live[e.id] === e) e.window.signedIn() }
        kotlin.concurrent.thread(name = "hub-hello") {
            val hello = try {
                Hello.ask({ hubPaths.execute(false, it) }, webBase, appVersion())
            } catch (ex: Exception) {
                null
            }
            if (hello is Hello.Answer.Ok) {
                hubPaths.learned(hello.direct)
                keepDirect(e.id, hello.direct)
                askLocalNetwork(hello.direct)
                if (hello.updateApp) activity.runOnUiThread {
                    android.widget.Toast.makeText(activity, com.icons8.hub.mobile.R.string.update_app, android.widget.Toast.LENGTH_LONG).show()
                }
            }
            com.icons8.hub.mobile.push.Pushes.registerNow(context, e.id)
        }
    }

    /** The page starts (`started`: it did already, from the phone) and the open call is answered — its ports: the same
     *  origins next time, the WebView's cache stays. */
    private fun begin(call: PluginCall, e: Live, updateApp: Boolean, started: Boolean = false) {
        if (!started) startPage(e)
        // "Try again" on the page's own failure: a new wait, the earlier hello's limit (kept armed after its early
        // failure) does not judge it
        e.retry = { e.asking.set(null); startPage(e) }
        pendingDone(e, call) { it.resolve(answer(e, updateApp)) }
    }

    private fun startPage(e: Live) = e.window.start()

    // ---- the open call: answered once — when the page starts, or with why not (the window closed first: "closed")

    private var quiet = false

    private fun pendingDone(e: Live, call: PluginCall, answer: (PluginCall) -> Unit) {
        synchronized(this) {
            if (e.pending !== call) return
            e.pending = null
        }
        answer(call)
    }

    private fun appVersion(): String = try {
        context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "0"
    } catch (e: Exception) {
        "0"
    }

    /**
     * The window on the screen with its loading screen; then — a channel's hub: its hello (`then`), the call answered
     * when the page starts; a plain loopback hub (a debug build) and a hub by address: its page at once.
     */
    private fun show(call: PluginCall, hub: HubWindow.Hub, p: LoopbackProxy?, paths: HubPaths?, sig: String,
                     then: ((Live) -> Unit)? = null): Live? {
        val activity = activity as MainActivity
        var made: Live? = null
        val build = {
            live[hub.id]?.let { end(it, "replaced") }
            val w = HubWindow(activity, activity.windowHost(::closed, { id -> live[id]?.retry?.invoke() }, ::gone),
                // the page keeps its first screen only in a store of the hub's own (a profile): a WebView without them
                // shares one store, whose hub's storage could not be told apart and deleted alone
                hub.copy(hubs = hubsOf(call)), keeps = !keepsNothing() && profilesIsolated())
            val e = Live(w, p, paths, sig)
            made = e
            live[hub.id] = e
            bringUp(e, null)
            com.icons8.hub.mobile.push.Pushes(activity).clearHub(hub.id)   // its banners are no news once it is open
            if (then == null) {
                startPage(e)
                e.retry = { startPage(e) }
                call.resolve(JSObject().put("id", hub.id).put("web", hub.web).put("updateApp", false))
            } else {
                synchronized(this) { e.pending = call }
                then(e)
            }
        }
        if (android.os.Looper.myLooper() == android.os.Looper.getMainLooper()) build() else activity.runOnUiThread(build)
        return made
    }

    /** `e` on the screen, the last one shown: the window that was there leaves for good or hidden (its page there). */
    private fun bringUp(e: Live, call: PluginCall?) {
        val was = shown
        if (was != null && was !== e) quietly { was.window.close("replaced") }
        call?.let { e.window.hubs = hubsOf(it) }
        live.remove(e.id)
        live[e.id] = e
        shown = e
        e.window.show()
        trim()
    }

    /** At most LIVE windows: the ones shown longest ago end first (never the one on the screen). */
    private fun trim(keep: Int = LIVE) {
        val over = live.values.filter { it !== shown }.take(maxOf(0, live.size - keep))
        for (e in over) end(e, "memory", notify = false)
    }

    /** The system is short of memory (MainActivity.onTrimMemory): every hidden window ends, the one shown stays. */
    fun trimHidden() = activity?.runOnUiThread { trim(1) }

    /** The shell's hubs (id, name, colour) for the window's list: bad entries are left out, at most 50. */
    private fun hubsOf(call: PluginCall): List<HubWindow.Entry> {
        val a = call.getArray("hubs") ?: return emptyList()
        return (0 until minOf(a.length(), 50)).mapNotNull { i ->
            val o = a.optJSONObject(i) ?: return@mapNotNull null
            val id = o.optString("id")
            if (id.isEmpty()) null else HubWindow.Entry(id, o.optString("name").take(80), HubColor.parse(o.optString("color", null)))
        }
    }

    /**
     * The shell leaves the window on the screen (no id), or ends one hub's window for good ({id, drop: true}: its
     * channel failed, the hub no longer knows this phone).
     */
    @PluginMethod
    fun close(call: PluginCall) {
        val id = call.getString("id")
        val drop = call.getBoolean("drop", false) == true
        activity.runOnUiThread {
            val e = if (id != null) live[id] else shown
            when {
                e == null -> {}
                drop -> end(e, "shell", notify = shown === e)
                shown === e -> e.window.close("shell")
            }
            call.resolve()
        }
    }

    /**
     * The hub is forgotten on this phone (unpaired here, or by the hub): its window ends and its WebView store goes —
     * cookies, storage (the page's kept first screen, appcache.js), cache. {id, ports: {web, files}}: the ports name
     * the hub's origins in a WebView without profiles, where only those origins' storage can go.
     */
    @PluginMethod
    fun drop(call: PluginCall) {
        val id = call.getString("id")
        if (id.isNullOrEmpty()) return call.reject("bad hub", "bad_hub")
        val ports = call.getObject("ports")
        activity.runOnUiThread {
            live[id]?.let { end(it, "forgotten", notify = shown === it) }
            File(context.filesDir, "hubs/$id/page").deleteRecursively()
            com.icons8.hub.mobile.proxy.HubData.forget(context, id)   // what its page kept: the key, then the folder
            wipe(id, listOfNotNull(ports?.optInt("web", 0), ports?.optInt("files", 0)).filter { it > 0 })
            call.resolve()
        }
    }

    private fun wipePrefs() = context.getSharedPreferences("hub-wipe", android.content.Context.MODE_PRIVATE)

    /** The hub's WebView store: its profile; without profiles — its two origins' storage. Retried at the next start
     *  when the profile is still held. */
    private fun wipe(id: String, ports: List<Int>) {
        val name = HubWindow.profileOf(id)
        if (androidx.webkit.WebViewFeature.isFeatureSupported(androidx.webkit.WebViewFeature.MULTI_PROFILE)) {
            val gone = try {
                val store = androidx.webkit.ProfileStore.getInstance()
                store.getProfile(name) == null || store.deleteProfile(name)
            } catch (e: Exception) {
                false
            }
            if (gone) wipePrefs().edit().remove(id).apply() else wipePrefs().edit().putString(id, name).apply()
        } else {
            val s = android.webkit.WebStorage.getInstance()
            for (p in ports) s.deleteOrigin("http://127.0.0.1:$p")
        }
    }

    private fun wipeLeft() {
        kotlin.concurrent.thread(name = "hub-data-wipe") {   // what the page of a hub no longer here kept (its key first)
            com.icons8.hub.mobile.proxy.HubData.wipeLeft(context) { File(context.filesDir, "hubs/$it").isDirectory }
        }
        val left = wipePrefs().all.keys.toList()
        if (left.isEmpty()) return
        activity?.runOnUiThread { for (id in left) if (live[id] == null) wipe(id, emptyList()) }
    }

    /** A window's page process is gone: it ends; the one on the screen opens anew (the shell's "lost"). */
    private fun gone(id: String) {
        val e = live[id] ?: return
        val wasShown = shown === e
        end(e, "gone", notify = false)
        if (wasShown) notifyListeners("failed", JSObject().put("id", id).put("reason", "lost"))
    }

    /** A window ends for good: off the screen, its WebView and proxy gone, its open call answered "closed". */
    private fun end(e: Live, why: String, notify: Boolean = false) {
        if (live[e.id] === e) live.remove(e.id)
        if (shown === e) shown = null
        e.retry = null
        e.window.destroy()
        e.proxy?.stop()   // a new launch secret on the next open
        e.paths?.let { ways.remove(it) }
        e.pending?.let { c -> pendingDone(e, c) { it.reject("closed", "closed") } }   // ended before its page came
        if (notify && !quiet) notifyListeners("closed", JSObject().put("id", e.id).put("why", why))
    }

    private fun quietly(close: () -> Unit) {
        quiet = true
        try { close() } finally { quiet = false }
    }

    /** The window left the screen (HubWindow.close): it lives on hidden when its page is there, else it ends. */
    private fun closed(id: String, why: String) {
        val e = live[id]
        if (e != null) {
            if (shown === e) shown = null
            if (!(e.ready || e.window.reloading) || keepsNothing() || why !in KEEP && !why.startsWith("switch:")) end(e, why)
        }
        if (!quiet) notifyListeners("closed", JSObject().put("id", id).put("why", why))
    }

    companion object {
        private const val ASKED = "local-net-asked"   // the app asked for the local network once: not again
        /**
         * Windows alive at once (the one shown and two hidden): a hub's page with a long feed takes some 60–90 MB of
         * the WebView's renderer (measured on the emulator, the stand's busy hub); three keep the app under ~300 MB
         * while switching between the two or three hubs a person works with is instant.
         */
        const val LIVE = 3
        /** ms the hub's hello may take: a hub that takes the connection and stays silent ends in "Try again" */
        const val HELLO_FOR = 30_000L
        /** ms between the hellos asked again after an early failure beside a kept page */
        const val AGAIN_AFTER = 2_000L
        /** Why a window left that keeps it alive hidden: the back gesture, the strip, "Add a hub", another hub over it. */
        private val KEEP = setOf("back", "switch", "add", "shell", "replaced")
    }
}
