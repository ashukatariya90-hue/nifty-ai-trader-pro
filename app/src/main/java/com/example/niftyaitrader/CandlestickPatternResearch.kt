package com.example.niftyaitrader

import android.os.Handler
import android.os.Looper
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.time.Instant
import java.time.OffsetDateTime
import java.util.Locale
import java.util.TimeZone

private data class PatternCsvRow(
    val timestamp: String,
    val open: Double,
    val high: Double,
    val low: Double,
    val close: Double,
    val volume: Double?
)

@Composable
internal fun CandlestickPatternResearch(
    csvText: String,
    apiBaseUrl: String,
    onResult: (String) -> Unit
) {
    var baseInterval by remember { mutableStateOf("300") }
    var busy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("WAITING FOR HISTORICAL CSV OR SAMPLE") }
    var result by remember { mutableStateOf("") }
    var rows by remember(csvText) {
        mutableStateOf(parsePatternCsv(csvText))
    }
    var dataSource by remember(csvText) {
        mutableStateOf(
            if (csvText.isBlank()) "NO DATA LOADED"
            else "USER-IMPORTED CSV"
        )
    }

    val muted = Color(0xFF9AABC7)
    val green = Color(0xFF63D6B0)
    val amber = Color(0xFFFFC76B)
    val red = Color(0xFFFF7777)

    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = Color(0xFF121C2E)
        )
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(9.dp)
        ) {
            Text(
                "V8.2 VISUAL CANDLESTICK RESEARCH",
                fontSize = 15.sp,
                fontWeight = FontWeight.Bold,
                color = Color.White
            )

            Text(
                "VISUAL CHART • EDUCATIONAL • READ-ONLY",
                color = amber,
                fontSize = 10.sp,
                fontWeight = FontWeight.Bold
            )

            Text(
                "Candles loaded: ${rows.size}",
                color = muted,
                fontSize = 11.sp
            )

            Text(
                "Data source: $dataSource",
                color = amber,
                fontSize = 10.sp
            )

            Button(
                onClick = {
                    if (busy || apiBaseUrl.isBlank()) {
                        return@Button
                    }

                    busy = true
                    status = "LOADING AUTOMATIC EDUCATIONAL SAMPLE"
                    result = ""

                    Thread {
                        var loaded = emptyList<PatternCsvRow>()
                        var error = ""

                        try {
                            val connection = (
                                URL(
                                    apiBaseUrl.trimEnd('/') +
                                        "/api/simulation/historical-sample?count=120"
                                ).openConnection() as HttpURLConnection
                            )

                            connection.requestMethod = "GET"
                            connection.connectTimeout = 15000
                            connection.readTimeout = 30000

                            connection.setRequestProperty(
                                "Accept",
                                "application/json"
                            )

                            val code = connection.responseCode

                            val stream = if (code in 200..299) {
                                connection.inputStream
                            } else {
                                connection.errorStream
                            }

                            val raw = stream?.bufferedReader()?.use {
                                it.readText()
                            }.orEmpty()

                            connection.disconnect()

                            if (code !in 200..299) {
                                error = "HTTP $code: $raw"
                            } else {
                                val root = JSONObject(raw)

                                val candles =
                                    root.optJSONArray("candles")
                                        ?: JSONArray()

                                loaded = (0 until candles.length())
                                    .mapNotNull { i ->
                                        val c = candles.optJSONObject(i)
                                            ?: return@mapNotNull null

                                        val timestamp =
                                            parsePatternTimestamp(
                                                c.optString("date")
                                            ) ?: return@mapNotNull null

                                        val o = c.optDouble(
                                            "open",
                                            Double.NaN
                                        )
                                        val h = c.optDouble(
                                            "high",
                                            Double.NaN
                                        )
                                        val l = c.optDouble(
                                            "low",
                                            Double.NaN
                                        )
                                        val close = c.optDouble(
                                            "close",
                                            Double.NaN
                                        )

                                        val volume =
                                            if (
                                                c.has("volume") &&
                                                !c.isNull("volume")
                                            ) {
                                                c.optDouble("volume")
                                            } else {
                                                null
                                            }

                                        if (
                                            !o.isFinite() ||
                                            !h.isFinite() ||
                                            !l.isFinite() ||
                                            !close.isFinite() ||
                                            o <= 0 ||
                                            h < maxOf(o, close) ||
                                            l > minOf(o, close) ||
                                            h < l
                                        ) {
                                            null
                                        } else {
                                            PatternCsvRow(
                                                timestamp,
                                                o,
                                                h,
                                                l,
                                                close,
                                                volume
                                            )
                                        }
                                    }

                                if (loaded.size < 3) {
                                    error =
                                        "Backend returned too few valid candles."
                                }
                            }
                        } catch (e: Exception) {
                            error = e.message ?: "Network error"
                        }

                        Handler(Looper.getMainLooper()).post {
                            if (error.isBlank()) {
                                rows = loaded

                                dataSource =
                                    "SYNTHETIC EDUCATIONAL SAMPLE • NOT LIVE NIFTY"

                                status =
                                    "SAMPLE LOADED • ${loaded.size} CANDLES • 5m BASE"

                                baseInterval = "300"
                            } else {
                                status = "SAMPLE LOAD FAILED"
                                result = error
                            }

                            busy = false
                        }
                    }.start()
                },
                enabled = !busy && apiBaseUrl.isNotBlank(),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(
                    if (busy) "LOADING SAMPLE…"
                    else "LOAD / REFRESH AUTOMATIC SAMPLE"
                )
            }

            Text(
                "Automatic sample is synthetic software-test data, not real or live NIFTY prices.",
                color = amber,
                fontSize = 10.sp
            )

            Text(
                "Base candle interval",
                color = Color.White,
                fontWeight = FontWeight.SemiBold,
                fontSize = 12.sp
            )

            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                listOf(
                    "60" to "1m",
                    "300" to "5m",
                    "600" to "10m",
                    "900" to "15m",
                    "1800" to "30m",
                    "3600" to "60m"
                ).forEach { (seconds, label) ->
                    FilterChip(
                        selected = baseInterval == seconds,
                        onClick = {
                            baseInterval = seconds
                            result = ""
                        },
                        label = {
                            Text(label, fontSize = 10.sp)
                        },
                        modifier = Modifier.weight(1f),
                        enabled = !busy
                    )
                }
            }

            Text(
                "Scan status: $status",
                color = muted,
                fontSize = 11.sp
            )

            Button(
                onClick = {
                    if (
                        busy ||
                        rows.size < 3 ||
                        apiBaseUrl.isBlank()
                    ) {
                        return@Button
                    }

                    busy = true
                    status = "ANALYSING"

                    Thread {
                        var output = ""
                        var newStatus = "REQUEST FAILED"

                        try {
                            val array = JSONArray()

                            rows.forEach { row ->
                                val item = JSONObject()
                                    .put("timestamp", row.timestamp)
                                    .put("open", row.open)
                                    .put("high", row.high)
                                    .put("low", row.low)
                                    .put("close", row.close)

                                if (row.volume != null) {
                                    item.put("volume", row.volume)
                                }

                                array.put(item)
                            }

                            val request = JSONObject()
                                .put("rows", array)
                                .put(
                                    "base_interval_seconds",
                                    baseInterval.toInt()
                                )
                                .put(
                                    "timeframes",
                                    JSONArray(
                                        listOf(
                                            "1m",
                                            "5m",
                                            "10m",
                                            "15m",
                                            "30m",
                                            "60m"
                                        )
                                    )
                                )

                            val connection = URL(
                                apiBaseUrl.trimEnd('/') +
                                    "/api/research/candlestick-patterns"
                            ).openConnection() as HttpURLConnection

                            connection.requestMethod = "POST"
                            connection.connectTimeout = 15000
                            connection.readTimeout = 45000
                            connection.doOutput = true

                            connection.setRequestProperty(
                                "Content-Type",
                                "application/json; charset=utf-8"
                            )

                            connection.setRequestProperty(
                                "Accept",
                                "application/json"
                            )

                            connection.outputStream.use {
                                it.write(
                                    request.toString()
                                        .toByteArray(Charsets.UTF_8)
                                )
                            }

                            val http = connection.responseCode

                            val stream = if (http in 200..299) {
                                connection.inputStream
                            } else {
                                connection.errorStream
                            }

                            val raw = stream?.bufferedReader()?.use {
                                it.readText()
                            }.orEmpty()

                            connection.disconnect()

                            if (http in 200..299) {
                                val root = JSONObject(raw)

                                val selectedTf = when (baseInterval) {
                                    "60" -> "1m"
                                    "300" -> "5m"
                                    "600" -> "10m"
                                    "900" -> "15m"
                                    "1800" -> "30m"
                                    else -> "60m"
                                }

                                val selected = root
                                    .optJSONObject("timeframes")
                                    ?.optJSONObject(selectedTf)

                                val patterns =
                                    selected?.optJSONArray("patterns")
                                        ?: JSONArray()

                                output = root.toString()

                                newStatus =
                                    if (patterns.length() > 0) {
                                        "PATTERNS FOUND (${patterns.length()})"
                                    } else {
                                        selected?.optString(
                                            "status",
                                            "NO RESULT"
                                        ) ?: "NO RESULT"
                                    }
                            } else {
                                output = "HTTP $http\n$raw"
                                newStatus = "HTTP $http"
                            }
                        } catch (e: Exception) {
                            output = e.message ?: "Network error"
                        }

                        Handler(Looper.getMainLooper()).post {
                            result = output
                            status = newStatus

                            onResult(
                                output.takeIf {
                                    it.startsWith("{")
                                } ?: ""
                            )

                            busy = false
                        }
                    }.start()
                },
                enabled = !busy &&
                    rows.size >= 3 &&
                    apiBaseUrl.isNotBlank(),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(
                    if (busy) "SCANNING…"
                    else "ANALYSE CANDLESTICK PATTERNS"
                )
            }

            if (rows.isEmpty()) {
                Text(
                    "No valid OHLC rows are loaded. Use the automatic sample button above, or import a timestamped OHLC CSV.",
                    color = amber,
                    fontSize = 11.sp
                )
            }

            if (result.isNotBlank()) {
                val root = remember(result) {
                    runCatching {
                        JSONObject(result)
                    }.getOrNull()
                }

                if (root == null) {
                    Text(
                        result,
                        color = red,
                        fontSize = 11.sp
                    )
                } else {
                    val chartTimeframe = when (baseInterval) {
                        "60" -> "1m"
                        "300" -> "5m"
                        "600" -> "10m"
                        "900" -> "15m"
                        "1800" -> "30m"
                        else -> "60m"
                    }

                    val chartView = root
                        .optJSONObject("timeframes")
                        ?.optJSONObject(chartTimeframe)

                    val chartPatterns =
                        chartView?.optJSONArray("patterns")
                            ?: JSONArray()

                    val markerCandles =
                        (0 until chartPatterns.length())
                            .mapNotNull {
                                chartPatterns.optJSONObject(it)
                                    ?.optInt("candles")
                            }
                            .maxOrNull() ?: 0

                    val markerNames =
                        (0 until chartPatterns.length())
                            .mapNotNull {
                                chartPatterns.optJSONObject(it)
                                    ?.optString("name")
                            }
                            .filter { it.isNotBlank() }
                            .distinct()
                            .joinToString(" • ")

                    Text(
                        "V8.2 VISUAL CANDLESTICK CHART",
                        color = Color.White,
                        fontWeight = FontWeight.Bold,
                        fontSize = 13.sp
                    )

                    Text(
                        "Last ${minOf(rows.size, 60)} base candles • $chartTimeframe pattern window",
                        color = muted,
                        fontSize = 10.sp
                    )

                    PatternCandlestickChart(
                        rows = rows,
                        markerCount = markerCandles,
                        markerLabel = markerNames.ifBlank {
                            "No latest pattern marker"
                        }
                    )

                    Text(
                        if (markerCandles > 0) {
                            "Amber dots mark the latest detected pattern window only; they are not entry/exit signals."
                        } else {
                            "No latest pattern marker for this timeframe."
                        },
                        color = amber,
                        fontSize = 10.sp
                    )

                    val views = root.optJSONObject("timeframes")

                    listOf(
                        "1m",
                        "5m",
                        "10m",
                        "15m",
                        "30m",
                        "60m"
                    ).forEach { tf ->
                        val view = views?.optJSONObject(tf)
                            ?: return@forEach

                        Text(
                            "$tf • ${view.optString("status")} • " +
                                "${view.optInt("candles_analyzed")} completed candles",
                            color = green,
                            fontWeight = FontWeight.Bold,
                            fontSize = 11.sp
                        )

                        val patterns =
                            view.optJSONArray("patterns") ?: JSONArray()

                        if (patterns.length() == 0) {
                            Text(
                                "No pattern detected in this timeframe.",
                                color = muted,
                                fontSize = 11.sp
                            )
                        } else {
                            for (i in 0 until patterns.length()) {
                                val p = patterns.optJSONObject(i)
                                    ?: continue

                                val bias = p.optString("bias")

                                val tint = when (bias) {
                                    "POTENTIALLY_BULLISH" -> green
                                    "POTENTIALLY_BEARISH" -> red
                                    else -> amber
                                }

                                Surface(
                                    color = tint.copy(alpha = .12f),
                                    shape = MaterialTheme.shapes.small
                                ) {
                                    Column(
                                        Modifier
                                            .fillMaxWidth()
                                            .padding(9.dp)
                                    ) {
                                        Text(
                                            p.optString("name"),
                                            color = tint,
                                            fontWeight = FontWeight.Bold,
                                            fontSize = 12.sp
                                        )

                                        Text(
                                            "${p.optString("status")} • " +
                                                "${p.optString("bias")} • " +
                                                "${p.optInt("candles")} candle(s)",
                                            color = muted,
                                            fontSize = 10.sp
                                        )

                                        Text(
                                            p.optString("explanation"),
                                            color = muted,
                                            fontSize = 11.sp
                                        )
                                    }
                                }
                            }
                        }
                    }

                    Text(
                        "Source authenticity: " +
                            "${root.optString("source_authenticity", "NOT VERIFIED")}. " +
                            "These are descriptions, not predictions or trade instructions.",
                        color = amber,
                        fontSize = 10.sp
                    )
                }
            }

            Text(
                "Intraday timestamps are required. Date-only daily rows are not supported. Select the actual interval of the imported CSV; do not guess it.",
                color = amber,
                fontSize = 10.sp
            )
        }
    }
}

