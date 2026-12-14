from flask import Flask, request, jsonify, render_template_string, Response, stream_with_context
import requests, os, sqlite3
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)


DB_PATH = os.path.join(os.path.dirname(__file__), "candles.db")

def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.execute('''
            CREATE TABLE IF NOT EXISTS candles (
                symbol TEXT NOT NULL,
                time INTEGER NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                PRIMARY KEY(symbol, time)
            )
        ''')

init_db()


def save_candle(symbol, candle):
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """INSERT OR REPLACE INTO candles
            (symbol, time, open, high, low, close)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (symbol, candle["time"], candle["open"],
             candle["high"], candle["low"], candle["close"])
        )

API = "https://otcfeed.com/v1"
KEY = os.getenv("OTCFEED_API_KEY", "")
HEADERS = {"Authorization": f"Bearer {KEY}"}
TIMEFRAMES = ["1m"]

PAGE = """
<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RASHI OTC PREDICTOR PRO</title>
<script src="https://unpkg.com/lightweight-charts@5.0.8/dist/lightweight-charts.standalone.production.js"></script>
<style>
*{box-sizing:border-box}
html,body{background:#080a0e;color:#eee;font-family:Arial;margin:0;padding:0;width:100%;min-height:100%;overflow-x:hidden}
body{padding:8px}
h2{text-align:center;color:#e9bd55;font-size:clamp(18px,5vw,26px);margin:12px 0}
.card{background:#151923;border:1px solid #80652e;border-radius:13px;padding:12px;margin:10px auto;width:100%;max-width:100%}
select,button{width:100%;min-height:46px;padding:12px;background:#242a35;color:white;border:1px solid #b18b39;border-radius:8px;margin-top:8px;font-size:16px}
.gold{color:#e9bd55}
#chart{height:55vh;min-height:320px;max-height:560px;width:100%;position:relative}
#status{color:#aaa;font-size:13px}
@media(max-width:600px){
body{padding:5px}
.card{padding:10px;margin:7px auto;border-radius:10px}
#chart{height:52vh;min-height:300px}
h2{font-size:19px}
}
/* QUOTEX STYLE FULL SCREEN */
body.cinema-mode {
  padding: 4px;
  margin: 0;
  height: 100dvh;
  overflow: hidden;
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-template-rows: auto minmax(0, 1fr);
  gap: 4px;
}
body.cinema-mode h2,
body.cinema-mode .card:nth-of-type(4) {display:none}
body.cinema-mode .card {
  min-width:0;
  margin:0;
  padding:5px;
  border-radius:6px;
}
body.cinema-mode .card:nth-of-type(1),
body.cinema-mode .card:nth-of-type(2) {
  grid-row:1;
}
body.cinema-mode .card:nth-of-type(3) {
  grid-column:1 / -1;
  grid-row:2;
  display:flex;
  flex-direction:column;
  min-height:0;
}
body.cinema-mode select {
  min-height:36px;
  padding:6px;
  margin:2px 0;
  font-size:14px;
}
body.cinema-mode #chart {
  flex:1;
  height:auto;
  min-height:0;
  max-height:none;
  width:100%;
}
body.cinema-mode #cinemaBtn {
  position:fixed;
  z-index:20;
  right:8px;
  top:8px;
  width:auto;
  min-height:30px;
  padding:5px 9px;
  margin:0;
  font-size:11px;
}
</style>
</head>
<body>
<h2>✦ RASHI OTC PREDICTOR PRO ✦</h2>
<div class="card">
<label class="gold">SELECT QUOTEX OTC MARKET</label>
<select id="symbol">
{% for s in symbols %}
<option value="{{s.symbol}}" {% if s.symbol==selected %}selected{% endif %}>{{s.name}}</option>
{% endfor %}
</select>
</div>
<div class="card">
<label class="gold">SELECT TIMEFRAME</label>
<select id="tf">
<option value="1m">1 Minute</option>
</select>
</div>
<div class="card">
<h3 class="gold">QUOTEX OTC CANDLE CHART</h3>
<div id="chart"></div>
<p id="estimate" style="color:#e9bd55;font-weight:bold">NEXT CANDLE EST. POWER: --</p>
<div id="smartPower" style="background:#151515;border:1px solid #c9a34a;border-radius:10px;padding:14px;margin:12px 0;text-align:center">
 <h3 style="color:#e9bd55;margin:4px">RASHI SMART POWER</h3>
 <div id="smartDirection" style="font-size:25px;font-weight:bold;color:#aaa">WAITING...</div>
 <div id="smartValue" style="color:#fff;font-size:20px;margin-top:8px">POWER: --</div>
 <div id="smartScore" style="color:#e9bd55;margin-top:6px">SIGNAL SCORE: --</div>
</div>
<p id="price">Price: Loading...</p>
<p id="status">Connecting...</p>
<button onclick="refreshChart()">Refresh Chart</button>
</div>
<div class="card">
<p class="gold">Green = Price increased | Red = Price decreased</p>
<small>Data provided by OTCFeed. It may differ from Quotex's own feed and is not tick-by-tick.</small>
</div>
<script>
const el=document.getElementById('chart');
el.style.position='relative';

const chart=LightweightCharts.createChart(el,{
 width:el.clientWidth,height:420,
 layout:{background:{color:'#151923'},textColor:'#ddd'},
 grid:{vertLines:{color:'#252b36'},horzLines:{color:'#252b36'}},
 handleScroll:{mouseWheel:false,pressedMouseMove:true,horzTouchDrag:true,vertTouchDrag:false},handleScale:{mouseWheel:true,pinch:true,axisPressedMouseMove:{time:false,price:true},axisDoubleClickReset:true},
 timeScale:{timeVisible:true,secondsVisible:false,rightOffset:15},
 rightPriceScale:{borderColor:'#444',scaleMargins:{top:0.1,bottom:0.1},autoScale:true,mode:0}
});
const series=chart.addSeries(LightweightCharts.CandlestickSeries,{
 upColor:'#16c784',downColor:'#ea3943',
 borderUpColor:'#16c784',borderDownColor:'#ea3943',
 wickUpColor:'#16c784',wickDownColor:'#ea3943'
});

// Mobile Quotex-style price scale drag
let priceDrag=null;
el.addEventListener('touchstart',e=>{
 const t=e.touches[0];
 const w=chart.priceScale('right').width();
 if(t.clientX-el.getBoundingClientRect().left < el.clientWidth-w)return;
 const r=series.priceScale().getVisibleRange();
 if(!r)return;
 priceDrag={y:t.clientY,from:r.from,to:r.to};
 series.priceScale().setAutoScale(false);
},{passive:true});
el.addEventListener('touchmove',e=>{
 if(!priceDrag)return;
 e.preventDefault();
 const dy=e.touches[0].clientY-priceDrag.y;
 const factor=Math.exp(dy/180);
 const mid=(priceDrag.from+priceDrag.to)/2;
 const half=(priceDrag.to-priceDrag.from)*factor/2;
 series.priceScale().setVisibleRange({from:mid-half,to:mid+half});
},{passive:false});
el.addEventListener('touchend',()=>{priceDrag=null;},{passive:true});

const snrLabelLayer=document.createElement('div');
snrLabelLayer.style.cssText='position:absolute;inset:0;pointer-events:none;z-index:20;overflow:hidden;';
el.appendChild(snrLabelLayer);

const ribbonLayer=document.createElement('canvas');
ribbonLayer.style.cssText='position:absolute;inset:0;pointer-events:none;z-index:4;width:100%;height:100%;';
el.appendChild(ribbonLayer);



let busy=false;
let refreshPending=false;



let powerOverlay=null;
let lastPowerCandles=[];

function calculatePower(c){
  const range=Math.max(c.high-c.low,0);
  const body=Math.abs(c.close-c.open);
  if(range===0)return 1000;
  const raw=1000+(body/range)*9000;
  return Math.min(10000,Math.max(1000,Math.round(raw/500)*500));
}


function updateTrendRibbon(candles){
  const canvas=ribbonLayer;
  const w=el.clientWidth,h=el.clientHeight;
  const dpr=window.devicePixelRatio||1;
  canvas.width=w*dpr; canvas.height=h*dpr;
  const ctx=canvas.getContext('2d');
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  if(candles.length<25)return;

  const ema=(period)=>{
    const k=2/(period+1),out=[];
    let value=candles[0].close;
    candles.forEach((c,i)=>{
      value=i===0?c.close:c.close*k+value*(1-k);
      out.push(value);
    });
    return out;
  };
  const fast=ema(9),slow=ema(21);
  for(let i=1;i<candles.length;i++){
    const x1=chart.timeScale().timeToCoordinate(candles[i-1].time);
    const x2=chart.timeScale().timeToCoordinate(candles[i].time);
    const a1=series.priceToCoordinate(fast[i-1]);
    const b1=series.priceToCoordinate(slow[i-1]);
    const a2=series.priceToCoordinate(fast[i]);
    const b2=series.priceToCoordinate(slow[i]);
    if([x1,x2,a1,b1,a2,b2].some(v=>v===null))continue;
    ctx.beginPath();
    ctx.moveTo(x1,a1);ctx.lineTo(x2,a2);
    ctx.lineTo(x2,b2);ctx.lineTo(x1,b1);ctx.closePath();
    ctx.fillStyle=fast[i]>=slow[i]?'rgba(22,199,132,0.22)':'rgba(22,199,132,0.10)';
    ctx.fill();
  }
}


async function smartPredict(candles){
  const direction=document.getElementById('smartDirection');
  const value=document.getElementById('smartValue');
  const scoreBox=document.getElementById('smartScore');

  try {
    const symbol=document.getElementById('symbol').value;
    const response=await fetch('/api/ai_predict?symbol='+encodeURIComponent(symbol));
    const ai=await response.json();

    if(response.ok && ai.direction){
      direction.textContent=ai.direction;
      direction.style.color=ai.direction==='GREEN'?'#16c784':
        ai.direction==='RED'?'#ea3943':'#e9bd55';
      value.textContent='AI MODEL: '+ai.direction;
      scoreBox.textContent='MODEL SCORES — GREEN: '+ai.green_score+
        '% | RED: '+ai.red_score+'%';
      document.getElementById('estimate').textContent=
        'AI NEXT CANDLE: '+ai.direction;
      return;
    }
  } catch(e) {
    console.error('AI prediction error:',e);
  }

  if(!candles || candles.length<50){
    direction.textContent='WAITING FOR DATA';
    value.textContent='POWER: --';
    scoreBox.textContent='Need at least 50 candles';
    return;
  }

  const data=candles.slice(-300);
  const closes=data.map(c=>c.close);

  function ema(period){
    const k=2/(period+1);
    let v=closes[0];
    for(let i=1;i<closes.length;i++)
      v=closes[i]*k+v*(1-k);
    return v;
  }

  const e9=ema(9),e21=ema(21),e50=ema(50);
  const last=data[data.length-1];
  const recent=data.slice(-14);
  const ranges=recent.map(c=>Math.max(c.high-c.low,0));
  const avgRange=ranges.reduce((a,b)=>a+b,0)/ranges.length;

  let gains=0,losses=0;
  for(let i=closes.length-14;i<closes.length;i++){
    const change=closes[i]-closes[i-1];
    if(change>0)gains+=change;
    else losses-=change;
  }
  const rs=losses===0?100:gains/Math.max(losses,1e-12);
  const rsi=100-(100/(1+rs));

  const momentum=last.close-data[Math.max(0,data.length-6)].close;
  let pressure=0;
  recent.forEach(c=>{
    const range=Math.max(c.high-c.low,1e-12);
    pressure+=(c.close-c.open)/range;
  });
  pressure/=recent.length;

  const range=Math.max(last.high-last.low,1e-12);
  const lowerWick=Math.min(last.open,last.close)-last.low;
  const upperWick=last.high-Math.max(last.open,last.close);
  const rejection=(lowerWick-upperWick)/range;

  let bull=0,bear=0;
  if(e9>e21)bull+=2;else bear+=2;
  if(e21>e50)bull+=2;else bear+=2;
  if(momentum>0)bull+=2;else if(momentum<0)bear+=2;
  if(rsi>=52 && rsi<=70)bull+=1.5;
  if(rsi<=48 && rsi>=30)bear+=1.5;
  if(pressure>0.15)bull+=2;
  if(pressure< -0.15)bear+=2;
  if(rejection>0.25)bull+=1;
  if(rejection< -0.25)bear+=1;

  const nearestSupport=snrLevels
    .filter(z=>z.type==='support' && z.price<=last.close)
    .sort((a,b)=>b.price-a.price)[0];
  const nearestResistance=snrLevels
    .filter(z=>z.type==='resistance' && z.price>=last.close)
    .sort((a,b)=>a.price-b.price)[0];

  if(nearestSupport && last.close-nearestSupport.price<=avgRange*1.5)
    bull+=1;
  if(nearestResistance && nearestResistance.price-last.close<=avgRange*1.5)
    bear+=1;

  const total=bull+bear;
  const edge=Math.abs(bull-bear);
  const signalScore=total?Math.round(edge/total*100):0;

  let result='NO TRADE';
  let color='#e9bd55';
  if(bull>=8 && bull-bear>=3){
    result='GREEN';
    color='#16c784';
  }else if(bear>=8 && bear-bull>=3){
    result='RED';
    color='#ea3943';
  }

  const strength=Math.min(1,edge/8);
  const rawPower=1000+strength*9000;
  const power=Math.max(1000,Math.min(10000,Math.round(rawPower/500)*500));

  direction.textContent=result;
  direction.style.color=color;
  value.textContent='EST. NEXT POWER: '+power;
  scoreBox.textContent='SIGNAL SCORE: '+signalScore+
    '% | RSI: '+rsi.toFixed(1)+' | EMA 9/21/50';

  document.getElementById('estimate').textContent=
    'NEXT CANDLE EST. POWER: '+power+' | '+result;
}

function updateCandlePower(candles){
  lastPowerCandles=candles;

  if(!powerOverlay){
    powerOverlay=document.createElement('div');
    powerOverlay.style.cssText=
      'position:absolute;inset:0;pointer-events:none;z-index:5;overflow:hidden;';
    el.appendChild(powerOverlay);
  }

  powerOverlay.innerHTML='';

  candles.forEach(c=>{
    const x=chart.timeScale().timeToCoordinate(c.time);
    const isGreen=c.close>=c.open;
    const y=series.priceToCoordinate(isGreen?c.high:c.low);

    if(x===null || y===null)return;

    const power=calculatePower(c);
    const label=document.createElement('div');

    label.textContent=String(Math.round(power/100)*100);
    label.style.cssText=
      'position:absolute;left:'+x+'px;top:'+(isGreen?y-22:y+8)+'px;'+
      'transform:translateX(-50%);font-size:11px;font-weight:bold;'+
      'white-space:nowrap;color:'+
      (c.close>=c.open?'#16c784':'#ea3943')+';'+
      'text-shadow:0 1px 3px #000;';

    powerOverlay.appendChild(label);
  });

}


// Keep Power labels attached to candles during chart movement
chart.timeScale().subscribeVisibleLogicalRangeChange(()=>{
  if(lastPowerCandles.length) updateCandlePower(lastPowerCandles);
});

chart.timeScale().subscribeVisibleTimeRangeChange(()=>{
  if(lastPowerCandles.length) updateCandlePower(lastPowerCandles);
});

if(typeof ResizeObserver !== 'undefined'){
  new ResizeObserver(()=>{
    if(lastPowerCandles.length) updateCandlePower(lastPowerCandles);
  }).observe(el);
}

let activeChartKey='';
let lastCandleTime=null;

let snrLines=[];
let snrLevels=[];

function updateSNR(candles){
  snrLines.forEach(line=>chart.removeSeries(line));
  snrLines=[];
  snrLabelLayer.innerHTML='';

  if(!candles || candles.length<40)return;

  const recent=candles.slice(-300);
  const last=recent[recent.length-1];
  const ranges=recent.slice(-50).map(c=>c.high-c.low).filter(r=>r>0);
  if(!ranges.length)return;

  const avgRange=ranges.reduce((a,b)=>a+b,0)/ranges.length;
  const tolerance=Math.max(Math.abs(last.close)*0.0003,avgRange*0.55);
  const zones=[];

  for(let i=2;i<recent.length-3;i++){
    const c=recent[i];
    const range=c.high-c.low;
    if(range<=0)continue;

    const lowerWick=Math.min(c.open,c.close)-c.low;
    const upperWick=c.high-Math.max(c.open,c.close);

    const swingLow=
      c.low<recent[i-1].low && c.low<recent[i-2].low &&
      c.low<recent[i+1].low && c.low<recent[i+2].low;

    const swingHigh=
      c.high>recent[i-1].high && c.high>recent[i-2].high &&
      c.high>recent[i+1].high && c.high>recent[i+2].high;

    const next=recent.slice(i+1,i+4);
    if(next.length<3)continue;

    const upMove=Math.max(...next.map(x=>x.high))-c.low;
    const downMove=c.high-Math.min(...next.map(x=>x.low));

    if(swingLow && lowerWick/range>=0.15 &&
       upMove>=avgRange*0.8 && c.close>=c.low+range*0.50){
      zones.push({
        price:c.low,type:'support',
        strength:Math.min(5,upMove/avgRange)+lowerWick/range*2,
        time:c.time
      });
    }

    if(swingHigh && upperWick/range>=0.15 &&
       downMove>=avgRange*0.8 && c.close<=c.high-range*0.50){
      zones.push({
        price:c.high,type:'resistance',
        strength:Math.min(5,downMove/avgRange)+upperWick/range*2,
        time:c.time
      });
    }
  }

  const clusters=[];
  zones.forEach(z=>{
    let group=clusters.find(g=>
      g.type===z.type && Math.abs(g.price-z.price)<=tolerance
    );
    if(!group){
      group={type:z.type,price:z.price,score:0,touches:0,lastTime:z.time};
      clusters.push(group);
    }
    group.price=(group.price*group.touches+z.price)/(group.touches+1);
    group.touches++;
    group.score+=z.strength;
    group.lastTime=Math.max(group.lastTime,z.time);
  });

  clusters.forEach(z=>{
    const old=snrLevels.find(g=>
      g.type===z.type && Math.abs(g.price-z.price)<=tolerance
    );
    if(!old){
      snrLevels.push({...z});
    }else{
      old.score=Math.max(old.score,z.score);
      old.touches=Math.max(old.touches,z.touches);
      old.lastTime=Math.max(old.lastTime,z.lastTime);
    }
  });

  snrLevels=snrLevels.filter(z=>{
    if(z.type==='support' && last.close<z.price) return false;
    if(z.type==='resistance' && last.close>z.price) return false;
    return true;
  });

  snrLevels.forEach(z=>{
    const strong=z.touches>=2 && z.score>=5;
    const line=chart.addSeries(LightweightCharts.LineSeries,{
      color:z.type==='support'?'#16c784':'#ea3943',
      lineWidth:strong?2:1,
      lineStyle:strong?LightweightCharts.LineStyle.Solid:LightweightCharts.LineStyle.Dotted,
      priceLineVisible:false,
      lastValueVisible:false,
      crosshairMarkerVisible:false
    });
    line.setData([
      {time:z.lastTime,value:z.price},
      {time:last.time,value:z.price}
    ]);
    snrLines.push(line);
  });
}
async function refreshChart(){
 if(busy){refreshPending=true;return;}
 busy=true;
 const status=document.getElementById('status');
 try{
  status.textContent='Loading candle data...';
  const symbol=document.getElementById('symbol').value;
  const tf=document.getElementById('tf').value;
  const r=await fetch('/api/candles?symbol='+encodeURIComponent(symbol)+'&tf='+tf);
  const d=await r.json();
  if(!r.ok)throw new Error(d.error||'API error');
  const candles=d.candles.map(c=>({
   time:Number(c.time),open:Number(c.open),
   high:Number(c.high),low:Number(c.low),close:Number(c.close)
  })).filter(c=>Number.isFinite(c.time)&&Number.isFinite(c.open)&&Number.isFinite(c.high)&&Number.isFinite(c.low)&&Number.isFinite(c.close));
  if(!candles.length)throw new Error('No candle data');
const chartKey=symbol+'_'+tf;

if(chartKey!==activeChartKey){
  snrLevels=[];
  series.setData(candles);
  activeChartKey=chartKey;
  lastCandleTime=candles[candles.length-1].time;
  chart.timeScale().setVisibleLogicalRange({
   from:candles.length-31,
   to:candles.length+29
  });
}else{
  const updates=candles.filter(c=>c.time>=lastCandleTime);
  updates.forEach(c=>series.update(c));
  lastCandleTime=candles[candles.length-1].time;
}
  updateSNR(candles);
  updateTrendRibbon(candles);
  updateCandlePower(candles);
  document.getElementById('price').textContent='Latest Close: '+candles[candles.length-1].close;
  status.textContent='Updated: '+new Date().toLocaleTimeString()+' | Candles: '+candles.length;
 }catch(e){status.textContent='Data error: '+e.message}
 finally{
  busy=false;
  if(refreshPending){refreshPending=false;refreshChart();}
 }
}
let liveSource=null;
function startLiveStream(){
 if(liveSource){liveSource.close();liveSource=null;}
 const symbol=document.getElementById('symbol').value;
 const tf=document.getElementById('tf').value;
 if(tf!=='1m')return;
 liveSource=new EventSource('/api/stream?symbol='+encodeURIComponent(symbol));
 liveSource.onmessage=(event)=>{
  try{
   const c=JSON.parse(event.data);
   const candle={
    time:Number(c.time),
    open:Number(c.open),
    high:Number(c.high),
    low:Number(c.low),
    close:Number(c.close)
   };
   if(!Object.values(candle).every(Number.isFinite))return;
   const previousRange=chart.timeScale().getVisibleLogicalRange();
   series.update(candle);
   if(candle.time>lastCandleTime){
    smartPredict(lastPowerCandles);
    lastCandleTime=candle.time;
    const span=previousRange ? previousRange.to-previousRange.from : 60;
    const center=series.data().length-1;
    chart.timeScale().setVisibleLogicalRange({
     from:center-span/2,
     to:center+span/2
    });
   }
   const existingIndex=lastPowerCandles.findIndex(x=>x.time===candle.time);
   if(existingIndex>=0){
    lastPowerCandles[existingIndex]=candle;
   }else{
    lastPowerCandles.push(candle);
   }
   updateSNR(lastPowerCandles);
   updateCandlePower(lastPowerCandles);
   document.getElementById('price').textContent='Latest Close: '+candle.close;
   document.getElementById('status').textContent='LIVE STREAM | '+new Date().toLocaleTimeString();
  }catch(e){console.error('Stream data error:',e);}
 };
 liveSource.onerror=()=>{document.getElementById('status').textContent='Reconnecting live stream...';};
}
async function switchPair(){
 if(liveSource){liveSource.close();liveSource=null;}
 await refreshChart();
 startLiveStream();
}
document.getElementById('symbol').addEventListener('change',switchPair);
document.getElementById('tf').addEventListener('change',switchPair);
new ResizeObserver(()=>chart.applyOptions({width:el.clientWidth})).observe(el);
refreshChart().then(startLiveStream);
</script>
<button id="cinemaBtn" onclick="document.body.classList.toggle('cinema-mode');document.getElementById('cinemaBtn').textContent=document.body.classList.contains('cinema-mode')?'EXIT CINEMA':'CINEMA MODE'">CINEMA MODE</button>
</body>
</html>
"""


@app.route("/")
def home():
    selected = request.args.get("symbol", "AUDNZD_otc")
    symbols = []

    try:
        r = requests.get(
            API + "/symbols",
            headers=HEADERS,
            timeout=15
        )
        r.raise_for_status()

        all_symbols = r.json().get("symbols", [])

        symbols = [
            s for s in all_symbols
            if s.get("broker") == "quotex"
            and s.get("market") == "otc"
        ]

    except requests.RequestException:
        symbols = []

    if symbols and selected not in [s["symbol"] for s in symbols]:
        selected = symbols[0]["symbol"]

    return render_template_string(
        PAGE,
        symbols=symbols,
        selected=selected
    )



@app.route("/api/ai_predict")
def ai_predict():
    import json, math

    symbol = request.args.get("symbol", "AUDNZD_otc")

    try:
        with open("ai_model.json") as f:
            model = json.load(f)

        with sqlite3.connect(DB_PATH) as db:
            rows = db.execute("""
                SELECT time, open, high, low, close
                FROM candles WHERE symbol=?
                ORDER BY time DESC LIMIT 21
            """, (symbol,)).fetchall()

        rows.reverse()
        if len(rows) < 21:
            return jsonify({"error": "Need at least 21 candles"}), 400

        t,o,h,l,c = rows[-1]
        closes = [x[4] for x in rows]
        rng = max(h-l, 1e-12)
        avg_range = sum(x[2]-x[3] for x in rows[-21:])/21

        values = [
            (c-o)/rng,
            (h-max(o,c))/rng,
            (min(o,c)-l)/rng,
            (c-closes[-2])/max(abs(closes[-2]),1e-12),
            (c-closes[-6])/max(abs(closes[-6]),1e-12),
            (c-closes[-11])/max(abs(closes[-11]),1e-12),
            (h-l)/max(avg_range,1e-12),
            (c-sum(closes[-5:])/5)/max(abs(c),1e-12),
            (c-sum(closes)/len(closes))/max(abs(c),1e-12)
        ]

        x = [(v-m)/sd for v,m,sd in zip(values,model["means"],model["stds"])]
        z = model["bias"] + sum(a*b for a,b in zip(model["weights"],x))
        prob = 1/(1+math.exp(-max(-30,min(30,z))))

        direction = "GREEN" if prob >= 0.58 else "RED" if prob <= 0.42 else "NO TRADE"

        return jsonify({
            "symbol": symbol,
            "direction": direction,
            "green_score": round(prob*100,2),
            "red_score": round((1-prob)*100,2)
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/candles")
def candles():
    if not KEY:
        return jsonify({"error": "API key missing"}), 400

    symbol = request.args.get("symbol", "AUDNZD_otc")
    tf = request.args.get("tf", "1m")

    if tf not in TIMEFRAMES:
        return jsonify({"error": "Invalid timeframe"}), 400

    try:
        r = requests.get(
            API + "/candles",
            params={
                "symbol": symbol,
                "tf": tf,
                "limit": 300
            },
            headers=HEADERS,
            timeout=20
        )

        r.raise_for_status()
        data = r.json()

        valid_candles = []

        for c in data.get("candles", []):
            try:
                candle = {
                    "time": int(c["time"]),
                    "open": float(c["open"]),
                    "high": float(c["high"]),
                    "low": float(c["low"]),
                    "close": float(c["close"])
                }

                valid_candles.append(candle)

            except (KeyError, TypeError, ValueError):
                continue

        valid_candles.sort(key=lambda c: c["time"])

        for candle in valid_candles:
            save_candle(symbol, candle)

        return jsonify({"candles": valid_candles})

    except requests.RequestException as e:
        return jsonify({"error": str(e)}), 502


@app.route("/api/stream")
def live_stream():
    symbol = request.args.get("symbol", "AUDNZD_otc")
    def generate():
        import time
        while True:
            try:
                with requests.get(
                    API + "/stream",
                    params={"symbol": symbol},
                    headers=HEADERS,
                    stream=True,
                    timeout=(10, None)
                ) as r:
                    r.raise_for_status()
                    for line in r.iter_lines(decode_unicode=True):
                        if line and line.startswith("data:"):
                            try:
                                import json
                                candle = json.loads(line[5:].strip())
                                save_candle(symbol, {
                                    "time": int(candle["time"]),
                                    "open": float(candle["open"]),
                                    "high": float(candle["high"]),
                                    "low": float(candle["low"]),
                                    "close": float(candle["close"])
                                })
                            except (ValueError, TypeError, KeyError):
                                pass
                            yield line + "\n\n"
            except requests.RequestException:
                yield ": reconnecting\n\n"
                time.sleep(2)

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
