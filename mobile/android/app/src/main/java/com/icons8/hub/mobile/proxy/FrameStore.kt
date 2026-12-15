package com.icons8.hub.mobile.proxy

import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.File
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.nio.file.StandardOpenOption
import javax.crypto.Cipher
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * The hub's stream as the phone last had it (spec d3626933 §2.2): the frames of one connection from its start — its
 * snapshot, then every patch after it — as the hub sent them, never read as the hub's events (the page alone does that,
 * with its own code). One connection is one generation: a folder of its own with the snapshot and the patches; the
 * pointer `current` turns to a new generation only once its snapshot is whole on the disk, then the older folders go —
 * a patch of an earlier connection never meets a later snapshot. Each frame is sealed apart with the hub's key, its
 * generation and place bound into the seal: a frame cut short, swapped or moved opens no more, and reading stops there.
 * The snapshot and the pointer are fsynced; a patch is not (one per event): a crash loses the last patches, and the page
 * shows an earlier state until the live one. The same as iOS's FrameStore.
 */
class FrameStore(private val dir: File, private val key: SecretKey) {
    class Frame(val event: String, val data: ByteArray)
    class Kept(val gen: Long, val frames: List<Frame>, val snapshotBytes: Long, val patchBytes: Long)

    private val lock = Any()
    private var gen = -1L
    private var count = 0
    private var patchBytes = 0L
    private var snapshotBytes = 0L
    private var out: FileOutputStream? = null

    /** A new connection's first frame: a generation of its own, the one kept from now on (throws when its snapshot
     *  could not reach the disk: nothing is kept then, the earlier generation stays). Its number is never used again,
     *  a drop() and a restart between: the highest one used stays in `last` — a frame of before never opens under a
     *  later snapshot. */
    fun begin(snapshot: Frame) = synchronized(lock) {
        close()
        val next = maxOf(gen, pointer() ?: 0L, number("last") ?: 0L) + 1
        dir.mkdirs()
        write(File(dir, "last"), next.toString().toByteArray())
        val g = File(dir, "gen-$next")
        g.deleteRecursively()
        g.mkdirs()
        val sealed = seal(next, 0, snapshot)
        write(File(g, "snapshot"), sealed)
        write(File(dir, "current"), next.toString().toByteArray())
        gen = next
        count = 1
        snapshotBytes = sealed.size.toLong()
        patchBytes = 0
        out = FileOutputStream(File(g, "patches"), true)
        dir.listFiles()?.filter { it.name.startsWith("gen-") && it.name != "gen-$next" }?.forEach { it.deleteRecursively() }
    }

    /** One more frame of the connection begun last; false when there is none to add to (begin first), when it is bigger
     *  than read() takes, or when it did not reach the disk — then nothing more is added until the next begin() (a
     *  frame half written would stop the reading there anyway). */
    fun append(f: Frame): Boolean = synchronized(lock) {
        val o = out ?: return false
        val sealed = seal(gen, count, f)
        if (sealed.size > MOST) {   // read() would stop at it: the frames after it would make a hole there
            close()
            return false
        }
        try {
            o.write(ByteBuffer.allocate(4).putInt(sealed.size).array())
            o.write(sealed)
            o.flush()
        } catch (e: java.io.IOException) {
            close()
            return false
        }
        count++
        patchBytes += 4 + sealed.size
        true
    }

    /** The kept generation's frames, the snapshot first, up to the first one that does not open; null — nothing kept. */
    fun read(): Kept? = synchronized(lock) {
        val g = pointer() ?: return null
        val folder = File(dir, "gen-$g")
        val snap = try { File(folder, "snapshot").readBytes() } catch (e: Exception) { return null }
        val first = open(g, 0, snap) ?: return null
        val frames = mutableListOf(first)
        var bytes = 0L
        try {
            DataInputStream(File(folder, "patches").inputStream().buffered()).use { s ->
                while (true) {
                    val n = try { s.readInt() } catch (e: java.io.EOFException) { break }
                    if (n <= 0 || n > MOST) break
                    val b = ByteArray(n)
                    try { s.readFully(b) } catch (e: java.io.EOFException) { break }
                    frames += open(g, frames.size, b) ?: break
                    bytes += 4 + n
                }
            }
        } catch (e: java.io.IOException) {
            // no patches yet
        }
        Kept(g, frames, snap.size.toLong(), bytes)
    }

    /** The bytes of the connection begun last: its snapshot, its patches since — the keeper starts a new connection
     *  (a new snapshot) once the patches outgrow GROW times the snapshot or MOST_PATCHES. */
    fun tooBig(): Boolean = synchronized(lock) { out != null && (patchBytes > GROW * snapshotBytes || patchBytes > MOST_PATCHES) }

    /** What is kept goes (the page found it broken, or the hub is forgotten); the next begin() starts anew. */
    fun drop() = synchronized(lock) {
        close()
        gen = maxOf(gen, pointer() ?: 0L)
        File(dir, "current").delete()
        dir.listFiles()?.filter { it.name.startsWith("gen-") }?.forEach { it.deleteRecursively() }
    }

    fun close() = synchronized(lock) {
        try { out?.close() } catch (e: java.io.IOException) { /* gone */ }
        out = null
    }

    private fun pointer(): Long? = number("current")

    private fun number(name: String): Long? = try { File(dir, name).readText().trim().toLong() } catch (e: Exception) { null }

    private fun aad(g: Long, i: Int) = "$g:$i".toByteArray()

    private fun seal(g: Long, i: Int, f: Frame): ByteArray = Cipher.getInstance(CIPHER).run {
        init(Cipher.ENCRYPT_MODE, key)
        updateAAD(aad(g, i))
        val plain = ByteArrayOutputStream().apply { write(f.event.toByteArray()); write('\n'.code); write(f.data) }.toByteArray()
        val sealed = doFinal(plain)
        check(iv.size == NONCE)
        iv + sealed
    }

    private fun open(g: Long, i: Int, b: ByteArray): Frame? = try {
        val plain = Cipher.getInstance(CIPHER).run {
            init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, b, 0, NONCE))
            updateAAD(aad(g, i))
            doFinal(b, NONCE, b.size - NONCE)
        }
        val nl = plain.indexOf('\n'.code.toByte())
        if (nl < 0) null else Frame(String(plain, 0, nl), plain.copyOfRange(nl + 1, plain.size))
    } catch (e: Exception) {
        null
    }

    private fun write(f: File, data: ByteArray) {
        val tmp = File(f.parentFile, ".${f.name}.tmp")
        FileOutputStream(tmp).use { it.write(data); it.fd.sync() }
        if (!tmp.renameTo(f)) throw java.io.IOException("rename")
        try {
            FileChannel.open(f.parentFile!!.toPath(), StandardOpenOption.READ).use { it.force(true) }
        } catch (e: Exception) {
            // a file system that does not sync folders
        }
    }

    companion object {
        private const val CIPHER = "AES/GCM/NoPadding"
        private const val NONCE = 12
        /** One frame at most (a big hub's snapshot is megabytes). */
        const val MOST = 64 * 1024 * 1024
        const val GROW = 2
        const val MOST_PATCHES = 8L * 1024 * 1024
    }
}
