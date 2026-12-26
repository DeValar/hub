package com.icons8.hub.mobile.hubview

import android.Manifest
import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.ContentValues
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Message
import android.os.SystemClock
import android.provider.MediaStore
import android.text.TextUtils
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.webkit.CookieManager
import android.webkit.GeolocationPermissions
import android.webkit.PermissionRequest
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.TextView
import androidx.activity.BackEventCompat
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.graphics.Insets
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.icons8.hub.mobile.R
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/**
 * The hub's window: a plain WebView over the shell with no bridge — no JavaScript interface, no message handler, no
 * Capacitor. The page can do here what it can in a browser tab, less: of the phone it gets only the microphone (sound
 * only, only its own origin) and the system file chooser. Its addresses stay on the hub's two loopback origins; the
 * rest goes to the system browser through LinkPolicy, or nowhere.
 */
class HubWindow(
    private val activity: AppCompatActivity,
    private val host: Host,
    val hub: Hub,
    /** the page may keep its first screen (the mark AgentsHubCache/1); false only in a debug build's e2e */
    private val keeps: Boolean = true,
) {
    /** One of the phone's hubs in the shell's list: its id, its name and the colour the shell gave it (HubColor, none from an earlier shell). */
    data class Entry(val id: String, val name: String, val color: Int? = null)

    /** A hub as the shell opens it: an id (the route), a name, and the loopback origins of its page and Files. */
    data class Hub(val id: String, val name: String, val web: String, val files: String?, val launchSecret: String? = null,
                   val to: String? = null, val hubs: List<Entry> = emptyList(),
                   /** A hub opened by its own http(s) address, as a browser would (no channel, no proxy): the window follows its
                    *  page's sign-in (another origin, Cloudflare Access) instead of handing that to the system browser. */
                   val direct: Boolean = false,
                   /** The phone keeps what the page asks it to (/__app/kv, DataStore): the page is told by "AgentsHubData/1". */
                   val data: Boolean = false) {
        /** The first address: the page, or one of its sessions or questions (an icons8-hub://open link, a push). */
        val start get() = if (to != null && TO.matches(to)) "$web/#/$to" else web
    }

    /** What the window needs from its activity and tells its plugin. */
    interface Host {
        fun chooseFiles(intent: Intent, done: (Array<Uri>?) -> Unit)
        fun askPermission(permission: String, done: (Boolean) -> Unit)
        fun closed(id: String, why: String)
        /** "Try again" on the window's loading screen. */
        fun retry(id: String) {}
        /** The page's process is gone (the system took it for memory, or it crashed): this window can show nothing more. */
        fun gone(id: String) {}
        /** The window is on the screen, its own skeleton over it: the launch's skeleton under it can go. */
        fun onScreen() {}
    }

    /** The phone's hubs (id, name) for the strip's list: given again each time the shell shows the window — a hub added
     *  meanwhile may bring the strip back (the page's last probe decides it again). */
    var hubs: List<Entry> = hub.hubs
        set(value) {
            field = value
            probed?.let { PageProbe.steps(it, false, value.size, WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) }
                ?.stripGone?.let { stripFor(it) }
        }

    /** The page's last answer to the strip's probe (onPageFinished). */
    private var probed: String? = null

    private val origins = HubOrigins(hub.web, hub.files)
    private val container = FrameLayout(activity)
    val web: WebView = WebView(activity)
    private val profile = profileOf(hub.id)
    private val chrome = Chrome()
    /** The hub's Files over its page (opened by a link of the page, closed by its arrow or the system's back). */
    private val files by lazy {
        FilesSheet(activity, if (WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) profile else null,
            web.settings.userAgentString, dark, chrome, ::routeFromFiles, ::download)
    }
    private var fold: Fold? = null
    /** The system's back gesture and the page's own motion of the screen (swipeback.js): the page follows the finger. */
    private val pageBack = PageBack { script, answer -> web.evaluateJavascript(script) { answer(it) } }
    private val back = object : OnBackPressedCallback(true) {
        // predictive back (Android 14 and later): the page moves the screen as far as the system's gesture has gone; not
        // over Files' layer (its own history goes first) and not before the page is there
        override fun handleOnBackStarted(backEvent: BackEventCompat) {
            if (files.shown || loading.stage != LoadingView.Stage.READY) return
            pageBack.start(if (backEvent.swipeEdge == BackEventCompat.EDGE_RIGHT) -1 else 1)
        }
        override fun handleOnBackProgressed(backEvent: BackEventCompat) = pageBack.progress(backEvent.progress)
        override fun handleOnBackCancelled() = pageBack.cancel()
        override fun handleOnBackPressed() {
            if (files.back()) return   // Files over the page: its own history, then back to the page
            if (loading.stage != LoadingView.Stage.READY) { close("back"); return }
            // the page moves the screen away itself when it has a back from where it is; else (the list, an earlier hub's
            // page) the window's own history, then the list of hubs
            pageBack.commit { if (web.canGoBack()) web.goBack() else close("back") }
        }
    }
    private val dark = (activity.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) ==
        Configuration.UI_MODE_NIGHT_YES
    /** The window's ground before the page has said its own colour (and for a page that says none). */
    private val background = if (dark) Color.rgb(0x12, 0x12, 0x14) else Color.WHITE
    /** The page's theme-color as it last said it (PageTheme): the system bars' places take it, as a browser's and the iOS
     *  window's do — the list's ground on the list, a chat's in a chat. Null — none said, or not "#rrggbb". */
    private var pageColor: Int? = null
    /** The loading screen covers the window (its ground is the bars' then). */
    private var covered = true
    /** The window's own screen until the page is there (connecting, loading, why it stopped). */
    val loading = LoadingView(activity, hub.name.ifEmpty { hub.id }, dark, { host.retry(hub.id) }, { close("back") })

    /** The strip with the hub's name over the page (stripFor decides whether it stays). */
    private lateinit var strip: View

    init {
        WebView.setWebContentsDebuggingEnabled(debuggable())
        // the system bars' places (the window is edge to edge and padded by them) show the container: the loading screen's
        // ground while it covers the window, so the bars and the plates are one ground; the page's colour after it
        container.setBackgroundColor(loading.ground)
        loading.onCover = {
            covered = it
            paintBars()
            // plates kept where they were while they showed (stripFor) go under the strip now, unseen: the screen has gone,
            // or it stopped and shows its words on the bare ground (a failure's cancelled fade never ends in onCover(false))
            if (!loading.platesUp) placePlates()
        }
        configure()
        web.setBackgroundColor(background)   // no white flash before the page paints
        // the page lives below the strip with the hub's name; the loading screen covers both (stripFor may take the strip away)
        container.addView(web, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
            .apply { topMargin = dp(SWITCHER_DP) })
        strip = switcher(background)
        container.addView(strip, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(SWITCHER_DP), Gravity.TOP))
        container.addView(loading, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        // the strip as the page of this hub's version will have it: with the message listener the page heads its list with
        // its own switcher and the strip goes as soon as its document is in — the page and the loading screen's plates stand
        // where they will be from the first frame, not 32 lower until the page's answer (as the iOS window's pageMenus).
        // An earlier hub's page brings the strip back by its answer (onPageFinished)
        stripFor(WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER))
        // the safe area, each side on its own (a cutout, the gesture bar, a fold's bar), and the keyboard: the window is
        // edge to edge, the page itself sets no viewport-fit=cover — it lives inside the padding
        ViewCompat.setOnApplyWindowInsetsListener(container) { _, insets ->
            bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            ime = insets.getInsets(WindowInsetsCompat.Type.ime()).bottom
            insetsIn = true
            pad()
            WindowInsetsCompat.CONSUMED
        }
        container.addOnLayoutChangeListener { _, _, _, _, _, _, _, _, _ -> pad() }
    }

    private var bars = Insets.NONE
    /** The system's bars have come (the window is padded by them): its plates stand where the launch's cover has them. */
    private var insetsIn = false
    private var ime = 0
    private val at = IntArray(2)
    /** pad() on the main loop's next turn, once however many layout passes asked for it */
    private val padLater = Runnable { pad() }

    /** the screen's bottom edge (the whole display, not the window: a phone may have cut the window above the keyboard) */
    @Suppress("DEPRECATION")
    private fun displayBottom(): Int =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) activity.windowManager.maximumWindowMetrics.bounds.bottom
        else android.util.DisplayMetrics().also { activity.windowManager.defaultDisplay.getRealMetrics(it) }.heightPixels

    /**
     * The page's padding: the safe area, and what the keyboard covers of the page (Keyboard.padding). Counted again at every
     * layout of the page itself: a phone that resizes the window above the keyboard moves it after the inset has come.
     */
    private fun pad() {
        val bottom = if (ime <= 0) bars.bottom else {   // the screen is measured only with the keyboard up
            container.getLocationOnScreen(at)
            Keyboard.padding(bars.bottom, ime, at[1] + container.height, displayBottom())
        }
        val changed = container.paddingLeft != bars.left || container.paddingTop != bars.top ||
            container.paddingRight != bars.right || container.paddingBottom != bottom
        Keyboard.apply(changed, container.isInLayout, { container.removeCallbacks(padLater); container.post(padLater) }) {
            container.setPadding(bars.left, bars.top, bars.right, bottom)
        }
    }

    /**
     * Whether the window keeps its strip: not when the phone has one hub (nothing to switch to) and the page offers "Hubs" in
     * its own ☰ menu (it says so by the class app-switch, set for a window with the mark in its User-Agent). An earlier hub's
     * page, without that item, keeps the strip: the way to the list is never taken away. Nor, whatever the number of hubs,
     * when the page heads its list with its own switcher that opens the window's menu (pageSwitches: meta hub-app-switcher
     * "page" and the message listener its button sends over). PageProbe.steps decides it from the page's answer.
     */
    private fun stripFor(gone: Boolean, plates: Boolean = true) {
        strip.visibility = if (gone) View.GONE else View.VISIBLE
        web.layoutParams = (web.layoutParams as FrameLayout.LayoutParams).apply { topMargin = if (gone) 0 else dp(SWITCHER_DP) }
        // the loading screen's plates where the page is: under the strip when it stays (until the page has said so they
        // stand where its own switcher leaves them, at the top: the page of this hub's version takes the strip away). The
        // hand-over to the page is flat on every loading screen of the window, also after "Try again" or the page's
        // return. An earlier hub's page with several hubs (it keeps the strip) moves them 32 lower once, while they show.
        // A page the plates do not meet (another origin's sign-in) leaves them where they are while they show: they follow
        // when they no longer do (onCover: the screen has gone, or a failure shows its words without them)
        if (plates) placePlates()
    }

    /** The system bars' places: the loading screen's ground while it covers the window, the page's colour after it. */
    private fun paintBars() {
        val c = if (covered) loading.ground else pageColor ?: background
        container.setBackgroundColor(c)
        // the bars' icons for that ground, not the system's look: a light page on a phone at night keeps them readable
        if (shown) barsInk(PageTheme.darkInk(c))
    }

    private fun barsInk(darkInk: Boolean) {
        WindowCompat.getInsetsController(activity.window, container).apply {
            isAppearanceLightStatusBars = darkInk
            isAppearanceLightNavigationBars = darkInk
        }
    }

    /** The loading screen's plates at the page's top as the strip leaves it. */
    private fun placePlates() {
        loading.skeleton.contentTop = if (strip.visibility == View.GONE) 0 else dp(SWITCHER_DP)
    }

    /** The hub's origin as the document-start script rules write it: the default port left out (http 80, https 443). */
    private fun ruleOrigin(): String = origin(hub.web)!!.removeSuffix(if (hub.web.startsWith("https:")) ":443" else ":80")

    /** A page address a window of a hub by address follows: any http or https one (a browser tab's way). */
    private fun webUrl(url: String) = hub.direct && (url.startsWith("http://") || url.startsWith("https://"))

    private fun dp(v: Int) = (v * activity.resources.displayMetrics.density).toInt()

    /** The hub's colour as a round dot: the menu's icon and the strip's. */
    private fun dot(color: Int, size: Int = 12): android.graphics.drawable.Drawable =
        android.graphics.drawable.GradientDrawable().apply {
            shape = android.graphics.drawable.GradientDrawable.OVAL
            setColor(color)
            setSize(dp(size), dp(size))
        }

    /** This hub's own colour, from the shell's list of hubs. */
    private val ownColor: Int? get() = hubs.firstOrNull { it.id == hub.id }?.color

    /**
     * The strip with the hub's name and a chevron: a press leaves for the list of hubs, where the person picks another
     * one or adds a new one (the other way beside the back gesture, which stays).
     */
    private fun switcher(background: Int): View {
        val ink = if (dark) Color.rgb(0xEE, 0xEE, 0xF0) else Color.rgb(0x1C, 0x1C, 0x1E)
        val muted = if (dark) Color.rgb(0xA0, 0xA0, 0xA8) else Color.rgb(0x6B, 0x6B, 0x73)
        val line = if (dark) Color.rgb(0x34, 0x34, 0x3A) else Color.rgb(0xE3, 0xE3, 0xE8)
        val name = hub.name.ifEmpty { hub.id }
        val label = TextView(activity).apply {
            text = name
            setTextColor(ink)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
            typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            maxWidth = activity.resources.displayMetrics.widthPixels - dp(80)   // a long name ends with "…", the chevron stays
        }
        val chevron = android.widget.ImageView(activity).apply {
            setImageResource(R.drawable.ic_chevron_down)
            setColorFilter(muted)
            setPadding(dp(6), 0, 0, 0)
        }
        val row = LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16), 0, dp(16), 0)
            ownColor?.let { c ->   // the hub's colour before its name
                addView(android.widget.ImageView(activity).apply {
                    setImageDrawable(dot(c, 10))
                    importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                    setPadding(0, 0, dp(8), 0)
                })
            }
            addView(label, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
            addView(chevron)
        }
        val bar = FrameLayout(activity)
        bar.setBackgroundColor(background)
        bar.addView(row, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        val rule = View(activity)
        rule.setBackgroundColor(line)
        bar.addView(rule, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 1, Gravity.BOTTOM))
        bar.isClickable = true
        bar.contentDescription = activity.getString(R.string.switch_hubs) + ", " + name
        val ripple = TypedValue()
        if (activity.theme.resolveAttribute(android.R.attr.selectableItemBackground, ripple, true)) {
            bar.foreground = activity.getDrawable(ripple.resourceId)
        }
        bar.setOnClickListener { menu(bar) }
        return bar
    }

    /**
     * The hubs of this phone over the window, the current one ticked, and "Add a hub": another one closes this window
     * for its own ("switch:<id>" - the shell opens it), "Add a hub" for the scanner ("add"). A shell that sent no list
     * (an earlier one): the strip leaves for the list of hubs.
     */
    private fun menu(anchor: View, dismissed: () -> Unit = {}) {
        val hubs = hubs
        if (hubs.isEmpty()) return close("switch")
        val m = PopupMenu(activity, anchor, Gravity.START)
        m.setOnDismissListener { dismissed() }
        // the hub's colour as a dot before its name (the icons of a popup menu are shown from Android 10; before, only names)
        if (Build.VERSION.SDK_INT >= 29) m.setForceShowIcon(true)
        hubs.forEachIndexed { i, (id, name, color) ->
            val item = m.menu.add(HUBS, i, i, name.ifEmpty { id })
            item.isChecked = id == hub.id
            if (color != null) item.icon = dot(color)
        }
        m.menu.setGroupCheckable(HUBS, true, true)
        m.menu.add(MORE, ADD, hubs.size, R.string.add_hub)
        m.setOnMenuItemClickListener { item ->
            if (item.itemId == ADD) close("add")
            else hubs.getOrNull(item.itemId)?.let { if (it.id != hub.id) close("switch:" + it.id) }
            true
        }
        m.show()
    }

    /**
     * A press of the page's own switcher (its main frame, on the hub's origin — the listener's rule): the menu of hubs
     * at the rectangle it sent, CSS pixels of the viewport. A transient anchor stands there while the menu is open.
     */
    private fun pageAsked(json: String?) {
        if (loading.stage != LoadingView.Stage.READY) return
        val d = activity.resources.displayMetrics.density
        val r = try { org.json.JSONObject(json ?: "{}") } catch (e: org.json.JSONException) { org.json.JSONObject() }
        // the container places the anchor inside its own padding (the system bars, a cutout) as it does the web view, so
        // only the web view's own margin is added, not web.left/web.top (those already count the padding)
        val own = web.layoutParams as FrameLayout.LayoutParams
        val anchor = View(activity)
        container.addView(anchor, FrameLayout.LayoutParams(maxOf(1, (r.optDouble("w", 44.0) * d).toInt()),
            maxOf(1, (r.optDouble("h", 44.0) * d).toInt())).apply {
            gravity = Gravity.TOP or Gravity.LEFT   // the page's x is from the left edge, in RTL too
            leftMargin = own.leftMargin + (r.optDouble("x", 0.0) * d).toInt()
            topMargin = own.topMargin + (r.optDouble("y", 0.0) * d).toInt()
        })
        anchor.post { menu(anchor) { container.removeView(anchor) } }
    }

    private fun debuggable() = (activity.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0

    @SuppressLint("SetJavaScriptEnabled")
    private fun configure() {
        // each hub its own store of cookies, storage and cache: one hub's page never reads another's (before any other
        // call on this WebView, as the profile API requires)
        if (WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) WebViewCompat.setProfile(web, profile)
        val s = web.settings
        s.javaScriptEnabled = true
        s.domStorageEnabled = true
        s.mediaPlaybackRequiresUserGesture = true
        s.allowFileAccess = false
        s.allowContentAccess = false
        s.setGeolocationEnabled(false)
        s.setSupportMultipleWindows(true)   // window.open comes to onCreateWindow, where LinkPolicy decides
        s.javaScriptCanOpenWindowsAutomatically = false
        // "AgentsHubSwitch/1": this window takes the way to the list of hubs from the page (LinkPolicy.HUBS_LINK), so the page offers
        // "Hubs" in its ☰ menu and the window may drop its own strip (a phone with one hub); "AgentsHubCache/1": the window
        // lives on hidden and the hub's store is deleted at unpairing, so the page may keep its first screen (appcache.js)
        s.userAgentString = s.userAgentString + " AgentsHub/" + appVersion() + " (Android) AgentsHubSwitch/1" +
            (if (keeps) " AgentsHubCache/1" else "") +
            // "AgentsHubData/1": the window's proxy keeps what the page asks it to keep, /__app/ (spec d3626933 §2.1)
            (if (hub.data) " AgentsHubData/1" else "")
        // the one script before the page: where its Files live (window.__hubFilesOrigin), written, never read back
        val filesOrigin = hub.files?.let { origin(it) }
        if (filesOrigin != null && WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            WebViewCompat.addDocumentStartJavaScript(web,
                "Object.defineProperty(window,'__hubFilesOrigin',{value:${PageScript.string(filesOrigin)},writable:false});",
                setOf(ruleOrigin()))
        }
        // the page's own switcher of hubs: the name this phone gave the hub, and the one channel back — a press of its
        // button (pageAsked), only from the hub's origin and its main frame
        if (WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            WebViewCompat.addDocumentStartJavaScript(web,
                "Object.defineProperty(window,'__hubAppName',{value:${PageScript.string(hub.name.ifEmpty { hub.id })},writable:false});",
                setOf(ruleOrigin()))
            // ... and the colour it gave the hub (HubColor: "#rrggbb" only, none from an earlier shell): the dot before the name
            ownColor?.let { c ->
                WebViewCompat.addDocumentStartJavaScript(web,
                    "Object.defineProperty(window,'__hubAppColor',{value:${PageScript.string(HubColor.hex(c))},writable:false});",
                    setOf(ruleOrigin()))
            }
        }
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(web, "hubSwitch", setOf(ruleOrigin())) { _, message, _, isMainFrame, _ ->
                if (isMainFrame) pageAsked(message.data)
            }
        }
        // the page's colour for the bars (a WebView has no themeColor): the channel first, then the script that speaks on it
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER) &&
            WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            WebViewCompat.addWebMessageListener(web, PageTheme.CHANNEL, setOf(ruleOrigin())) { _, message, _, isMainFrame, _ ->
                if (isMainFrame) {
                    pageColor = PageTheme.parse(message.data)
                    paintBars()
                }
            }
            WebViewCompat.addDocumentStartJavaScript(web, PageTheme.SCRIPT, setOf(ruleOrigin()))
        }
        web.webViewClient = Client()
        web.webChromeClient = chrome
        web.setDownloadListener { url, _, disposition, mime, _ -> download(url, disposition, mime) }
    }

    /** The window on the screen with its loading screen (the page comes with start()); a window kept hidden comes back
     *  as it was — its page, its scroll, a draft in its field. */
    fun show() {
        if (container.parent == null) {
            (activity.findViewById<ViewGroup>(android.R.id.content)).addView(container,
                FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        }
        paintBars()   // its bars' icons for its ground (hidden, it left them to the system's look)
        onScreenWhenPlaced()
        ViewCompat.requestApplyInsets(container)
        back.remove()
        activity.onBackPressedDispatcher.addCallback(activity, back)
        fold?.stop()
        fold = Fold(activity, web, setOf(ruleOrigin()), origin(hub.web)!!).also { it.start() }
        web.onResume()
    }

    /** The launch's cover under the window goes in the frame the window is first drawn inside the system's bars (its insets
     *  in, its layout done): not at its adding, when a frame may still show it unpadded or not laid out — the plates would
     *  step for a frame. A window that never gets its insets leaves the cover to its own time limit. */
    private fun onScreenWhenPlaced() {
        unplaced()
        val tree = container.viewTreeObserver
        val listener = object : ViewTreeObserver.OnPreDrawListener {
            override fun onPreDraw(): Boolean {
                if (!insetsIn || container.isLayoutRequested) return true
                unplaced()
                Log.i(TAG, "the window is on the screen (screen ${loading.mark})")   // the device test places its grabs by it
                host.onScreen()
                return true
            }
        }
        tree.addOnPreDrawListener(listener)
        placing = tree to listener
    }

    /** The wait for the first placed frame, if any: taken off the observers that may hold it (a window hidden or ended before
     *  that frame must not leave it on the activity's, running every frame and holding the window). */
    private var placing: Pair<ViewTreeObserver, ViewTreeObserver.OnPreDrawListener>? = null

    /** From the observer it was put on and from the container's own now: one taken before the container was attached is
     *  a floating one, merged into the window's at the attach (its listeners move there, it is no longer alive). */
    private fun unplaced() {
        val (tree, listener) = placing ?: return
        placing = null
        for (t in listOf(tree, container.viewTreeObserver)) if (t.isAlive) t.removeOnPreDrawListener(listener)
    }

    /** Off the screen, alive: the page goes on hidden (its stream lets go after a while, api.js), shown again by show(). */
    fun hide() {
        unplaced()
        fold?.stop()
        fold = null
        back.remove()
        files.close()
        val was = shown
        (container.parent as? ViewGroup)?.removeView(container)
        if (was) barsInk(!dark)   // the shell's list again: the system's look (not for a window ended while hidden)
        web.onPause()
    }

    val shown get() = container.parent != null

    private var forgetForm = false

    /** The hub's sign-in form let the phone in (its 303 to the page): once the page is there the form's entries leave
     *  the history — back from the hub's page goes to the list, not to the form or its wrong tries. */
    fun signedIn() {
        forgetForm = true
    }

    /** A place of the page (a session, a question: a push's tap, a link) in a window already open. */
    fun go(to: String) {
        if (destroyed) return
        if (reloading) { main.postDelayed({ go(to) }, 150); return }   // its page on its way: goes there once it came
        if (TO.matches(to)) web.evaluateJavascript("location.hash = ${PageScript.string("#/$to")}", null)
    }

    /** The page: loaded (again after "Try again"). */
    fun start() {
        loading.loading()
        val secret = hub.launchSecret
        if (secret == null) {
            web.loadUrl(hub.start)
            return
        }
        // the proxy's launch secret, in this hub's own cookie store, on both its origins — before the first request
        val cookies = if (WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE))
            WebViewCompat.getProfile(web).cookieManager else CookieManager.getInstance()
        val origins = listOfNotNull(hub.web, hub.files)
        var left = origins.size
        for (o in origins) {
            cookies.setCookie(o, "hub_launch=$secret; Path=/; HttpOnly; SameSite=Strict") {
                left -= 1
                if (left == 0) web.loadUrl(hub.start)
            }
        }
    }

    /** Downloads read the WebView's cookies of this hub's profile (the launch secret), not the app's default store. */
    private fun cookieFor(url: String): String? {
        val cookies = if (WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE))
            WebViewCompat.getProfile(web).cookieManager else CookieManager.getInstance()
        return cookies.getCookie(url)
    }

    /** The person (or the shell) leaves the window: off the screen, and the plugin decides whether it lives on hidden
     *  (a page that is there) or ends (destroy). */
    fun close(why: String) {
        hide()
        host.closed(hub.id, why)
    }

    private var destroyed = false
    private val main = android.os.Handler(android.os.Looper.getMainLooper())
    /** The pages that came under the loading screen after the first (onPageStarted): a look belongs to the last of them. */
    private var covers = 0
    /** The page that was there is being loaded anew, under the loading screen. */
    val reloading get() = loading.seen && (loading.stage == LoadingView.Stage.LOADING || loading.stage == LoadingView.Stage.STATE)

    fun destroy() {
        if (destroyed) return
        destroyed = true
        hide()
        web.stopLoading()
        web.destroy()
        files.destroy()
    }

    private fun openExternal(url: String) {
        if (!LinkPolicy.externalOk(url)) return
        try {
            activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (e: ActivityNotFoundException) {
            Log.w(TAG, "no app opens ${Uri.parse(url).scheme}")
        }
    }

    private inner class Client : WebViewClient() {
        // the page's process is gone (the system took it for memory while the window was hidden, or it crashed): the
        // WebView can show nothing more — the plugin ends this window (unanswered, the system would end the whole app)
        override fun onRenderProcessGone(view: WebView, detail: android.webkit.RenderProcessGoneDetail): Boolean {
            Log.w(TAG, "page process gone (crash: ${detail.didCrash()})")
            if (!destroyed) host.gone(hub.id)
            return true
        }

        // the page reloaded itself in a window already shown (another version of the hub, a plugin, the sign-in): the one that
        // was on the screen is gone, its last picture would stay and scroll with nobody to draw what comes — the loading
        // screen over it, as at the open, until the new one has drawn. Told when the new document came, not at a tap that
        // turns into a download; never for a change of the address inside the page, nor over a picture or a video of the
        // hub's opened in the window
        override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) {
            if (hub.direct || loading.stage != LoadingView.Stage.READY || origin(url) != origin(hub.web) || !LinkPolicy.isPage(url)) return
            Log.i(TAG, "the page reloads itself")
            loading.loading()
            covers += 1
            live(view, covers)
        }

        /** The new document under the screen: gone as soon as the page says its state, not at its load, which waits for every
         *  picture, and not at a page with no mark of its state ("old": its load looks at its styles too); in STATE_FOR — why
         *  not (counted in looks: a frozen app looks at nothing). On the app's own queue: a hidden
         *  window's view runs nothing it was given. */
        private fun live(view: WebView, cover: Int, looks: Int = 0) {
            if (destroyed || cover != covers || loading.stage != LoadingView.Stage.LOADING) return
            if (looks * 150L > STATE_FOR) return loading.failed("state")
            main.postDelayed({ live(view, cover, looks + 1) }, 150)
            view.evaluateJavascript("document.readyState === 'loading' ? 'parsing' : $STATE_PROBE") { v ->
                if (cover == covers && loading.stage == LoadingView.Stage.LOADING && (v?.trim('"') ?: "").let { it != "old" && it in LIVE_STATES }) loading.ready()
            }
        }

        // the page is there when its own document finished with its styles in (not a page the proxy answered with an
        // error, not a blank one): the loading screen goes
        // the hub as last seen (appcache.js) is drawn by the page's own script, long before its load event — which waits
        // for every picture and icon through the channel: the loading screen goes as soon as the page has drawn it
        override fun onPageCommitVisible(view: WebView, url: String) {
            // another origin's page (a sign-in) says no colour (the script and its channel are the hub's only): the window's own
            if (origin(url) != origin(hub.web) && pageColor != null) {
                pageColor = null
                paintBars()
            }
            if (origin(url) == origin(hub.web) && loading.stage == LoadingView.Stage.LOADING) keptShown(view, SystemClock.elapsedRealtime())
        }

        private fun keptShown(view: WebView, since: Long) {
            if (loading.stage != LoadingView.Stage.LOADING || SystemClock.elapsedRealtime() - since > KEPT_FOR) return
            view.evaluateJavascript("$KEPT_PROBE + ',' + $STRIP_PROBE") { v ->
                if (loading.stage != LoadingView.Stage.LOADING) return@evaluateJavascript
                val answer = v?.trim('"') ?: ""
                if (answer.startsWith("true,")) {
                    Log.i(TAG, "kept screen in ${SystemClock.elapsedRealtime() - since} ms")
                    // the strip as this page has it, before the loading screen goes: an earlier hub's page that keeps it
                    // does not move 32 lower on the screen when its load says so
                    PageProbe.steps(answer.substringAfter(','), false, hubs.size,
                        WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)).stripGone?.let { stripFor(it) }
                    loading.ready()
                } else view.postDelayed({ keptShown(view, since) }, 150)
            }
        }

        override fun onPageFinished(view: WebView, url: String) {
            if (forgetForm && origin(url) == origin(hub.web)) {
                forgetForm = false
                view.clearHistory()   // everything before this page: the form and its tries
            }
            if (origin(url) != origin(hub.web)) {
                // a hub by address: its sign-in page is another origin (Cloudflare Access): the window shows it — with the
                // strip, the hub's name and the way to the other hubs over a page that has neither. The hub page's last
                // answer is no longer the page's: the hubs given again (hubs) must not take the strip away over this one.
                // The loading screen fades over the sign-in, not over the hub's skeleton: its plates do not move in view
                probed = null
                stripFor(false, plates = !loading.platesUp)
                if (hub.direct && loading.stage == LoadingView.Stage.LOADING) loading.ready()
                return
            }
            // "Hubs" in ☰ (class app-switch) and its own switcher of hubs (meta hub-app-switcher "page") decide the strip —
            // for every document of the hub, also one that comes after a sign-in the window already shows (PageProbe); a
            // document of the hub's origin that is not its page (no styles: the proxy's error page) keeps the strip too
            view.evaluateJavascript(STRIP_PROBE) { v ->
                probed = v
                val steps = PageProbe.steps(v, loading.stage == LoadingView.Stage.LOADING, hubs.size,
                    WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER))
                stripFor(steps.stripGone ?: false)
                if (steps.waits) {
                    loading.waitingState()
                    waitForState(view, SystemClock.elapsedRealtime())
                }
            }
        }

        /** The loading screen stays until the page shows the hub's state, not only its files; in STATE_FOR — why not. The
         *  wait is counted look by look, a second at most for each: a frozen app's time is not the page's. */
        private fun waitForState(view: WebView, since: Long, waited: Long = 0) {
            if (loading.stage != LoadingView.Stage.STATE) return
            val looked = SystemClock.elapsedRealtime()
            view.evaluateJavascript("[$STATE_PROBE, $DRAWN_PROBE].join(',')") { v ->
                if (loading.stage != LoadingView.Stage.STATE) return@evaluateJavascript
                val a = (v?.trim('"') ?: "").split(',')
                val s = a.getOrNull(0) ?: ""
                if (a.getOrNull(1) == "true" && loading.covering) loading.drawn()   // the page's first screen is there: the ground goes, once
                val took = SystemClock.elapsedRealtime() - since
                when {
                    s in LIVE_STATES -> {
                        Log.i(TAG, "state ($s) in $took ms")
                        loading.ready()
                    }
                    waited > STATE_FOR -> {
                        Log.w(TAG, "state not in ${STATE_FOR / 1000} s ($s)")
                        loading.failed("state")
                    }
                    // looked at often until the first screen is drawn (the ground is over it), then as before
                    else -> view.postDelayed({ waitForState(view, since, waited + minOf(1000L, SystemClock.elapsedRealtime() - looked)) },
                        if (loading.covering) 50L else 250L)
                }
            }
        }

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val url = request.url.toString()
            // "Hubs" in the page's ☰ menu: back to the list of hubs, as the back gesture goes — from the hub's own page only
            if (LinkPolicy.isHubsLink(url)) {
                if (request.isForMainFrame && origin(view.url) == origin(hub.web)) close("switch")
                return true
            }
            // a hub by address follows other origins in the window only as a browser follows a sign-in (Cloudflare Access):
            // a redirect, or a page that is already not the hub's; a link the person taps on the hub's own page to another
            // origin goes to the system browser (no look-alike page under the hub's name)
            if (request.isForMainFrame && webUrl(url) && (!request.hasGesture() || origin(view.url) != origin(hub.web))) return false
            return when (LinkPolicy.navigation(url, origins, request.isForMainFrame)) {
                "allow" -> if (request.isForMainFrame && isFiles(url)) { files.open(url, container); true } else false
                "external" -> { openExternal(url); true }
                else -> true
            }
        }
    }

    private val filesOrigin = hub.files?.let { origin(it) }
    private fun isFiles(url: String) = filesOrigin != null && origin(url) == filesOrigin

    /** An address of the hub's: its Files over the page, in their own layer; the page's own in the window. */
    private fun openHub(url: String) {
        if (isFiles(url)) files.open(url, container)
        else {
            files.close()
            web.loadUrl(url)
        }
    }

    /** Where an address asked in the Files layer goes: true — not there (the page's window, the browser, nowhere). */
    private fun routeFromFiles(url: String, mainFrame: Boolean): Boolean =
        when (LinkPolicy.navigation(url, origins, mainFrame)) {
            "allow" -> if (!mainFrame || isFiles(url)) false else { openHub(url); true }
            "external" -> { openExternal(url); true }
            else -> true
        }

    private inner class Chrome : WebChromeClient() {
        override fun onPermissionRequest(request: PermissionRequest) {
            val sameOrigin = origin(request.origin.toString()) == origin(hub.web)
            val audioOnly = request.resources.isNotEmpty() &&
                request.resources.all { it == PermissionRequest.RESOURCE_AUDIO_CAPTURE }
            if (!sameOrigin || !audioOnly) {
                request.deny()
                return
            }
            host.askPermission(Manifest.permission.RECORD_AUDIO) { ok ->
                if (ok) request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) else request.deny()
            }
        }

        override fun onGeolocationPermissionsShowPrompt(origin: String, callback: GeolocationPermissions.Callback) {
            callback.invoke(origin, false, false)
        }

        override fun onShowFileChooser(view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
            val documents = params.createIntent().addCategory(Intent.CATEGORY_OPENABLE)
            if (params.mode == FileChooserParams.MODE_OPEN_MULTIPLE) documents.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
            // the camera as one more source of the system chooser: a photo comes back as a file, the page never holds
            // the camera. The app declares CAMERA (its own QR scanner), so the camera app's intent needs it granted:
            // asked once, on the first attachment; refused — the chooser offers files only
            val accepts = params.acceptTypes.joinToString(",")
            val wantsCamera = accepts.isEmpty() || accepts.contains("image")
            val show = { camera: Boolean ->
                val chooser = Intent.createChooser(documents, null)
                if (camera) chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, arrayOf(Intent(MediaStore.ACTION_IMAGE_CAPTURE)))
                host.chooseFiles(chooser) { uris -> callback.onReceiveValue(uris) }
            }
            if (wantsCamera) host.askPermission(Manifest.permission.CAMERA) { ok -> show(ok) } else show(false)
            return true
        }

        // window.open: the hub's own address loads here, the rest — the system browser; an empty window ("Sign in to
        // Claude" opens one on the press and sets its address later) is a trampoline: its first address leaves
        override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: Message): Boolean {
            if (!isUserGesture) return false
            val trampoline = WebView(activity)
            trampoline.webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                    val url = r.url.toString()
                    when (LinkPolicy.windowOpen(url, origins)) {
                        "hub" -> openHub(url)
                        "external" -> openExternal(url)
                    }
                    v.destroy()
                    return true
                }
            }
            val transport = resultMsg.obj as WebView.WebViewTransport
            transport.webView = trampoline
            resultMsg.sendToTarget()
            return true
        }
    }

    /**
     * A download from the hub (its Files or a file the page offers): through the loopback proxy, into Downloads. Only
     * the hub's own origins — a download from elsewhere opens in the system browser instead.
     */
    private fun download(url: String, disposition: String?, mime: String?) {
        if (!LinkPolicy.isHub(url, origins)) {
            openExternal(url)
            return
        }
        val name = URLUtil.guessFileName(url, disposition, mime)
        val cookie = cookieFor(url)
        val resolver = activity.contentResolver
        thread(name = "hub-download") {
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, name)
                if (mime != null) put(MediaStore.Downloads.MIME_TYPE, mime)
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val item = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return@thread
            try {
                val c = URL(url).openConnection() as HttpURLConnection
                if (cookie != null) c.setRequestProperty("Cookie", cookie)
                c.instanceFollowRedirects = false
                c.inputStream.use { input -> resolver.openOutputStream(item)!!.use { input.copyTo(it) } }
                resolver.update(item, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
                Log.i(TAG, "download done")   // no name: the log is the system's, a file's name is the owner's (08.12)
            } catch (e: Exception) {
                resolver.delete(item, null, null)
                Log.w(TAG, "download failed: ${e.javaClass.simpleName}")
            }
        }
    }

    private fun appVersion(): String = try {
        activity.packageManager.getPackageInfo(activity.packageName, 0).versionName ?: "0"
    } catch (e: PackageManager.NameNotFoundException) {
        "0"
    }

    companion object {
        const val TAG = "HubWindow"
        const val HUBS = 1   // the groups of the strip's list: the hubs (one ticked), then "Add a hub"
        const val MORE = 2
        const val ADD = 1000
        const val SWITCHER_DP = 32   // the strip of a phone with several hubs: a line, the whole width is the touch
        const val STATE_FOR = 45_000L   // ms the hub's first state may take after its page (megabytes on a big hub)
        /** What the page says (STATE_PROBE) when there is nothing left to wait for. */
        private val LIVE_STATES = setOf("ok", "old", "cached", "signin")
        const val KEPT_FOR = 15_000L    // ms the page's kept screen is looked for before its load (then the load decides)
        /** The page's answer for the strip (PageProbe.steps): its styles, "Hubs" in ☰ (class app-switch) and its own
         *  switcher of hubs (meta hub-app-switcher "page"). */
        const val STRIP_PROBE = "document.styleSheets.length + ',' + document.documentElement.classList.contains('app-switch') + ',' + " +
            "((document.querySelector('meta[name=hub-app-switcher]') || {}).content || '')"
        /** The page drew the hub as last seen: its state "cached" (appcache.js) or "kept" (the keeper of the stream,
         *  appkept.js); an earlier hub's page — html.from-cache. keptShown reads it with the strip after a comma
         *  (STRIP_PROBE). */
        const val KEPT_PROBE = "(() => { const r = document.documentElement, h = r.getAttribute('data-hub-state');" +
            " return h !== null ? h === 'cached' || h === 'kept' : r.classList.contains('from-cache'); })()"
        // the page's own mark of its first state (as the iOS window's): "ok" — the list is drawn from the hub's first
        // snapshot (html[data-snap] is "1"; the connection mark goes on earlier, when the stream opens, seconds before
        // the snapshot on a big hub); a page that has the attribute but not its value yet is still waiting ("wait", or
        // "off" — the stream failed and the page tries again); a page of an earlier hub has no attribute at all (this
        // one's has it empty from its start): the connection mark is all there is, "ok" by it; "cached" — the hub as
        // last seen, drawn from the page's own store while the stream is on its way (appcache.js: the page says it is
        // connecting); "old" — no #conn; "signin" — the hub's own sign-in form (its page's password): shown, nothing to
        // wait for. A page of this hub says it all itself, html[data-hub-state] (mobile/PAGE-CONTRACT.md: on, empty, from
        // its first paint — "wait"; a word this build does not know is a page that is there, "ok"); the marks above are
        // read only for a page without it, an earlier hub's
        const val STATE_PROBE = "(() => { const h = document.documentElement.getAttribute('data-hub-state');" +
            " if (h !== null) return h === '' ? 'wait' : ['off', 'cached', 'signin'].includes(h) ? h : 'ok';" +
            " if (document.querySelector('form[action=\"/signin\"]')) return 'signin';" +
            " const d = document.querySelector('#conn .dot'); if (!d) return 'old';" +
            " if (document.documentElement.classList.contains('from-cache')) return 'cached';" +
            " const s = d.dataset.s || 'wait', r = document.documentElement;" +
            " if (!r.hasAttribute('data-snap')) return s === 'ok' || s === 'warn' ? 'ok' : s;" +
            " return r.dataset.snap === '1' ? 'ok' : s === 'off' ? 'off' : 'wait'; })()"
        /** The page has drawn its first screen: its scripts run (html[data-snap] on) and its list shows something: the list's
         *  skeleton on the screen (#sk-list laid out, its ancestors shown too — not a chat opened by a link or a push over a
         *  hidden list — and fully there: an earlier hub fades it in after 300 ms) or, a page without one (Classic, a wider
         *  window, a chat), the list from the first snapshot (data-snap "1"). Before it the window's ground covers an empty
         *  list with no sign of loading. The "Hub ▾" row of a page that switches hubs itself comes with the first snapshot
         *  over the same skeleton, as in a browser: it is not waited for (shell/skeleton.json is measured from that page
         *  before it). As the iOS window's drawnProbe. */
        const val DRAWN_PROBE = "(() => { const r = document.documentElement; if (!r.hasAttribute('data-snap')) return false;" +
            " if (r.dataset.snap === '1') return true; const k = document.getElementById('sk-list');" +
            " return !!k && k.getClientRects().length > 0 && getComputedStyle(k).opacity === '1'; })()"
        val TO = Regex("^s/[A-Za-z0-9._-]{1,80}(/q\\d{1,9})?$")

        /** The hub's own WebView profile (its cookies, storage, cache), deleted when the hub is forgotten. */
        fun profileOf(id: String) = "hub-" + id.replace(Regex("[^A-Za-z0-9_-]"), "_")
    }
}
