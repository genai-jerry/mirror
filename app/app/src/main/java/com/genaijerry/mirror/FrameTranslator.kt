package com.genaijerry.mirror

import java.io.IOException

/**
 * One cropped picture of the text, ready to be sent on.
 *
 * @param jpeg the crop, JPEG encoded.
 * @param region where the crop was taken from in the camera view, in
 *   fractions of the view — this is what the overlay is anchored to.
 */
class FrameCrop(val jpeg: ByteArray, val region: NormalizedRect) {
    override fun toString(): String = "FrameCrop(${jpeg.size} bytes, $region)"
}

/**
 * What the backend answered about one crop.
 *
 * This is the 200 body of `POST /v1/frames/translate` (the design's API
 * contract), with the region hint kept in the same fractions-of-1 convention
 * the rest of the app uses — fractions of the crop that was uploaded, though,
 * not of the camera view.
 *
 * @param regionHint where in the crop the text was read, or null when the
 *   backend read no text at all. A crop of a blank wall comes back with both
 *   texts empty, no hint and a 200: it is an answer, not a failure.
 * @param sourceLanguage the language the backend used, sent or detected, as
 *   configuration spells its code. Null for a blank frame sent with no
 *   source, and for an older backend that does not name it.
 */
data class FrameTranslation(
    val recognizedText: String,
    val translatedText: String,
    val regionHint: NormalizedRect?,
    val cached: Boolean,
    val sourceLanguage: String? = null,
) {
    /** True when the backend read no text in the crop — the blank wall. */
    val isBlank: Boolean get() = translatedText.isBlank()
}

/**
 * What a refresh cycle hands its crop to: the backend, through
 * [BackendFrameTranslator].
 *
 * An implementation that fails tells the cycle so by throwing: the cycle
 * treats that as a finished-and-failed cycle and starts the next one on
 * schedule. Keeping the last good translation on screen through that failure
 * is [TranslatedOverlayState]'s rule, not this interface's.
 */
fun interface FrameTranslator {
    suspend fun translate(crop: FrameCrop): FrameTranslation
}

/**
 * The backend could not tell which language a frame sent with no source is in
 * (422 `language_not_detected`, the detect design's decision D5).
 *
 * It is an [IOException] like every other failed cycle, so everything that
 * already treats a failure as "keep the last overlay" is unchanged; only code
 * that wants to say so on screen needs to tell it apart.
 */
class LanguageNotDetected(message: String) : IOException(message)
