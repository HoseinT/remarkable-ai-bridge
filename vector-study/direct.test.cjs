const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(__dirname+'/inkbridge-direct.qmd','utf8');
const code=src.slice(src.indexOf('function ibCombinedReceive'),src.indexOf('        Timer {',src.indexOf('function ibCombinedReceive')));
const id=i=>'00000000-0000-4000-8000-00000000000'+i;
function fixture(action='replace',number=5){
 const pages=[1,2,3,4,5].map(id),copies=[],nav=[];
 const doc={visibleName:'IB Copy 7429',archived:false,fileType:1,id:id(6),isQuickSheet:()=>false,
 get pageCount(){return pages.length},idForPage:i=>pages[i],pageForId:p=>pages.indexOf(p)};
 const view={ibCombinedDoc:()=>doc,inkBridgeNativeDocumentId:doc.id,inkBridgeNativePageId:id(number)};
 const state={active:0,target:0,shown:[true]};
 const bar={ibStrokeCount:3,inkBridgeNativeSceneView:{goToPage:i=>nav.push(i)},inkBridgeSnapshot:()=>state};
 const r={nonce:'b'.repeat(24),token:'f'.repeat(24),request:'1234567890123',doc:doc.id,page:id(number),box:[10,300,800,250]};
 const b={visibleItems:()=>({complete:true,items:[view]}),replyCurrent:r,replyOpen:true,stateMode:0,visible:true,
 nativeAttempted:{},nativePlacements:{[r.request]:{...r,ibToolbar:bar,ibCount:3}},lastSentRequest:r.request,
 ibPhase:0,ibTicks:0,replyQueue:[r],closeReply(){this.replyOpen=false},
 cleanUuid:x=>typeof x==='string' && x.length===36?x:'',nativeToolbar:()=>bar};
 const ctrl={copyPages(...args){copies.push(JSON.stringify(args));return true}};
 vm.runInNewContext(code+'Object.assign(inkBridge,{ibApproveCombined,ibCombinedReceive,ibCombinedTick,ibCombinedStop,ibCombinedStep})',
 {inkBridge:b,DocumentController:ctrl,inkBridgeStatusTimeout:{restart(){}},console:{log(){}}});
 const offer=JSON.stringify({...r,original:pages,mode:'offer'});
 const ready=JSON.stringify({...r,source:id(7),original:pages,action,mode:'approved'});
 b.ibCombinedReceive(offer);
 b.ibCombinedReceive(ready);
 b.ibCombinedTick();assert.equal(b.ibPhase,-1);assert(!copies.length);
 b.ibApproveCombined('add');assert.equal(b.ibPhase,-1);
 b.ibApproveCombined('replace');assert.equal(b.ibPhase,-2);
 b.ibApproveCombined('replace');b.ibCombinedTick();
 b.ibCombinedReceive(JSON.stringify({...JSON.parse(ready),action:'add'}));
 assert.equal(b.ibPhase,-2);assert(!copies.length);
 b.ibCombinedReceive(ready);
 assert.equal(b.ibPhase,0);
 assert(b.ibCombined);
 return {b,doc,view,bar,state,r,pages,copies,ctrl,nav}
}
for(const change of [f=>f.doc.fileType=2,f=>f.doc.archived=true,f=>f.r.box=[],f=>f.pages.reverse(),
 f=>f.b.nativeJob={},f=>f.b.nativeAttempted[f.r.token]=true,f=>f.b.nativeToolbar=()=>null,
 f=>f.r.page=id(1),f=>f.r.token='x',f=>f.bar.ibStrokeCount++,f=>f.pages.push(id(8)),
 f=>f.b.replyOpen=false,f=>f.state.target=-1,f=>f.state.shown[0]=false,f=>f.b.visibleItems=()=>({complete:false})]){
 const f=fixture();change(f);f.b.ibCombinedTick();assert.equal(f.copies.length,0);assert.equal(f.b.ibPhase,3);
}
for(const mode of ['ok','timeout','wrong','navigated','changed','throw','delayed']){
 const {b,ctrl,pages,copies,view,nav}=fixture();
 if(mode==='throw')ctrl.copyPages=()=>{copies.push('failed');throw Error()};
 if(mode==='delayed'){b.replyQueue=[];b.replyOpen=false;b.ibCombinedTick();assert(!copies.length);b.replyOpen=true}
 b.ibCombinedTick();b.ibCombinedTick();
 if(mode!=='timeout')pages.push(id(8));
 if(mode==='wrong')pages.reverse();
 if(mode==='changed')view.inkBridgeNativePageId=id(3);
 if(mode==='navigated')view.inkBridgeNativePageId=id(8);
 b.ibCombinedTick();b.ibCombinedTick();
 if(nav.length)view.inkBridgeNativePageId=id(8);
 for(let i=0;i<70;i++)b.ibCombinedTick();
 assert.equal(copies.length,1);
 if(mode!=='throw')assert.equal(copies[0],JSON.stringify([id(7),[0],id(6),5]));
 assert.deepEqual(nav,['ok','delayed'].includes(mode)?[5]:[]);
 assert(b.replyOpen);assert.equal(b.ibPhase,3);
}

