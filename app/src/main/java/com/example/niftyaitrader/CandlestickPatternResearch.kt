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
    var status by remember { mutableStateOf("WAITING FOR DATA") }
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
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text(
                "V8.4 CANDLESTICK RESEARCH",
                fontSize = 16.sp,
                fontWeight = FontWeight.Bold,
                color = Color.White
            )

            Text(
                "VISUAL CHART • EDUCATIONAL • READ-ONLY",
                color = amber,
                fontSize = 10.sp,
                fontWeight = FontWeight.Bold
            )

            Text("Candles loaded: ${rows.size}", color = muted)

            Text(
                "Data source: $dataSource",
                color = amber,
                fontSize = 10.sp
            )

            Button(
                onClick = {
                    if (busy || apiBaseUrl.isBlank()) return@Button

                    busy = true
                    status = "LOADING AUTOMATIC SAMPLE"
                    result = ""

                    Thread {
                        var loaded = emptyList<PatternCsvRow>()
                        var error = ""

                        try {
                            val connection = URL(
                                apiBaseUrl.trimEnd('/') +
                                    "/api/simulation/historical-sample?count=120"
                            ).openConnection() as HttpURLConnection

                            connection.requestMethod = "GET"
                            connection.connectTimeout = 15000
                            connection.readTimeout = 30000
                            connection.setRequestProperty("Accept", "application/json")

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
                                val candles = JSONObject(raw)
                                    .optJSONArray("candles") ?: JSONArray()

                                loaded = (0 until candles.length()).mapNotNull { i ->
                                    val c = candles.optJSONObject(i)
                                        ?: return@mapNotNull null

                                    val timestamp = parsePatternTimestamp(
                                        c.optString("date")
                                    ) ?: return@mapNotNull null

                                    val o = c.optDouble("open", Double.NaN)
                                    val h = c.optDouble("high", Double.NaN)
                                    val l = c.optDouble("low", Double.NaN)
                                    val close = c.optDouble("close", Double.NaN)

                                    val volume = if (
                                        c.has("volume") && !c.isNull("volume")
                                    ) c.optDouble("volume") else null

                                    if (
                                        !o.isFinite() || !h.isFinite() ||
                                        !l.isFinite() || !close.isFinite() ||
                                        o <= 0 || h < maxOf(o, close) ||
                                        l > minOf(o, close) || h < l
                                    ) null else {
                                        PatternCsvRow(
                                            timestamp, o, h, l, close, volume
                                        )
                                    }
                                }

                                if (loaded.size < 3) {
                                    error = "Backend returned too few valid candles."
                                }
                            }
                        } catch (e: Exception) {
                            error = e.message ?: "Network error"
                        }

                        Handler(Looper.getMainLooper()).post {
                            if (error.isBlank()) {
                                rows = loaded
                                result = ""
                                dataSource =
                                    "SYNTHETIC EDUCATIONAL SAMPLE • NOT LIVE NIFTY"
                                status = "SAMPLE LOADED • ${loaded.size} CANDLES"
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
                "Synthetic software-test data only. These are not real or live NIFTY prices.",
                color = amber,
                fontSize = 10.sp
            )

            if (rows.isNotEmpty()) {
                Text(
                    "CANDLESTICK CHART",
                    color = Color.White,
                    fontWeight = FontWeight.Bold
                )

                PatternCandlestickChart(rows)

                V84EvidencePanel(rows)
            }

            HorizontalDivider(color = Color(0xFF263650))

            Text(
                "BASE CANDLE INTERVAL",
                color = Color.White,
                fontWeight = FontWeight.SemiBold
            )

            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(3.dp)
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
                        label = { Text(label, fontSize = 9.sp) },
                        modifier = Modifier.weight(1f),
                        enabled = !busy
                    )
                }
            }

            Text("Scan status: $status", color = muted, fontSize = 11.sp)

            Button(
                onClick = {
                    if (busy || rows.size < 3 || apiBaseUrl.isBlank()) {
                        return@Button
                    }

                    busy = true
                    status = "ANALYSING PATTERNS"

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
                                .put("base_interval_seconds", baseInterval.toInt())
                                .put(
                                    "timeframes",
                                    JSONArray(
                                        listOf(
                                            "1m", "5m", "10m",
                                            "15m", "30m", "60m"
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
                                it.write(request.toString().toByteArray(Charsets.UTF_8))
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
                                val tf = when (baseInterval) {
                                    "60" -> "1m"
                                    "300" -> "5m"
                                    "600" -> "10m"
                                    "900" -> "15m"
                                    "1800" -> "30m"
                                    else -> "60m"
                                }

                                val patterns = root
                                    .optJSONObject("timeframes")
                                    ?.optJSONObject(tf)
                                    ?.optJSONArray("patterns") ?: JSONArray()

                                output = root.toString()
                                newStatus = if (patterns.length() > 0) {
                                    "PATTERNS FOUND (${patterns.length()})"
                                } else {
                                    "SCAN COMPLETED • NO PATTERNS REPORTED"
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
                            onResult(output.takeIf { it.startsWith("{") } ?: "")
                            busy = false
                        }
                    }.start()
                },
                enabled = !busy && rows.size >= 3 && apiBaseUrl.isNotBlank(),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(
                    if (busy) "SCANNING…"
                    else "ANALYSE CANDLESTICK PATTERNS"
                )
            }

            if (rows.isEmpty()) {
                Text(
                    "No candles loaded. Use automatic sample loading or import timestamped OHLC CSV.",
                    color = amber,
                    fontSize = 11.sp
                )
            }

            if (result.isNotBlank()) {
                val root = remember(result) {
                    runCatching { JSONObject(result) }.getOrNull()
                }

                if (root == null) {
                    Text(result, color = red, fontSize = 11.sp)
                } else {
                    val tf = when (baseInterval) {
                        "60" -> "1m"
                        "300" -> "5m"
                        "600" -> "10m"
                        "900" -> "15m"
                        "1800" -> "30m"
                        else -> "60m"
                    }

                    val view = root.optJSONObject("timeframes")
                        ?.optJSONObject(tf)

                    val patterns = view?.optJSONArray("patterns")
                        ?: JSONArray()

                    Text(
                        "PATTERN RESULTS • $tf",
                        color = green,
                        fontWeight = FontWeight.Bold
                    )

                    Text(
                        "${view?.optString("status", "NO RESULT")} • " +
                            "${view?.optInt("candles_analyzed") ?: 0} candles analysed",
                        color = muted,
                        fontSize = 11.sp
                    )

                    if (patterns.length() == 0) {
                        Text(
                            "No pattern detected for this timeframe.",
                            color = muted,
                            fontSize = 11.sp
                        )
                    }

                    for (i in 0 until patterns.length()) {
                        val p = patterns.optJSONObject(i) ?: continue
                        val bias = p.optString("bias")

                        val tint = when (bias) {
                            "POTENTIALLY_BULLISH" -> green
                            "POTENTIALLY_BEARISH" -> red
                            else -> amber
                        }

                        Surface(
                            color = tint.copy(alpha = 0.12f),
                            shape = MaterialTheme.shapes.small
                        ) {
                            Column(
                                Modifier
                                    .fillMaxWidth()
                                    .padding(10.dp)
                            ) {
                                Text(
                                    p.optString("name"),
                                    color = tint,
                                    fontWeight = FontWeight.Bold
                                )
                                Text(
                                    "${p.optString("status")} • $bias • " +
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

                    Text(
                        "Source authenticity: ${root.optString("source_authenticity", "NOT VERIFIED")}. Pattern descriptions are not predictions.",
                        color = amber,
                        fontSize = 10.sp
                    )
                }
            }

            Text(
                "Intraday timestamps are required for CSV pattern analysis. Select the actual interval of the imported CSV; do not guess it.",
                color = amber,
                fontSize = 10.sp
            )
        }
    }
}

@Composable
private fun V84EvidencePanel(rows: List<PatternCsvRow>) {
    val muted = Color(0xFF9AABC7)
    val green = Color(0xFF63D6B0)
    val amber = Color(0xFFFFC76B)

    val closes = rows.map { it.close }
    val last = rows.last()

    val ema9 = v84Ema(closes, 9)
    val ema21 = v84Ema(closes, 21)
    val rsi = v84Rsi(closes, 14)

    val range = (last.high - last.low).coerceAtLeast(0.000001)
    val body = kotlin.math.abs(last.close - last.open)
    val lowerWick = minOf(last.open, last.close) - last.low
    val upperWick = last.high - maxOf(last.open, last.close)

    val candleName = when {
        body / range <= 0.10 -> "DOJI-LIKE CANDLE"
        lowerWick >= body * 2 && upperWick <= body ->
            "LONG LOWER-WICK CANDLE"
        upperWick >= body * 2 && lowerWick <= body ->
            "LONG UPPER-WICK CANDLE"
        last.close > last.open -> "BULLISH CANDLE"
        last.close < last.open -> "BEARISH CANDLE"
        else -> "NEUTRAL CANDLE"
    }

    val candleDirection = when {
        candleName == "BULLISH CANDLE" ||
            candleName == "LONG LOWER-WICK CANDLE" -> 1
        candleName == "BEARISH CANDLE" ||
            candleName == "LONG UPPER-WICK CANDLE" -> -1
        else -> 0
    }

    val trendDirection = when {
        ema9 == null || ema21 == null -> 0
        ema9 > ema21 -> 1
        ema9 < ema21 -> -1
        else -> 0
    }

    val momentumDirection = when {
        rsi == null -> 0
        rsi > 50 -> 1
        rsi < 50 -> -1
        else -> 0
    }

    val available = listOf(
        candleDirection, trendDirection, momentumDirection
    ).count { it != 0 }

    val agreement = if (candleDirection == 0) 0 else listOf(
        trendDirection, momentumDirection
    ).count { it == candleDirection }

    val evidence = when {
        rows.size < 21 || available < 2 -> "INSUFFICIENT EVIDENCE"
        candleDirection != 0 && agreement == 2 -> "EVIDENCE AGREEMENT"
        else -> "MIXED EVIDENCE"
    }

    val statusColor = when (evidence) {
        "EVIDENCE AGREEMENT" -> green
        "MIXED EVIDENCE" -> amber
        else -> muted
    }

    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = Color(0xFF18243A)
        )
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(9.dp)
        ) {
            Text(
                "CANDLE & INDICATOR CONTEXT",
                color = green,
                fontWeight = FontWeight.Bold
            )

            V84EvidenceRow("Latest candle", candleName, muted)

            V84EvidenceRow(
                "EMA 9",
                ema9?.let { "%.2f".format(Locale.US, it) }
                    ?: "UNAVAILABLE",
                muted
            )

            V84EvidenceRow(
                "EMA 21",
                ema21?.let { "%.2f".format(Locale.US, it) }
                    ?: "UNAVAILABLE",
                muted
            )

            V84EvidenceRow(
                "Trend context",
                when {
                    ema9 == null || ema21 == null -> "INSUFFICIENT DATA"
                    ema9 > ema21 -> "EMA 9 ABOVE EMA 21"
                    ema9 < ema21 -> "EMA 9 BELOW EMA 21"
                    else -> "EMAs EQUAL"
                },
                muted
            )

            V84EvidenceRow(
                "RSI 14",
                rsi?.let { "%.2f".format(Locale.US, it) }
                    ?: "UNAVAILABLE",
                muted
            )

            V84EvidenceRow(
                "Momentum context",
                when {
                    rsi == null -> "INSUFFICIENT DATA"
                    rsi > 50 -> "RSI ABOVE 50"
                    rsi < 50 -> "RSI BELOW 50"
                    else -> "RSI AT 50"
                },
                muted
            )

            HorizontalDivider(color = Color(0xFF34435B))

            Text(
                "EVIDENCE ALIGNMENT",
                color = green,
                fontWeight = FontWeight.Bold
            )

            Text(
                evidence,
                color = statusColor,
                fontWeight = FontWeight.Bold,
                fontSize = 17.sp
            )

            Text(
                "$agreement of 2 supporting contexts agree with the latest candle context.",
                color = muted,
                fontSize = 11.sp
            )

            Text(
                "Descriptive historical research only. This is not trade confirmation, a BUY/SELL signal, or a prediction. Synthetic sample results do not represent actual NIFTY conditions.",
                color = amber,
                fontSize = 10.sp
            )
        }
    }
}

