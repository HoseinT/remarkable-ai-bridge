/* InkBridge: local Markdown + KaTeX renderer. No remote resources or model calls. */
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const katex = require('katex');
const {chromium} = require('playwright');
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function mathHTML(tex, displayMode) {
  try {
    return katex.renderToString(tex, {displayMode, throwOnError:false, trust:false, strict:'ignore', maxExpand:1000, maxSize:20});
  } catch { return '<code>'+esc(tex)+'</code>'; }
}
async function main() {
  const {Marked} = await import('marked');
  const [input, output, widthArg, firstArg] = process.argv.slice(2);
  const width = Number(widthArg), first = Number(firstArg);
  if (!input || !output || !Number.isInteger(width) || width<500 || width>1320 || !Number.isInteger(first)||first<300||first>1450) throw Error('Invalid render arguments');
  const parser = new Marked({gfm:true,breaks:false});
  parser.use({renderer:{
    html(token){return esc(token.text);},
    image(token){return esc('[Image: '+(token.text || 'image')+']');},
    link(token){return this.parser.parseInline(token.tokens || []);}
  },extensions:[
    {name:'ibBlockMath',level:'block',
      start(src){const m=src.match(/(?:^|\n)[ \t]*(?:\$\$|\\\[)/);return m?.index;},
      tokenizer(src){const m=src.match(/^[ \t]*(?:\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\])[ \t]*(?:\n|$)/);if(m)return {type:'ibBlockMath',raw:m[0],text:m[1]??m[2]};},
      renderer(t){return '<div class="ib-math">'+mathHTML(t.text,true)+'</div>\n';}},
    {name:'ibInlineMath',level:'inline',
      start(src){const m=src.match(/\\\(|\$(?!\$)/);return m?.index;},
      tokenizer(src){const m=src.match(/^(?:\\\(([^\n]+?)\\\)|\$(?![\s$])([^$\n]+?)(?<!\s)\$(?!\$))/);if(m)return {type:'ibInlineMath',raw:m[0],text:m[1]??m[2]};},
      renderer(t){return mathHTML(t.text,false);}}
  ]});
  fs.mkdirSync(output,{recursive:true});
  const md=fs.readFileSync(input,'utf8');
  if(md.length>150000) throw Error('Answer exceeds preview size limit');
  const css = pathToFileURL(path.join(path.dirname(require.resolve('katex')),'katex.min.css')).href;
  const html = '<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="'+css+'"><style>'+
    'html,body{margin:0;padding:0;background:#fff;color:#111;}body{width:'+width+'px;font:27px/1.48 Arial,sans-serif;overflow-wrap:anywhere;}main{padding:22px 24px;box-sizing:border-box}'+
    'h1,h2,h3{line-height:1.2;margin:0.65em 0 0.3em}h1{font-size:38px}h2{font-size:33px}h3{font-size:29px}p,ul,ol,pre,blockquote,table{margin:0 0 .65em}'+
    'li{margin:0.2em 0} pre{white-space:pre-wrap;background:#f0f0f0;padding:10px;font-size:23px}code{font-family:Consolas,monospace;font-size:.9em}'+
    'blockquote{border-left:3px solid #999;padding-left:13px}table{border-collapse:collapse;font-size:23px;width:100%;table-layout:fixed}td,th{border:1px solid #777;padding:6px;vertical-align:top}'+
    '.ib-math{margin:0.5em 0;overflow:hidden}.katex-display{margin:0.4em 0}.katex{font-size:1.03em}.katex-display>.katex{white-space:nowrap}'+
    '</style></head><body><main>'+parser.parse(md)+'</main></body></html>';
  const htmlPath=path.join(output,'preview.html');
  fs.writeFileSync(htmlPath,html);
  const launchOptions={headless:true,...(process.env.INKBRIDGE_CHROMIUM?{executablePath:process.env.INKBRIDGE_CHROMIUM}: {})};
  let browser;
  try { browser=await chromium.launch(launchOptions); }
  catch(e) {
    if(process.platform!=='win32'||process.env.INKBRIDGE_CHROMIUM)throw e;
    // Windows fallback if the Playwright browser is not installed.
    browser=await chromium.launch({headless:true,channel:'msedge'});
  }
  try {
    const page=await browser.newPage({viewport:{width,height:1450},deviceScaleFactor:1});
    await page.route(/https?:\/\//,route=>route.abort());
    await page.goto(pathToFileURL(htmlPath).href,{waitUntil:'load'});
    await page.evaluate(async()=>{await document.fonts.ready; for(const el of document.querySelectorAll('.katex-display')){const k=el.firstElementChild;if(k&&k.scrollWidth>el.clientWidth){k.style.fontSize=Math.max(.65,el.clientWidth/k.scrollWidth)+'em';}}});
    const layout=await page.evaluate(()=>{
      const main=document.querySelector('main');
      const forbidden=[];
      const walker=document.createTreeWalker(main,NodeFilter.SHOW_TEXT);
      while(walker.nextNode()){
        let n=walker.currentNode;if(!n.textContent.trim())continue;
        if(n.parentElement.closest('.katex'))continue;
        const range=document.createRange();range.selectNodeContents(n);
        for(const r of range.getClientRects())if(r.height>0)forbidden.push([Math.floor(r.top),Math.ceil(r.bottom)]);
      }
      for(const el of main.querySelectorAll('.katex, tr')){const r=el.getBoundingClientRect();if(r.height>0)forbidden.push([Math.floor(r.top),Math.ceil(r.bottom)]);}
      return {height:Math.ceil(main.getBoundingClientRect().bottom),forbidden};
    });
    if(layout.height>100000)throw Error('Preview too long');
    const pages=[];let y=0;
    while(y<layout.height && pages.length<80){
      const max=pages.length===0?first:1450;
      let end=Math.min(layout.height,y+max);
      if(end<layout.height){
        // Find a cut between lines/formula boxes near the bottom of the viewport.
        let safe=end;
        while(safe>y+Math.floor(max*.55)&&layout.forbidden.some(([a,b])=>safe>a-2&&safe<b+2))safe--;
        if(safe>y+Math.floor(max*.55))end=safe;
      }
      const h=end-y, name='page-'+(pages.length+1)+'.png';
      await page.screenshot({path:path.join(output,name),fullPage:true,clip:{x:0,y,width,height:h}});
      pages.push({name,width,height:h});y=end;
    }
    if(y<layout.height)throw Error('Preview exceeds 80 images');
    fs.writeFileSync(path.join(output,'pages.json'),JSON.stringify(pages));
    console.log(JSON.stringify(pages));
  } finally {await browser.close();}
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
