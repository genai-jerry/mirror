package com.genaijerry.mirror

import android.graphics.Bitmap
import android.graphics.Matrix
import android.graphics.Rect
import android.media.Image
import android.os.Looper
import androidx.camera.core.ImageInfo
import androidx.camera.core.ImageProxy
import androidx.camera.core.impl.TagBundle
import androidx.camera.core.impl.utils.ExifData
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.google.android.gms.tasks.Task
import com.google.android.gms.tasks.Tasks
import com.google.android.odml.image.MlImage
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.Text
import com.google.mlkit.vision.text.TextRecognizer
import androidx.test.core.app.ApplicationProvider
import com.google.mlkit.common.MlKit
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf

/**
 * The real analyzer, fed real camera-frame objects, with the two ML Kit
 * recognizers replaced by fakes that answer as the real ones would on a
 * Japanese sign and on a Malayalam sign.
 *
 * It proves the scenario "Japanese text is found on the phone" up to the
 * model itself: a region only the Japanese recognizer finds moves the anchor,
 * and the refresh cycle can cut that region out to send to the backend. What
 * the real Japanese model finds on a real sign is the system test plan's
 * ST-18, run on a phone.
 */
@RunWith(AndroidJUnit4::class)
class CameraTextAnalyzerFramesTest {

    private val frameWidth = 200
    private val frameHeight = 100

    /** Where the fake recognizer says the sign is, in frame pixels. */
    private val signBox = Rect(100, 60, 180, 80)

    private val signRegion = NormalizedRect(x = 0.5f, y = 0.6f, width = 0.4f, height = 0.2f)

    /**
     * On a phone ML Kit starts itself from its content provider. Robolectric
     * starts no providers, and InputImage needs ML Kit started.
     */
    @Before
    fun startMlKit() {
        runCatching { MlKit.initialize(ApplicationProvider.getApplicationContext()) }
    }

    @Test
    fun a_japanese_sign_only_the_japanese_recognizer_finds_moves_the_anchor_and_is_cut_out() {
        val tracker = TextRegionTracker()
        val latin = FakeRecognizer(found = emptyList())
        val japanese = FakeRecognizer(found = listOf(signBox), text = "東京駅")
        val analyzer = CameraTextAnalyzer(tracker) { listOf(latin, japanese) }
        val frame = FakeFrame(frameWidth, frameHeight)

        analyzer.analyze(frame)
        shadowOf(Looper.getMainLooper()).idle()

        assertEquals(1, latin.framesSeen)
        assertEquals(1, japanese.framesSeen)
        assertEquals(1, frame.closes)
        assertAnchorAt(signRegion, tracker.anchor)
        val crop = analyzer.crop(tracker.anchor!!.region)
        assertNotNull(crop)
        assertTrue(crop!!.jpeg.isNotEmpty())
        assertRect(signRegion, crop.region)
    }

    @Test
    fun a_malayalam_sign_the_latin_recognizer_finds_still_moves_the_anchor() {
        val tracker = TextRegionTracker()
        val latin = FakeRecognizer(found = listOf(signBox), text = "മലയാളം")
        val japanese = FakeRecognizer(found = emptyList())
        val analyzer = CameraTextAnalyzer(tracker) { listOf(latin, japanese) }
        val frame = FakeFrame(frameWidth, frameHeight)

        analyzer.analyze(frame)
        shadowOf(Looper.getMainLooper()).idle()

        assertEquals(1, frame.closes)
        assertAnchorAt(signRegion, tracker.anchor)
    }

    @Test
    fun closing_the_analyzer_closes_both_recognizers() {
        val latin = FakeRecognizer(found = emptyList())
        val japanese = FakeRecognizer(found = emptyList())
        val analyzer = CameraTextAnalyzer(TextRegionTracker()) { listOf(latin, japanese) }

        analyzer.analyze(FakeFrame(frameWidth, frameHeight))
        shadowOf(Looper.getMainLooper()).idle()
        analyzer.close()

        assertEquals(1, latin.closes)
        assertEquals(1, japanese.closes)
    }

    private fun assertAnchorAt(expected: NormalizedRect, anchor: TextAnchor?) {
        assertNotNull("the tracker was told of no text", anchor)
        assertTrue("the anchor is the fallback, not the found text", anchor!!.detected)
        assertRect(expected, anchor.region)
    }

    /** A recognizer that finds the same text blocks on every frame. */
    private class FakeRecognizer(
        private val found: List<Rect>,
        private val text: String = "",
    ) : TextRecognizer {
        var framesSeen = 0
        var closes = 0

        override fun process(image: InputImage): Task<Text> {
            framesSeen++
            val blocks = found.map { box ->
                Text.TextBlock(text, box, emptyList<android.graphics.Point>(), "und", Matrix(), emptyList<Text.Line>())
            }
            return Tasks.forResult(Text(text, blocks))
        }

        override fun process(image: MlImage): Task<Text> = error("not used")

        override fun process(bitmap: Bitmap, rotationDegrees: Int): Task<Text> = error("not used")

        override fun process(image: Image, rotationDegrees: Int): Task<Text> = error("not used")

        override fun process(image: Image, rotationDegrees: Int, matrix: Matrix): Task<Text> =
            error("not used")

        override fun process(
            buffer: java.nio.ByteBuffer,
            width: Int,
            height: Int,
            rotationDegrees: Int,
            format: Int,
        ): Task<Text> = error("not used")

        override fun close() {
            closes++
        }

        override fun getDetectorType(): Int = 0

        override fun getOptionalFeatures(): Array<com.google.android.gms.common.Feature> =
            emptyArray()
    }

    /** A camera frame of [width] × [height] pixels, held level. */
    private class FakeFrame(private val width: Int, private val height: Int) : ImageProxy {
        var closes = 0
        private var cropRect = Rect(0, 0, width, height)

        override fun close() {
            closes++
        }

        override fun getCropRect(): Rect = cropRect

        override fun setCropRect(rect: Rect?) {
            cropRect = rect ?: Rect(0, 0, width, height)
        }

        override fun getFormat(): Int = android.graphics.ImageFormat.YUV_420_888

        override fun getHeight(): Int = height

        override fun getWidth(): Int = width

        override fun getPlanes(): Array<ImageProxy.PlaneProxy> = emptyArray()

        override fun getImageInfo(): ImageInfo = LevelImageInfo

        override fun getImage(): Image? = null

        override fun toBitmap(): Bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
    }

    private object LevelImageInfo : ImageInfo {
        override fun getTagBundle(): TagBundle = TagBundle.emptyBundle()

        override fun getTimestamp(): Long = 0L

        override fun getRotationDegrees(): Int = 0

        override fun getSensorToBufferTransformMatrix(): Matrix = Matrix()

        override fun populateExifData(exifBuilder: ExifData.Builder) {}
    }
}