@Composable
private fun V84EvidenceRow(
    label: String,
    value: String,
    muted: Color
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(
            label,
            color = muted,
            fontSize = 11.sp,
            modifier = Modifier.weight(1f)
        )
        Text(
            value,
            color = Color.White,
            fontSize = 11.sp,
            fontWeight = FontWeight.SemiBold
        )
    }
}

private fun v84Ema(
    values: List<Double>,
    period: Int
): Double? {
    if (values.size < period) return null

    val alpha = 2.0 / (period + 1.0)
    var ema = values.take(period).average()

    for (value in values.drop(period)) {
        ema = alpha * value + (1.0 - alpha) * ema
    }

    return ema
}

private fun v84Rsi(
    values: List<Double>,
    period: Int
): Double? {
    if (values.size <= period) return null

    val changes = values.zipWithNext { a, b -> b - a }

    var gain = changes.take(period)
        .filter { it > 0 }
        .sum() / period

    var loss = -changes.take(period)
        .filter { it < 0 }
        .sum() / period

    for (change in changes.drop(period)) {
        gain = (
            (period - 1) * gain + maxOf(change, 0.0)
        ) / period

        loss = (
            (period - 1) * loss + maxOf(-change, 0.0)
        ) / period
    }

    return when {
        loss == 0.0 && gain == 0.0 -> 50.0
        loss == 0.0 -> 100.0
        else -> 100.0 - (100.0 / (1.0 + gain / loss))
    }
}

