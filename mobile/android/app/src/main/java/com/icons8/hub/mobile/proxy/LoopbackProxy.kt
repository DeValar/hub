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
    /** what the page asks the phone to keep for it, /__app/kv (DataStore, spec d3626933 §2.3); null — nothing */
    private val data: DataStore? = null,
) {
    /** the owner's words kept until the hub answers them (spec d3626933 §2.4), in the same store */
    private val outbox = data?.let { Outbox(it) }
    private val resend = outbox?.let { o ->
        val onPool = { r: Runnable ->
            try { if (open) pool.execute(r) } catch (e: java.util.concurrent.RejectedExecutionException) { /* stopped */ }
        }
        OutboxSend(o, hubWeb, { r -> paths?.execute(false, r) ?: client.newCall(r).execute() }, onPool, { ms, r ->
            onPool(Runnable { try { Thread.sleep(ms); r.run() } catch (e: InterruptedException) { /* the window closed */ } })
        })
    }
    /** the hub's stream kept on the phone for the page (spec d3626933 §2.2), and its connection to the hub */
    private val keptStream = data?.let { KeptStream(it.frames()) }
    private val keeper = keptStream?.let { k ->
        StreamKeeper(k, ::openStream, { r -> try { if (open) pool.execute(r) } catch (e: java.util.concurrent.RejectedExecutionException) { /* stopped */ } },
            { resend?.kick() }, { if (open) events.revoked() })
    }
    // the headers of the page's last stream request (its language, its cookies): the keeper's own asks them of the hub
    @Volatile private var streamHeaders: List<Pair<String, String>> = emptyList()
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
        resend?.kick()   // the window opens: what an earlier run left waiting goes (an untaken try sets its own next one)
    }

    /** The way to the hub changed: the keeper's connection moves to it with no break of the page's stream. */
    fun reroute() { keeper?.reroute() }

    fun stop() {
        open = false
        keptStream?.stop()   // no frame is written after this (a forgetting wipes the folder next)
        keeper?.stop()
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
            // closed by stop() between its accept and here (the window closing): nothing to serve — a throw on the pool's
            // thread would end the app
            val (input, out) = try {
                s.tcpNoDelay = true
                s.getInputStream().buffered() to s.getOutputStream().buffered()
            } catch (e: IOException) {
                return
            }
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
        return when (val to = Answer.route(port == webPort, req.method, req.target, lang, kept, keptStream != null)) {
            Answer.Route.Report -> {   // the window's CSP reports stay here
                Log.i(TAG, "csp report: " + Rules.cspCategory(req.body ?: ByteArray(0)))
                Http.writeSimple(out, 204, "No Content", keepAlive = req.keepAlive)
                req.keepAlive
            }
            is Answer.Route.App -> app(to, req, out)
            is Answer.Route.Copy -> fromPhone(to, req, port, dest, out)
            is Answer.Route.Hub -> toHub(to, req, port, dest, lang, out)
            is Answer.Route.Keeper -> follow(to.fresh, req, port, dest, lang, out)
        }
    }

    /** The page follows the hub's stream through the keeper: the kept generation, then the live frames, a ping every
     *  PING_MS (a closed page shows here); the stream ends when the keeper's connection does. The keeper off (a frame
     *  too big for it) — the stream goes to the hub as any. */
    private fun follow(fresh: Boolean, req: Request, port: Int, dest: String?, lang: String, out: java.io.OutputStream): Boolean {
        streamHeaders = rules.upstreamHeaders(req.headers)
        val k = keptStream!!
        val p = k.follow(fresh) ?: return toHub(Answer.Route.Hub(null, false, true), req, port, dest, lang, out)
        keeper!!.poke()
        try {
            Http.writeHead(out, 200, "OK", listOf("Content-Type" to "text/event-stream; charset=utf-8",
                "Cache-Control" to "no-store", "Transfer-Encoding" to "chunked", "Connection" to "close"))
            out.flush()
            while (open) {
                val b = p.next(PING_MS)
                if (b === KeptStream.END) break
                Http.writeChunk(out, if (b === KeptStream.QUIET) PING else b as ByteArray)
            }
            Http.writeChunk(out, ByteArray(0))
        } finally {
            k.leave(p)
            keeper.poke()
        }
        return false
    }

    /** The keeper's own GET of the hub's stream, with the page's headers, on the way the proxy takes now. */
    private fun openStream(): StreamKeeper.Hub {
        val request = OkRequest.Builder().url(hubWeb + KEEPER_TARGET).headers(keeperHeaders(streamHeaders)).get()
            .tag(Silence::class.java, Silence(streamSilence)).build()
        val r = paths?.execute(false, request) ?: client.newCall(request).execute()
        val revoked = try { Answer.revoked(r.code, r.header("Content-Type")) { r.peekBody(4096).string() } }
            catch (e: Exception) { r.close(); throw e }
        return StreamKeeper.Hub(r.code, if (r.code == 200) r.body.byteStream() else null, revoked) { r.close() }
    }

    /** The proxy's own answer under /__app/ (AppRoutes), from this phone's disk; never the hub. A body over what a
     *  value may hold is not read: 413, and the connection closes (serve: its body was not all read). */
    private fun app(to: Answer.Route.App, req: Request, out: java.io.OutputStream): Boolean {
        val a = when {
            !to.web -> AppRoutes.Answer(404, "{\"error\":\"not_found\"}".toByteArray())   // Files' origin keeps nothing
            req.stream != null -> AppRoutes.Answer(413, "{\"error\":\"too_big\"}".toByteArray())
            else -> AppRoutes.answer(data, outbox, req.method, req.target, req.body, req.header("X-Hub") != null,
                AppRoutes.order(req.header(AppRoutes.ORDER)))
        }
        if (a.status == 200 && req.method == "POST") resend?.again()   // the person's "send again": it goes now
        return writeApp(a, req, out)
    }

    /** One of the proxy's own answers to the WebView. */
    private fun writeApp(a: AppRoutes.Answer, req: Request, out: java.io.OutputStream): Boolean {
        val h = mutableListOf("Content-Length" to a.body.size.toString(), "Cache-Control" to "no-store")
        a.type?.let { h += "Content-Type" to it }
        h += a.headers
        h += "Connection" to if (req.keepAlive) "keep-alive" else "close"
        Http.writeHead(out, a.status, AppRoutes.reason(a.status), h)
        out.write(a.body)
        out.flush()
        return req.keepAlive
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
        // the owner's words with their client_id in the header (spec d3626933 §2.4): on the disk before they go
        val kept = if (port == webPort) outbox?.admit(req.method, req.target, req.headers, req.body) else null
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
            if (kept != null) {   // kept on the phone: "it goes when the hub answers", not "it may have arrived"
                resend?.waiting()
                return writeApp(AppRoutes.kept(kept), req, out)
            }
            Http.writeSimple(out, 502, "Bad Gateway", reason.toByteArray(), "text/plain; charset=utf-8", req.keepAlive)
            return req.keepAlive
        }
        resp.use { r ->
            val a = Answer.reply(port == webPort, req.method, req.target, to.kept, r.code, r.header("Content-Type")) {
                r.peekBody(4096).string()
            }
            if (a.signedIn) data?.reopen()   // signed in again: the page's store takes values again (wiped at the sign-out)
            if (a.signedIn && open) events.signedIn()
            if (a.revoked && open) events.revoked()
            val down = rules.downstreamHeaders(r.headers.map { it.first to it.second })
            val h = rules.withPolicy(down, port, dest) + ("Connection" to if (req.keepAlive) "keep-alive" else "close")
            if (Answer.signedOut(port == webPort, req.method, req.target, r.code)) {   // its kept data, stream and outbox go
                keptStream?.stop()   // first: a late frame of the keeper makes no folder again
                keeper?.stop()
                data?.wipe()
            }
            if (kept != null) return answered(kept, r, h, req, out)
            // the hub answers: what waits in the outbox goes — and one it took says the way is there (the pause starts over)
            if (r.code < 500 && r.code != 408 && r.code != 429) resend?.heard() else resend?.kick()
            // the document or the strings: whole (a copy for the next start), or the copy goes (a refusal, a sign-in)
            if (a.copy == Answer.CopyAct.KEEP && keepCopy(to.kept!!, r, down, h, lang, out)) return req.keepAlive
            if (a.copy != Answer.CopyAct.NONE) store!!.remove(to.kept!!)
            pass(r, h, a.noBody, out)
            return req.keepAlive
        }
    }

    /** The hub's answer to words the outbox keeps, passed whole: the page reads its outcome from it right here, so the
     *  entry goes (one the hub did not take — 5xx, 408, 429 — stays waiting for the outbox's next pass). */
    private fun answered(kept: Outbox.Entry, r: okhttp3.Response, h: List<Pair<String, String>>, req: Request,
                         out: java.io.OutputStream): Boolean {
        val body = OutboxSend.answerOf(r)
        val o = outbox!!
        if (r.code >= 500 || r.code == 408 || r.code == 429) {
            // the hub did not take it (a relay's 502 for a hub that is out): the phone sends it again — the page is told
            // "kept", as with no answer, not the hub's status (it would give the words back, and they would come twice)
            o.settle(kept.id, r.code, body)
            resend?.waiting()
            return writeApp(AppRoutes.kept(kept), req, out)
        }
        o.drop(kept.id)
        resend?.heard()   // the hub took it: what else waits goes (after this entry's own outcome), the pause starts over
        Http.writeHead(out, r.code, r.message, h + ("Content-Length" to body.size.toString()))
        out.write(body)
        out.flush()
        if (open) events.answered()
        return req.keepAlive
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
        /** The keeper's own ask of the hub's stream (the page's kept=1 is the phone's, never the hub's). */
        const val KEEPER_TARGET = "/api/stream?delta=2"
        /** A page following the keeper hears something this often: a page gone shows as a failed write. */
        const val PING_MS = 15_000L
        private val PING = ": ping\n\n".toByteArray()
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

/** The page's headers on the keeper's own stream. Without its Accept-Encoding: OkHttp then asks for gzip itself and unpacks
 *  the stream as it comes, frame by frame (KeeperStreamTest). */
internal fun keeperHeaders(page: List<Pair<String, String>>): Headers = Headers.Builder().apply {
    for ((k, v) in page) {
        if (k.equals("If-None-Match", true) || k.equals("If-Modified-Since", true) || k.equals("Accept-Encoding", true)) continue
        addUnsafeNonAscii(k, v)
    }
}.build()
