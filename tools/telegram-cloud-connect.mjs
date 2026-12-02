process.stdin.setRawMode?.(true);
process.stdout.write('Ready for connection JSON on stdin (hidden).\n');
let input='';
for await (const chunk of process.stdin) {
  input += chunk.toString();
  if (/[\r\n]/.test(input)) break;
}
process.stdin.setRawMode?.(false);
try {
  const config=JSON.parse(input.trim());
  async function api(method,data={}) {
    const response=await fetch(`https://api.telegram.org/bot${config.token}/${method}`,{
      method:'POST',body:new URLSearchParams(data),signal:AbortSignal.timeout(20000)});
    const result=await response.json();
    if(!result.ok)throw Error('Telegram rejected request: '+response.status);
    return result.result;
  }
  const bot=await api('getMe');
  const hook=await api('getWebhookInfo');
  console.log(JSON.stringify({username:bot.username,webhook_already_set:!!hook.url}));
  if(config.url){
    await api('setWebhook',{url:config.url+'/api/telegram/webhook',secret_token:config.webhook_secret,allowed_updates:'["message"]'});
    const check=await api('getWebhookInfo');
    console.log(JSON.stringify({webhook_verified:check.url===config.url+'/api/telegram/webhook'}));
  }
} catch {console.error('Connection failed; credentials were not printed.');process.exitCode=1;}
