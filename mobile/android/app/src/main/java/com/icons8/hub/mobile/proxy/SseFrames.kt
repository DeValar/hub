package com.icons8.hub.mobile.proxy

import java.io.ByteArrayOutputStream

/**
 * The frames of a server-sent event stream, and nothing of what they say (spec d3626933 §2.1: the page alone reads the
 * hub's events): an event's name and its data, as the bytes come in pieces from the network. A comment (": ping") and a
 * field the stream does not use (id, retry) are no frame. write() puts a frame back in the stream's own form, under the
 * name given. The same as iOS's SseFrames; the cases both check are mobile/test/sse-frames.json.
 */
class SseFrames {
    private val line = ByteArrayOutputStream()
    private var event = ""
    private val data = ByteArrayOutputStream()
    private var hasData = false
    private var lastCr = false

    /** The frames these bytes complete (the rest waits for the next ones). */
    fun feed(bytes: ByteArray, from: Int = 0, to: Int = bytes.size): List<FrameStore.Frame> {
        val out = mutableListOf<FrameStore.Frame>()
        for (i in from until to) {
            val b = bytes[i]
            if (b == LF && lastCr) { lastCr = false; continue }   // the LF of a CRLF: the line ended at its CR
            lastCr = b == CR
            if (b == LF || b == CR) end()?.let(out::add) else {
                line.write(b.toInt())
                if (line.size() > MOST_LINE) throw IllegalStateException("line too long")
            }
        }
        return out
    }

    private fun end(): FrameStore.Frame? {
        val l = line.toByteArray()
        line.reset()
        if (l.isEmpty()) {   // a blank line: the frame is complete
            val f = if (hasData) FrameStore.Frame(event.ifEmpty { "message" }, data.toByteArray()) else null
            event = ""
            data.reset()
            hasData = false
            return f
        }
        if (l[0] == ':'.code.toByte()) return null
        val colon = l.indexOf(':'.code.toByte())
        val name = String(l, 0, if (colon < 0) l.size else colon)
        var start = if (colon < 0) l.size else colon + 1
        if (start < l.size && l[start] == ' '.code.toByte()) start++
        when (name) {
            "event" -> event = String(l, start, l.size - start)
            "data" -> {
                // a frame bigger than the keeper keeps is no frame of this stream (the line's own limit is the same)
                if (data.size() + l.size - start + 1 > MOST_LINE) {   // the frame is dropped whole; the reader starts clean
                    data.reset()
                    hasData = false
                    event = ""
                    throw IllegalStateException("frame too long")
                }
                if (hasData) data.write(LF.toInt())
                data.write(l, start, l.size - start)
                hasData = true
            }
        }
        return null
    }

    companion object {
        private const val LF = '\n'.code.toByte()
        private const val CR = '\r'.code.toByte()
        private const val MOST_LINE = FrameStore.MOST

        /** A frame in the stream's own form under `name`: each line of its data a data: line, then a blank line. */
        fun write(name: String, data: ByteArray): ByteArray {
            val o = ByteArrayOutputStream()
            o.write("event: $name\n".toByteArray())
            var s = 0
            for (i in 0..data.size) {
                if (i == data.size || data[i] == LF) {
                    o.write("data: ".toByteArray())
                    o.write(data, s, i - s)
                    o.write(LF.toInt())
                    s = i + 1
                }
            }
            o.write(LF.toInt())
            return o.toByteArray()
        }
    }
}
