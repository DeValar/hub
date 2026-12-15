package com.icons8.hub.mobile.proxy

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Log
import java.security.KeyStore
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

/**
 * The key of what a hub's page keeps on the phone (DataStore, spec d3626933 §5): an AES-256-GCM key of the Android
 * Keystore, one per hub — it never leaves the Keystore, so the store's files copied elsewhere open nowhere. Made at its
 * first use; forget() drops it before the store's folder goes, so files a failed delete left open no more.
 */
object DataKeys {
    private const val TAG = "HubData"

    private fun alias(route: String) = "hub.data.$route"

    private fun store(): KeyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }

    /** The hub's data key; made now when there is none. null — the Keystore refused (the store keeps nothing then). */
    @Synchronized
    fun of(route: String): SecretKey? = try {
        (store().getEntry(alias(route), null) as? KeyStore.SecretKeyEntry)?.secretKey ?: KeyGenerator
            .getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
                init(KeyGenParameterSpec.Builder(alias(route), KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256)
                    .build())
            }.generateKey()
    } catch (e: Exception) {
        Log.w(TAG, "no data key: ${e.javaClass.simpleName}")
        null
    }

    @Synchronized
    fun forget(route: String) {
        try {
            store().deleteEntry(alias(route))
        } catch (e: Exception) {
            Log.w(TAG, "data key not dropped: ${e.javaClass.simpleName}")
        }
    }
}
