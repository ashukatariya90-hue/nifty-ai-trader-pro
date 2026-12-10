package com.example.niftyaitrader
import android.os.Handler
import android.os.Looper
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

@Composable
internal fun GhostTradeResearch(csvText:String,apiBaseUrl:String) {
 var busy by remember { mutableStateOf(false) }
 var status by remember(csvText) { mutableStateOf(if(csvText.isBlank()) "IMPORT HISTORICAL OHLCV CSV FIRST" else "READY TO ANALYSE") }
 var response by remember { mutableStateOf<JSONObject?>(null) }
 var error by remember { mutableStateOf("") }
 val muted=Color(0xFF9AABC7); val accent=Color(0xFF70B7FF); val amber=Color(0xFFFFC76B)
 Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=Color(0xFF121C2E))) {
  Column(Modifier.fillMaxWidth().padding(16.dp),verticalArrangement=Arrangement.spacedBy(9.dp)) {
   Text("V9.0 • INDEPENDENT GTI-INSPIRED RESEARCH",color=Color.White,fontSize=15.sp,fontWeight=FontWeight.Bold)
   Text("DEMAND / SUPPLY • ACTIVITY • DAILY / WEEKLY POC",color=amber,fontSize=10.sp,fontWeight=FontWeight.Bold)
   Text("Original educational calculations from imported OHLCV CSV. Not the proprietary Ghost Trade Indicator.",color=muted,fontSize=11.sp)
   Text("Input: "+if(csvText.isBlank()) "NO CSV" else "IMPORTED CSV",color=muted,fontSize=11.sp)
   Button(onClick={
    if(busy||csvText.isBlank()||apiBaseUrl.isBlank()) return@Button
    busy=true; status="ANALYSING SUPPLIED DATA"; error=""; response=null
    Thread {
     var parsed:JSONObject?=null; var failure=""
     try {
      val conn=URL(apiBaseUrl.trimEnd('/')+"/api/research/ghost-trade").openConnection() as HttpURLConnection
      conn.requestMethod="POST"; conn.connectTimeout=15000; conn.readTimeout=45000; conn.doOutput=true
      conn.setRequestProperty("Content-Type","text/csv; charset=utf-8"); conn.setRequestProperty("Accept","application/json")
      conn.outputStream.use { it.write(csvText.toByteArray(Charsets.UTF_8)) }
      val code=conn.responseCode; val stream=if(code in 200..299) conn.inputStream else conn.errorStream
      val raw=stream?.bufferedReader()?.use { it.readText() }.orEmpty(); conn.disconnect()
      if(code in 200..299) parsed=JSONObject(raw) else failure="HTTP "+code+": "+raw
     } catch(e:Exception) { failure=e.message?:"Network error" }
     Handler(Looper.getMainLooper()).post { response=parsed; error=failure; status=if(parsed!=null) "RESEARCH COMPLETE • SOURCE UNVERIFIED" else "RESEARCH UNAVAILABLE"; busy=false }
    }.start()
   },enabled=!busy&&csvText.isNotBlank()&&apiBaseUrl.isNotBlank(),modifier=Modifier.fillMaxWidth()) {
    Text(if(busy) "ANALYSING…" else "RUN GTI-INSPIRED RESEARCH")
   }
   Text("Status: "+status,color=accent,fontSize=11.sp)
   if(error.isNotBlank()) Text(error,color=Color(0xFFFF8888),fontSize=11.sp)
   response?.let { data ->
    HorizontalDivider(color=Color(0xFF263650))
    Text("STRUCTURE CONTEXT",color=muted,fontSize=10.sp)
    Text(data.optString("structure_context","UNAVAILABLE"),color=Color.White,fontWeight=FontWeight.Bold)
    Text("Candles analysed: "+data.optInt("observations"),color=muted,fontSize=11.sp)
    Text("DEMAND / SUPPLY ZONES",color=Color.White,fontWeight=FontWeight.Bold)
    val zones=data.optJSONArray("demand_supply_zones")
    if(zones==null||zones.length()==0) Text("No zones detected in supplied sample.",color=muted,fontSize=11.sp)
    else for(i in 0 until minOf(zones.length(),8)) {
     val z=zones.optJSONObject(i)?:continue
     Text(z.optString("type")+"  "+z.optDouble("lower")+" – "+z.optDouble("upper")+" • "+z.optString("strength")+" • retests "+z.optInt("retests_after_creation"),
      color=if(z.optString("type")=="DEMAND") accent else Color(0xFFFF8888),fontSize=11.sp)
    }
    Text("RECENT ACTIVITY TAGS",color=Color.White,fontWeight=FontWeight.Bold)
    val events=data.optJSONArray("activity_events")
    if(events==null||events.length()==0) Text("No activity event met the independent rules.",color=muted,fontSize=11.sp)
    else for(i in maxOf(0,events.length()-5) until events.length()) {
     val e=events.optJSONObject(i)?:continue
     Text(e.optString("timestamp")+" • "+e.optJSONArray("tags"),color=amber,fontSize=10.sp)
    }
    Text("DAILY POC (APPROXIMATE)",color=Color.White,fontWeight=FontWeight.Bold)
    val daily=data.optJSONArray("daily_poc")
    if(daily!=null) for(i in maxOf(0,daily.length()-3) until daily.length()) {
     val p=daily.optJSONObject(i)?:continue
     Text(p.optString("period")+": "+p.opt("poc"),color=muted,fontSize=11.sp)
    }
    Text("WEEKLY POC (APPROXIMATE)",color=Color.White,fontWeight=FontWeight.Bold)
    val weekly=data.optJSONArray("weekly_poc")
    if(weekly!=null) for(i in maxOf(0,weekly.length()-3) until weekly.length()) {
     val p=weekly.optJSONObject(i)?:continue
     Text(p.optString("period")+": "+p.opt("poc"),color=muted,fontSize=11.sp)
    }
    Text("POC uses candle typical-price × reported volume; it is not true tick-level volume-at-price. These are descriptive research tags, not trade signals.",color=amber,fontSize=10.sp)
   }
  }
 }
}
