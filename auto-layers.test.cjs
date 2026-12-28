const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {test} = require('node:test');
const src = fs.readFileSync(__dirname + '/inkbridge-capture-auto-layers.qmd','utf8');
const code = src.slice(src.indexOf('function inkBridgeSnapshot()'),src.indexOf('Repeater {',src.indexOf('function inkBridgeSnapshot()')));
const target = 'InkBridge';
function setup(names=['Notes',target]) {
    const rows = names.map((ibName,ibId)=>({ibName,ibId,ibVisible:true,ibSelected:ibId===0}));
    const calls = [];
    const ctl = {
        currentLayer:0,
        setCurrentLayer(id) {
            calls.push(['select',id]);
            rows.forEach(r=>r.ibSelected=r.ibId===id);
            this.currentLayer=id;
        },
        addLayer() {
            rows.push({ibName:'New layer',ibId:rows.length,ibVisible:true});
            this.setCurrentLayer(rows.length-1);
        },
        setLayerName(id,name) { rows[id].ibName=name; },
        insertImageFileAsSceneItem() { calls.push(['insert',this.currentLayer]); }
    };
    const root={inkBridgeNativeController:ctl, selectSelection(){}};
    let now=0;
    vm.runInNewContext(code+'Object.assign(root,{inkBridgeSnapshot,inkBridgeInsertNativeImage})',
        {root,Date:{now:()=>now},inkBridgeLayersProbe:{get count(){return rows.length},itemAt:i=>rows[i]}});
    const job={phase:'start',url:'mock',origin:{}};
    function step(guard=()=>true) {
        now+=100;
        return root.inkBridgeInsertNativeImage(job,guard);
    }
    function run(guard) {
        for(let i=0;i<80;i++) {
            const result=step(guard);
            if(result) return result;
        }
        throw Error('did not terminate');
    }
    return {root,ctl,rows,calls,run,step,job};
}
for (const names of [['Notes'],['Notes',target]]) {
    test(names.length===1?'create':'reuse',()=>{
        const s=setup(names);
        assert.equal(s.run(),'requested');
        assert.deepEqual(s.calls,[['select',1],['insert',1],['select',0]]);
        assert.deepEqual(s.rows.map(r=>r.ibName),['Notes',target]);
    });
}
test('already selected',()=>{
    const s=setup([target]);
    s.run();
    assert.deepEqual(s.calls,[['insert',0]]);
});
for (const [label,change] of [
    ['hidden',s=>s.rows[1].ibVisible=false],
    ['missing role',s=>delete s.rows[1].ibName],
    ['conflicting active',s=>s.ctl.currentLayer=1],
    ['duplicate index',s=>s.rows[1].ibId=0],
    ['ambiguous name',s=>s.rows[0].ibName=target],
    ['stale selection',s=>s.rows[1].ibSelected=true],
    ['missing method',s=>delete s.ctl.setCurrentLayer]
]) test(label,()=>{
    const s=setup(); change(s); s.run(); assert.deepEqual(s.calls,[]);
});
test('full model',()=>{
    const s=setup(['a','b','c','d','e']); s.run(); assert.equal(s.rows.length,5);
});
test('late layer update',()=>{
    const s=setup(['Notes']); s.ctl.addLayer=()=>{}; s.run();
    assert.equal(s.rows[0].ibName,'Notes'); assert.deepEqual(s.calls,[]);
});
test('page changed after selection',()=>{
    const s=setup(); let same=true;
    s.root.selectSelection=()=>same=false;
    s.run(()=>same); assert.deepEqual(s.calls,[['select',1]]);
});
test('native throw restores layer',()=>{
    const s=setup(); s.ctl.insertImageFileAsSceneItem=()=>{throw Error('uncertain')};
    assert.throws(()=>s.run(),/uncertain/); assert.equal(s.ctl.currentLayer,0);
});
test('failed restore signals warning',()=>{
    const s=setup(); s.ctl.insertImageFileAsSceneItem=()=>s.ctl.setCurrentLayer=()=>{};
    assert.equal(s.run(),'requested-check-layer');
});
test('actual acceptance blocks duplicate and provisional page',()=>{
    const s=setup();
    const data={token:'t',request:'q',doc:'d',page:'p',pages:[[500,120]],box:[10,10,200,100]};
    const ctx={nativePage:false,documentId:'d',pageId:'p'};
    const env={nativeJob:null,nativeCreated:{},inkBridgeLayerWait:{restart(){}},replyCurrent:data,replyOpen:true,stateMode:0,nativeAttempted:{},
      inkBridgeReplyImage:{status:1},Image:{Ready:1},captureContext:()=>ctx,
      nativePlacements:{},scenePoint:(_,x,y)=>({x,y}),
      nativeToolbar:()=>s.root,Qt:{point:(x,y)=>({x,y})},closeReply(){},inkBridgeStatusTimeout:{restart(){}}};
    env.inkBridge=env;
    const start=src.indexOf('function rememberNativePlacement(');
    vm.runInNewContext(src.slice(start,src.indexOf('onVisibleChanged:',start)),env);
    env.acceptIntoLayer(); assert.deepEqual(s.calls,[]);
    ctx.nativePage=true;
    env.rememberNativePlacement('q',ctx,data.box.slice());
    data.box[0]++;
    env.acceptIntoLayer();
    assert.match(env.replyNotice,/mismatch/);
    assert.deepEqual(s.calls,[]);
    data.box[0]--;
    env.acceptIntoLayer(); env.acceptIntoLayer();
    env.advanceLayerJob(); env.advanceLayerJob(); env.acceptIntoLayer();
    assert.deepEqual(s.calls,[['select',1],['insert',1],['select',0]]);
});
for (const [label, transform, valid] of [
    ['zoom and pan',(x,y)=>({x:x*0.5-120,y:y*0.5+30}),true],
    ['collapsed axes',(x,y)=>({x:x+y,y:x+y}),false],
    ['reversed axes',(x,y)=>({x:-x,y:-y}),false],
    ['invalid point',(x,y)=>({x:NaN,y}),false],
]) test('placement: '+label,()=>{
    const env={nativeToolbar:()=>({}),nativePlacements:{},scenePoint:(_,x,y)=>transform(x,y)};
    vm.runInNewContext(src.slice(src.indexOf('function rememberNativePlacement('),
        src.indexOf('function acceptIntoLayer(')),env);
    env.rememberNativePlacement('q',{nativePage:true,documentId:'d',pageId:'p'},[10,20,600,100]);
    const p=env.nativePlacements.q;
    assert.equal(Boolean(p),valid);
    if(valid) assert.deepEqual([p.ax,p.ay,p.bx,p.cy],[-120,30,0.5,0.5]);
});
test('unconfirmed rename restores original without inserting',()=>{
    const s=setup(['Notes']); s.ctl.setLayerName=()=>{};
    assert.equal(s.run(),'Check new layer. Rename it InkBridge.');
    assert.deepEqual(s.calls,[['select',1],['select',0]]);
});
test('delayed selection and restore only issue each command once',()=>{
    const s=setup();
    const select=s.ctl.setCurrentLayer.bind(s.ctl);
    const pending=[];
    s.ctl.setCurrentLayer=id=>pending.push(id);
    for(let i=0;i<5;i++) assert.equal(s.step(),'');
    assert.deepEqual(pending,[1]);
    select(pending.shift());
    for(let i=0;i<4;i++) assert.equal(s.step(),'');
    assert.deepEqual(pending,[0]);
    select(pending.shift());
    assert.equal(s.step(),'requested');
    assert.deepEqual(s.calls,[['select',1],['insert',1],['select',0]]);
});
test('late addition and late rename, model temporarily inconsistent',()=>{
    const s=setup(['Notes']);
    let adds=0,renames=0;
    s.ctl.addLayer=()=>adds++;
    s.ctl.setLayerName=(id,name)=>{assert.equal(id,1);assert.equal(name,target);renames++};
    for(let i=0;i<4;i++) s.step();
    s.rows.push({ibName:'Layer 2',ibId:1,ibSelected:false,ibVisible:true});
    s.ctl.currentLayer=1;
    s.step();
    assert.equal(renames,0);
    s.rows[0].ibSelected=false; s.rows[1].ibSelected=true;
    for(let i=0;i<5;i++) s.step();
    assert.equal(renames,1);
    assert.deepEqual(s.calls,[]);
    s.rows[1].ibName=target;
    assert.equal(s.run(),'requested');
    assert.equal(adds,1);
    assert.deepEqual(s.calls,[['insert',1],['select',0]]);
});
test('new layer left inactive',()=>{
    const s=setup(['Notes']);
    s.ctl.addLayer=()=>s.rows.push({ibName:'Layer 2',ibId:1,ibSelected:false,ibVisible:true});
    assert.equal(s.run(),'requested');
    assert.deepEqual(s.calls,[['select',1],['insert',1],['select',0]]);
});
test('creation timeout blocks duplicate add but permits manually repaired layer',()=>{
    const s=setup(['Notes']);
    let adds=0;
    s.ctl.addLayer=()=>adds++;
    s.run();
    assert.ok(s.job.created && !s.job.attempted);
    s.job.phase='start';
    s.run();
    assert.equal(adds,1);
    s.rows.push({ibName:target,ibId:1,ibSelected:false,ibVisible:true});
    s.job.phase='start';
    assert.equal(s.run(),'requested');
    assert.equal(adds,1);
});
test('page changes between creation and rename',()=>{
    const s=setup(['Notes']);
    s.step();
    s.step(()=>false);
    assert.equal(s.rows[1].ibName,'New layer');
    assert.deepEqual(s.calls,[['select',1]]);
});
test('pending replies follow the original page and open only once',()=>{
    let ctx={documentId:'unknown',pageId:'unknown'};
    const env={replyQueue:[],waitingReplies:[],nativePlacements:{},cleanUuid:v=>v,
        captureContext:()=>ctx,visible:true,replyOpen:false,stateMode:0,height:1872,
        lastSentRequest:'1234567890121'};
    const start=src.indexOf('function acceptReply(');
    vm.runInNewContext(src.slice(start,src.indexOf('function changeReplyPage(',start)),env);
    function deliver(request,page,token) {
        const box=[10,20,600,100];
        env.nativePlacements[request]={doc:'d',page,box};
        const msg=JSON.stringify({request,doc:'d',page,box,token:token.repeat(24),pages:[[600,110]]});
        env.acceptReply(msg); env.acceptReply(msg);
    }
    deliver('1234567890120','p','a');
    deliver('1234567890121','q','b');
    assert.equal(env.waitingReplies.length,2);
    assert.equal(env.replyOpen,false);
    for(const c of [{documentId:'d',pageId:'q'}, {nativePage:true,documentId:'other',pageId:'q'},
        {nativePage:true,documentId:'d',pageId:'other'}]) {
        ctx=c; env.showWaitingReply(); assert.equal(env.replyOpen,false);
    }
    ctx={nativePage:true,documentId:'d',pageId:'q'};
    env.stateMode=2; env.showWaitingReply(); assert.equal(env.replyOpen,false);
    env.stateMode=0; env.showWaitingReply(); assert.equal(env.replyIndex,1);
    assert.equal(env.replyOpen,true);
    ctx.pageId='p'; env.showWaitingReply(); assert.equal(env.replyIndex,1);
    env.openReply(0,false);
    assert.equal(env.waitingReplies.length,0);
    env.replyOpen=false; env.showWaitingReply(); assert.equal(env.replyOpen,false);
    deliver('1234567890122','p','c');
    assert.equal(env.replyOpen,true);
    assert.equal(env.replyIndex,2);
});
