package com.genaijerry.mirror.ui

import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.genaijerry.mirror.R
import com.genaijerry.mirror.TranslatedOverlay

/** Test tags the unit tests address the overlay by. */
object TranslatedOverlayTags {
    const val TEXT = "overlay.text"
    const val LABEL = "overlay.label"
}

/**
 * How much of the view's width the overlay takes at the very least.
 *
 * A region can be a short word in a corner, and a translation of it is usually
 * longer than the word was. Below this the overlay would be a column of one
 * letter per line.
 */
private const val MINIMUM_WIDTH_FRACTION = 0.35f

/** How solid the backing behind the words is, over a live camera view. */
private const val BACKING_ALPHA = 0.72f

/** The language label is quieter than the translation it sits above. */
private const val LABEL_ALPHA = 0.8f

/**
 * The translated text, drawn over the live camera view where the source text
 * sits.
 *
 * The place comes from the camera view itself, not from a panel at the edge of
 * the screen: the region is in fractions of the view (see `NormalizedRect`),
 * so this turns those fractions into whatever space the preview is actually
 * filling. It is drawn on a dark backing, because white words straight onto a
 * daylit scene cannot be read.
 *
 * Above the translation, inside the same backing, a small line names the
 * language the backend read the text in ("From Japanese"), so the label moves,
 * stays and clears with the translation it describes (the detect design,
 * decision D9). An overlay whose language the backend did not name has no
 * label.
 *
 * Nothing at all is drawn when there is no overlay — before the first cycle
 * has answered, and on a blank wall.
 *
 * @param languageName turns a language code into the name the languages list
 *   gives it, or the code itself when the list does not name it.
 */
@Composable
fun TranslatedOverlayLayer(
    overlay: TranslatedOverlay?,
    languageName: (String) -> String,
    modifier: Modifier = Modifier,
) {
    val showing = overlay ?: return
    BoxWithConstraints(modifier = modifier.fillMaxSize()) {
        val region = showing.region
        val width = maxWidth * region.width.coerceIn(MINIMUM_WIDTH_FRACTION, 1f)
        // Kept inside the view: a region at the right-hand edge would otherwise
        // push a wider translation off the screen.
        val left = (maxWidth * region.x.coerceIn(0f, 1f))
            .coerceAtMost((maxWidth - width).coerceAtLeast(0.dp))
        val top = maxHeight * region.y.coerceIn(0f, 1f)

        Surface(
            modifier = Modifier
                .offset(x = left, y = top)
                .width(width)
                .testTag(TranslatedOverlayTags.TEXT),
            color = Color.Black.copy(alpha = BACKING_ALPHA),
            shape = MaterialTheme.shapes.small,
        ) {
            Column(modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)) {
                showing.sourceLanguage?.let { code ->
                    Text(
                        text = stringResource(R.string.overlay_source_label, languageName(code)),
                        modifier = Modifier.testTag(TranslatedOverlayTags.LABEL),
                        style = MaterialTheme.typography.labelSmall,
                        color = Color.White.copy(alpha = LABEL_ALPHA),
                    )
                }
                Text(
                    text = showing.text,
                    style = MaterialTheme.typography.titleMedium,
                    color = Color.White,
                )
            }
        }
    }
}
