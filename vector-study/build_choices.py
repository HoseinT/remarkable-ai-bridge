"""Build the two-choice disposable notebook workflow."""
from pathlib import Path
import hashlib

here=Path(__file__).resolve().parent
raw=(here.parent/'inkbridge-capture-auto-layers.qmd').read_bytes()
if hashlib.sha256(raw).hexdigest()!='e41f8e4ce978d19cf592f582c64b825983b51379ea4d5dcabb04b2b7dcde29cb':
    raise ValueError('review production base')
src=raw.decode()


def change(old,new):
    global src
    if src.count(old)!=1:
        raise ValueError(old)
    src=src.replace(old,new)


def before(anchor,block):
    change(anchor,block+anchor)


before('    property string inkBridgeNativeDocumentId: {',
       '    function ibCombinedDoc() { return root.document }\n')
before('    function inkBridgeGetValue(obj, names) {','''    property int ibStrokeCount: 0
    Connections {
        target: root.inkBridgeNativeSceneView ? root.inkBridgeNativeSceneView.strokeHandler : null
        ignoreUnknownSignals: true
        function onStrokeCompleted(line) { root.ibStrokeCount++ }
    }
''')
change('nativePlacements[request] = { doc:ctx.documentId,','''nativePlacements[request] = { ibToolbar:toolbar, ibCount:toolbar.ibStrokeCount, doc:ctx.documentId,''')
change('console.log("InkBridge native placement recorded", request, JSON.stringify(nativePlacements[request]))',
       'console.log("InkBridge native placement recorded")')