@Composable
private fun PatternCandlestickChart(
    rows: List<PatternCsvRow>,
    markerCount: Int,
    markerLabel: String
) {
    val visible = rows.takeLast(60)

    val muted = Color(0xFF9AABC7)
    val up = Color(0xFF63D6B0)
    val down = Color(0xFFFF7777)
    val marker = Color(0xFFFFC76B)

    if (visible.isEmpty()) {
        Text(
            "No candles available for chart.",
            color = muted,
            fontSize = 11.sp
        )
        return
    }

    val highest = visible.maxOf { it.high }
    val lowest = visible.minOf { it.low }
    val span = (highest - lowest).coerceAtLeast(0.0000001)
    val latest = visible.last()

    Text(
        "Latest close: ${"%.2f".format(Locale.US, latest.close)} • " +
            "High: ${"%.2f".format(Locale.US, highest)} • " +
            "Low: ${"%.2f".format(Locale.US, lowest)}",
        color = muted,
        fontSize = 10.sp
    )

    if (markerLabel.isNotBlank()) {
        Text(
            "Latest detected: $markerLabel",
            color = marker,
            fontSize = 10.sp
        )
    }

    Canvas(
        modifier = Modifier
            .fillMaxWidth()
            .height(220.dp)
    ) {
        val left = 8f
        val right = size.width - 8f
        val top = 12f
        val bottom = size.height - 12f

        val plotHeight = (bottom - top).coerceAtLeast(1f)
        val plotWidth = (right - left).coerceAtLeast(1f)
        val step = plotWidth / visible.size.toFloat()

        val bodyWidth = (step * 0.58f)
            .coerceAtLeast(2f)
            .coerceAtMost(9f)

        fun y(price: Double): Float {
            return bottom -
                (((price - lowest) / span).toFloat() * plotHeight)
        }

        for (line in 0..4) {
            val gy = top + plotHeight * line / 4f

            drawLine(
                color = muted.copy(alpha = 0.22f),
                start = Offset(left, gy),
                end = Offset(right, gy),
                strokeWidth = 1f
            )
        }

        visible.forEachIndexed { index, candle ->
            val x = left + step * (index + 0.5f)

            val color =
                if (candle.close >= candle.open) up else down

            val highY = y(candle.high)
            val lowY = y(candle.low)
            val openY = y(candle.open)
            val closeY = y(candle.close)

            // Candle wick
            drawLine(
                color = color,
                start = Offset(x, highY),
                end = Offset(x, lowY),
                strokeWidth = 1.5f
            )

            // Candle body
            val bodyTop = minOf(openY, closeY)

            val bodyHeight =
                kotlin.math.abs(closeY - openY)
                    .coerceAtLeast(2f)

            drawRect(
                color = color,
                topLeft = Offset(
                    x - bodyWidth / 2f,
                    bodyTop
                ),
                size = Size(
                    bodyWidth,
                    bodyHeight
                )
            )

            // Amber marker on the latest pattern window
            val markerBars = markerCount.coerceIn(0, 3)

            if (
                markerBars > 0 &&
                index >= visible.size - markerBars
            ) {
                drawCircle(
                    color = marker,
                    radius = 3.5f,
                    center = Offset(
                        x,
                        (highY - 7f).coerceAtLeast(top + 3f)
                    )
                )
            }
        }
    }

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Canvas(Modifier.size(9.dp)) {
                drawCircle(
                    up,
                    radius = size.minDimension / 2f
                )
            }
            Text(
                "Up candle",
                color = muted,
                fontSize = 9.sp
            )
        }

        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Canvas(Modifier.size(9.dp)) {
                drawCircle(
                    down,
                    radius = size.minDimension / 2f
                )
            }
            Text(
                "Down candle",
                color = muted,
                fontSize = 9.sp
            )
        }

        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Canvas(Modifier.size(9.dp)) {
                drawCircle(
                    marker,
                    radius = size.minDimension / 2f
                )
            }
            Text(
                "Latest pattern window",
                color = muted,
                fontSize = 9.sp
            )
        }
    }
}

