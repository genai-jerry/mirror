package com.genaijerry.mirror

import android.graphics.Bitmap
import android.graphics.Matrix
import android.util.Log
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.core.graphics.scale
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.TextRecognizer
import com.google.mlkit.vision.text.japanese.JapaneseTextRecognizerOptions
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import java.io.ByteArrayOutputStream

private const val TAG = "CameraTextAnalyzer"

/**
 * Watches the camera's frames for text and keeps the newest frame to hand.
 *
 * It does the two device-side jobs of this task at once, because both need
 * every frame:
 *
 *  - it asks the on-device recognizers **where** text is and tells the
 *    [tracker], frame by frame, so the anchor follows the text;
 *  - it keeps the newest frame, so a refresh cycle can cut the anchor's
 *    rectangle out of a real picture.
 *
 * There are two recognizers (design decision D8 of the detect-source-language
 * change): the Latin one, which finds Malayalam text, and the Japanese one,
 * which finds kana and kanji. Each frame goes through both, one after the
 * other, and the tracker is told once, with the rectangles of both.
 *
 * What the recognizers *read* is thrown away. Only their rectangles are used:
 * the reading is the backend's job (design decision D4).
 */
class CameraTextAnalyzer(
    private val tracker: TextRegionTracker,
    openRecognizers: () -> List<TextRecognizer> = {
        listOf(
            TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS),
            TextRecognition.getClient(JapaneseTextRecognizerOptions.Builder().build()),
        )
    },
) : ImageAnalysis.Analyzer, FrameCropSource, AutoCloseable {

    /**
     * Opened on the first frame, not in the constructor: a screen that never
     * gets a frame — a phone with no usable camera, a unit test — never loads
     * the recognizers at all.
     */
    private val lazyRecognizers: Lazy<List<TextRecognizer>> = lazy(openRecognizers)

    /**
     * The newest frame, turned the way a person holds the phone. Written by
     * the camera's analysis thread, read by the refresh cycle, so it is
     * volatile. A replaced frame is left to the garbage collector rather than
     * recycled, because a cycle may be reading it at that moment.
     */
    @Volatile
    private var newestFrame: Bitmap? = null

    override fun analyze(image: ImageProxy) {
        val upright = try {
            image.toBitmap().uprightBy(image.imageInfo.rotationDegrees)
        } catch (failure: Throwable) {
            Log.w(TAG, "A camera frame could not be read", failure)
            image.close()
            return
        }
        newestFrame = upright

        val recognizers = try {
            lazyRecognizers.value
        } catch (failure: Throwable) {
            Log.w(TAG, "The text recognizers could not be opened", failure)
            image.close()
            return
        }

        val input = InputImage.fromBitmap(upright, 0)
        val locators = recognizers.map { recognizer ->
            RegionLocator { onFound, onFailed ->
                recognizer.process(input).addOnCompleteListener { task ->
                    if (task.isSuccessful) {
                        onFound(
                            task.result.textBlocks.mapNotNull { block ->
                                block.boundingBox?.asNormalized(upright.width, upright.height)
                            },
                        )
                    } else {
                        onFailed(task.exception ?: IllegalStateException("cancelled"))
                    }
                }
            }
        }

        locateOneAfterAnother(locators) { regions ->
            // A recognizer that refused the frame counted as one that found no
            // text, so a frame both refuse reaches the tracker as a frame with
            // no text, which is what engages the middle-of-the-view fallback.
            try {
                tracker.onTextLocated(regions)
            } finally {
                image.close()
            }
        }
    }

    override fun crop(region: NormalizedRect): FrameCrop? {
        val frame = newestFrame ?: return null
        val inView = region.clampedToView()
        val cut = CropGeometry.pixelRect(inView, frame.width, frame.height)
        val cutOut = Bitmap.createBitmap(frame, cut.left, cut.top, cut.width, cut.height)
        val size = CropGeometry.downscaled(cutOut.width, cutOut.height)
        val sent =
            if (size.width == cutOut.width && size.height == cutOut.height) {
                cutOut
            } else {
                cutOut.scale(size.width, size.height)
            }

        val jpeg = ByteArrayOutputStream().use { bytes ->
            sent.compress(Bitmap.CompressFormat.JPEG, CropGeometry.JPEG_QUALITY, bytes)
            bytes.toByteArray()
        }

        if (sent !== cutOut) sent.recycle()
        if (cutOut !== frame) cutOut.recycle()

        return FrameCrop(jpeg = jpeg, region = inView)
    }

    override fun close() {
        newestFrame = null
        if (!lazyRecognizers.isInitialized()) return
        lazyRecognizers.value.forEach { recognizer ->
            runCatching { recognizer.close() }
                .onFailure { Log.w(TAG, "A text recognizer did not close cleanly", it) }
        }
    }
}

/**
 * One recognizer's search of one frame. It answers exactly once: [onFound]
 * with the rectangles it found, or [onFailed] when it could not search.
 */
internal fun interface RegionLocator {
    fun locate(onFound: (List<NormalizedRect>) -> Unit, onFailed: (Throwable) -> Unit)
}

/**
 * Runs [locators] one after the other, never two at once, and calls
 * [onFinished] exactly once, after the last, with every rectangle they found
 * joined in order. A locator that fails, or throws while starting, counts as
 * one that found no text, so the others' rectangles still get through.
 *
 * Internal so the unit suite can drive it with fake recognizers: the real
 * ones need ML Kit's native library and a camera frame.
 */
internal fun locateOneAfterAnother(
    locators: List<RegionLocator>,
    onFinished: (List<NormalizedRect>) -> Unit,
) {
    val found = mutableListOf<NormalizedRect>()

    fun next(index: Int) {
        if (index == locators.size) {
            onFinished(found.toList())
            return
        }
        var answered = false
        fun answerOnce(regions: List<NormalizedRect>) {
            if (answered) return
            answered = true
            found += regions
            next(index + 1)
        }
        try {
            locators[index].locate(
                { regions -> answerOnce(regions) },
                { failure ->
                    Log.w(TAG, "A text recognizer refused a frame", failure)
                    answerOnce(emptyList())
                },
            )
        } catch (failure: Throwable) {
            Log.w(TAG, "A text recognizer could not be started", failure)
            answerOnce(emptyList())
        }
    }

    next(0)
}

/** This frame turned [rotationDegrees] clockwise, so its text reads level. */
private fun Bitmap.uprightBy(rotationDegrees: Int): Bitmap {
    if (rotationDegrees % 360 == 0) return this
    val turn = Matrix().apply { postRotate(rotationDegrees.toFloat()) }
    val upright = Bitmap.createBitmap(this, 0, 0, width, height, turn, true)
    if (upright !== this) recycle()
    return upright
}

/**
 * This pixel rectangle as fractions of a frame [width] × [height] pixels.
 *
 * Internal rather than private so the unit suite can pin it: this is the step
 * that decides where on screen the app believes the text sits.
 */
internal fun android.graphics.Rect.asNormalized(width: Int, height: Int): NormalizedRect =
    NormalizedRect(
        x = left.toFloat() / width,
        y = top.toFloat() / height,
        width = this.width().toFloat() / width,
        height = this.height().toFloat() / height,
    ).clampedToView()