change('listeningFor: ["inkbridgeAnswer"]','listeningFor: ["inkbridgeAnswer", "inkbridgeNative"]')
before('                if (sgn === "inkbridgeAnswer")','''                if (sgn === "inkbridgeNative")
                    inkBridge.ibCombinedReceive(message)
''')
before('        function acceptReply(message) {','''        property var ibCombined: null
        property string ibChoice: ""
        property double ibDeadline: 0
        property int ibPhase: 0
        property int ibTicks: 0
        function ibCombinedReceive(message) {
            try {
                var a = JSON.parse(message)
                if (!a || a.request !== inkBridge.lastSentRequest ||
                    !/^[a-f0-9]{24}$/.test(a.token) || !/^[0-9]{10,16}$/.test(a.request) ||
                    !inkBridge.cleanUuid(a.doc) || !Array.isArray(a.original) ||
                    a.original.length < 5 || a.original.length > 30 ||
                    a.original.indexOf(a.page) < 0) return
                for (var i=0;i<a.original.length;i++)
                    if (!inkBridge.cleanUuid(a.original[i]) || a.original.indexOf(a.original[i]) !== i) return
                if (a.mode === "offer") {
                    if (!/^[a-f0-9]{24}$/.test(a.nonce) || inkBridge.nativeAttempted[a.token] ||
                        (inkBridge.ibCombined && inkBridge.ibPhase !== 3 &&
                         inkBridge.ibCombined.request === a.request)) return
                    inkBridge.ibChoice = ""
                    inkBridge.ibPhase = -1
                    inkBridge.ibTicks = 0
                    inkBridge.ibCombined = a
                    console.log("InkBridge combined offer")
                    return
                }
                var prev = inkBridge.ibCombined
                if (!prev || prev.nonce !== a.nonce || a.token !== prev.token || prev.doc !== a.doc || prev.page !== a.page ||
                    JSON.stringify(prev.original) !== JSON.stringify(a.original)) return
                if (inkBridge.ibPhase === 4) {
                    if (a.mode === "failed") return inkBridge.ibCombinedStop("Verification failed. Both pages kept.")
                    if (a.mode !== "verified" || a.action !== "replace" ||
                        inkBridge.ibChoice !== "replace" || a.inserted !== prev.inserted ||
                        a.source !== prev.source) return
                    try { inkBridge.ibCombinedStep(true) }
                    catch (e) { inkBridge.ibCombinedStop("Removal uncertain. Check pages before continuing.") }
                    return
                }
                if (inkBridge.ibPhase !== -2 || a.action !== inkBridge.ibChoice) return
                if (a.mode === "failed") {
                    inkBridge.ibCombinedStop("Could not prepare page. Try the image option.")
                    return
                }
                if (a.mode !== "approved" || !inkBridge.cleanUuid(a.source) ||
                    inkBridge.cleanUuid(a.source) !== a.source || a.source === a.doc ||
                    a.doc !== prev.doc || JSON.stringify(a.original) !== JSON.stringify(prev.original) ||
                    !Array.isArray(a.box) || a.box.length !== 4) return
                inkBridge.ibCombined = a
                inkBridge.ibTicks = 0
                inkBridge.ibPhase = 0
            } catch (e) { console.log("InkBridge combined invalid message") }
        }
        function ibApproveCombined(action) {
            var a = inkBridge.ibCombined
            var r = inkBridge.replyCurrent
            if (!a || !r || a.token !== r.token || inkBridge.ibPhase !== -1 ||
                inkBridge.nativeAttempted[a.token] || inkBridge.nativeJob ||
                !inkBridge.replyOpen || a.request !== inkBridge.lastSentRequest ||
                a.page !== r.page || a.doc !== r.doc || a.request !== r.request) return
            if (action !== "replace") return
            inkBridge.ibChoice = action
            inkBridge.ibDeadline = Date.now()+72000
            inkBridge.ibPhase = -2
            inkBridge.ibTicks = 0
            inkBridge.replyNotice = "Preparing editable page..."
            console.log("InkBridge approve combined " + a.nonce + " " + action)
        }
        function ibCombinedStop(message) {
            inkBridge.ibPhase = 3
            console.log("InkBridge combined",message)
            var r = inkBridge.replyCurrent
            if (inkBridge.replyOpen && r && r.token === inkBridge.ibCombined.token)
                inkBridge.replyNotice = message
        }
        function ibCombinedTick() {
            if (!inkBridge.ibCombined || inkBridge.ibPhase === 3 || inkBridge.ibPhase === -1) return
            if (inkBridge.ibPhase === -2) {
                if (++inkBridge.ibTicks > 180) inkBridge.ibCombinedStop("Preparation timed out.")
                return
            }
            try { inkBridge.ibCombinedStep() }
            catch (e) { inkBridge.ibCombinedStop("Action failed. Check pages before continuing.") }
        }
        function ibCombinedStep(verified) {
            var a = inkBridge.ibCombined
            var r = inkBridge.replyCurrent
            var phase = inkBridge.ibPhase
            var n = a.original.length
            var target = a.original.indexOf(a.page)
            var slot = target+1
            if (phase !== 5 && Date.now() >= inkBridge.ibDeadline)
                return inkBridge.ibCombinedStop("Approval expired. Check pages.")
            if (++inkBridge.ibTicks > 60)
                return inkBridge.ibCombinedStop("Timed out. Check notebook pages.")
            if (phase === 0 && !inkBridge.replyOpen && !inkBridge.replyQueue.some(function(v) {
                return v.token === a.token
            })) return
            if (!inkBridge.visible || inkBridge.nativeJob || inkBridge.stateMode !== 0 ||
                inkBridge.lastSentRequest !== a.request || !inkBridge.replyOpen || !r ||
                a.token !== r.token || a.request !== r.request || r.page !== a.page || r.doc !== a.doc ||
                JSON.stringify(r.box) !== JSON.stringify(a.box))
                return inkBridge.ibCombinedStop("Preview changed. Stopped.")
            var p = inkBridge.nativePlacements[a.request]
            var bar = inkBridge.nativeToolbar()
            if (!bar || !p || p.ibToolbar !== bar || p.ibCount !== bar.ibStrokeCount ||
                p.doc !== a.doc || p.page !== a.page || JSON.stringify(p.box) !== JSON.stringify(a.box))
                return inkBridge.ibCombinedStop("Capture or handwriting changed.")
            var scan = inkBridge.visibleItems(inkBridge.parent)
            var views = scan.items.filter(function(v) { return typeof v.ibCombinedDoc === "function" })
            if (!scan.complete || views.length !== 1)
                return inkBridge.ibCombinedStop("Cannot verify document view.")
            var v = views[0]
            var doc = v.ibCombinedDoc()
            if (!doc || doc.visibleName !== "IB Copy 7429" || doc.fileType !== 1 ||
                doc.archived !== false || doc.isQuickSheet() || inkBridge.cleanUuid(doc.id) !== a.doc ||
                inkBridge.cleanUuid(v.inkBridgeNativeDocumentId) !== a.doc ||
                (doc.pageCount !== n && doc.pageCount !== n+1))
                return inkBridge.ibCombinedStop("Wrong notebook or page count.")
            if (phase === 5 && doc.pageCount === n) {
                if (inkBridge.cleanUuid(v.inkBridgeNativePageId) !== a.inserted)
                    return inkBridge.ibCombinedStop("Check the final page.")
                for (var j=0;j<n;j++) {
                    var expected = j === target ? a.inserted : a.original[j]
                    if (inkBridge.cleanUuid(doc.idForPage(j)) !== expected || doc.pageForId(expected) !== j)
                        return inkBridge.ibCombinedStop("Unexpected result. Check pages.")
                }
                inkBridge.ibPhase = 3
                inkBridge.closeReply()
                inkBridge.statusText = "Page replaced. Backup saved on PC."
                inkBridgeStatusTimeout.restart()
                console.log("InkBridge replacement complete")
                return
            }
            for (var i=0;i<n;i++) {
                var pos = doc.pageCount === n+1 && i >= slot ? i+1 : i
                if (inkBridge.cleanUuid(doc.idForPage(pos)) !== a.original[i] || doc.pageForId(a.original[i]) !== pos)
                    return inkBridge.ibCombinedStop("Page order changed.")
            }
            var page = inkBridge.cleanUuid(v.inkBridgeNativePageId)
            var scene = bar.inkBridgeNativeSceneView
            if (phase === 0) {
                if (page !== a.page || doc.pageCount !== n || inkBridge.nativeAttempted[a.token] ||
                    !scene || typeof scene.goToPage !== "function" ||
                    typeof DocumentController.copyPages !== "function")
                    return inkBridge.ibCombinedStop("Cannot start comparison. Check the captured page.")
                var state = bar.inkBridgeSnapshot()
                if (!state || state.active < 0 || state.active !== state.target || !state.shown[state.active])
                    return inkBridge.ibCombinedStop("Select the visible InkBridge layer.")
                inkBridge.nativeAttempted[a.token] = true
                inkBridge.ibPhase = 1
                inkBridge.ibTicks = 0
                inkBridge.replyNotice = "Adding editable page..."
                console.log("InkBridge combined requesting copy")
                if (DocumentController.copyPages(a.source,[0],doc.id,slot) === false)
                    inkBridge.ibCombinedStop("Copy refused. Check pages.")
                return
            }
            if (doc.pageCount === n && phase === 1 && page === a.page) return
            if (doc.pageCount !== n+1) return inkBridge.ibCombinedStop("Page count changed.")
            var inserted = inkBridge.cleanUuid(doc.idForPage(slot))
            if (!inserted || a.original.indexOf(inserted) >= 0 || doc.pageForId(inserted) !== slot ||
                (phase !== 1 && inserted !== a.inserted))
                return inkBridge.ibCombinedStop("Cannot verify new page.")
            if (phase === 5) return
            if (phase === 4) {
                if (page !== inserted || Date.now() >= inkBridge.ibDeadline)
                    return inkBridge.ibCombinedStop("Verification stopped. Both pages kept.")
                if (verified !== true) return
                var layer = bar.inkBridgeSnapshot()
                if (inkBridge.ibChoice !== "replace" || !scene || !layer || layer.active < 0 ||
                    layer.active !== layer.target || !layer.shown[layer.active] ||
                    typeof DocumentController.deletePages !== "function")
                    return inkBridge.ibCombinedStop("Cannot verify layer. Both pages kept.")
                inkBridge.ibPhase = 5
                inkBridge.ibTicks = 0
                inkBridge.replyNotice = "Checking final page..."
                console.log("InkBridge replacement requesting removal")
                if (DocumentController.deletePages(doc.id,[target]) === false)
                    inkBridge.ibCombinedStop("Removal refused. Check pages.")
                return
            }
            if (page === inserted) {
                if (inkBridge.ibChoice === "replace") {
                    a.inserted = inserted
                    inkBridge.ibDeadline = Math.min(inkBridge.ibDeadline,Date.now()+20000)
                    inkBridge.ibPhase = 4
                    inkBridge.ibTicks = 0
                    inkBridge.replyNotice = "Verifying both pages..."
                    console.log("InkBridge replacement ready " + a.token + " " + inserted)
                    return
                }
                return inkBridge.ibCombinedStop("Missing replacement approval. Both pages kept.")
            }
            if (page !== a.page) return inkBridge.ibCombinedStop("Page changed. Check the new page.")
            if (phase === 1) {
                a.inserted = inserted
                inkBridge.ibPhase = 2
                inkBridge.ibTicks = 0
                console.log("InkBridge combined navigating")
                scene.goToPage(slot)
            }
        }
        Timer {
            interval: 400
            repeat: true
            running: inkBridge.ibCombined !== null && inkBridge.ibPhase !== -1 && inkBridge.ibPhase !== 3
            onTriggered: inkBridge.ibCombinedTick()
        }

''')
before('                    text: inkBridge.replyCurrent ? "InkBridge','''                    visible: !ibApprovalBar.visible
''')
before('                Image {\r\n                    id: inkBridgeReplyImage','''                Rectangle {
                    id: ibApprovalBar
                    visible: !!inkBridge.ibCombined && !!inkBridge.replyCurrent &&
                             inkBridge.replyCurrent.token === inkBridge.ibCombined.token &&
                             inkBridge.ibPhase !== 3 && !inkBridge.nativeAttempted[inkBridge.replyCurrent.token]
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 5
                    width: parent.width-24
                    height: 45
                    color: "white"
                    border.width: 2
                    Text {
                        anchors.centerIn: parent
                        font.pixelSize: 21
                        text: inkBridge.ibPhase === -1 ? "Replace current page" : "Preparing replacement..."
                    }
                    TapHandler {
                        enabled: inkBridge.ibPhase === -1
                        acceptedPointerTypes: PointerDevice.Pen | PointerDevice.Finger | PointerDevice.Generic
                        gesturePolicy: TapHandler.DragThreshold
                        onTapped: inkBridge.ibApproveCombined("replace")
                    }
                }

''')
before('            if (data.pages.length !== 1) {','''            if (inkBridge.ibCombined && inkBridge.ibCombined.token === data.token &&
                inkBridge.ibPhase !== -1 && inkBridge.ibPhase !== 3) {
                replyNotice = "An editable page is being prepared."
                return
            }
''')
change('text: "Add to InkBridge"', 'text: "Add image"')
change('function closeReply() {', """function closeReply() {
            if (ibCombined && ibPhase !== -1 && ibPhase !== 3) ibPhase = 3""")
(here/'inkbridge-direct.qmd').write_bytes(src.encode())
