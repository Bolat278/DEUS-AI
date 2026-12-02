type Env={DB?:D1Database;TELEGRAM_BOT_TOKEN?:string;INGEST_KEY?:string;WEBHOOK_SECRET?:string;STATION_NAME?:string};
const json=(value:unknown,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store'}});
const escape=(value:unknown)=>String(value).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]!));
async function equal(a:string,b:string){if(!a||!b)return false;const hash=async(s:string)=>new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s)));const x=await hash(a),y=await hash(b);let diff=0;for(let i=0;i<x.length;i++)diff|=x[i]^y[i];return diff===0}
async function telegram(env:Env,method:string,data:unknown){const r=await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),signal:AbortSignal.timeout(12000)});const result=await r.json() as any;return {ok:!!result.ok,code:result.error_code||r.status}}
async function send(env:Env,chat:string,message:string){return telegram(env,'sendMessage',{chat_id:chat,text:message,parse_mode:'HTML'})}
async function sendQueued(env: Env, chat: string, message: string) {
 if (!message.startsWith('{')) return send(env, chat, message);
 const payload = JSON.parse(message);
 const bytes = Uint8Array.from(atob(payload.photo), c => c.charCodeAt(0));
 const form = new FormData();
 form.set('chat_id', chat);
 form.set('caption', payload.caption);
 form.set('parse_mode', 'HTML');
 form.set('photo', new Blob([bytes], {type: 'image/jpeg'}), 'threat.jpg');
 const response = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendPhoto`,
  {method: 'POST', body: form, signal: AbortSignal.timeout(12000)});
 const result = await response.json() as any;
 return {ok: !!result.ok, code: result.error_code || response.status};
}
function validPhoto(photo: unknown) {
 if (typeof photo !== 'string' || photo.length > 266668 || !/^[A-Za-z0-9+/]+={0,2}$/.test(photo)) return false;
 try {
  const bytes = atob(photo);
  return bytes.length <= 200000 && bytes.startsWith('ÿØÿ') && bytes.endsWith('ÿÙ');
 } catch { return false; }
}
export async function drain(env:Env){
 const db=env.DB!;const now=Date.now();
 await db.prepare("UPDATE cloud_outbox SET status='failed' WHERE status='sending' AND retry<?").bind(now).run();
 const rows=(await db.prepare("SELECT event,chat,message FROM cloud_outbox WHERE status IN ('pending','failed') AND attempts<3 AND retry<=? LIMIT 40").bind(now).all()).results as any[];
 for(let i=0;i<rows.length;i+=5)await Promise.all(rows.slice(i,i+5).map(async row=>{
  const claim=await db.prepare("UPDATE cloud_outbox SET status='sending',attempts=attempts+1,retry=? WHERE event=? AND chat=? AND status IN ('pending','failed') AND retry<=? RETURNING event").bind(now+60000,row.event,row.chat,now).first();if(!claim)return;
  let result={ok:false,code:0};try{result=await sendQueued(env,row.chat,row.message)}catch{}
  const caption = row.message.startsWith('{') ? JSON.parse(row.message).caption : row.message;
  await db.prepare('UPDATE cloud_outbox SET status=?,retry=?,message=CASE WHEN ? OR attempts>=3 THEN ? ELSE message END WHERE event=? AND chat=?')
   .bind(result.ok?'sent':result.code===403?'blocked':'failed',Date.now()+60000,result.ok||result.code===403?1:0,caption,row.event,row.chat).run();
  if(result.code===403)await db.prepare('UPDATE cloud_subscribers SET active=0 WHERE chat=?').bind(row.chat).run();
 }));
}
export async function handleAlerts(request:Request,env:Env,ctx:ExecutionContext):Promise<Response|null>{
 const path=new URL(request.url).pathname;if(!path.startsWith('/api/'))return null;
 if(!env.DB)return json({error:'Database unavailable'},503);const db=env.DB;
 if(path==='/api/public'&&request.method==='GET'){
  const beat=await db.prepare("SELECT value FROM cloud_meta WHERE key='heartbeat'").first<{value:string}>();
  return json({location:env.STATION_NAME||'Точка наблюдения DEUS',online:Date.now()-Number(beat?.value||0)<90000,link:'https://t.me/DEUStech_bot?start=deus_station'});
 }
 if(request.method!=='POST')return json({error:'Not found'},404);
 if(Number(request.headers.get('content-length')||0)>300000)return json({error:'Too large'},413);
 if(path==='/api/telegram/webhook'){
  if(!await equal(request.headers.get('x-telegram-bot-api-secret-token')||'',env.WEBHOOK_SECRET||''))return json({error:'Forbidden'},403);
  const update=await request.json() as any;const message=update.message||{};const chat=message.chat||{};
  if(chat.type==='private'&&Number.isSafeInteger(chat.id)){
   const id=String(chat.id);const [cmd,arg]=(message.text||'').trim().split(/\s+/);
   if(cmd==='/start'&&arg==='deus_station'){
    await db.prepare('INSERT INTO cloud_subscribers(chat,active) VALUES (?,1) ON CONFLICT(chat) DO UPDATE SET active=1').bind(id).run();
    ctx.waitUntil(send(env,id,'✅ Вы подписались на предупреждения DEUS: <b>'+escape(env.STATION_NAME||'Точка наблюдения DEUS')+'</b>.\nПри возможной опасности здесь появится сообщение.\nОтписка: /stop. Геолокация и номер телефона не запрашиваются.'));
   }else if(cmd==='/stop'){
    await db.prepare('UPDATE cloud_subscribers SET active=0 WHERE chat=?').bind(id).run();
    ctx.waitUntil(send(env,id,'Оповещения DEUS отключены. Для подключения снова отсканируйте QR-код.'));
   }else if(cmd==='/start')ctx.waitUntil(send(env,id,'Для подписки отсканируйте QR-код вашей точки DEUS. Отписка: /stop.'));
  }
  return json({ok:true});
 }
 if(!await equal(request.headers.get('authorization')||'','Bearer '+(env.INGEST_KEY||''))||!env.INGEST_KEY)return json({error:'Forbidden'},403);
 if(path==='/api/heartbeat'){
  await db.prepare("INSERT INTO cloud_meta(key,value) VALUES ('heartbeat',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value").bind(String(Date.now())).run();
  ctx.waitUntil(drain(env));const subscribers=await db.prepare('SELECT count(*) AS n FROM cloud_subscribers WHERE active=1').first<{n:number}>();
  const delivery=await db.prepare('SELECT status,count(*) AS n FROM cloud_outbox GROUP BY status').all();
  return json({ok:true,subscribers:subscribers?.n||0,delivery:delivery.results});
 }
 if(path==='/api/events'){
  const raw = await request.text();
  if (new TextEncoder().encode(raw).length > 300000) return json({error:'Too large'},413);
  let body: any;
  try { body = JSON.parse(raw); } catch { return json({error:'Invalid JSON'},400); }
  if (!body || typeof body !== 'object') return json({error:'Invalid event'},400);
  if (body.photo !== undefined && !validPhoto(body.photo)) return json({error:'Invalid JPEG'},400);
  if(!/^[a-zA-Z0-9_-]{8,100}$/.test(body.id||'')||!['WARNING','CRITICAL','MANUAL'].includes(body.severity))return json({error:'Invalid event'},400);
  const already=await db.prepare('SELECT id FROM cloud_events WHERE id=?').bind(body.id).first();if(already){ctx.waitUntil(drain(env));return json({ok:true,duplicate:true})}
  const recent=await db.prepare('SELECT severity FROM cloud_events WHERE created>?').bind(Date.now()-60000).all();
  if(body.severity!=='MANUAL'&&recent.results.some((e:any)=>e.severity==='CRITICAL'||body.severity!=='CRITICAL'))return json({ok:true,cooldown:true});
  const title=body.severity==='MANUAL'?(body.test?'🔔 ТЕСТ DEUS — опасности нет':'⚠️ Сообщение оператора DEUS'):'🚨 DEUS: обнаружена возможная опасность';
  const text='<b>'+title+'</b>\nТочка: '+escape(env.STATION_NAME||'Точка наблюдения DEUS')+'\nОбнаружено: '+escape(String(body.labels||'Проверка связи').slice(0,400))+'\nУровень: '+escape(body.severity)+'\n'+escape(String(body.observed_at||new Date().toISOString()).slice(0,40))+'\nСоблюдайте осторожность и следуйте указаниям персонала.\nОтписка: /stop';
  const message = body.photo ? JSON.stringify({caption: text, photo: body.photo}) : text;
  await db.batch([db.prepare('INSERT OR IGNORE INTO cloud_events(id,severity,created) VALUES (?,?,?)').bind(body.id,body.severity,Date.now()),db.prepare("INSERT OR IGNORE INTO cloud_outbox(event,chat,message,status,attempts,retry) SELECT ?,chat,?,'pending',0,0 FROM cloud_subscribers WHERE active=1").bind(body.id,message)]);
  ctx.waitUntil(drain(env));return json({ok:true,queued:true});
 }
 return json({error:'Not found'},404);
}