@Composable
private fun PatternCandlestickChart(
    rows: List<PatternCsvRow>
) {
    val visible = rows.takeLast(60)
    val muted = Color(0xFF9AABC7)
    val up = Color(0xFF63D6B0)
    val down = Color(0xFFFF7777)

    if (visible.isEmpty()) return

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
        val bodyWidth = (step * 0.58f).coerceIn(2f, 9f)

        fun y(price: Double): Float =
            bottom - (((price - lowest) / span).toFloat() * plotHeight)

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
            val color = if (candle.close >= candle.open) up else down

            val highY = y(candle.high)
            val lowY = y(candle.low)
            val openY = y(candle.open)
            val closeY = y(candle.close)

            drawLine(
                color = color,
                start = Offset(x, highY),
                end = Offset(x, lowY),
                strokeWidth = 1.5f
            )

            drawRect(
                color = color,
                topLeft = Offset(
                    x - bodyWidth / 2f,
                    minOf(openY, closeY)
                ),
                size = Size(
                    bodyWidth,
                    kotlin.math.abs(closeY - openY).coerceAtLeast(2f)
                )
            )
        }
    }

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Text("● Up candle", color = up, fontSize = 10.sp)
        Text("● Down candle", color = down, fontSize = 10.sp)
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
                "timestamp", "datetime", "date",
                "indexdate", "tradedate"
            )
        } &&
        h.any { it in setOf("open", "openindexvalue", "openprice") } &&
        h.any { it in setOf("high", "highindexvalue", "highprice") } &&
        h.any { it in setOf("low", "lowindexvalue", "lowprice") } &&
        h.any {
            it in setOf(
                "close", "closingindexvalue",
                "closeindexvalue", "closingprice"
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
        setOf("timestamp", "datetime", "date", "indexdate", "tradedate")
    )
    val oi = col(setOf("open", "openindexvalue", "openprice"))
    val hi = col(setOf("high", "highindexvalue", "highprice"))
    val li = col(setOf("low", "lowindexvalue", "lowprice"))
    val ci = col(
        setOf("close", "closingindexvalue", "closeindexvalue", "closingprice")
    )
    val vi = col(setOf("volume", "totaltradedvolume", "tradedvolume"))

    return lines.drop(headerAt + 1).mapNotNull { line ->
        val p = line.split(",").map { it.trim().trim('"') }

        if (listOf(ti, oi, hi, li, ci).any { it < 0 || it >= p.size }) {
            return@mapNotNull null
        }

        val timestamp = parsePatternTimestamp(p[ti])
            ?: return@mapNotNull null

        val o = p[oi].toDoubleOrNull()
        val h = p[hi].toDoubleOrNull()
        val l = p[li].toDoubleOrNull()
        val c = p[ci].toDoubleOrNull()

        val v = if (vi >= 0 && vi < p.size) {
            p[vi].toDoubleOrNull()
        } else null

        if (
            o == null || h == null || l == null || c == null ||
            !o.isFinite() || !h.isFinite() ||
            !l.isFinite() || !c.isFinite() ||
            o <= 0 || h < maxOf(o, c) ||
            l > minOf(o, c) || h < l
        ) {
            null
        } else {
            PatternCsvRow(timestamp, o, h, l, c, v)
        }
    }.sortedBy { it.timestamp }.takeLast(20000)
}

private fun parsePatternTimestamp(value: String): String? {
    val raw = value.trim()

    runCatching {
        return Instant.parse(raw).toString()
    }

    runCatching {
        return OffsetDateTime.parse(raw).toInstant().toString()
    }

    for (format in listOf(
        "yyyy-MM-dd HH:mm:ss",
        "yyyy-MM-dd HH:mm",
        "dd-MM-yyyy HH:mm:ss",
        "dd-MM-yyyy HH:mm",
        "dd/MM/yyyy HH:mm:ss",
        "dd/MM/yyyy HH:mm"
    )) {
        val parser = SimpleDateFormat(
            format,
            Locale.ENGLISH
        ).apply {
            isLenient = false
            timeZone = TimeZone.getTimeZone("UTC")
        }

        val date = runCatching { parser.parse(raw) }.getOrNull()

        if (date != null) {
            return Instant.ofEpochMilli(date.time).toString()
        }
    }

    return null
}