console.log('15 refusals and 7 workflow paths passed');

{
 const {b,view,pages,copies,ctrl}=fixture();
 b.ibCombinedTick();pages.push(id(8));view.inkBridgeNativePageId=id(8);b.ibCombinedTick();
 ctrl.deletePages=()=>{pages.splice(4,1);return true};
 b.ibCombinedReceive(JSON.stringify({...b.ibCombined,mode:'verified'}));b.ibCombinedTick();
 assert(!b.replyOpen);
 b.replyOpen=true;
 const r={...b.replyCurrent,token:'a'.repeat(24),page:id(8),request:'1234567890124'};
 b.replyCurrent=r;b.lastSentRequest=r.request;
 b.nativePlacements[r.request]={...b.nativePlacements['1234567890123'],page:r.page};
 b.ibCombinedReceive(JSON.stringify({...r,original:pages,mode:'offer'}));
 b.ibCombinedTick();assert.equal(copies.length,1);
 b.ibApproveCombined('replace');
 b.ibCombinedReceive(JSON.stringify({...r,original:pages,action:'replace',mode:'approved',source:id(9)}));
 b.ibCombinedTick();assert.equal(copies.length,2);
 assert.equal(copies[1],JSON.stringify([id(9),[0],id(6),5]));
}

for(const mode of ['ok','timeout','wrong nonce','changed','wrong layer','navigation','closed','expired','wrong page','refused','throw']){
 const {b,ctrl,view,pages,state,bar}=fixture('replace');
 let deletes=0;
 ctrl.deletePages=(doc,indices)=>{
    deletes++;assert.equal(doc,id(6));assert.equal(JSON.stringify(indices),'[4]');
    if(mode==='throw')throw Error();
    if(mode==='refused')return false;
    pages.splice(4,1);return true
 };
 b.ibCombinedTick();pages.push(id(8));b.ibCombinedTick();view.inkBridgeNativePageId=id(8);b.ibCombinedTick();
 assert.equal(b.ibPhase,4);assert.equal(deletes,0);
 const msg={...b.ibCombined,mode:'verified'};
 if(mode==='wrong nonce')msg.nonce='bad';
 if(mode==='wrong page')msg.inserted=id(3);
 if(mode==='changed')bar.ibStrokeCount++;
 if(mode==='wrong layer')state.target=-1;
 if(mode==='navigation')view.inkBridgeNativePageId=id(5);
 if(mode==='closed')b.replyOpen=false;
 if(mode==='expired')b.ibDeadline=1;
 if(mode!=='timeout')for(let j=0;j<2;j++)b.ibCombinedReceive(JSON.stringify(msg));
 for(let j=0;j<65;j++)b.ibCombinedTick();
 assert.equal(deletes,['ok','refused','throw'].includes(mode)?1:0,mode);
 assert.equal(pages.length,mode==='ok'?5:6);
 assert.equal(b.ibPhase,3);
}
console.log('Repeated replies and 11 replacement paths passed');

for(const number of [1,2,3,4,5])for(const mode of ['replace','misplaced','reordered','changed target']){
 const {b,ctrl,view,pages,copies,nav}=fixture('replace',number);
 const original=pages.slice();
 let removed=0;
 ctrl.deletePages=(doc,indices)=>{
    assert.equal(JSON.stringify(indices),JSON.stringify([number-1]));
    removed++;pages.splice(number-1,1);return true
 };
 b.ibCombinedTick();
 assert.equal(copies[0],JSON.stringify([id(7),[0],id(6),number]));
 pages.splice(mode==='misplaced'?0:number,0,id(8));
 b.ibCombinedTick();
 if(mode==='misplaced'){assert.equal(b.ibPhase,3);assert.equal(nav.length,0);continue}
 assert.deepEqual(nav,[number]);
 view.inkBridgeNativePageId=id(8);b.ibCombinedTick();
 if(mode==='reordered')[pages[0],pages[5]]=[pages[5],pages[0]];
 const msg={...b.ibCombined,mode:'verified'};
 if(mode==='changed target')msg.page=id(number===1?2:1);
 b.ibCombinedReceive(JSON.stringify(msg));b.ibCombinedTick();
 assert.equal(removed,mode==='replace'?1:0);
 if(mode==='replace'){
    original.splice(number-1,1,id(8));
    assert.deepEqual(pages,original);assert.equal(b.replyOpen,false)
 }
}
console.log('20 page position cases passed');

assert(!/Add editable page|Confirm deletion|ibConfirmUntil/.test(src));
assert(src.includes('onTapped: inkBridge.ibApproveCombined("replace")'));
assert(src.includes('text: "Add image"'));
