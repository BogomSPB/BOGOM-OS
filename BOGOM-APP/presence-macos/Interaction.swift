import AppKit
import Metal

// Карта вычисляется только из позиций собственных частиц. Экран и окна других
// приложений не считываются. Клавиша Option передаёт управление Finder.
struct DustMask {
    static func contains(_ point:NSPoint, frame:NSRect, map:MTLBuffer) -> Bool {
        guard frame.contains(point), map.length >= 128*80*4 else { return false }
        let x=Int((point.x-frame.minX)*128/frame.width), y=Int((point.y-frame.minY)*80/frame.height)
        let cells=map.contents().bindMemory(to:UInt32.self,capacity:128*80)
        var hits=0
        for row in max(0,y-1)...min(79,y+1) {
            for col in max(0,x-1)...min(127,x+1) where cells[row*128+col] != 0 { hits+=1 }
        }
        return hits>=2
    }
}

final class DustPanel:NSPanel {
    override var canBecomeKey:Bool {false}
    override var canBecomeMain:Bool {false}
    let input = OrbitView(frame:.zero)
    init(_ frame:NSRect) {
        super.init(contentRect:frame,styleMask:[.borderless,.nonactivatingPanel],backing:.buffered,defer:false)
        isReleasedWhenClosed=false; isOpaque=false; hasShadow=false
        backgroundColor = .clear
        isExcludedFromWindowsMenu=true; hidesOnDeactivate=false; animationBehavior = .none
        collectionBehavior=[.canJoinAllSpaces,.stationary,.ignoresCycle]
        level=NSWindow.Level(rawValue:Int(CGWindowLevelForKey(.desktopIconWindow))+1)
        title="BOGOM · Поворот"; ignoresMouseEvents=true; contentView=input
    }
    func connect(_ engine:PresenceRenderer?) {
        if input.engine === engine && input.flat == nil {return}
        stop()
        guard let engine else { return }
        input.engine=engine
        engine.picking = { [weak self] mask in self?.input.update(mask) }
        orderFrontRegardless()
    }
    func connectFlat(_ view:FlatPresenceView) {
        if input.flat === view {return}
        stop()
        input.flat=view
        input.watchFlat()
        orderFrontRegardless()
    }
    func stop() {
        input.detach()
        ignoresMouseEvents=true
        orderOut(nil)
    }
}

final class OrbitView:NSView {
    weak var engine:PresenceRenderer?
    weak var flat:FlatPresenceView?
    private var dragging=false,gesture=false
    private var timeout:Timer?,timer:Timer?
    private var anchor:NSPoint?
    private var focus=false
    override func acceptsFirstMouse(for event:NSEvent?) -> Bool {true}
    override func resetCursorRects() {
        if focus {addCursorRect(bounds,cursor:dragging ? .closedHand : .openHand)}
    }
    override func draw(_ dirtyRect:NSRect) {
        // Полностью прозрачные пиксели окна macOS пропускают мышь.
        if focus { NSColor.black.withAlphaComponent(0.005).setFill(); dirtyRect.fill() }
    }
    private func enable(_ hit:Bool) {
        guard let window else {return}
        if dragging && NSEvent.pressedMouseButtons & 1 == 0 { releaseDrag() }
        let on=dragging || gesture || (hit && !NSEvent.modifierFlags.contains(.option) && NSEvent.pressedMouseButtons==0)
        if on != focus {
            focus=on; window.ignoresMouseEvents = !on
            window.invalidateCursorRects(for:self); needsDisplay=true
        }
    }
    func update(_ mask:MTLBuffer) {
        guard let window else {return}
        enable(DustMask.contains(NSEvent.mouseLocation,frame:window.frame,map:mask))
    }
    func watchFlat() {
        let t=Timer(timeInterval:1.0/20,repeats:true) { [weak self] _ in
            guard let self,let window=self.window,let flat=self.flat else {return}
            self.enable(flat.covers(window.convertPoint(fromScreen:NSEvent.mouseLocation)))
        }
        timer=t; RunLoop.main.add(t,forMode:.common)
    }
    private func hold(_ value:Bool) { engine?.holding=value; flat?.holding=value }
    private func change(_ x:CGFloat,_ y:CGFloat) {
        engine?.orbit(Float(x),Float(y)); flat?.orbit(Float(x),Float(y))
    }
    private func releaseDrag() {
        dragging=false; anchor=nil; hold(gesture); window?.invalidateCursorRects(for:self)
    }
    private func touch(_ event:NSEvent) {
        let p=convert(event.locationInWindow,from:nil)
        engine?.sense.contact(p,in:bounds)
        flat?.sense.contact(p,in:bounds)
    }
    override func mouseDown(with event:NSEvent) {
        touch(event)
        if event.clickCount==2 {
            engine?.resetView(); flat?.resetView()
            return
        }
        dragging=true; anchor=event.locationInWindow; hold(true)
        window?.invalidateCursorRects(for:self)
    }
    override func mouseDragged(with event:NSEvent) {
        guard dragging,let old=anchor else {return}
        let p=event.locationInWindow
        change((p.x-old.x)*0.012,(old.y-p.y)*0.011)
        anchor=p
    }
    override func mouseUp(with event:NSEvent) { releaseDrag() }
    private func gestureBegan() {
        gesture=true; hold(true); timeout?.invalidate()
        let t=Timer(timeInterval:0.22,repeats:false) { [weak self] _ in
            guard let self else {return}
            self.gesture=false; self.hold(self.dragging)
        }
        timeout=t; RunLoop.main.add(t,forMode:.common)
    }
    override func scrollWheel(with event:NSEvent) {
        guard event.momentumPhase.isEmpty else {return}
        touch(event); gestureBegan()
        let gain:CGFloat=event.hasPreciseScrollingDeltas ? 0.008 : 0.085
        if !event.hasPreciseScrollingDeltas && event.scrollingDeltaX==0 {
            change(event.scrollingDeltaY*gain,0)
        } else { change(event.scrollingDeltaX*gain,-event.scrollingDeltaY*gain) }
    }
    override func rotate(with event:NSEvent) {
        touch(event); gestureBegan(); change(CGFloat(event.rotation) * CGFloat.pi/180,0)
    }
    func detach() {
        timer?.invalidate();timer=nil;timeout?.invalidate();timeout=nil
        gesture=false;releaseDrag();engine?.picking=nil;engine=nil;flat=nil
        focus=false;needsDisplay=true
    }
}
