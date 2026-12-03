// Renderiza la capa de efectos (PNG con transparencia) — uso: node fx.js <carpeta>
const { chromium } = require('playwright'); const path=require('path'); const fs=require('fs');
(async()=>{ const out=process.argv[2]; fs.mkdirSync(out,{recursive:true});
  const b=await chromium.launch(); const pg=await b.newPage({viewport:{width:1080,height:1920}});
  await pg.goto('file://'+path.resolve(__dirname,'fx.html'));
  for(let i=0;i<300;i++){ await pg.evaluate(t=>render(t), i/30);
    await pg.screenshot({path:path.join(out,String(i).padStart(4,'0')+'.png'), omitBackground:true}); }
  await b.close(); })();
