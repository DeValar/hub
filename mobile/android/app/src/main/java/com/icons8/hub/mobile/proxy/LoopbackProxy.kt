package com.icons8.hub.mobile.proxy

import android.util.Log
import com.icons8.hub.mobile.channel.PinMismatch
import com.icons8.hub.mobile.channel.Silence
import java.io.IOException
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketException
import java.security.SecureRandom
import java.util.concurrent.Executors
import javax.net.ssl.SSLException
import okhttp3.Headers
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.OkHttpClient
import okhttp3.Request as OkRequest
import okhttp3.RequestBody.Companion.toRequestBody

/**
 * The hub's two origins on this phone's loopback (§5.1): the WebView loads http://127.0.0.1:<web> and :<files>, the
 * proxy carries each request to the hub over its pinned TLS channel. Only the WebView of this window gets in: a
 * request without the launch secret's cookie, or with another Host, is refused with 403 and never reaches the hub.
 */
class LoopbackProxy(
    private val client: OkHttpClient,
    private val hubWeb: String,
    private val hubFiles: String,
    private val events: Events,
    wantWeb: Int = 0,
    wantFiles: Int = 0,
    /** the hub's two ways (through the service, directly at home — hub spec d3212826 §5); null — the service only */
    private val paths: com.icons8.hub.mobile.channel.HubPaths? = null,
    /** the page's document and strings kept on the phone (PageStore); null — none kept */
    private val store: PageStore? = null,
) {
    interface Events {
        /** The page's own document could not come: the window shows the reason (offline, key_changed…). */
        fun failed(reason: String)
        /** The hub answered 403 device_revoked: this phone is no longer paired with it. */
        fun revoked()
        /** One answer of the hub carried to the WebView whole (the window's loading bar counts them). */
        fun answered() {}
        /** The hub's own sign-in form (its page's password, core/pagepass.py) let this phone in: the jar has its cookie. */
        fun signedIn() {}
    }

    val secret: String = ByteArray(32).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
    private val web = bind(wantWeb)
    private val files = bind(wantFiles)
    val webPort get() = web.localPort
    val filesPort get() = files.localPort
    val rules = Rules(webPort, filesPort, hubWeb, hubFiles, secret)
    private val pool = Executors.newCachedThreadPool { r -> Thread(r, "hub-proxy").apply { isDaemon = true } }
    @Volatile private var open = true
    // the WebView's connections in this window: closed with it, else the next window on the same port (the cache's
    // origin) would get the WebView's idle ones still served by this stopped proxy and its old launch secret
    private val clients: MutableSet<Socket> = java.util.Collections.newSetFromMap(java.util.concurrent.ConcurrentHashMap())
    // the kept files (PageStore) this window has asked for already: only the first ask is answered from the phone
    private val firstAsk: MutableSet<String> = java.util.Collections.newSetFromMap(java.util.concurrent.ConcurrentHashMap())

    private fun bind(port: Int): ServerSocket {
        val s = ServerSocket()
        // the last window's connections linger in TIME_WAIT on this port (the proxy closes them): without it the bind
        // fails, the port changes and the WebView's cache of the hub (kept by origin) is gone; a socket of another
        // still listening there keeps the port taken all the same
        s.reuseAddress = true
        try {
            s.bind(InetSocketAddress(InetAddress.getByName("127.0.0.1"), port), 64)
        } catch (e: IOException) {
            s.bind(InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 64)   // taken by another: a new one
        }
        return s
    }

    fun start() {
        for (s in listOf(web, files)) pool.execute {
            while (open) {
                val c = try { s.accept() } catch (e: IOException) { break }
                clients.add(c)
                if (!open) {   // stopped meanwhile: stop() may have closed the set before this one came in
                    clients.remove(c)
                    try { c.close() } catch (_: IOException) {}
                    break
                }
                pool.execute { try { serve(c, s.localPort) } finally { clients.remove(c) } }
            }
        }
    }

    fun stop() {
        open = false
        try { web.close() } catch (_: IOException) {}
        try { files.close() } catch (_: IOException) {}
        for (c in clients.toList()) try { c.close() } catch (_: IOException) {}
        clients.clear()
        client.dispatcher.cancelAll()
        paths?.close()
        pool.shutdownNow()
    }

    private fun serve(sock: Socket, port: Int) {
        sock.use { s ->
            s.tcpNoDelay = true
            val input = s.getInputStream().buffered()
            val out = s.getOutputStream().buffered()
            try {
                while (open) {
                    val req = Http.read(input) ?: return
                    if (!rules.admitted(port, req.header("Host"), req.header("Cookie"))) {
                        Http.writeSimple(out, 403, "Forbidden")
                        return
                    }
                    if (!forward(req, port, out)) return
                    if ((req.stream?.remaining ?: 0L) > 0L) return   // its body was not all read: the connection is not at a request
                }
            } catch (e: TooLarge) {
                try { Http.writeSimple(out, 413, "Payload Too Large", TOO_LARGE.toByteArray(), "text/plain; charset=utf-8") }
                catch (_: IOException) {}
            } catch (e: BadRequest) {
                try { Http.writeSimple(out, 400, "Bad Request") } catch (_: IOException) {}
            } catch (e: SocketException) {
                // the WebView closed the connection (a stream left, a page gone): nothing to answer
            } catch (e: InterruptedException) {
                // the window closed (stop): its requests in flight end here — a thread of the proxy never takes the
                // app down with it
            } catch (e: Exception) {
                if (open) Log.w(TAG, "connection: $e")
            }
        }
    }

    /** From now on every ask of the kept files is answered by the hub, none from the phone (it wants the sign-in: its
     *  form, not the hub as last seen); its 200s are still kept for the next start. Before the window's page starts
     *  again — else that start's first ask could still be answered from the phone. */
    fun answerFromHub() {
        firstAsk.addAll(PageStore.NAMES)
    }

    /** The page's kept files as Answer.route asks them: the window's first asks here, the copies in the store. */
    private val kept = store?.let { s ->
        object : Answer.Kept {
            override fun first(name: String) = firstAsk.add(name)
            override fun copy(name: String, lang: String) = s.get(name, lang)
            override fun has(name: String) = s.has(name)
        }
    }

    /**
     * Carries one request where Answer.route sends it and its answer back; false when the connection must close after
     * it. The page's document and strings (PageStore): the window's first ask of each is answered from the phone at once
     * and asked of the hub beside; a later one (the page reloading itself) goes to the hub as any request.
     */
    private fun forward(req: Request, port: Int, out: java.io.OutputStream): Boolean {
        val dest = req.header("Sec-Fetch-Dest")
        val lang = req.header("Accept-Language") ?: ""
        return when (val to = Answer.route(port == webPort, req.method, req.target, lang, kept)) {
            Answer.Route.Report -> {   // the window's CSP reports stay here
                Log.i(TAG, "csp report: " + Rules.cspCategory(req.body ?: ByteArray(0)))
                Http.writeSimple(out, 204, "No Content", keepAlive = req.keepAlive)
                req.keepAlive
            }
            is Answer.Route.Copy -> fromPhone(to, req, port, dest, out)
            is Answer.Route.Hub -> toHub(to, req, port, dest, lang, out)
        }
    }

    /** A kept copy to the WebView at once; the hub asked beside (revalidate). */
    private fun fromPhone(to: Answer.Route.Copy, req: Request, port: Int, dest: String?, out: java.io.OutputStream): Boolean {
        val e = to.entry
        val h = rules.withPolicy(e.headers, port, dest) + ("Content-Length" to e.body.size.toString()) +
            ("Connection" to if (req.keepAlive) "keep-alive" else "close")
        Http.writeHead(out, 200, "OK", h)
        out.write(e.body)
        out.flush()
        if (open) events.answered()
        pool.execute { revalidate(to.name, hubWeb + req.target, req, e) }
        return req.keepAlive
    }

    /** One request to the hub and its answer back, as Answer.reply reads it. */
    private fun toHub(to: Answer.Route.Hub, req: Request, port: Int, dest: String?, lang: String,
                      out: java.io.OutputStream): Boolean {
        val resp = try {
            send(to, req, port)
        } catch (e: InterruptedException) {
            throw e   // the window closed: serve() ends the connection quietly
        } catch (e: IOException) {
            val reason = reason(e)
            Log.w(TAG, "hub: $reason ($e)")
            // the page's own document only: a stopped proxy's cut requests are no news, and Files' failing document
            // is Files' (their sheet over the page), not the window's
            if (Answer.failTells(port == webPort, dest) && open) events.failed(reason)
            Http.writeSimple(out, 502, "Bad Gateway", reason.toByteArray(), "text/plain; charset=utf-8", req.keepAlive)
            return req.keepAlive
        }
        resp.use { r ->
            val a = Answer.reply(port == webPort, req.method, req.target, to.kept, r.code, r.header("Content-Type")) {
                r.peekBody(4096).string()
            }
            if (a.signedIn && open) events.signedIn()
            if (a.revoked && open) events.revoked()
            val down = rules.downstreamHeaders(r.headers.map { it.first to it.second })
            val h = rules.withPolicy(down, port, dest) + ("Connection" to if (req.keepAlive) "keep-alive" else "close")
            // the document or the strings: whole (a copy for the next start), or the copy goes (a refusal, a sign-in)
            if (a.copy == Answer.CopyAct.KEEP && keepCopy(to.kept!!, r, down, h, lang, out)) return req.keepAlive
            if (a.copy != Answer.CopyAct.NONE) store!!.remove(to.kept!!)
            pass(r, h, a.noBody, out)
            return req.keepAlive
        }
    }

    /** The request on its way to the hub (the service's way or the home one): its headers, its body, the stream's watch. */
    private fun send(to: Answer.Route.Hub, req: Request, port: Int): okhttp3.Response {
        val headers = Headers.Builder()
        for ((k, v) in rules.upstreamHeaders(req.headers)) {
            if (to.whole && (k.equals("If-None-Match", true) || k.equals("If-Modified-Since", true))) continue
            headers.addUnsafeNonAscii(k, v)
        }
        val body = when {
            req.body != null -> req.body.toRequestBody(req.header("Content-Type")?.toMediaTypeOrNull())
            req.stream != null -> StreamBody(req.header("Content-Type")?.toMediaTypeOrNull(), req.stream)
            req.method in WITH_BODY -> ByteArray(0).toRequestBody(null)
            else -> null
        }
        // the hub's page stream: no byte for streamSilence — a connection the network dropped without a word (a phone
        // asleep, a NAT gone, home left), ended on either way (Silence); the page says it is reconnecting and gets a whole
        // snapshot with its new stream
        val base = if (port == webPort) hubWeb else hubFiles
        val request = OkRequest.Builder().url(base + req.target).headers(headers.build()).method(req.method, body)
            .apply { if (to.stream) tag(Silence::class.java, Silence(streamSilence)) }
            .build()
        return paths?.execute(port == filesPort, request) ?: client.newCall(request).execute()
    }

    /** A 200 of a kept file kept and passed whole, when it fits; false — too big: not kept, the caller passes it on. */
    private fun keepCopy(name: String, r: okhttp3.Response, down: List<Pair<String, String>>, h: List<Pair<String, String>>,
                         lang: String, out: java.io.OutputStream): Boolean {
        val bytes = fitting(r) ?: return false
        store!!.put(name, down, bytes, lang)
        Http.writeHead(out, r.code, r.message, h + ("Content-Length" to bytes.size.toString()))
        out.write(bytes)
        out.flush()
        if (open) events.answered()
        return true
    }

    /** The whole body of a 200 when it fits a kept copy (PageStore.MAX); null — too big, left unread to pass it on. */
    private fun fitting(r: okhttp3.Response): ByteArray? =
        r.body.source().let { it.request(PageStore.MAX + 1L); if (it.buffer.size > PageStore.MAX) null else r.body.bytes() }

    /** The hub's answer to the WebView as it comes: its head, then its body in chunks (none when it has none). */
    private fun pass(r: okhttp3.Response, h: List<Pair<String, String>>, noBody: Boolean, out: java.io.OutputStream) {
        if (noBody) {
            Http.writeHead(out, r.code, r.message, h + ("Content-Length" to "0"))
            out.flush()
        } else {
            Http.writeHead(out, r.code, r.message, h + ("Transfer-Encoding" to "chunked"))
            Http.copyChunked(r.body.byteStream(), out)
        }
        if (open) events.answered()
    }

    /**
     * A file answered from the phone (PageStore) asked of the hub beside: unchanged (304) — kept; another (200) — kept
     * for the next start; any other answer — dropped. A phone the hub no longer knows, or a hub whose key changed, is
     * said as for any request; no network — the copy stays.
     */
    private fun revalidate(name: String, url: String, req: Request, e: PageStore.Entry) {
        val headers = Headers.Builder()
        for ((k, v) in rules.upstreamHeaders(req.headers)) {
            if (!k.equals("If-None-Match", true) && !k.equals("If-Modified-Since", true)) headers.addUnsafeNonAscii(k, v)
        }
        headers.addUnsafeNonAscii("If-None-Match", e.etag)
        val request = OkRequest.Builder().url(url).headers(headers.build()).get().build()
        try {
            (paths?.execute(false, request) ?: client.newCall(request).execute()).use { r -> rechecked(name, r, e.lang) }
        } catch (ex: IOException) {
            if (reason(ex) == "key_changed" && open) events.failed("key_changed")
        } catch (ex: Exception) {
            if (open) Log.w(TAG, "revalidate: $ex")
        }
    }

    /** The hub's answer to a kept copy asked beside, as Answer.recheck reads it: the copy kept, replaced or dropped. */
    private fun rechecked(name: String, r: okhttp3.Response, lang: String) {
        val a = Answer.recheck(r.code, r.header("Content-Type")) { r.peekBody(4096).string() }
        if (a.revoked && open) events.revoked()
        val bytes = if (a.copy == Answer.CopyAct.KEEP) fitting(r) else null
        if (bytes != null) store?.put(name, rules.downstreamHeaders(r.headers.map { it.first to it.second }), bytes, lang)
        else if (a.copy != Answer.CopyAct.NONE) store?.remove(name)
    }

    /**
     * A big request body on its way to the hub: read from the WebView's connection as OkHttp writes it, never held. It can
     * be sent once (a second try would find it gone): a way that fails halfway is not tried again with the same body.
     */
    private class StreamBody(private val type: okhttp3.MediaType?, private val input: BoundedInput) : okhttp3.RequestBody() {
        override fun contentType() = type
        override fun contentLength() = input.length
        override fun isOneShot() = true
        override fun writeTo(sink: okio.BufferedSink) {
            if (input.remaining != input.length) throw IOException("the body was sent once already")
            val buf = ByteArray(16 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                sink.write(buf, 0, n)
            }
            if (input.remaining > 0) throw IOException("the body ended early")
        }
    }

    companion object {
        const val TAG = "HubProxy"
        /** The hub's stream says something every 15 s (modules/web/server.py STREAM_WAIT): three times that with no
         * byte is a dead connection. A debug build's e2e sets it shorter (HubViewPlugin, <files>/e2e-stream-silence). */
        @Volatile var streamSilence = 45L
        private val WITH_BODY = setOf("POST", "PUT", "PATCH", "PROPPATCH", "REPORT")
        /** Where the hub's sign-in form posts (modules/web/signin.py). */
        const val SIGNIN = "/signin"
        /** What the page gets (as text) when a request is over what the app passes on. */
        const val TOO_LARGE = "This upload is too large to send from the app"

        /** The words of a failed request: the key changed, no network or no hub, or something else of the channel. */
        fun reason(e: Throwable): String {
            var c: Throwable? = e
            while (c != null) {
                if (c is PinMismatch) return "key_changed"
                c = c.cause
            }
            return when (e) {
                is java.net.UnknownHostException -> "offline"
                is java.net.ConnectException, is java.net.SocketTimeoutException -> "unreachable"
                is SSLException -> "tls"
                else -> "channel"
            }
        }
    }
}
