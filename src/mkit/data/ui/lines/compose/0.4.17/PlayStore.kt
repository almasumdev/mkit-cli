package mkit.ui

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.net.Uri

/**
 * Opens the app's pages in Google Play. Both calls name the Play Store app itself
 * (`com.android.vending`) so the phone never offers a browser or another store, and fall back to the
 * plain https link when the Play Store app is not there. If nothing at all can open the link, the
 * call does nothing (it never crashes).
 */
object PlayStore {
    private const val VENDING = "com.android.vending"

    /** The app's store listing ([packageName] defaults to the running app). */
    fun openListing(context: Context, packageName: String = context.packageName) {
        val id = Uri.encode(packageName)
        launch(
            context,
            Uri.parse("market://details?id=$id"),
            Uri.parse("https://play.google.com/store/apps/details?id=$id"),
        )
    }

    /**
     * Play's subscription settings for the app ("Manage in Google Play"); [sku] opens that one
     * subscription when given.
     */
    fun openSubscriptions(context: Context, sku: String? = null) {
        val pkg = Uri.encode(context.packageName)
        val tail = if (sku.isNullOrEmpty()) "" else "&sku=${Uri.encode(sku)}"
        val uri = Uri.parse("https://play.google.com/store/account/subscriptions?package=$pkg$tail")
        launch(context, uri, uri)
    }

    /** Tries [first] in the Play Store app, then [fallback] in whatever opens it. */
    private fun launch(context: Context, first: Uri, fallback: Uri) {
        try {
            context.startActivity(view(context, first).setPackage(VENDING))
        } catch (e: ActivityNotFoundException) {
            try {
                context.startActivity(view(context, fallback))
            } catch (ignored: ActivityNotFoundException) {
                // No Play Store and no browser: nothing to open.
            }
        }
    }

    private fun view(context: Context, uri: Uri): Intent =
        Intent(Intent.ACTION_VIEW, uri).apply {
            if (!context.isActivity()) addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }

    private tailrec fun Context.isActivity(): Boolean = when (this) {
        is Activity -> true
        is ContextWrapper -> baseContext.isActivity()
        else -> false
    }
}
