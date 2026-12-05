
package com.example.niftyaitrader

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject

private val V83_GREEN = Color(0xFF63D6B0)
private val V83_AMBER = Color(0xFFFFC76B)
private val V83_MUTED = Color(0xFF9AABC7)
private val V83_PANEL = Color(0xFF121C2E)

@Composable
internal fun ResearchDashboardV83(
    multiFactorJson: String,
    validationJson: String,
    walkForwardJson: String,
    researchStatus: String
) {
    val factors = parseV83Json(multiFactorJson)
    val validation = parseV83Json(validationJson)
    val walk = parseV83Json(walkForwardJson)

    val factorAgreement = factors?.optString("factor_agreement")
        ?.takeIf { !it.isNullOrBlank() } ?: "UNAVAILABLE"

    val contextScore = factors?.let {
        if (it.has("directional_context_score") &&
            !it.isNull("directional_context_score")
        ) it.optString("directional_context_score") else "UNAVAILABLE"
    } ?: "UNAVAILABLE"

    val datasetValid = validation?.let {
        if (it.has("valid")) {
            if (it.optBoolean("valid")) "VALID" else "INVALID"
        } else "NOT REPORTED"
    } ?: "NOT AVAILABLE"

    val rowCount = validation?.optString("row_count")
        ?.takeIf { !it.isNullOrBlank() }
        ?: "See backend response"

    val gapCount = validation?.let {
        if (it.has("gap_count")) it.optString("gap_count")
        else "NOT REPORTED"
    } ?: "NOT AVAILABLE"

    val observations = walk?.let {
        if (it.has("out_of_sample_predictions"))
            it.optString("out_of_sample_predictions")
        else "NOT REPORTED"
    } ?: "NOT AVAILABLE"

    val accuracy = walk?.let {
        if (it.has("directional_accuracy_pct") &&
            !it.isNull("directional_accuracy_pct")
        ) "${it.optString("directional_accuracy_pct")}%"
        else "NOT REPORTED"
    } ?: "NOT AVAILABLE"

    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = V83_PANEL)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                "V8.3 RESEARCH DASHBOARD",
                color = Color.White,
                fontSize = 17.sp,
                fontWeight = FontWeight.Bold
            )

            Text(
                "COMBINED HISTORICAL CONTEXT • READ-ONLY",
                color = V83_AMBER,
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold
            )

            V83Row("Research pipeline", researchStatus)
            HorizontalDivider(color = Color(0xFF263650))

            Text(
                "FACTOR CONTEXT",
                color = V83_GREEN,
                fontWeight = FontWeight.Bold
            )
            V83Row("Factor agreement", factorAgreement)
            V83Row("Context score", contextScore)

            HorizontalDivider(color = Color(0xFF263650))

            Text(
                "DATA QUALITY",
                color = V83_GREEN,
                fontWeight = FontWeight.Bold
            )
            V83Row("Dataset validation", datasetValid)
            V83Row("Rows reported", rowCount)
            V83Row("Detected gaps", gapCount)

            HorizontalDivider(color = Color(0xFF263650))

            Text(
                "WALK-FORWARD RESEARCH",
                color = V83_GREEN,
                fontWeight = FontWeight.Bold
            )
            V83Row("Out-of-sample observations", observations)
            V83Row("Historical directional accuracy", accuracy)

            HorizontalDivider(color = Color(0xFF263650))

            Text(
                "SOURCE & FRESHNESS",
                color = V83_GREEN,
                fontWeight = FontWeight.Bold
            )
            V83Row("Automatic sample", "SYNTHETIC TEST DATA")
            V83Row("Exchange authenticity", "NOT VERIFIED")
            V83Row("Live feed freshness", "NOT AVAILABLE")
            V83Row("News / options OI", "NOT CONNECTED")

            Text(
                "These values describe the returned research dataset only. " +
                    "Synthetic results do not establish real-market accuracy, " +
                    "future performance or a market direction. Missing fields " +
                    "are reported as unavailable rather than estimated.",
                color = V83_AMBER,
                fontSize = 11.sp
            )
        }
    }
}

private fun parseV83Json(raw: String): JSONObject? {
    if (raw.isBlank()) return null
    return runCatching { JSONObject(raw) }.getOrNull()
}

@Composable
private fun V83Row(label: String, value: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(
            label,
            color = V83_MUTED,
            fontSize = 12.sp,
            modifier = Modifier.weight(1f)
        )
        Spacer(Modifier.width(8.dp))
        Text(
            value,
            color = Color.White,
            fontSize = 12.sp,
            fontWeight = FontWeight.SemiBold
        )
    }
}
