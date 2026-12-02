import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
process.stdin.setRawMode?.(true);console.log('Ready for cloud link JSON on stdin (hidden).');
let text='';for await(const chunk of process.stdin){text+=chunk.toString();if(/[\r\n]/.test(text))break}process.stdin.setRawMode?.(false);
try{const config=JSON.parse(text.trim());
 if(config.url!=='https://deus-alerts-station.boxydeck.chatgpt.site')throw Error();
 const response=await fetch(config.url+'/api/heartbeat',{method:'POST',headers:{Authorization:'Bearer '+config.key,'Content-Type':'application/json'},body:'{}'});
 if(!response.ok)throw Error();
 const dir=path.join(process.env.LOCALAPPDATA,'DEUS','alerts');await mkdir(dir,{recursive:true});
 await writeFile(path.join(dir,'cloud.json'),JSON.stringify(config),{mode:0o600});
 console.log('Cloud authenticated and desktop pairing saved.');
}catch{console.error('Cloud pairing failed. No credentials printed.');process.exitCode=1}
