package com.icons8.hub.mobile.proxy

import java.io.ByteArrayOutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.zip.Deflater
import java.util.zip.GZIPOutputStream
import okhttp3.OkHttpClient
import okhttp3.Request
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Test

/** The keeper's stream of a hub that packs it (one gzip stream, flushed after every frame): asked for packed, and each frame
 *  read the moment it came, before the next one is sent; a hub that does not pack it is read as it is. */
class KeeperStreamTest {
    private val asked = LinkedBlockingQueue<String>()
    private val say = LinkedBlockingQueue<String>()
    private val hub = ServerSocket(0, 5, InetAddress.getByName("127.0.0.1"))

    private fun serve(packs: Boolean) = Thread({
        val s = hub.accept()
        val inp = s.getInputStream().bufferedReader(Charsets.ISO_8859_1)
        var encoding = ""
        while (true) {
            val h = inp.readLine() ?: return@Thread
            if (h.isEmpty()) break
            if (h.lowercase().startsWith("accept-encoding:")) encoding = h.substringAfter(":").trim()
        }
        asked.put(encoding)
        val out = s.getOutputStream()
        out.write(("HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n" + (if (packs) "Content-Encoding: gzip\r\n" else "") +
            "Connection: close\r\n\r\n").toByteArray())
        out.flush()
        val raw = ByteArrayOutputStream()
        val z = object : GZIPOutputStream(raw, 512, true) { init { def.setLevel(Deflater.DEFAULT_COMPRESSION) } }
        while (true) {
            val f = say.take()
            if (f.isEmpty()) break
            if (packs) { z.write(f.toByteArray()); z.flush(); out.write(raw.toByteArray()); raw.reset() } else out.write(f.toByteArray())
            out.flush()
        }
        s.close()
    }, "stand-hub").apply { isDaemon = true }.start()

    @After
    fun stop() = hub.close()

    private fun frames(packs: Boolean) {
        serve(packs)
        say.put("event: snapshot\ndata: " + (0 until 30000).joinToString(",") { "row ${it * 7919}" } + "\n\n")
        val headers = keeperHeaders(listOf("Accept-Language" to "en", "Accept-Encoding" to "gzip, deflate, br", "If-None-Match" to "x"))
        val request = Request.Builder().url("http://127.0.0.1:${hub.localPort}/api/stream?delta=2").headers(headers).build()
        OkHttpClient.Builder().readTimeout(8, TimeUnit.SECONDS).build().newCall(request).execute().use { r ->
            assertEquals("gzip", asked.poll(5, TimeUnit.SECONDS))
            val body = r.body.byteStream()
            val sse = SseFrames()
            fun next(): List<String> {
                val room = ByteArray(16 * 1024)
                while (true) {
                    val n = body.read(room)
                    if (n < 0) return listOf("end")
                    val got = sse.feed(room.copyOf(n)).map { it.event }
                    if (got.isNotEmpty()) return got
                }
            }
            assertEquals(listOf("snapshot"), next())
            say.put("event: patch\ndata: {\"seq\": 2}\n\n")   // the next is said only once the one before was read
            assertEquals(listOf("patch"), next())
            say.put("event: patch\ndata: {\"seq\": 3}\n\n")
            assertEquals(listOf("patch"), next())
            say.put("")
        }
    }

    @Test
    fun `a packed stream is asked for and every frame is read at once`() = frames(true)

    @Test
    fun `a hub that does not pack its stream is read as it is`() = frames(false)
}