private fun parsePatternCsv(
    raw: String
): List<PatternCsvRow> {
    if (raw.isBlank()) return emptyList()

    val lines = raw.removePrefix("\uFEFF")
        .lineSequence()
        .map { it.trim() }
        .filter { it.isNotBlank() }
        .toList()

    val headerAt = lines.indexOfFirst { line ->
        val h = line.split(",")
            .map {
                it.trim().trim('"').lowercase()
                    .replace(Regex("[^a-z0-9]"), "")
            }.toSet()

        h.any {
            it in setOf(
                "timestamp",
                "datetime",
                "date",
                "indexdate",
                "tradedate"
            )
        } &&
        h.any {
            it in setOf(
                "open",
                "openindexvalue",
                "openprice"
            )
        } &&
        h.any {
            it in setOf(
                "high",
                "highindexvalue",
                "highprice"
            )
        } &&
        h.any {
            it in setOf(
                "low",
                "lowindexvalue",
                "lowprice"
            )
        } &&
        h.any {
            it in setOf(
                "close",
                "closingindexvalue",
                "closeindexvalue",
                "closingprice"
            )
        }
    }

    if (headerAt < 0) return emptyList()

    val headers = lines[headerAt].split(",").map {
        it.trim().trim('"').lowercase()
            .replace(Regex("[^a-z0-9]"), "")
    }

    fun col(names: Set<String>) =
        headers.indexOfFirst { it in names }

    val ti = col(
        setOf(
            "timestamp",
            "datetime",
            "date",
            "indexdate",
            "tradedate"
        )
    )

    val oi = col(
        setOf("open", "openindexvalue", "openprice")
    )

    val hi = col(
        setOf("high", "highindexvalue", "highprice")
    )

    val li = col(
        setOf("low", "lowindexvalue", "lowprice")
    )

    val ci = col(
        setOf(
            "close",
            "closingindexvalue",
            "closeindexvalue",
            "closingprice"
        )
    )

    val vi = col(
        setOf(
            "volume",
            "totaltradedvolume",
            "tradedvolume"
        )
    )

    return lines.drop(headerAt + 1).mapNotNull { line ->
        val p = line.split(",")
            .map { it.trim().trim('"') }

        if (
            listOf(ti, oi, hi, li, ci).any {
                it < 0 || it >= p.size
            }
        ) {
            return@mapNotNull null
        }

        val timestamp =
            parsePatternTimestamp(p[ti])
                ?: return@mapNotNull null

        val o = p[oi].toDoubleOrNull()
        val h = p[hi].toDoubleOrNull()
        val l = p[li].toDoubleOrNull()
        val c = p[ci].toDoubleOrNull()

        val v =
            if (vi >= 0 && vi < p.size) {
                p[vi].toDoubleOrNull()
            } else {
                null
            }

        if (
            o == null ||
            h == null ||
            l == null ||
            c == null ||
            !o.isFinite() ||
            !h.isFinite() ||
            !l.isFinite() ||
            !c.isFinite() ||
            o <= 0 ||
            h < maxOf(o, c) ||
            l > minOf(o, c) ||
            h < l
        ) {
            null
        } else {
            PatternCsvRow(
                timestamp,
                o,
                h,
                l,
                c,
                v
            )
        }
    }.sortedBy { it.timestamp }.takeLast(20000)
}

private fun parsePatternTimestamp(
    value: String
): String? {
    val raw = value.trim()

    runCatching {
        return Instant.parse(raw).toString()
    }

    runCatching {
        return OffsetDateTime.parse(raw).toInstant().toString()
    }

    for (
        format in listOf(
            "yyyy-MM-dd HH:mm:ss",
            "yyyy-MM-dd HH:mm",
            "dd-MM-yyyy HH:mm:ss",
            "dd-MM-yyyy HH:mm",
            "dd/MM/yyyy HH:mm:ss",
            "dd/MM/yyyy HH:mm"
        )
    ) {
        val parser = SimpleDateFormat(
            format,
            Locale.ENGLISH
        ).apply {
            isLenient = false
            timeZone = TimeZone.getTimeZone("UTC")
        }

        val date = runCatching {
            parser.parse(raw)
        }.getOrNull()

        if (date != null) {
            return Instant.ofEpochMilli(date.time).toString()
        }
    }

    return null
}
